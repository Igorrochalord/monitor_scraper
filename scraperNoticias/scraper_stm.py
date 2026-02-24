import requests
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ScraperSTM:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER STM -----")
        
        self.BASE_URL = "https://www.stm.jus.br"
        self.ORIGEM = "stm"
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        self.NUM_PAGINAS_PRIMEIRA_EXECUCAO = 1
        self.NUM_PAGINAS_ATUALIZACAO = 1
        self.ITENS_POR_PAGINA = 10
        self.REQUEST_TIMEOUT = 15
        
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
            print("Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _parse_date(self, data_str):
        try:
            return datetime.strptime(data_str, "%d/%m/%Y")
        except ValueError:
            return datetime.utcnow()

    def _scrap_news_content(self, url):
        try:
            response = requests.get(url, verify=False, timeout=self.REQUEST_TIMEOUT)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')
            conteudo = soup.find('div', id="k2Container")
            return str(conteudo) if conteudo else ""
        except Exception as e:
            print(f"Erro ao acessar notícia {url}: {str(e)}")
            return ""

    def run(self):
        print("----- INICIANDO SCRAPER STM -----")
        
        count = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = self.NUM_PAGINAS_PRIMEIRA_EXECUCAO if count == 0 else self.NUM_PAGINAS_ATUALIZACAO
        
        print(f"Execução: {'Primeira' if count == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        for pagina in range(num_paginas_a_raspar):
            try:
                url = f"https://www.stm.jus.br/informacao/agencia-de-noticias?start={pagina * self.ITENS_POR_PAGINA}"
                print(f"Processando página {pagina+1}/{num_paginas_a_raspar}")
                
                response = requests.get(url, verify=False, timeout=self.REQUEST_TIMEOUT)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                noticias = soup.find('div', class_="itemList").find_all('div', class_="itemContainer")
                
                if not noticias:
                    print(f"Nenhuma notícia encontrada na página {pagina+1}. Fim do scraping.")
                    break

                for noticia in noticias:
                    try:
                        titulo = noticia.find('h3', class_="catItemTitle").text.strip()
                        link = "https://www.stm.jus.br" + noticia.find('h3', class_="catItemTitle").find('a').get('href')
                        data_str = noticia.find('span', class_="catItemDateCreated").text.strip()
                        subtitulo = noticia.find('div', class_="catItemIntroText").text.strip()
                        
                        imagem_tag = noticia.find('span', class_="catItemImage").find('img')
                        imagem = "https://www.stm.jus.br" + imagem_tag.get('src') if imagem_tag and imagem_tag.get('src') else None

                        data_publicacao = self._parse_date(data_str)
                        conteudo = self._scrap_news_content(link)

                        news_data = {
                            "url": link,
                            "title": titulo,
                            "date": data_publicacao,
                            "origem": self.ORIGEM
                        }

                        content_data = {
                            "url": link,
                            "title": titulo,
                            "date": data_publicacao,
                            "description": [conteudo],
                            "images": [imagem] if imagem else [],
                            "origem": self.ORIGEM,
                            "resumo": subtitulo
                        }

                        result = self.noticias_collection.update_one(
                            {"url": news_data["url"]},
                            {"$set": news_data},
                            upsert=True
                        )

                        if result.upserted_id:
                            news_id = result.upserted_id
                        else:
                            existing_doc = self.noticias_collection.find_one({"url": news_data["url"]})
                            news_id = existing_doc["_id"]

                        content_data["id"] = news_id
                        self.noticias_conteudo_collection.update_one(
                            {"url": content_data["url"]},
                            {"$set": content_data},
                            upsert=True
                        )

                        print(f"Notícia processada: {titulo}")
                    except Exception as e:
                        print(f"Erro ao processar notícia: {str(e)}")
                        
            except Exception as e:
                print(f"Erro ao processar página {pagina+1}: {str(e)}")
                
        print("Scraping concluído!")
        self.client.close()

if __name__ == "__main__":
    try:
        ScraperSTM().run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")