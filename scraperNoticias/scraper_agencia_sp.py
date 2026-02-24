import requests
from bs4 import BeautifulSoup
from datetime import datetime
import connect_local
import time
from concurrent.futures import ThreadPoolExecutor
import threading
from urllib.parse import urljoin

class Base:
    """
    Classe para raspar notícias da Agência SP e armazená-las no MongoDB.
    """

    def __init__(self):
        """
        Inicializa o scraper, configurando a conexão com o banco de dados
        e as variáveis de scraping.
        """
        print("Configurando o Scraper da Agência SP...")

        # Conecta ao banco de dados MongoDB
        self.client = connect_local.conectarBanco()
        if not self.client:
            raise Exception("Não foi possível conectar ao banco de dados.")

        self.database = self.client["database"]
        self.noticias_collection = self.database["noticias"]
        self.noticias_conteudo_collection = self.database["noticias_conteudo"]
        self.lock = threading.Lock()

        # Configurações de scraping
        self.BASE_URL = "https://www.agenciasp.sp.gov.br"
        self.HEADERS = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept-Language': 'pt-BR,pt;q=0.9',
            'Referer': self.BASE_URL
        }
        self.MAX_THREADS = 5

        print("Configuração concluída com sucesso.")

    def _extract_news_date(self, soup):
        """Extrai e converte a data da notícia do HTML."""
        time_tag = soup.select_one('span.elementor-post-info__item--type-date time')
        if time_tag and time_tag.text:
            try:
                data_str = time_tag.text.strip().split('-')[0].strip()
                return datetime.strptime(data_str, '%d/%m/%Y')
            except Exception as e:
                print(f"Erro ao converter data: {e}")
        return datetime.utcnow()

    def _extract_main_image(self, soup):
        """Extrai a URL da imagem principal da notícia."""
        capa_div = soup.find("div", class_="elementor-element-ced2435")
        if capa_div:
            img_tag = capa_div.find("img")
            if img_tag and img_tag.get('src'):
                src = img_tag['src']
                if not src.startswith(('http:', 'https:')):
                    src = urljoin(self.BASE_URL, src)
                return [src]
        return []

    def _scrape_news_details(self, url):
        """Raspa os detalhes (conteúdo, resumo, imagem) de uma notícia específica."""
        try:
            response = requests.get(url, headers=self.HEADERS, timeout=15)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            publication_date = self._extract_news_date(soup)

            content_div = soup.find("div", class_="elementor-element-5a922b4")
            description = str(content_div) if content_div else ""

            summary_div = soup.find("div", class_="elementor-element-4784657")
            summary = summary_div.get_text(strip=True) if summary_div else ""

            image_url = self._extract_main_image(soup)

            return {
                "description": description,
                "date": publication_date,
                "resumo": summary,
                "images": image_url
            }

        except Exception as e:
            print(f"Erro ao processar notícia {url}: {e}")
            return {
                "description": "",
                "date": datetime.utcnow(),
                "resumo": "",
                "images": []
            }

    def _process_news_block(self, news_block):
        """
        Processa um bloco de notícia, extrai o link e o título, e salva no banco de dados.
        Esta função será executada em uma thread.
        """
        try:
            title_tag = news_block.find("h3", class_="elementor-heading-title")
            if not title_tag:
                return

            title = title_tag.get_text(strip=True)
            link_tag = title_tag.find("a")
            if not link_tag or not link_tag.get('href'):
                return

            link = urljoin(self.BASE_URL, link_tag['href'])
            details = self._scrape_news_details(link)
            time.sleep(1)

            news_data = {
                "url": link,
                "title": title,
                "date": details["date"],
                "origem": "agencia_sp",
            }

            content_data = {
                "url": link,
                "title": title,
                "date": details["date"],
                "description": [details["description"]],
                "images": details["images"],
                "origem": "agencia_sp",
                "resumo": details["resumo"]
            }

            with self.lock:
                result = self.noticias_collection.update_one(
                    {"url": news_data["url"]},
                    {"$set": news_data},
                    upsert=True
                )

                news_id = result.upserted_id if result.upserted_id else self.noticias_collection.find_one({"url": news_data["url"]})["_id"]
                content_data["id"] = news_id

                self.noticias_conteudo_collection.update_one(
                    {"url": content_data["url"]},
                    {"$set": content_data},
                    upsert=True
                )

            print(f"Notícia processada: {title}")

        except Exception as e:
            print(f"Erro ao processar bloco de notícia: {e}")

    def _scrape_agencia_sp_pages(self, pages_to_scrape):
        """
        Método auxiliar para raspar um número específico de páginas, usando multithreading.
        """
        try:
            for page in range(1, pages_to_scrape + 1):
                url = f"{self.BASE_URL}/noticias/" if page == 1 else f"{self.BASE_URL}/noticias/page/{page}/"
                print(f"Processando página {page}: {url}")

                response = requests.get(url, headers=self.HEADERS, timeout=20)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')

                blocks = soup.find_all("article") or soup.find_all("div", class_="e-con-inner")
                if not blocks:
                    print(f"Nenhuma notícia encontrada na página {page}. Fim do scraping.")
                    break

                with ThreadPoolExecutor(max_workers=self.MAX_THREADS) as executor:
                    executor.map(self._process_news_block, blocks)

                time.sleep(2)

        except Exception as e:
            print(f"Erro ao raspar Agência SP: {e}")

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("Iniciando o scraping da Agência SP...")
        
        try:
            count = self.noticias_collection.count_documents({'origem': 'agencia_sp'})
            if count == 0:
                print("Primeira execução - raspando notícias iniciais...")
                self._scrape_agencia_sp_pages(pages_to_scrape=3)
            else:
                print("Atualizando notícias recentes...")
                self._scrape_agencia_sp_pages(pages_to_scrape=1)
        except Exception as e:
            print(f"Erro fatal no método run: {e}")
        
        print("Scraping concluído!")

# ===============================================
# Execução do programa
# ===============================================
if __name__ == "__main__":
    try:
        scraper = Base()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")