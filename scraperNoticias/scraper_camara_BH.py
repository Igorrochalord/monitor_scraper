import random
import threading
import requests
from bs4 import BeautifulSoup
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import re 
from urllib.parse import urljoin

from .connect_local import conectarBanco
#from connect_local import conectarBanco

class CmbhScraper:
    def __init__(self):
        print("Configurando o Scraper da CMBH...")

        self._connect_to_database()

        self.BASE_URL = "https://www.cmbh.mg.gov.br"
        self.LISTING_URL_TEMPLATE = "https://www.cmbh.mg.gov.br/comunica%C3%A7%C3%A3o/noticias?page={}"
        self.ORIGIN = "cmbh"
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
        if not date_string:
            return None
        
        date_string_clean = date_string.strip()

        meses_pt = {
            'janeiro': 1, 'fevereiro': 2, 'março': 3, 'abril': 4,
            'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
            'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
        }

        try:
            match_listing = re.search(r'(\d{2}/\d{2}/\d{4})', date_string_clean)
            if match_listing:
                date_part = match_listing.group(1)
                date_obj = datetime.strptime(date_part, "%d/%m/%Y")
                return date_obj.replace(tzinfo=timezone.utc)
            
            # Padrão para a página interna: "dia da semana, DD Mês, YYYY - hh:mm"
            match_internal = re.search(r'\w+,\s*(\d{1,2})\s+(\w+),\s*(\d{4})', date_string_clean, re.IGNORECASE)
            if match_internal:
                day = int(match_internal.group(1))
                month = meses_pt.get(match_internal.group(2).lower())
                year = int(match_internal.group(3))
                if month:
                    return datetime(year, month, day, 0, 0, 0).replace(tzinfo=timezone.utc)
        except ValueError as e:
            print(f"[WARN] Erro ao parsear '{date_string_clean}': {e}.")
        
        print(f"[WARN] Nenhum formato de data correspondente para CMBH: '{date_string_clean}'. Retornando None.")
        return None

    def _process_listing_page(self, page_number):
        print(f"\n[INFO] Processando página de listagem: {page_number}")
        
        url = self.LISTING_URL_TEMPLATE.format(page_number)
        response = self._request_with_retry(url)
        if not response:
            return []

        soup = BeautifulSoup(response.text, 'html.parser')
        
        news_items_data = []
        news_blocks = soup.find_all('div', class_=lambda c: c and 'views-row' in c)

        if not news_blocks:
            print("[INFO] Nenhum bloco de notícia encontrado no HTML fornecido.")
            return []

        for block in news_blocks:
            title_tag = block.find('h4', class_='field-content')
            link_tag = title_tag.find('a', href=True) if title_tag else None
            
            if not link_tag:
                continue
            
            link_full = urljoin(self.BASE_URL, link_tag['href'])
            title = title_tag.get_text(strip=True)
            
            summary_tag = block.find('div', class_=lambda c: c and 'field-content' in c and 'hidden-xs' in c)
            summary_listing = summary_tag.get_text(strip=True) if summary_tag else ""
            
            date_tag = block.find('span', class_='date-display-single')
            date_text_listing = date_tag.get_text(strip=True) if date_tag else ""
            
            parsed_date_obj = self._parse_date(date_text_listing)
            if parsed_date_obj is None: 
                print(f"[WARN] Data de listagem '{date_text_listing}' inválida para '{title}'. Usando data UTC atual zerada.")
                parsed_date_obj = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

            image_listing_url = None
            img_tag = block.find('img', class_='img-responsive')
            if img_tag and img_tag.get('src'):
                img_src = img_tag['src']
                if not img_src.startswith('http'):
                    image_listing_url = urljoin(self.BASE_URL, img_src)
                else:
                    image_listing_url = img_src
            
            if self.news_collection.find_one({"url": link_full}):
                print(f"[SKIP] Já existe ou link inválido: {link_full}")
                continue

            news_data = {
                "url": link_full,
                "date": parsed_date_obj,
                "origem": self.ORIGIN,
                "title": title,
            }
            inserted_id = self.news_collection.insert_one(news_data).inserted_id
            news_items_data.append((link_full, parsed_date_obj, title, summary_listing, inserted_id, image_listing_url))

        return news_items_data

    def _scrape_news_detailed_content(self, news_item_data):
        link, date_obj_from_list, title_from_list, summary_from_list, news_id, image_listing_url = news_item_data
        
        if self.content_collection.find_one({"id": news_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {news_id}")
            return False

        response = self._request_with_retry(link)
        if not response:
            print(f"[ERRO] Falha ao acessar conteúdo de {link}")
            return None

        soup = BeautifulSoup(response.text, 'html.parser')
        
        title_tag = soup.find('div', class_='field-name-title').find('h1') if soup.find('div', class_='field-name-title') else None
        final_title = title_tag.get_text(strip=True) if title_tag else title_from_list

        summary_tag = soup.find('div', class_='chamada')
        summary_final = summary_tag.get_text(strip=True) if summary_tag else summary_from_list
        
        final_date_obj = date_obj_from_list
        date_internal_tag = soup.find('div', class_='field-name-field-data-noticia').find('span', class_='date-display-single') if soup.find('div', class_='field-name-field-data-noticia') else None
        date_text_internal = date_internal_tag.get_text(strip=True) if date_internal_tag else ""
        
        parsed_internal_date = self._parse_date(date_text_internal)
        if parsed_internal_date:
            final_date_obj = parsed_internal_date
            print(f"[INFO] Data da interna usada para '{final_title[:60]}': {final_date_obj.strftime('%d/%m/%Y')}")
        else:
            print(f"[WARN] Data interna '{date_text_internal}' inválida para '{final_title[:60]}'. Usando data da listagem.")

        main_content_container = soup.find('div', class_='field-name-body')
        
        description_html_array = []
        # Inicia a lista de imagens com a imagem da listagem
        images_list = [image_listing_url] if image_listing_url else []

        if main_content_container:
            print(f"[INFO] Contêiner 'field-name-body' encontrado. Extraindo conteúdo...")

            for element in main_content_container.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'span', 'b', 'i', 'strong', 'figure', 'blockquote']):
                if element.get_text(strip=True).replace('\xa0', '').strip() == '':
                    continue
                description_html_array.append(str(element).strip())
            
            description_html_final = "\n".join(description_html_array)
            description_html_array = [f'<div style="word-wrap: break-word;">{description_html_final}</div>']

            # Extrai imagens adicionais do corpo do texto
            for img_tag in main_content_container.find_all('img', src=True):
                image_src = img_tag['src']
                if not image_src.startswith('http'):
                    image_src = urljoin(self.BASE_URL, image_src)
                if image_src not in images_list:
                    images_list.append(image_src)
        else:
            print(f"[WARN] Contêiner 'field-name-body' não encontrado para {link}. Descrição e imagens vazias.")
        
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
        print("Iniciando scraping da CMBH...")
        
        current_news_count = self.news_collection.count_documents({'origem': self.ORIGIN})
        
        num_pages_to_scrape = self.MAX_PAGES_TO_SCRAPE
        if current_news_count > 0:
            num_pages_to_scrape = min(2, self.MAX_PAGES_TO_SCRAPE) 
        
        print(f"Execução: {'Primeira' if current_news_count == 0 else 'Subsequente'}, raspando até {num_pages_to_scrape} páginas.")

        all_listing_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGES) as executor_pages:
            futures_pages = [
                executor_pages.submit(self._process_listing_page, i) for i in range(1, num_pages_to_scrape + 1)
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

        print("----- SCRAPER CMBH CONCLUÍDO -----")
        self.client.close() 

if __name__ == "__main__":
    try:
        scraper = CmbhScraper()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")