import cfscrape
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from urllib.parse import urljoin
import connect_local
import threading
import queue
import time

class ScraperIBGE:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER IBGE -----")

        self.BASE_URL = "https://agenciadenoticias.ibge.gov.br"
        self.MAX_THREADS = 5
        self.ITEMS_PER_PAGE = 20
        self.TOTAL_PAGES = 15
        self.ORIGIN = 'ibge'
        
        self.page_queue = queue.Queue()
        self.lock = threading.Lock()
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            print("[INFO] Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"[ERRO] Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _scrape(self, url):
        try:
            scraper = cfscrape.create_scraper()
            response = scraper.get(url)
            response.raise_for_status()
            return BeautifulSoup(response.text, 'html.parser')
        except Exception as e:
            print(f"[ERRO] Erro ao acessar {url}: {e}")
            return None

    def _extract_news_list(self, noticia_div):
        try:
            link = noticia_div.find('a', href=True)
            if not link:
                return None
                
            url = urljoin(self.BASE_URL, link['href'])
            
            titulo_h3 = noticia_div.find('h3')
            data_str = None
            if titulo_h3:
                data_span = titulo_h3.find('span', class_='lista-noticias__data')
                data_str = data_span.get_text(strip=True) if data_span else None
            
            date_obj = None
            if data_str:
                try:
                    date_obj = datetime.strptime(data_str, '%d/%m/%Y').replace(tzinfo=timezone.utc)
                except ValueError:
                    print(f"[WARN] Data inválida: {data_str}")
            
            titulo = titulo_h3.get_text(strip=True) if titulo_h3 else None
            if titulo and data_str and data_str in titulo:
                titulo = titulo.replace(data_str, '').strip()
            
            resumo_element = noticia_div.find('p', class_='mod-articles-category-introtext')
            resumo = resumo_element.get_text(strip=True) if resumo_element else ""
            
            return {
                'url': url,
                'date': date_obj,
                'origem': self.ORIGIN,
                'title': titulo,
                '_resumo': resumo  
            }
        except Exception as e:
            print(f"[ERRO] Erro extraindo notícia: {e}")
            return None

    def _extract_thumb_image(self, noticia_div):
        try:
            thumb_div = noticia_div.find('div', class_='lista-noticias__foto')
            if thumb_div:
                img_tag = thumb_div.find('img', src=True)
                if img_tag:
                    return urljoin(self.BASE_URL, img_tag['src'])
            return None
        except Exception as e:
            print(f"[ERRO] Erro extraindo thumb: {e}")
            return None

    def _extract_news_content(self, url, news_id, thumb_img, resumo):
        soup = self._scrape(url)
        if not soup:
            return None
        
        try:
            content_div = soup.find("div", class_="single") or soup.find("div", class_="texto-conteudo")
            descriptions = []
            if content_div:
                descriptions = [str(p) for p in content_div.find_all(['p', 'h2', 'h3', 'ul', 'ol'])]
            
            imagens = [thumb_img] if thumb_img else []
            
            titulo_element = soup.find("h2") or soup.find("h1", class_="documentFirstHeading") or soup.find("h1")
            titulo = titulo_element.get_text(strip=True) if titulo_element else ""

            return {
                'url': url,
                'date': datetime.now(timezone.utc),
                'description': descriptions,
                'id': news_id,
                'images': imagens,
                'origem': self.ORIGIN,
                'resumo': resumo,
                'title': titulo
            }
        except Exception as e:
            print(f"[ERRO] Erro extraindo conteúdo: {e}")
            return None

    def _process_page(self, page_num):
        start = page_num * self.ITEMS_PER_PAGE
        url = f"{self.BASE_URL}/agencia-noticias.html?start={start}"
        
        with self.lock:
            print(f"[INFO] Thread {threading.current_thread().name} processando página {page_num + 1}")
        
        soup = self._scrape(url)
        if not soup:
            return
        
        noticias = soup.find_all('div', class_='lista-noticias__item')
        
        for noticia_div in noticias:
            try:
                news_data = self._extract_news_list(noticia_div)
                if not news_data:
                    continue
                
                resumo = news_data.pop('_resumo', '')
                
                with self.lock:
                    existing = self.noticias_collection.find_one({'url': news_data['url']})
                    if existing:
                        print(f"[SKIP] Notícia já existe: {news_data['title']}")
                        continue
                    
                    result = self.noticias_collection.insert_one(news_data)
                    news_id = result.inserted_id
                    print(f"[OK] Notícia básica inserida (ID: {news_id}): {news_data['title']}")
                    
                    thumb_img = self._extract_thumb_image(noticia_div)
                    content_data = self._extract_news_content(news_data['url'], news_id, thumb_img, resumo)
                    
                    if content_data:
                        self.noticias_conteudo_collection.insert_one(content_data)
                        print(f"[OK] Conteúdo inserido para: {content_data['title']}")
                    
            except Exception as e:
                print(f"[ERRO] Erro processando notícia: {e}")
        
        time.sleep(1)

    def _worker(self):
        while True:
            page_num = self.page_queue.get()
            if page_num is None:
                self.page_queue.task_done()
                break
                
            try:
                self._process_page(page_num)
            finally:
                self.page_queue.task_done()

    def run(self):
        print("[INFO] Iniciando scraping com multithreading...")
        
        for page in range(self.TOTAL_PAGES):
            self.page_queue.put(page)
        
        threads = []
        for i in range(self.MAX_THREADS):
            t = threading.Thread(target=self._worker, name=f"Thread-{i+1}")
            t.start()
            threads.append(t)
        
        self.page_queue.join()
        
        for _ in range(self.MAX_THREADS):
            self.page_queue.put(None)
        
        for t in threads:
            t.join()
        
        print("\nScraping concluído!")

if __name__ == "__main__":
    try:
        scraper = ScraperIBGE()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")