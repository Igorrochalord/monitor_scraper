import random
import threading
import requests
from bs4 import BeautifulSoup
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import re 
from urllib.parse import urljoin
from .connect_local import conectarBanco
#from connect_local import conectarBanco

class Base:
    def __init__(self):
        print("Configurando o Scraper da ALAC...")
        self._connect_to_database()
        self.BASE_URL = "https://www.al.ac.leg.br"
        self.LISTING_URL_TEMPLATE = "https://www.al.ac.leg.br/?cat=3&paged={}"
        self.ORIGIN = "alac"
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        }
        self.MAX_PAGES_TO_SCRAPE = 1
        self.MAX_WORKERS_PAGES = 3
        self.MAX_WORKERS_CONTENT = 8
        self.GLOBAL_SEMAPHORE = threading.Semaphore(10)

        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        """
        Método para estabelecer a conexão com o banco de dados.
        """
        self.client = conectarBanco()
        if not self.client:
            raise Exception("Não foi possível conectar ao banco de dados.")

        self.database = self.client["database"]
        self.news_collection = self.database["noticias"]
        self.content_collection = self.database["noticias_conteudo"]

    def _request_with_retry(self, url, attempts=3, timeout=15):
        for i in range(attempts):
            try:
                with self.GLOBAL_SEMAPHORE:
                    response = requests.get(url, headers=self.HEADERS, timeout=timeout)
                response.raise_for_status() 
                time.sleep(random.uniform(0.5, 1.2)) 
                return response
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i) 
        return None

    def _parse_date(self, date_string):
        # Converte string de data no formato "DD de Mês de YYYY" para datetime.
        if not date_string:
            return None
        
        date_string_clean = date_string.strip()
        
        meses_pt = {
            'janeiro': 1, 'fevereiro': 2, 'março': 3, 'abril': 4,
            'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
            'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
        }

        try:
            parts = date_string_clean.lower().split(' de ')
            if len(parts) == 3:
                day = int(parts[0])
                month = meses_pt.get(parts[1])
                year = int(parts[2])
                if month:
                    return datetime(year, month, day, 0, 0, 0)
        except ValueError as e:
            print(f"[WARN] Erro ao parsear '{date_string_clean}' como 'DD Mês YYYY': {e}.")
        
        print(f"[WARN] Nenhum formato de data correspondente para ALAC: '{date_string_clean}'. Retornando None.")
        return None

    def _process_listing_page(self, page_number):
        print(f"\n[INFO] Processando página de listagem: {page_number}")
        
        url = self.LISTING_URL_TEMPLATE.format(page_number)
        response = self._request_with_retry(url)
        if not response:
            return []

        soup = BeautifulSoup(response.text, 'html.parser')
        
        news_items_data = []
        news_blocks = soup.find('div', class_='zak-posts').find_all('article', class_=lambda c: c and 'post' in c)

        if not news_blocks:
            print("[INFO] Nenhum bloco de notícia encontrado no HTML fornecido.")
            return []

        for block in news_blocks:
            link_tag = block.find('h2', class_='entry-title').find('a', href=True)
            if not link_tag:
                continue
            
            link_full = link_tag['href']
            if not link_full.startswith('http'):
                link_full = urljoin(self.BASE_URL, link_full)
            
            title = link_tag.get_text(strip=True)
            
            summary_tag = block.find('div', class_='zak-entry-summary')
            summary_listing = summary_tag.find('p').get_text(strip=True) if summary_tag and summary_tag.find('p') else ""
            
            date_tag = block.find('time', class_='entry-date')
            date_text_listing = date_tag.get_text(strip=True) if date_tag else ""
            
            parsed_date_obj = self._parse_date(date_text_listing)
            if parsed_date_obj is None: 
                print(f"[WARN] Data de listagem '{date_text_listing}' inválida para '{title}'. Usando data UTC atual zerada.")
                parsed_date_obj = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

            image_listing_url = None
            img_tag = block.find('img', class_='wp-post-image')
            if img_tag and img_tag.get('src'):
                img_src = img_tag['src']
                if not img_src.startswith('http'):
                    image_listing_url = urljoin(self.BASE_URL, img_src)
                else:
                    image_listing_url = img_src

            if not link_full or self.news_collection.find_one({"url": link_full}):
                print(f"[SKIP] Já existe ou link inválido: {link_full}")
                continue

            news_data = {
                "url": link_full,
                "date": parsed_date_obj,
                "origem": self.ORIGIN,
                "title": title
            }
            inserted_id = self.news_collection.insert_one(news_data).inserted_id

            news_items_data.append((link_full, parsed_date_obj, title, summary_listing, inserted_id))

        return news_items_data

    def _scrape_news_detailed_content(self, news_item_data):
        link, date_obj_from_list, title_from_list, summary_from_list, news_id = news_item_data
        
        if self.content_collection.find_one({"id": news_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {news_id}")
            return False

        response = self._request_with_retry(link)
        if not response:
            print(f"[ERRO] Falha ao acessar conteúdo de {link}")
            return None

        soup = BeautifulSoup(response.text, 'html.parser')
        
        title_tag = soup.find('h1', class_='entry-title')
        final_title = title_tag.get_text(strip=True) if title_tag else title_from_list

        summary_tag = soup.find('div', class_='zak-entry-summary')
        summary_final = summary_tag.find('p').get_text(strip=True) if summary_tag and summary_tag.find('p') else summary_from_list
        
        final_date_obj = date_obj_from_list
        date_time_attr = soup.find('time', class_='entry-date')['datetime'] if soup.find('time', class_='entry-date') else None
        
        if date_time_attr:
            try:
                parsed_internal_date = datetime.fromisoformat(date_time_attr.split('-05:00')[0])
                final_date_obj = parsed_internal_date
                print(f"[INFO] Data da interna usada para '{final_title[:60]}': {final_date_obj.strftime('%d/%m/%Y')}")
            except Exception as e:
                print(f"[WARN] Erro ao parsear data interna '{date_time_attr}': {e}. Usando data da listagem.")

        main_content_container = soup.find('div', class_='entry-content')
        
        description_html_array = []
        images_list = []

        if main_content_container:
            print(f"[INFO] Contêiner 'entry-content' encontrado. Extraindo conteúdo...")

            for img_tag in main_content_container.find_all('img', src=True):
                image_src = img_tag['src']
                if not image_src.startswith('http'):
                    image_src = urljoin(self.BASE_URL, image_src)
                if image_src not in images_list:
                    images_list.append(image_src)
            
            for element in main_content_container.find_all(['script', 'style', 'iframe', 'nav', 'footer', 'aside']):
                element.decompose()
            
            description_html_array.append(f'<div style="word-wrap: break-word;">{str(main_content_container)}</div>')

        else:
            print(f"[WARN] Contêiner 'entry-content' não encontrado para {link}. Descrição e imagens vazias.")
        
        content_data = {
            "url": link,
            "date": final_date_obj,
            "description": description_html_array,
            "id": news_id,
            "images": images_list,
            "origem": self.ORIGIN,
            "resumo": summary_final,
            "title": final_title
        }

        self.content_collection.update_one(
            {"id": news_id},
            {'$set': content_data},
            upsert=True
        )
        print(f"[OK] Conteúdo salvo para: {final_title[:60]}...")
        return True

    def run(self):
        print("Iniciando scraping do ALAC...")
        
        all_listing_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGES) as executor_pages:
            futures_pages = [
                executor_pages.submit(self._process_listing_page, i) for i in range(1, self.MAX_PAGES_TO_SCRAPE + 1)
            ]

            for future in as_completed(futures_pages):
                try:
                    page_tasks = future.result()
                    if not page_tasks:
                        print("[INFO] Uma página não retornou notícias. Assumindo fim da paginação.")
                        break 
                    all_listing_tasks.extend(page_tasks)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar uma página de listagem: {e}")
        
        if all_listing_tasks:
            print(f"\n[INFO] Total de {len(all_listing_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")
            
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTENT) as executor_content:
                futures_content = []
                for news_item_tuple in all_listing_tasks:
                    futures_content.append(
                        executor_content.submit(
                            self._scrape_news_detailed_content, 
                            news_item_tuple
                        )
                    )
                
                for _ in as_completed(futures_content):
                    pass 

        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER ALAC CONCLUÍDO -----")
        self.client.close() 

if __name__ == "__main__":
    try:
        scraper = Base()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")