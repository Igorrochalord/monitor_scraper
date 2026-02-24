import requests
from bs4 import BeautifulSoup
from datetime import datetime
from bson.objectid import ObjectId
from concurrent.futures import ThreadPoolExecutor, as_completed
#from connect_local import conectarBanco
from .connect_local import conectarBanco

class ScraperTJPI:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER TJPI -----")
        
        self.MAX_PAGES_TO_SCRAPE = 1
        self.MAX_THREADS = 5
        self.MAIN_PAGE_URL = "https://www.tjpi.jus.br/portaltjpi/noticias/"
        self.ORIGEM = "tjpi"
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.db = self.client["database"]
            self.noticias_collection = self.db["noticias"]
            self.noticias_conteudo_collection = self.db["noticias_conteudo"]
            print("[INFO] Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"[ERRO] Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _insert_news(self, news_data):
        result = self.noticias_collection.insert_one(news_data)
        print(f"[OK] Notícia '{news_data['title']}' inserida em 'noticias' com sucesso! ID: {result.inserted_id}")
        return result.inserted_id

    def _insert_content(self, content_data):
        self.noticias_conteudo_collection.insert_one(content_data)
        print(f"[OK] Conteúdo da notícia '{content_data['title']}' inserido em 'noticias_conteudo' com sucesso!")

    def _find_news_by_url(self, url):
        return self.noticias_collection.find_one({"url": url})

    def _parse_main_page(self):
        page_number = 1
        links_to_scrape = []
        
        while page_number <= self.MAX_PAGES_TO_SCRAPE:
            page_url = f"{self.MAIN_PAGE_URL}?_page={page_number}" if page_number > 1 else self.MAIN_PAGE_URL
            print(f"[INFO] Buscando links na página {page_number}/{self.MAX_PAGES_TO_SCRAPE}: {page_url}")
            
            try:
                response = requests.get(page_url)
                if response.status_code != 200:
                    print(f"[WARN] Erro ao acessar a página {page_url}. Código: {response.status_code}")
                    break
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Erro de requisição ao acessar {page_url}: {e}")
                break
                
            soup = BeautifulSoup(response.content, 'html.parser')
            news_items = soup.select('.pt-cv-content-item')

            if not news_items:
                print("[INFO] Nenhum item de notícia encontrado. Fim da paginação.")
                break
                
            for item in news_items:
                link_tag = item.select_one('h4.pt-cv-title a')
                if link_tag:
                    url_noticia = link_tag['href']
                    title_noticia = link_tag.text.strip()
                    resumo_noticia = item.select_one('.pt-cv-content').text.strip() if item.select_one('.pt-cv-content') else ""
                    
                    date_str = item.select_one('time')['datetime'] if item.select_one('time') else ""
                    date_noticia = datetime.fromisoformat(date_str) if date_str else datetime.now()
                    
                    img_tag = item.select_one('img.pt-cv-thumbnail')
                    image_url = img_tag['src'] if img_tag and 'src' in img_tag.attrs else None

                    links_to_scrape.append({
                        "url": url_noticia,
                        "title": title_noticia,
                        "resumo": resumo_noticia,
                        "date": date_noticia,
                        "images": [image_url] if image_url else []
                    })
            
            next_page_link = soup.select_one('.pt-cv-pagination-wrapper li.active + li a')
            if not next_page_link:
                print("[INFO] Não há mais páginas. Fim da raspagem da página principal.")
                break
            
            page_number += 1
        
        return links_to_scrape

    def _scrape_and_save_article(self, item):
        url_noticia = item['url']
        
        if self._find_news_by_url(url_noticia):
            print(f"[SKIP] A notícia com a URL '{url_noticia}' já existe. Pulando...")
            return
            
        content_data = self._parse_internal_page(url_noticia, item)

        if content_data:
            news_data = {
                "url": url_noticia,
                "date": item['date'],
                "origem": self.ORIGEM,
                "title": item['title']
            }
            inserted_id = self._insert_news(news_data)

            content_data_with_id = {
                "_id": ObjectId(inserted_id),
                "url": url_noticia,
                "date": content_data['date'],
                "description": content_data['description'],
                "id": inserted_id,
                "images": content_data['images'],
                "origem": self.ORIGEM,
                "resumo": content_data['resumo'],
                "title": content_data['title']
            }
            
            self._insert_content(content_data_with_id)

    def _parse_internal_page(self, url, scraped_data):
        print(f"[INFO] Extraindo conteúdo da página interna: {url}")
        try:
            response = requests.get(url, timeout=10)
            if response.status_code != 200:
                print(f"[ERRO] Erro ao acessar a página interna {url}. Código: {response.status_code}")
                return None
        except requests.exceptions.RequestException as e:
            print(f"[ERRO] Erro de requisição ao acessar {url}: {e}")
            return None

        soup = BeautifulSoup(response.content, 'html.parser')
        content_div = soup.find('div', class_='post-excerpt', id='post-excerpt')
        if not content_div:
            print(f"[WARN] Não foi possível encontrar o conteúdo para a URL: {url}")
            return None
            
        for share_div in content_div.find_all('div', class_='addtoany_share_save_container'):
            share_div.decompose()
        
        description_html = str(content_div)
        date_tag = content_div.find('time', class_='post-time')
        date_internal_str = date_tag.text.strip().replace('quinta-feira,', '').strip() if date_tag else ""

        try:
            date_internal = datetime.strptime(date_internal_str, '%d de %B de %Y')
        except ValueError:
            print(f"[WARN] Não foi possível converter a data '{date_internal_str}'. Usando a data da lista de notícias.")
            date_internal = scraped_data.get('date', datetime.now())

        content_data = {
            "url": url,
            "date": date_internal,
            "description": [description_html],
            "images": scraped_data.get("images", []),
            "origem": self.ORIGEM,
            "title": scraped_data.get("title", ""),
            "resumo": scraped_data.get("resumo", "")
        }
        return content_data

    def run(self):
        print("[INFO] Iniciando o processo de raspagem...")
        news_items = self._parse_main_page()
        
        if not news_items:
            print("[INFO] Nenhuma notícia encontrada para processar.")
            return
            
        print(f"[INFO] Total de {len(news_items)} notícias encontradas. Iniciando a raspagem individual com multithreading...")
        
        with ThreadPoolExecutor(max_workers=self.MAX_THREADS) as executor:
            futures = [executor.submit(self._scrape_and_save_article, item) for item in news_items]
            for future in as_completed(futures):
                pass
                
        print("[INFO] Raspagem concluída com sucesso.")

if __name__ == "__main__":
    try:
        scraper = ScraperTJPI()
        scraper.run()
    except Exception as e:
        print(f"[ERRO] Ocorreu um erro fatal durante a execução: {e}")