import random
import threading
import requests
from bs4 import BeautifulSoup
# import connect_local
from .connect_local import conectarBanco
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ScraperALMG:
    """
    Classe para raspar notícias da Assembleia Legislativa de Minas Gerais (ALMG).
    """

    def __init__(self):
        """
        Inicializa o scraper, configurando a conexão com o banco de dados
        e as variáveis de scraping.
        """
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALEMG -----")
        
        self.client = conectarBanco()
        if not self.client:
            raise Exception("Erro: Não foi possível conectar ao banco de dados. Saindo.")
        
        self.database = self.client["database"]
        self.noticias_collection = self.database["noticias"]
        self.noticias_conteudo_collection = self.database["noticias_conteudo"]
        
        self.BASE_URL = "https://www.almg.gov.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/comunicacao/noticias/index.html"
        self.ORIGEM = "almg"
        
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.8,en-US;q=0.5,en;q=0.3",
            "Referer": self.BASE_URL
        }
        
        self.MAX_PAGINAS_RASPAR = 50
        self.MAX_WORKERS_PAGINAS = 3
        self.MAX_WORKERS_CONTEUDO = 8
        self.SEMAFORO_GLOBAL = threading.Semaphore(10)
        
        print("Configuração concluída com sucesso.")

    def _request_com_retry(self, url, tentativas=3, timeout=10):
        """Método auxiliar para fazer requisições HTTP com retentativas e semáforo."""
        for i in range(tentativas):
            try:
                with self.SEMAFORO_GLOBAL:
                    resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if resp.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    return resp
                print(f"[WARN] URL: {url} status {resp.status_code}. Tentativa {i+1}/{tentativas}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_datetime_almg(self, date_string):
        """Método auxiliar para converter a string de data para um objeto datetime."""
        clean_date_string = date_string.split(" - Atualizado em")[0].strip()
        try:
            dt_obj = datetime.strptime(clean_date_string, "%d/%m/%Y - %H:%M")
            return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            try:
                return datetime.strptime(clean_date_string, "%d/%m/%Y")
            except ValueError as e:
                print(f"[WARN] Erro ao parsear data '{clean_date_string}': {e}. Retornando data UTC atual.")
                return datetime.utcnow()

    def _scrap_noticia_conteudo_detalhado(self, link, data_obj, titulo, resumo_listagem, noticia_id, imagem_listagem_url):
        """Método para coletar o conteúdo detalhado de uma notícia e o salvar no DB."""
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_com_retry(link)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        content_container = soup.find('div', class_='texto-com-ancoras')
        
        description_html_array = []
        images_list = []

        if imagem_listagem_url:
            images_list.append(imagem_listagem_url)

        if content_container:
            content_elements = content_container.find_all(['p', 'h2', 'h3', 'h4', 'h5', 'h6'])
            paragraphs_html = '\n'.join([str(el).strip() for el in content_elements])
            
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)

            for img_tag in content_container.find_all('img', class_='img-fluid', src=True):
                src = img_tag['src']
                if src:
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    if src not in images_list:
                        images_list.append(src)
        else:
            print(f"[WARN] Contêiner 'texto-com-ancoras' não encontrado para {link}. Descrição vazia.")
        
        resumo_final = resumo_listagem 
        
        content_data = {
            "url": link,
            "date": data_obj,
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

    def _processar_pagina_listagem_almg(self, pagina_num):
        """Método que coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        url_listagem = f"{self.NOTICIAS_LISTING_URL_BASE}?reloaded&page={pagina_num}&sort=instancedate_dt+desc"
        print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
        
        resp = self._request_com_retry(url_listagem)
        if not resp:
            print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
            return []

        soup = BeautifulSoup(resp.text, 'html.parser')
        noticia_blocos = soup.find_all('article', class_='card')

        tarefas_conteudo_para_pagina = []

        if not noticia_blocos:
            print(f"[INFO] Nenhuma notícia encontrada na página {pagina_num}. Fim do conteúdo.")
            return []

        for bloco in noticia_blocos:
            titulo_tag = bloco.find('h2').find('a', href=True)
            titulo = titulo_tag.get_text(strip=True) if titulo_tag else "Sem Título"
            link_relativo = titulo_tag['href'] if titulo_tag else None
            link_completo = f"{self.BASE_URL}{link_relativo}" if link_relativo and not link_relativo.startswith('http') else link_relativo

            if not link_completo:
                print(f"[WARN] Link não encontrado para '{titulo}'. Pulando.")
                continue
            
            resumo_tag = bloco.find('p', class_='d-none d-lg-block mb-0')
            resumo_listagem = resumo_tag.get_text(strip=True) if resumo_tag else ""

            data_tag = bloco.find('small', class_='mt-2 text-gray-550')
            data_str = data_tag.get_text(strip=True) if data_tag else ""
            data_obj = self._parse_datetime_almg(data_str)

            imagem_listagem_url = None
            img_tag = bloco.find('img', class_='object-fit-cover', src=True)
            if img_tag:
                src = img_tag['src']
                if not src.startswith('http'):
                    src = f"{self.BASE_URL}{src}"
                imagem_listagem_url = src

            news_data = {
                "url": link_completo,
                "date": data_obj,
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
            
            tarefas_conteudo_para_pagina.append((link_completo, data_obj, titulo, resumo_listagem, news_id, imagem_listagem_url))
        
        return tarefas_conteudo_para_pagina

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER ALEMG -----")
        
        count_noticias_almg = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        
        print(f"Execução: {'Primeira' if count_noticias_almg == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
            futuros_paginas = {
                executor_paginas.submit(self._processar_pagina_listagem_almg, i): i
                for i in range(1, num_paginas_a_raspar + 1)
            }

            for future in as_completed(futuros_paginas):
                page_num = futuros_paginas[future]
                try:
                    tasks_from_page = future.result()
                    if not tasks_from_page:
                        print(f"[INFO] Página {page_num} não retornou notícias. Possível fim da paginação ou erro.")
                    all_content_tasks.extend(tasks_from_page)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar página {page_num}: {e}")
                time.sleep(random.uniform(0.5, 1.0))
        
        if all_content_tasks:
            print(f"\n[INFO] Total de {len(all_content_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")
            
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTEUDO) as executor_conteudo:
                futuros_conteudo = [
                    executor_conteudo.submit(
                        self._scrap_noticia_conteudo_detalhado, 
                        link, data_obj, titulo, resumo_listagem, news_id, imagem_listagem_url
                    ) for link, data_obj, titulo, resumo_listagem, news_id, imagem_listagem_url in all_content_tasks
                ]
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
                
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER ALEMG CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperALMG()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")