import random
import threading
import requests
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperAgenciaPublica:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER AGENCIA PUBLICA -----")
        
        self.BASE_URL = "https://apublica.org"
        self.NEWS_LISTING_URL_BASE = f"{self.BASE_URL}/arquivo/page/"
        self.ORIGIN = "agencia_publica"
        self.ITEMS_PER_PAGE = 10
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.8,en-US;q=0.5,en;q=0.3",
            "Referer": self.BASE_URL
        }
        self.MAX_PAGES_TO_SCRAPE = 1
        self.MAX_WORKERS_PAGES = 3
        self.MAX_WORKERS_CONTENT = 8
        self.GLOBAL_SEMAPHORE = threading.Semaphore(10)
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.database = self.client["database"]
            self.news_collection = self.database["noticias"]
            self.content_collection = self.database["noticias_conteudo"]
            print("Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _request_with_retry(self, url, attempts=3, timeout=10):
        for i in range(attempts):
            try:
                with self.GLOBAL_SEMAPHORE:
                    response = requests.get(url, headers=self.HEADERS, timeout=timeout)
                response.raise_for_status()
                time.sleep(random.uniform(0.5, 1.5))
                return response
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_date_agencia_publica(self, date_string):
        if not date_string:
            return None

        try:
            parts = date_string.strip().lower().split(' de ')
            meses = {
                'janeiro': 1, 'fevereiro': 2, 'março': 3, 'abril': 4,
                'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
                'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
            }
            if len(parts) == 3:
                day = int(parts[0])
                month = meses.get(parts[1])
                year = int(parts[2])
                if month:
                    return datetime(year, month, day, 0, 0, 0)
        except Exception as e:
            print(f"[WARN] Erro ao parsear data '{date_string}': {e}. Retornando None.")
            return None
    
    def _scrape_news_detailed_content(self, url, date_obj_from_list, title_from_list, summary_from_list, news_id):
        if self.content_collection.find_one({"id": news_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {news_id}")
            return False

        response = self._request_with_retry(url)
        if not response:
            print(f"[ERRO] Falha ao acessar conteúdo de {url}")
            return False

        soup = BeautifulSoup(response.text, 'html.parser')
        content_div = soup.find('div', class_='entry-content') or soup.find('div', class_='post-content')
        
        description_html_array = []
        images_list = []
        summary_final = summary_from_list

        if content_div:
            paragraphs_html = ""
            for element in content_div.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'span', 'b', 'i', 'strong', 'figure', 'img', 'div']):
                if element.name == 'figure' and element.find('img'):
                    img_tag = element.find('img', src=True)
                    if img_tag:
                        image_src = img_tag['src']
                        if not image_src.startswith('http'):
                            image_src = f"{self.BASE_URL}{image_src}"
                        if image_src not in images_list:
                            images_list.append(image_src)
                elif element.name == 'img' and element.get('src'):
                    image_src = element['src']
                    if not image_src.startswith('http'):
                        image_src = f"{self.BASE_URL}{image_src}"
                    if image_src not in images_list:
                        images_list.append(image_src)
                else:
                    paragraphs_html += str(element).strip() + "\n"
            
            description_html_array.append(f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>')
            
            first_p_in_content = content_div.find('p')
            if first_p_in_content:
                summary_final = first_p_in_content.get_text(strip=True)
        else:
            print(f"[WARN] Contêiner de conteúdo principal não encontrado para {url}. Descrição vazia.")
        
        final_date_obj = date_obj_from_list

        content_data = {
            "url": url,
            "date": final_date_obj,
            "description": description_html_array,
            "id": news_id,
            "images": images_list,
            "origem": self.ORIGIN,
            "resumo": summary_final,
            "title": title_from_list
        }

        self.content_collection.update_one({"id": news_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo salvo para: {title_from_list[:60]}...")
        return True

    def _process_listing_page_agencia_publica(self, page_num):
        url_listing = f"{self.NEWS_LISTING_URL_BASE}{page_num}/"
        
        print(f"\n[INFO] Buscando página de listagem: {url_listing}")
        
        response = self._request_with_retry(url_listing)
        if not response:
            print(f"[ERRO] Falha ao acessar página {page_num}. Pulando.")
            return []

        soup = BeautifulSoup(response.text, 'html.parser')
        tasks_for_page = []
        articles = soup.find_all('article')

        if not articles:
            print(f"[INFO] Nenhuma notícia (article) encontrada na página {page_num}. Fim do conteúdo?")
            return []

        for article in articles:
            title_tag = article.find('h2')
            title = title_tag.get_text(strip=True) if title_tag else "Sem Título"
            link_tag = article.find('a', class_='stretched-link') or article.find('a', href=True)
            link = link_tag['href'] if link_tag else None

            if not link:
                print(f"[WARN] Link não encontrado para '{title}'. Pulando.")
                continue
            
            if not link.startswith('http'):
                link = f"{self.BASE_URL}{link}"
            
            date_time_tag = article.find('time', class_='published')
            date_string = date_time_tag['datetime'] if date_time_tag and date_time_tag.get('datetime') else ""
            
            date_obj = self._parse_date_agencia_publica(date_string)
            if date_obj is None:
                print(f"[WARN] Data para notícia '{title}' está vazia ou no formato inválido. Usando data UTC atual zerada como fallback.")
                date_obj = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

            summary_listing = ""
            image_listing_url = None
            figure_img = article.find('figure', class_='featured-image')
            if figure_img:
                img_tag = figure_img.find('img', src=True)
                if img_tag:
                    src = img_tag['src']
                    if not src.startswith('http'):
                        image_listing_url = f"{self.BASE_URL}{src}"
                    else:
                        image_listing_url = src

            news_data = {
                "url": link,
                "date": date_obj,
                'origem' : self.ORIGIN,
                "title": title,
            }
            
            existing_news_doc = self.news_collection.find_one({"url": news_data["url"]})
            if existing_news_doc:
                news_id = existing_news_doc["_id"]
                print(f"[SKIP] Notícia básica já existe: {title}")
            else:
                result = self.news_collection.insert_one(news_data)
                news_id = result.inserted_id
                print(f"[OK] Notícia básica inserida: {title}")
            
            tasks_for_page.append((link, date_obj, title, summary_listing, news_id))

        return tasks_for_page

    def run(self):
        print("----- INICIANDO SCRAPER AGENCIA PUBLICA -----")
        
        count_news = self.news_collection.count_documents({'origem': self.ORIGIN})
        initial_pages_to_scrape = 12
        subsequent_pages_to_scrape = 2
        
        if count_news == 0:
            num_pages_to_scrape = min(initial_pages_to_scrape, self.MAX_PAGES_TO_SCRAPE)
            print(f"Execução: Primeira, raspando até {num_pages_to_scrape} páginas.")
        else:
            num_pages_to_scrape = min(subsequent_pages_to_scrape, self.MAX_PAGINAS_TO_SCRAPE)
            print(f"Execução: Subsequente, raspando até {num_pages_to_scrape} páginas.")

        all_content_tasks = []
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGES) as executor_pages:
            futures_pages = [executor_pages.submit(self._process_listing_page_agencia_publica, i) for i in range(1, num_pages_to_scrape + 1)]
            for future in as_completed(futures_pages):
                try:
                    tasks_from_page = future.result()
                    if not tasks_from_page:
                        print(f"[INFO] Uma página não retornou notícias. Assumindo fim da paginação. Parando busca de listagens.")
                        break
                    all_content_tasks.extend(tasks_from_page)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar uma página de listagem: {e}")
                time.sleep(random.uniform(0.5, 1.0))
        
        if all_content_tasks:
            print(f"\n[INFO] Total de {len(all_content_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")
            
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTENT) as executor_content:
                futures_content = [
                    executor_content.submit(
                        self._scrape_news_detailed_content, 
                        link, date_obj_from_list, title, summary_listing, news_id
                    ) for link, date_obj_from_list, title, summary_listing, news_id in all_content_tasks
                ]
                processed_content_count = 0
                for future in as_completed(futures_content):
                    if future.result():
                        processed_content_count += 1
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")
            
        print("----- SCRAPER AGENCIA PUBLICA CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperAgenciaPublica()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")