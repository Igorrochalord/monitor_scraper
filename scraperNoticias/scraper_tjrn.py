import requests
from bs4 import BeautifulSoup
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
# from connect_local import conectarBanco
from .connect_local import conectarBanco

class ScraperTJRN:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER TJRN -----")
        
        self.MAX_PAGES_TO_SCRAPE = 1
        self.MAIN_PAGE_URL = "https://www.tjrn.jus.br/noticias"
        self.MAX_THREADS = 5
        self.ORIGEM = "tjrn"
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.db = self.client["database"]
            self.noticias_collection = self.db["noticias"]
            self.conteudo_collection = self.db["noticias_conteudo"]
            print("[INFO] Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"[ERRO] Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _insert_news(self, news_data):
        result = self.noticias_collection.insert_one(news_data)
        print(f"[OK] Notícia '{news_data['title']}' inserida em 'noticias' com sucesso! ID: {result.inserted_id}")
        return result.inserted_id

    def _insert_content(self, content_data):
        self.conteudo_collection.insert_one(content_data)
        print(f"[OK] Conteúdo da notícia '{content_data['title']}' inserido em 'noticias_conteudo' com sucesso!")

    def _find_news_by_url(self, url):
        return self.noticias_collection.find_one({"url": url})

    def _parse_date(self, date_str):
        try:
            return datetime.fromisoformat(date_str)
        except (ValueError, TypeError):
            print(f"[WARN] Não foi possível converter a data '{date_str}'. Usando a data atual.")
            return datetime.now()

    def _scrape_pages_data(self, urls):
        all_news_items = []
        with ThreadPoolExecutor(max_workers=self.MAX_THREADS) as executor:
            future_to_url = {executor.submit(requests.get, url, timeout=10): url for url in urls}
            
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    response = future.result()
                    response.raise_for_status()
                    soup = BeautifulSoup(response.content, 'html.parser')
                    script_tag = soup.find('script', id='__NEXT_DATA__')
                    
                    if script_tag:
                        data = json.loads(script_tag.string)
                        news_content = data.get('props', {}).get('pageProps', {}).get('resultados', {}).get('content', [])
                        all_news_items.extend(news_content)
                    else:
                        print(f"[WARN] JSON não encontrado na página {url}.")
                
                except requests.exceptions.RequestException as e:
                    print(f"[ERRO] Erro de requisição ao acessar {url}: {e}")
                except json.JSONDecodeError as e:
                    print(f"[ERRO] Erro ao decodificar JSON de {url}: {e}")
        return all_news_items

    def _process_and_save_article(self, item):
        url_noticia = f"{self.MAIN_PAGE_URL}/{item['apelido']}"
        
        if self._find_news_by_url(url_noticia):
            print(f"[SKIP] A notícia com a URL '{url_noticia}' já existe. Pulando...")
            return
        
        news_data = {
            "url": url_noticia,
            "date": self._parse_date(item.get('data_publicacao')),
            "origem": self.ORIGEM,
            "title": item.get('titulo', '')
        }
        inserted_id = self._insert_news(news_data)

        content_blocks = item.get('corpo', {}).get('blocks', [])
        description_html = ""
        for block in content_blocks:
            if block['type'] == 'paragraph':
                description_html += f"<p>{block['data']['text']}</p>"
            elif block['type'] == 'image':
                description_html += f"<img src='https://assets.tjrn.jus.br{block['data']['file']['url']}'/>"
        
        image_url_capa = f"https://assets.tjrn.jus.br{item.get('url_img')}" if item.get('url_img') else None
        images = [image_url_capa] if image_url_capa else []

        content_data = {
            "_id": inserted_id,
            "id": inserted_id,
            "url": url_noticia,
            "date": self._parse_date(item.get('data_publicacao')),
            "description": [description_html],
            "images": images,
            "origem": self.ORIGEM,
            "resumo": "",
            "title": item.get('titulo', '')
        }
        
        self._insert_content(content_data)

    def run(self):
        print("[INFO] Iniciando o processo de raspagem...")
        
        urls_to_scrape = [self.MAIN_PAGE_URL]
        for page_num in range(1, self.MAX_PAGES_TO_SCRAPE):
            urls_to_scrape.append(f"{self.MAIN_PAGE_URL}?size=20&page={page_num}")
        
        print(f"[INFO] Coletando dados de {len(urls_to_scrape)} páginas...")
        
        news_items = self._scrape_pages_data(urls_to_scrape)
        
        if not news_items:
            print("[INFO] Nenhuma notícia encontrada para processar.")
            return
        
        print(f"[INFO] Total de {len(news_items)} notícias encontradas. Iniciando o salvamento...")

        for item in news_items:
            self._process_and_save_article(item)
            
        print("[INFO] Raspagem concluída com sucesso.")

if __name__ == "__main__":
    try:
        scraper = ScraperTJRN()
        scraper.run()
    except Exception as e:
        print(f"[ERRO] Ocorreu um erro fatal durante a execução: {e}")