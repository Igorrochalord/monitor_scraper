import requests
from bs4 import BeautifulSoup
# import connect_local
from .connect_local import conectarBanco
from datetime import datetime
import time
from urllib.parse import urljoin
import concurrent.futures
import threading
from utils import generate_random_user_agent

class ScraperANPR:
    """
    Classe para raspar notícias da Associação Nacional dos Procuradores da República (ANPR).
    """
    
    def __init__(self):
        """
        Inicializa o scraper, configurando a conexão com o banco de dados e as variáveis.
        """
        print("Iniciando a configuração do scraper da ANPR...")

        # --- Conexão com Banco de Dados ---
        self.client = self._data_base_connection()
        if not self.client:
            print("[ERRO CRÍTICO] Falha na conexão com o banco de dados. Encerrando.")
            # Dependendo do ambiente, um `sys.exit()` pode ser mais adequado, mas `exit()` funciona.
            exit()

        # --- Configurações de Threading e Coleções ---
        self.lock = threading.Lock()
        try:
            self.database = self.client["database"]
            self.news = self.database["noticias"]
            self.news_content = self.database["noticias_conteudo"]
            print("[INFO] Coleções do banco de dados inicializadas com sucesso")
        except Exception as e:
            print(f"[ERRO] Falha ao acessar coleções do banco: {str(e)}")
            exit()

        # --- Configurações Gerais do Scraper ---
        self.timer = 0.6  # Intervalo entre requests
        self.origem = "anpr"  # Identificador da fonte
        self.BASE_URL = "https://www.anpr.org.br/comunicacao/noticias"
        self.PAGES_PER_REQUEST = 15
        
        print("Configuração concluída com sucesso.")

    def _data_base_connection(self):
        """Estabelece conexão com o banco de dados com tratamento completo de erros"""
        try:
            client = conectarBanco()
            if client is None:
                print("[ERRO] Falha na conexão: função conectarBanco() retornou None")
                return None
            
            client.server_info()
            print("[INFO] Conexão com o banco de dados estabelecida com sucesso")
            return client
        except Exception as e:
            print(f"[ERRO CRÍTICO] Falha na conexão com o banco de dados: {str(e)}")
            return None

    def _get_random_user_agent(self):
        """Método auxiliar para obter um User-Agent aleatório."""
        return generate_random_user_agent()

    def _get_random_headers(self):
        """Método auxiliar para gerar headers aleatórios para as requisições."""
        return {
            'User-Agent': self._get_random_user_agent(),
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,application/json,image/webp,*/*;q=0.8',
            'Referer': 'https://www.google.com/'
        }

    def _scrape_news_pages(self, num_pages):
        """Método para raspar notícias de múltiplas páginas usando ThreadPoolExecutor."""
        num_pages = min(num_pages, 1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            executor.map(self._process_page, range(num_pages))

    def _process_page(self, page_number):
        """Método que processa uma página da listagem de notícias."""
        page_url = f"{self.BASE_URL}?start={page_number * self.PAGES_PER_REQUEST}"
        
        try:
            response = requests.get(page_url, headers=self._get_random_headers(), timeout=15)
            soup = BeautifulSoup(response.text, 'html.parser')
            news_items = soup.find_all('div', class_='col-12 col-md-6 col-lg-4')
            
            if not news_items:
                print(f"No news found on page {page_number + 1}")
                return
            
            for news_item in news_items:
                self._process_news_item(news_item)
                
        except Exception as e:
            print(f"Error accessing page {page_number + 1}: {str(e)}")

    def _process_news_item(self, news_item):
        """Método que extrai e salva os dados de um item de notícia da listagem."""
        try:
            title = news_item.find('h4').get_text(strip=True) if news_item.find('h4') else "no title"
            link = news_item.find('a')['href'] if news_item.find('a') else None
            
            if not link:
                return
                
            if not link.startswith('http'):
                link = urljoin(self.BASE_URL, link)
            
            date_tag = news_item.find('time')
            if date_tag and 'datetime' in date_tag.attrs:
                date_obj = datetime.fromisoformat(date_tag['datetime'])
            else:
                date_obj = datetime.utcnow()
            
            detailed_content = self._scrape_news_content(link)
            time.sleep(self.timer)
            
            news_data = {
                'title': title,
                'url': link,
                'date': date_obj,
                'origem': self.origem
            }
            
            content_data = {
                'title': title,
                'url': link,
                'date': date_obj,
                'description': detailed_content['description'],
                'images': detailed_content['images'],
                'origem': self.origem,
                'resumo': detailed_content['resumo']
            }
            
            with self.lock:
                result = self.news.update_one(
                    {"url": news_data["url"]},
                    {"$set": news_data},
                    upsert=True
                )
                
                if result.upserted_id is not None:
                    news_id = result.upserted_id
                else:
                    document = self.news.find_one({"url": news_data["url"]})
                    news_id = document["_id"]
                
                content_data["id"] = news_id
                self.news_content.update_one(
                    {"url": content_data["url"]},
                    {"$set": content_data},
                    upsert=True
                )
                
                print(f"News processed: {title}")
                
        except Exception as e:
            print(f"Error processing news: {str(e)}")

    def _scrape_news_content(self, url):
        """Método que raspa o conteúdo detalhado de uma única notícia."""
        try:
            response = requests.get(url, headers=self._get_random_headers(), timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            images = []
            img_container = soup.find('div', class_='article-full-image float-left')
            if img_container:
                img_tag = img_container.find('img')
                if img_tag:
                    img_url = img_tag.get('data-src') or img_tag.get('src')
                    if img_url:
                        images.append({"imagePost": img_url})
            
            content = soup.find('div', class_="content-area col-lg-10 mx-auto")
            description = [str(content)] if content else [""]
            
            summary = ""
            
            return {
                "images": images,
                "description": description,
                "resumo": summary
            }
        except Exception as e:
            print(f"Error processing news content {url}: {str(e)}")
            return {
                "images": [],
                "description": [""],
                "resumo": ""
            }
    
    def run(self):
        print("Iniciando o scraping da ANPR...")
        count = self.news.count_documents({'origem': self.origem})
        if count == 0:
            print("Primeira execução: raspando todas as notícias")
            self._scrape_news_pages(30)
        else:
            print("Execução subsequente: raspando as 5 primeiras páginas para atualizar")
            self._scrape_news_pages(5)
        
        self.client.close()
        print("✅ Scraping concluído!")

if __name__ == "__main__":
    try:
        scraper = ScraperANPR()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {str(e)}")