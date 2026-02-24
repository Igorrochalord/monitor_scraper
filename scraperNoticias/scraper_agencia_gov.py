import requests
import cfscrape
from bs4 import BeautifulSoup
import time
from datetime import datetime, timezone
from pymongo import ReturnDocument
import connect_local  

class Base:

    def __init__(self):
        self.client = connect_local.conectarBanco()

    def scrape(self, url):
        try:
            scraper = cfscrape.create_scraper()
            response = scraper.get(url)
            return BeautifulSoup(response.text, 'html.parser')
        except Exception as e:
            print(f"Erro ao acessar a página {url}: {e}")
            return None

    def news_list(self, noticia):
        try:
            link = noticia.find("a")["href"]
            data_elemento = noticia.find("div", class_="data-noticia")
            data_str = data_elemento.get_text(strip=True) if data_elemento else ""
            data_obj = datetime.strptime(data_str, "%d/%m/%Y %H:%M").replace(tzinfo=timezone.utc) if data_str else None
            titulo = noticia.find("p", class_="titulo-noticia bg-titulo-noticia").get_text(strip=True)

            return {
                "url": link,
                "date": data_obj,
                "origem": "agencia_gov",
                "title": titulo
            }
        except Exception as e:
            print(f"Erro ao extrair informações da notícia: {e}")
            return None
    def news_content(self, url, news_id):
        response = self.scrape(url)
        if not response:
            return None

        try:
            titulo = response.find("h1", class_="titulo-noticia-conteudo").get_text(strip=True)
            resumo = response.find("p", class_="resumo-noticia-conteudo")
            resumo = resumo.get_text(strip=True) if resumo else ""

            imagens = response.find("div", class_="texto-conteudo").find_all("img")
            imagens_urls = [img["src"] for img in imagens if "src" in img.attrs]

            texto_conteudo_div = response.find("div", class_="texto-conteudo")
            descriptions = [str(texto_conteudo_div)] if texto_conteudo_div else []

            return {
                "url": url,
                "date": datetime.now(timezone.utc), 
                "description": descriptions, 
                "id": news_id,
                "images": imagens_urls,
                "origem": "agencia_gov",
                "resumo": resumo,
                "title": titulo
            }
        except Exception as e:
            print(f"Erro ao extrair conteúdo da notícia {url}: {e}")
            return None
    

    def run(self):
        print("Iniciando scraping da Agência Gov...")
        database = self.client["database"]
        noticias_collection = database["noticias"]
        noticias_conteudo_collection = database["noticias_conteudo"]

        base_url = "https://agenciagov.ebc.com.br/noticias"
        next_page = base_url  
        page_count = 1  

        while next_page and page_count <= 20:
            print(f"Acessando página {page_count}: {next_page}")
            response = self.scrape(next_page)

            if not response:
                print(f"Erro ao acessar página {page_count}. Pulando...")
                break
            noticias = response.find_all("li", class_="noticia pagina-noticias")
            if not noticias:
                print(f"Nenhuma notícia encontrada na página {page_count}. Encerrando...")
                break
            for noticia in noticias:
                try:
                    news_data = self.news_list(noticia)
                    if not news_data:
                        continue
                    
                    existing_news = noticias_collection.find_one({"url": news_data["url"]})
                    if existing_news:
                        print(f"Notícia já no banco: {news_data['title']}")
                        continue
                    inserted_news = noticias_collection.find_one_and_update(
                        {"url": news_data["url"]}, 
                        {"$set": news_data}, 
                        upsert=True, 
                        return_document=ReturnDocument.AFTER
                    )
                    news_id = inserted_news["_id"]
                    content_data = self.news_content(news_data["url"], news_id)
                    if content_data:
                        noticias_conteudo_collection.find_one_and_update(
                            {"url": content_data["url"]}, 
                            {"$set": content_data}, 
                            upsert=True
                        )
                        print(f"Notícia salva: {news_data['title']}")

                except Exception as e:
                    print(f"Erro ao processar notícia na página {page_count}: {e}")
            next_page_link = response.find("a", string=str(page_count + 1)) 
            if next_page_link:
                href = next_page_link["href"]
                next_page = f"https://agenciagov.ebc.com.br{href}" if href.startswith("/") else href
                page_count += 1
                time.sleep(2) 
            else:
                print("Não há mais páginas para navegar.")
                break
        print("Scraping concluído.")

if __name__ == "__main__":
    scraper = Base()
    scraper.run()
