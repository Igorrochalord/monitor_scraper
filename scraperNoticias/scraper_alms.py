import random
import threading
import requests
from bs4 import BeautifulSoup
# import connect_local
from .connect_local import conectarBanco
import time
from datetime import datetime 
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperALMS:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALMS -----")

        # Conexão com o banco de dados MongoDB
        self.client = conectarBanco()
        if not self.client:
            raise Exception("Erro: Não foi possível conectar ao banco de dados. Saindo.")
        
        self.database = self.client["database"]
        self.noticias_collection = self.database["noticias"]
        self.noticias_conteudo_collection = self.database["noticias_conteudo"]

        # Configurações de scraping
        self.BASE_URL = "https://al.ms.gov.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/Agencia-de-Noticias" 
        self.ORIGEM = "alms" 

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

    def _parse_date_alms(self, date_str_ddmmyyyy):
        """Método auxiliar para converter uma string de data para um objeto date."""
        try:
            return datetime.strptime(date_str_ddmmyyyy.strip(), "%d/%m/%Y").date()
        except ValueError as e:
            print(f"[WARN] Erro ao parsear data '{date_str_ddmmyyyy}': {e}. Retornando data UTC atual.")
            return datetime.utcnow().date()

    def _parse_time_alms(self, time_str_hhmm):
        """Método auxiliar para converter uma string de hora para um objeto time."""
        try:
            parts = time_str_hhmm.strip().split(':')
            hour = int(parts[0])
            minute = int(parts[1])
            return datetime.min.replace(hour=hour, minute=minute).time() 
        except Exception as e:
            print(f"[WARN] Erro ao parsear hora '{time_str_hhmm}': {e}.")
        return datetime.min.time()

    def _scrap_noticia_conteudo_detalhado(self, link, data_obj_combined, titulo, resumo_listagem, noticia_id):
        """Coleta o conteúdo detalhado de uma notícia e o salva no DB."""
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_com_retry(link)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        text_content_div = soup.find('div', class_='col-lg-10 col-lg-offset-1') 
        
        description_html_array = []
        images_list = []

        if text_content_div:
            all_p_tags = text_content_div.find_all('p') 
            paragraphs_html = '\n'.join([str(p_tag).strip() for p_tag in all_p_tags])
            
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)
        else:
            print(f"[WARN] Contêiner de texto 'col-lg-10 col-lg-offset-1' não encontrado para {link}. Descrição vazia.")
        
        image_container_div = soup.find('div', class_='col-lg-8 col-lg-offset-2 marginbot20')
        if image_container_div:
            img_tag = image_container_div.find('img', class_='img-responsive', src=True)
            if img_tag:
                image_src = img_tag['src']
                if not image_src.startswith('http'):
                    image_src = f"{self.BASE_URL}{image_src}"
                images_list.append(image_src)
        else:
            print(f"[INFO] Contêiner de imagem 'col-lg-8 col-lg-offset-2' não encontrado para {link}. Imagem vazia.")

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

    def _processar_pagina_listagem_alms(self, pagina_num):
        """Coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        url_listagem = f"{self.NOTICIAS_LISTING_URL_BASE}?page={pagina_num}"
        
        print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
        
        resp = self._request_com_retry(url_listagem)
        if not resp:
            print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
            return []

        soup = BeautifulSoup(resp.text, 'html.parser')
        news_list_container = soup.find('ul', class_='newslist')
        
        tarefas_conteudo_para_pagina = []

        if not news_list_container:
            print(f"[INFO] Nenhuma lista de notícias (ul.newslist) encontrada na página {pagina_num}. Fim do conteúdo?")
            return []

        current_date_str = "" 
        for child in news_list_container.children:
            if child.name == 'b':
                current_date_str = child.get_text(strip=True)
                print(f"[INFO] Nova data de grupo: {current_date_str}")
            elif child.name == 'li': 
                item_news_list_div = child.find('div', class_='itemnewslist')
                if not item_news_list_div: continue 
                h6_tag = item_news_list_div.find('h6')
                link_tag = h6_tag.find('a', class_='Titulo_noticia', href=True) if h6_tag else None
                
                if not link_tag:
                    print(f"[WARN] Link não encontrado para um item de notícia. Pulando.")
                    continue

                full_text_in_h6 = link_tag.get_text(strip=True) 

                if ' - ' in full_text_in_h6:
                    time_title_parts = full_text_in_h6.split(' - ', 1) 
                    time_str_hhmm = time_title_parts[0].strip() 
                    titulo = time_title_parts[1].strip() 
                else:
                    time_str_hhmm = "00:00" 
                    titulo = full_text_in_h6.strip()

                link_completo = f"{self.BASE_URL}{link_tag['href']}" if link_tag['href'].startswith('/') else link_tag['href']
                resumo_listagem = ""

                parsed_date_part = self._parse_date_alms(current_date_str) 
                parsed_time_part = self._parse_time_alms(time_str_hhmm) 
                
                data_obj_combined = datetime.combine(parsed_date_part, parsed_time_part)

                news_data = {
                    "url": link_completo,
                    "date": data_obj_combined,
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
                
                tarefas_conteudo_para_pagina.append((link_completo, data_obj_combined, titulo, resumo_listagem, news_id))

        return tarefas_conteudo_para_pagina

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER ALMS (Assembleia Legislativa de Mato Grosso do Sul) -----")
        
        count_noticias_alms = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        
        print(f"Execução: {'Primeira' if count_noticias_alms == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
            futuros_paginas = {
                executor_paginas.submit(self._processar_pagina_listagem_alms, i): i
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
                        link, data_obj_combined, titulo, resumo_listagem, news_id
                    ) for link, data_obj_combined, titulo, resumo_listagem, news_id in all_content_tasks
                ]
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
                    
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER ALMS CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperALMS()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")