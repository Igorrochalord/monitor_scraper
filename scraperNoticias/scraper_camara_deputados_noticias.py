import requests
import cfscrape
from bs4 import BeautifulSoup
import json
import time
from datetime import datetime
from . import connect_local
# import connect_local

class Base:

    def __init__(self):
        self.client = connect_local.conectarBanco()

    # A função 'scrape' é responsável por fazer a requisição à API e retornar a listagem de notícias:
    def scrape(self, url, payload):
        headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36",
            "accept": "application/json"
        }
        try:
            response = requests.post(url, json=payload, headers=headers)
            response_content = json.loads(response.content)
            return response_content
        except Exception as e:
            print(f"Erro ao tentar acessar a API: {url}", "Erro: ", e)
            return None
    
    # A função 'scrape_details' é responsável por acessar a página de detalhamento de cada notícia, a URL é acessada no banco de dados:
    def scrape_details(self, url):
        try:
            scraper = cfscrape.create_scraper()
            response = scraper.get(url)
            return BeautifulSoup(response.text, 'html.parser')
        except Exception as e:
            print(f"Erro ao tentar acessar a página: {url}", "Erro: ", e)
            return None
        
    # A função 'news_list' é responsável por extrair e tratar os dados das notícias (listagem):
    def news_list(self, noticia):
        news_data = {
            "id": noticia["_id"],
            "title": noticia["_source"].get("titulo", ""),
            "resumo": noticia["_source"].get("resumo", ""),
            "date_str": noticia["_source"].get("data", ""), # "2023-01-01T21:36:00"
            "url": noticia["_source"].get("url", ""),
            "categorias": noticia["_source"].get("retrancas", []),
            "tags": noticia["_source"].get("tags", []),
            "comissoes": noticia["_source"].get("comissoes", []),
            "deputados": noticia["_source"].get("deputados", []),
            "rodape": noticia["_source"].get("rodape", ""),
            "origem": "camara_deputados",
        }

        # Tratamento da data:
        date_obj = datetime.strptime(news_data['date_str'], "%Y-%m-%dT%H:%M:%S")

        news_data["date"] = date_obj
        # ---------------------------------------------

        # Tratamento das imagens:
        news_data["images"] = []

        if noticia["_source"].get("imagem"):
            for image in noticia["_source"]["imagem"]:
                image_data = {
                    "imageName": image["nome"],
                    "imageThumbnail": image["sizes"]["thumbnail"].get("url", ""),
                    "imageMedium": image["sizes"]["medium"].get("url", ""),
                    "imagePost": image["sizes"]["medium_large"].get("url", "")
                }
                news_data["images"].append(image_data)
        else:
            news_data["images"] = []
        # ---------------------------------------------

        return news_data

    # A função 'news_content' é responsável por extrair e tratar os dados do conteúdo de cada notícia:
    def news_content(self, content_soup, content_url, news_data):
        content_data = {
            "title": news_data["title"],
            "resumo": news_data["resumo"],
            "description": "",
            "date": news_data["date"], # "2023-01-01T21:36:00"
            "url": content_url,
            "images": news_data["images"],
            "video": "",
            "infografico_iframe": "",
            "categorias": news_data["categorias"],
            "tags": news_data["tags"],
            "comissoes": news_data["comissoes"],
            "deputados": news_data["deputados"],
            "rodape": news_data["rodape"],
            "origem": news_data["origem"],
        }

        # Tratamento da descrição:
        descriptions = content_soup.find_all(class_='js-article-read-more')
        try:
            content_data['description'] = [info.encode_contents().decode() for info in descriptions]
        except Exception as e:
            print("Erro ao extrair a descrição da notícia", e)

        # Tratamento do vídeo:
        video_iframe = content_soup.find('iframe')
        if video_iframe:
            video_id = video_iframe.get('data-youtube-id')
            if video_id:
                content_data['video'] = f'https://www.youtube.com/watch?v={video_id}'
        
        # Tratamento do infográfico:
        infografico_iframe = content_soup.find('div', class_='js-article-read-more')
        if infografico_iframe:
            info_iframe = infografico_iframe.find('iframe', class_='infografico-container')
            if info_iframe:
                content_data['infografico_iframe'] = info_iframe.decode()

        return content_data
    
    # O método 'run' é responsável por executar o scraper:
    def run(self):
        print("Executando o método run da classe Base")
        database = self.client["database"]
        noticias_collection = database["noticias"]
        noticias_conteudo_collection = database["noticias_conteudo"]
        # ---------------------------------------------
        # O trecho de código abaixo será utilizado posteriormente para salvar o status do scraper:
        #    self.statusScraperCollection = database["status_scraper"]
        # ---------------------------------------------

        pagina = 1
        stop = False

        # Definição do payload:
        payload = {
            "order": "data",
            "pagina": 1,
            "q": "*",
            "tiposDeProposicao": "",
            # "ano": 2022
            # "temaPortal" : "Agropecuária"
        }

        # ---------------------------------------------
        # O trecho de código abaix será utilizado posteriormente para obter o total de dados disponíveis na API:
        #   response = self.scrape(url, payload)
        #   totalDados = response["hits"]["total"]
        #   print('totalDados', totalDados)
        # ---------------------------------------------

        # # Criando um conjunto para armazenar IDs únicos:
        # unique_ids = set()

        # # Criando um conjunto para armazenar os IDs duplicados:
        # duplicates = []

        # # Verificando se existem documentos duplicados:
        # for doc in noticias_conteudo_collection.find():
        #     if doc['id'] in unique_ids:
        #         duplicates.append(doc)
        #     else:
        #         unique_ids.add(doc['id'])

        # # Exibindo os documentos duplicados:
        # for doc in duplicates:
        #     print(f'O documento com o ID {doc["id"]} está duplicado.')
        
        # ---------------------------------------------

        # O loop abaixo é responsável por percorrer as páginas da API e extrair os dados das notícias o número de itens é definido manualmente range(1, número-de-itens, 20):
        # for i in range(1, 8174, 20):

        while True:
            payload["pagina"] = pagina
            url = "https://www.camara.leg.br/busca-api/api/v1/busca/noticias/_search"
            response = self.scrape(url, payload)
            print("Scraping da página: ", pagina)

            if not response:
                print("Erro ao acessar a API!")
                break

            noticias = response["hits"]["hits"]

            if not noticias:
                print("Nenhuma notícia encontrada na página:", pagina)
                break
            
            # O loop abaixo é responsável por percorrer as notícias na API e extrair os dados:
            for noticia in noticias:
                try:
                    news_data = self.news_list(noticia)
                    noticia_db = noticias_collection.find_one(news_data)
                    
                    if not noticia_db:
                        # response = noticias_collection.insert_one(news_data)
                        content_url = news_data['url'].replace('"', '').replace("“", "").replace("”", "")
                        self.timer = 0.6
                        if content_url:
                            content_soup = self.scrape_details("https://" + content_url)
                        else:
                            print("URL da notícia não encontrada!")

                        if not content_soup:
                            continue
                        content_data = self.news_content(content_soup, content_url, news_data)

                        if not content_data['description']:
                            # O loop abaixo é responsável por tentar acessar a página da notícia até 5 vezes caso o conteúdo não seja extraído corretamente:
                            for i in range(5):
                                if i > 0:
                                    print("Tentativa: ", i)
                                content_soup = self.scrape_details("https://" + content_url)
                                content_data = self.news_content(content_soup, content_url, news_data)
                                if content_data['description']:
                                    # content_data['id'] = id
                                    # content_db = noticias_conteudo_collection.find_one(content_data)
                                    break
                                else:
                                    time.sleep(self.timer+0.2)
                                    print(f"Erro ao consultar detalhamento da notícia: {id} ! Tentando novamente...")
                        # else:
                        #     content_data['id'] = id
                        #     content_db = noticias_conteudo_collection.find_one(content_data)

                        if not content_data['description']:
                            print("A descrição está vazia. Não é possível prosseguir.", id)
                            break 
                        # news_datails = None

                        if content_data['description']:
                            news = noticias_collection.insert_one(news_data)
                            if news.acknowledged:  # Verifica se a inserção foi reconhecida
                                content_data['id'] = news.inserted_id 
                                news_datails = noticias_conteudo_collection.insert_one(content_data)
                            print("Notícia registrada com sucesso no banco! ID: ",news.inserted_id)
                            print("Conteúdo da notícia registrado com sucesso no banco! ID: ", news_datails.inserted_id)
                        else:
                            print(f"A descrição está vazia. URL: {content_url}") 
                            break
                    else:
                        print("Notícia já consta no banco! ID: ", noticia_db["_id"])
                        # o stop abaixo é utilizado para interromper o loop caso a notícia já exista no banco
                        stop = True
                        break

                except Exception as e:
                    print("Erro ao processar a notícia", "Erro: ", e)
                    break
            
            # O stop abaixo é utilizado para interromper o loop caso a notícia já exista no banco
            if stop:
                break
            else:
                pagina += 1
        
        print("Scraping concluído com sucesso.")
    
if __name__ == "__main__":
    scraper = Base()
    scraper.run()
