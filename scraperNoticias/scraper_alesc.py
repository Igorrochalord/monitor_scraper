import random
import threading
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import datetime

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, WebDriverException

class ScraperALSC:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALESC -----")
        
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados. Saindo.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise # Relança a exceção para que o programa pare.

        self.BASE_URL = "https://agenciaal.alesc.sc.gov.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/index.php/noticias"
        self.ORIGEM = "alesc"
        
        self.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        self.MAX_PAGINAS_RASPAR = 50
        self.PAGE_SLEEP_INTERVAL = (0.5, 1.5)
        self.REQUEST_TIMEOUT = 20
        self.MAX_ATTEMPTS = 3
        self.driver_lock = threading.Lock()
        self.driver = self._create_webdriver()

        print("Configuração concluída com sucesso.")

    def _create_webdriver(self):
        """Cria e devolve uma instância configurada do Chrome WebDriver."""
        options = Options()
        options.add_argument("--headless")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument(f"user-agent={self.USER_AGENT}")
        options.add_argument("--window-size=1920,1080")
        return webdriver.Chrome(options=options)

    def _restart_driver(self):
        """Reinicia a instância do WebDriver em caso de falha."""
        with self.driver_lock:
            if self.driver:
                try:
                    self.driver.quit()
                except Exception as e:
                    print(f"[WARN] Não foi possível encerrar o driver atual: {e}")
            self.driver = self._create_webdriver()

    def _get_page_html(self, url, wait_locator=None):
        """Obtém o HTML de uma página utilizando Selenium com retentativas."""
        ultimo_erro = None
        for tentativa in range(1, self.MAX_ATTEMPTS + 1):
            try:
                with self.driver_lock:
                    if self.driver is None:
                        self.driver = self._create_webdriver()
                    self.driver.get(url)
                    if wait_locator:
                        by, value = wait_locator
                        WebDriverWait(self.driver, self.REQUEST_TIMEOUT).until(
                            EC.presence_of_element_located((by, value))
                        )
                    html = self.driver.page_source
                time.sleep(random.uniform(*self.PAGE_SLEEP_INTERVAL))
                return html
            except (TimeoutException, WebDriverException) as e:
                ultimo_erro = e
                print(f"[WARN] Falha ao carregar '{url}' (tentativa {tentativa}/{self.MAX_ATTEMPTS}): {e}")
                self._restart_driver()
                time.sleep(tentativa)
            except Exception as e:
                ultimo_erro = e
                print(f"[ERRO] Erro inesperado ao carregar '{url}' (tentativa {tentativa}/{self.MAX_ATTEMPTS}): {e}")
                self._restart_driver()
                time.sleep(tentativa)
        print(f"[ERRO] Não foi possível obter o HTML após múltiplas tentativas para: {url}. Último erro: {ultimo_erro}")
        return None

    def _shutdown_resources(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception as e:
                print(f"[WARN] Não foi possível encerrar o driver Selenium: {e}")
            finally:
                self.driver = None
        if getattr(self, "client", None):
            try:
                self.client.close()
            except Exception as e:
                print(f"[WARN] Não foi possível encerrar a conexão com o banco: {e}")

    def _parse_full_date_alesc(self, date_string):
        """Método auxiliar para converter a string de data para um objeto datetime, zerando a hora."""
        try:
            dt_obj = datetime.strptime(date_string.strip(), "%d/%m/%Y")
            return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError as e:
            print(f"[WARN] Erro ao parsear data completa '{date_string}': {e}. Retornando data UTC atual zerada.")
            return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    def _parse_time_alesc(self, time_string):
        """Método auxiliar para converter a string de hora para um objeto time."""
        try:
            parts = time_string.strip().split(':')
            hour = int(parts[0])
            minute = int(parts[1])
            return datetime.min.replace(hour=hour, minute=minute).time()
        except Exception as e:
            print(f"[WARN] Erro ao parsear hora '{time_string}': {e}.")
        return datetime.min.time()

    def _scrap_noticia_conteudo_detalhado(self, link, data_obj_combined, titulo, resumo_listagem, noticia_id):
        """Método para coletar o conteúdo detalhado de uma notícia e o salvar no DB."""
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        page_html = self._get_page_html(link, wait_locator=(By.CSS_SELECTOR, "div.cont_desc_noticia"))
        if not page_html:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(page_html, 'html.parser')
        
        cont_desc_noticia_div = soup.find('div', class_='cont_desc_noticia')
        
        description_html_array = []
        images_list = []

        if cont_desc_noticia_div:
            format_editor_div = cont_desc_noticia_div.find('div', class_='format_editor')
            
            if format_editor_div:
                inner_html_content = str(format_editor_div.decode_contents()).strip()
                formatted_description = f'<div style="word-wrap: break-word;">\n{inner_html_content}\n</div>'
                description_html_array.append(formatted_description)
                
                first_img_tag = format_editor_div.find('img', src=True)
                if first_img_tag:
                    image_src = first_img_tag['src']
                    if not image_src.startswith('http'):
                        image_src = f"{self.BASE_URL}{image_src}"
                    images_list.append(image_src)
            else:
                print(f"[WARN] Contêiner 'format_editor' não encontrado em 'cont_desc_noticia' para {link}. Descrição vazia.")
        else:
            print(f"[WARN] Contêiner 'cont_desc_noticia' não encontrado para {link}. Descrição vazia.")
        
        resumo_final = resumo_listagem
        
        content_data = {
            "url": link,
            "date": data_obj_combined,
            "description": description_html_array,
            "id": noticia_id,
            "images": images_list,
            "origem": self.ORIGEM,
            "resumo": resumo_final,
            "title": titulo
        }

        self.noticias_conteudo_collection.update_one({"id": noticia_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {titulo}")
        return True

    def _processar_pagina_listagem_alesc(self, pagina_num):
        """Método que coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        offset = (pagina_num - 1) * 8
        url_listagem = f"{self.NOTICIAS_LISTING_URL_BASE}/P{offset}" if offset > 0 else self.NOTICIAS_LISTING_URL_BASE
        
        print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
        
        page_html = self._get_page_html(url_listagem, wait_locator=(By.CSS_SELECTOR, "div.item_gabinete"))
        if not page_html:
            print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
            return [], 0

        soup = BeautifulSoup(page_html, 'html.parser')
        noticia_blocos = soup.find_all('div', class_='item_gabinete')

        tarefas_conteudo_para_pagina = []

        if not noticia_blocos:
            print(f"[INFO] Nenhuma notícia encontrada na página {pagina_num}. Fim do conteúdo?")
            return [], 0

        for bloco in noticia_blocos:
            titulo_tag = bloco.find('h1', class_='vintedois').find('a', href=True)
            titulo = titulo_tag.get_text(strip=True) if titulo_tag else "Sem Título"
            link_relativo = titulo_tag['href'] if titulo_tag else None
            
            link_completo = f"{self.BASE_URL}{link_relativo}" if link_relativo and not link_relativo.startswith('http') else link_relativo

            if not link_completo:
                print(f"[WARN] Link não encontrado para '{titulo}'. Pulando.")
                continue
            
            resumo_tag = bloco.find('p').find('a', class_='grey')
            resumo_listagem = resumo_tag.get_text(strip=True) if resumo_tag else ""

            data_div = bloco.find('div', class_='data_list_gabinete')
            data_str_full = data_div.get_text(separator=' ', strip=True) if data_div else ""
            
            parts_data_str = data_str_full.split(' - ')
            
            date_part_str_to_parse = ""
            if len(parts_data_str) >= 2:
                date_time_parts_raw = data_str_full.split(' - ')
                for part in date_time_parts_raw:
                    if '/' in part and len(part.split('/')) == 3:
                        date_part_str_to_parse = part.strip()
                        break
                
                if not date_part_str_to_parse and len(date_time_parts_raw) > 0:
                     date_part_str_to_parse = date_time_parts_raw[0].strip()

            data_obj_only_date = self._parse_full_date_alesc(date_part_str_to_parse) 
            if not data_obj_only_date:
                data_obj_only_date = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                print(f"[WARN] Falha crítica ao parsear data de listagem '{date_part_str_to_parse}'. Usando data atual zerada.")
            
            news_data = {
                "url": link_completo,
                "date": data_obj_only_date,
                'origem' : self.ORIGEM,
                "title": titulo,
            }
            
            existing_news_doc = self.noticias_collection.find_one({"url": news_data["url"]})
            if existing_news_doc:
                news_id = existing_news_doc["_id"]
                print(f"[SKIP] Notícia básica já existe: {titulo}")
            else:
                result = self.noticias_collection.insert_one(news_data)
                news_id = result.inserted_id
                print(f"[OK] Notícia básica inserida: {titulo}")
            
            tarefas_conteudo_para_pagina.append((link_completo, data_obj_only_date, titulo, resumo_listagem, news_id))

        return tarefas_conteudo_para_pagina, 0

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER ALESC (Assembleia Legislativa de Santa Catarina) -----")
        try:
            count_noticias_alesc = self.noticias_collection.count_documents({'origem': self.ORIGEM})
            num_paginas_a_raspar = 1
            
            print(f"Execução: {'Primeira' if count_noticias_alesc == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

            all_content_tasks = []

            for page_num in range(1, num_paginas_a_raspar + 1):
                try:
                    tasks_from_page, _ = self._processar_pagina_listagem_alesc(page_num)
                    if not tasks_from_page:
                        print(f"[INFO] Página {page_num} não retornou notícias. Possível fim da paginação ou erro.")
                    all_content_tasks.extend(tasks_from_page)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar página {page_num}: {e}")
                time.sleep(random.uniform(*self.PAGE_SLEEP_INTERVAL))
            
            if all_content_tasks:
                print(f"\n[INFO] Total de {len(all_content_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")

                conteudos_processados_count = 0
                for link, data_obj_only_date, titulo, resumo_listagem, news_id in all_content_tasks:
                    if self._scrap_noticia_conteudo_detalhado(link, data_obj_only_date, titulo, resumo_listagem, news_id):
                        conteudos_processados_count += 1
                    time.sleep(random.uniform(*self.PAGE_SLEEP_INTERVAL))
                print(f"[INFO] Conteúdos detalhados processados: {conteudos_processados_count}")

            else:
                print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

            print("----- SCRAPER ALESC CONCLUÍDO -----")
        finally:
            self._shutdown_resources()

if __name__ == "__main__":
    try:
        scraper = ScraperALSC()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")
