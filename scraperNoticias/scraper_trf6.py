import random
import threading
import requests
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperTRF6:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER TRF6 -----")
        
        self.BASE_URL = "https://portal.trf6.jus.br"
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        }
        self.SEMAFORO_GLOBAL = threading.Semaphore(10)
        self.MESES = {
            "janeiro": "01", "fevereiro": "02", "março": "03", "abril": "04",
            "maio": "05", "junho": "06", "julho": "07", "agosto": "08",
            "setembro": "09", "outubro": "10", "novembro": "11", "dezembro": "12"
        }
        self.MAX_PAGES_TO_SCRAPE = 1
        self.MAX_WORKERS_PAGES = 3
        self.MAX_WORKERS_CONTENT = 5
        self.ORIGEM = "trf6"

        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Não foi possível conectar ao banco de dados.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            print("Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _request_with_retry(self, url, tentativas=3, timeout=10):
        for i in range(tentativas):
            try:
                with self.SEMAFORO_GLOBAL:
                    resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if resp.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    return resp
                else:
                    print(f"[WARN] URL: {url} status {resp.status_code}. Tentativa {i+1}/{tentativas}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_date_trf6(self, date_string):
        try:
            parts = date_string.split(" de ")
            day = int(parts[0].strip())
            month_name = parts[1].strip()
            year = int(parts[2].strip()[:4])
            
            month_num = self.MESES.get(month_name.lower())
            if month_num:
                return datetime(year, int(month_num), day, 0, 0, 0)
        except Exception as e:
            print(f"[WARN] Erro ao parsear data '{date_string}': {e}. Retornando data UTC atual.")
        return datetime.utcnow()

    def _scrap_news_content(self, conteudo_url, data_obj, titulo, noticia_id):
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_with_retry(conteudo_url)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {conteudo_url}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        conteudo_div = soup.find('div', class_="ct-inner-content")
        description_html_array = []
        resumo_text = ""
        images_list = []

        if conteudo_div:
            description_html_array.append(str(conteudo_div).strip())
            first_p = conteudo_div.find('p')
            if first_p:
                resumo_text = first_p.text.strip()
            for img_tag in conteudo_div.find_all('img'):
                src = img_tag.get('src')
                if src:
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    images_list.append(src)
        else:
            print(f"[WARN] Div de conteúdo (ct-inner-content) não encontrada para {conteudo_url}")
        
        content_data = {
            "url": conteudo_url,
            "date": data_obj,
            "description": description_html_array,
            "id": noticia_id,
            "images": images_list,
            "origem": self.ORIGEM,
            "resumo": resumo_text,
            "title": titulo
        }

        self.noticias_conteudo_collection.update_one({"url": content_data["url"]}, 
                                                     {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {titulo}")
        return True

    def _process_news_listing(self, noticia_bloco):
        titulo = noticia_bloco.find('a').text.strip()
        link = noticia_bloco.find('a').get('href')
        data_str = noticia_bloco.find('div', class_="oxy-post-meta-date").text.strip()
        
        data_obj = self._parse_date_trf6(data_str)

        news_data = {
            "url": link,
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

        return (link, data_obj, titulo, news_id)

    def run(self):
        print("----- INICIANDO SCRAPER TRF6 -----")
        
        count_noticias_trf6 = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        if count_noticias_trf6 == 0:
            print("Primeira execução para TRF6, raspando 12 páginas.")
            num_paginas_a_raspar = 1
        else:
            print("Execuções subsequentes para TRF6, raspando 2 páginas.")
            num_paginas_a_raspar = 1

        all_content_tasks = []

        for pagina_num in range(1, num_paginas_a_raspar + 1):
            url_listagem = f"{self.BASE_URL}/noticias/page/{pagina_num}/"
            print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
            resp = self._request_with_retry(url_listagem)
            
            if not resp:
                print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
                continue

            soup = BeautifulSoup(resp.text, 'html.parser')
            noticias_blocos = soup.find_all('div', class_="oxy-post")

            if not noticias_blocos:
                print(f"[INFO] Nenhuma notícia encontrada na página {pagina_num}. Fim do conteúdo.")
                break

            for noticia_bloco in noticias_blocos:
                task = self._process_news_listing(noticia_bloco)
                if task:
                    all_content_tasks.append(task)
            
            time.sleep(random.uniform(0.5, 1.0))

        if all_content_tasks:
            print(f"\n[INFO] Total de {len(all_content_tasks)} notícias para extrair conteúdo detalhado.")
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTENT) as executor_conteudo:
                futuros_conteudo = {
                    executor_conteudo.submit(self._scrap_news_content, *task): task
                    for task in all_content_tasks
                }
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
        else:
            print("[INFO] Nenhuma notícia coletada para extrair conteúdo detalhado.")

        print(f"[INFO] Raspagem do TRF6 concluída.")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperTRF6()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")