import cfscrape 
from bs4 import BeautifulSoup 
from . import connect_local
# import connect_local
from datetime import datetime
import time


class Base():
    
    def __init__(self):        
        self.client = self.conectarBanco()
    
    def conectarBanco(self):
        return connect_local.conectarBanco()
    
    def scrape(self, url):
        try:
            scraper = cfscrape.create_scraper()
            response = scraper.get(url)
            return BeautifulSoup(response.text, 'html.parser')
        except Exception as e:
            print(f"Erro ao tentar acessar a página: {url}", "Erro: ", e)
            return None
    
    def news_list(self, noticia):
        news_data = {
            "title": "",
            "date_str": "", # "2023-01-01T21:36:00"
            "url": "",
            "origem": "SF",
            "images": [],
        }

        # Puxe as informações dentro de cada notícia.
        informacoes = noticia.find('a')
        if informacoes:
            news_data['url'] = "https://www12.senado.leg.br" + informacoes.get('href')
        
        titulo_element = noticia.find('a')
        if titulo_element:
            strong_element = titulo_element.find('strong')
            if strong_element:
                news_data['title'] = strong_element.text + ': ' + titulo_element.find('span').text
            else:
                news_data['title'] = titulo_element.find('span').text
                        
        data_element = noticia.find(class_='text-muted normalis-xs')
        if data_element:
            dataStr = data_element.text
            date_format =  '%d/%m/%Y %Hh%M'
            dataObjeto= datetime.strptime(dataStr, date_format)
            news_data['date_str'] = dataStr
            news_data['date'] = dataObjeto
            
        imagem_element = noticia.find('img')
        if imagem_element:
            image_data = {
                    "imageName": "",
                    "imageThumbnail": "",
                    "imageMedium": "",
                    "imagePost": imagem_element.get('src')
                }
            news_data["images"].append(image_data)
        else:
            news_data["images"] = []

        return news_data
    
    def news_content(self, content_soup, content_url, news_data):
        content_data = {
            "title": "",
            "resumo": "",
            "description": "",
            "date": news_data["date"], # "2023-01-01T21:36:00"
            "url": content_url,
            "images": news_data["images"],
            "video": "",
            "origem": news_data["origem"],
        }

        # Tratamento do título:
        title = content_soup.find_all('h1')
        content_data['title'] = [info.encode_contents().decode() for info in title]

        # Tratamento da descrição:
        classes_possiveis = ['col-md-8', 'secao-principal', 'col-xs-12']
        for classe in classes_possiveis:
            descriptions = content_soup.find_all(class_=classe)
            if descriptions:
                break  # Sai do loop se encontrar o elemento
            else:
                descriptions = content_soup.find(attrs={'id':'materia'})
                if descriptions:
                    break  # Sai do loop se encontrar o elemento

        try:
            content_data['description'] = [info.encode_contents().decode() for info in descriptions]
        except Exception as e:
            print("Erro ao extrair a descrição da notícia", e)
        
        imagem_element = content_soup.find('img')
        if imagem_element:
            image_data = {
                    "imageName": "",
                    "imageThumbnail": "",
                    "imageMedium": "",
                    "imagePost": imagem_element.get('src')
                }
            content_data["images"].append(image_data)
        else:
            content_data["images"] = []
        
        # Tratamento do vídeo:
        video_iframe = content_soup.find('div', class_='col-md-8')
        if video_iframe:
            info_iframe = video_iframe.find('div', class_='embed-responsive')
            if info_iframe:
                content_data['video'] = info_iframe.decode()

        return content_data 

    def run(self):
        print("Executando o método run da classe Base")
        database = self.client["database"]
        noticias_collection = database["noticias"]
        noticias_conteudo_collection = database["noticias_conteudo"] 

        pagina = 1
        stop = False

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

        while True:
            url = "https://www12.senado.leg.br/noticias/ultimas/" + str(pagina)
            response = self.scrape(url)

            print("Scraping da página: ", pagina)

            if not response:
                print("Erro ao acessar a API!")
                break

            noticias = response.find(class_ = "list-unstyled lista-resultados")

            if not noticias:
                print("Nenhuma notícia encontrada na página:", pagina)
                break
            
            # O loop abaixo é responsável por percorrer as notícias de listagem e extrair os dados:
            for noticia in noticias.find_all("li"):
                try:
                    news_data = self.news_list(noticia)
                    noticia_db = noticias_collection.find_one({"title": news_data['title']})
                    
                    if not noticia_db:
                        content_url = news_data['url'].replace('https://', '')
                        self.timer = 0.6

                        if content_url:
                            content_soup = self.scrape("https://" + content_url)
                        else:
                            print("URL da notícia não encontrada!")
                        
                        if not content_soup:
                            continue
                        content_data = self.news_content(content_soup, content_url, news_data)

                        # Tentando acessar a página da notícia novamente caso o detalhamento não seja salvo no banco:
                        if not content_data['description']:
                            # O loop abaixo é responsável por tentar acessar a página da notícia até 5 vezes caso o conteúdo não seja extraído corretamente:
                            for i in range(5):
                                if i > 0:
                                    print("Tentativa: ", i)
                                content_soup = self.scrape("https://" + content_url)
                                content_data = self.news_content(content_soup, content_url, noticia)
                                if content_data['description']:
                                    # content_data['id'] = id
                                    # content_db = noticias_conteudo_collection.find_one(content_data)
                                    break
                                else:
                                    time.sleep(self.timer+0.2)
                                    print(f"Erro ao consultar detalhamento da notícia. Tentando novamente...")
                        # else:
                        #     content_db = noticias_conteudo_collection.find_one(content_data)
                        
                        if not content_data['description']:
                            print("A descrição está vazia. Não é possível prosseguir.")
                            break 
                        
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

                        # response = noticias_collection.insert_one(news_data)
                        # print("Notícia registrada com sucesso no banco! ID: ",response.inserted_id)
                    else:
                        print("Notícia já consta no banco! ID: ", noticia_db["_id"])
                        # o stop abaixo é utilizado para interromper o loop caso a notícia já exista no banco
                        stop = True
                        break

                except Exception as e:
                    print("Erro ao processar a notícia", "Erro: ", e)
            
            # O stop abaixo é utilizado para interromper o loop caso a notícia já exista no banco
            if stop:
                break
            else:
                pagina += 1
                # break

        print("Scraping concluído com sucesso.")

if __name__ == "__main__":
    scraper = Base()
    scraper.run()