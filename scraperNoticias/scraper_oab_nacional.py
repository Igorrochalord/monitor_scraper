import requests
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime

class Base():
    
    def __init__(self, *args, **kwargs):        
        self.client = self.conectarBanco()
    
    def conectarBanco(self):
        return connect_local.conectarBanco()
        
    def run(self):
        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]
        count = self.noticias.count_documents({'origem': 'oab_nacional'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(100)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia, news_data):
        meses = {
            "janeiro": "01",
            "fevereiro": "02",
            "março": "03",
            "abril": "04",
            "maio": "05",
            "junho": "06",
            "julho": "07",
            "agosto": "08",
            "setembro": "09",
            "outubro": "10",
            "novembro": "11",
            "dezembro": "12"
        }

        response = requests.get(conteudoNoticia['url'])
        print(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')
        imagensNoticia = soup.find('div', id="noticia-carrossel")
        if imagensNoticia is not None:
            imagensNoticia = imagensNoticia.find_all('img')
            imgNoticia = [ "https://www.oab.org.br" + img.get('src') for img in imagensNoticia ]

        data_str = soup.find('div', class_="noticia-data").text.strip().split(",")[1].split("às")[0].split("de")
        data_str = f"{data_str[2].strip()}/{meses[data_str[1].strip()]}/{data_str[0].strip()}"
        data_obj = datetime.strptime(data_str, "%Y/%m/%d") 

        conteudo = soup.find('div', class_="noticia-texto")

        conteudoNoticia['images'] = imgNoticia if imagensNoticia is not None else ''
        conteudoNoticia['date'] = data_obj 
        news_data['date'] = data_obj  
        conteudoNoticia['description'] = [str(conteudo)] if conteudo else []

    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)
        for pagina in range(num_paginas):
            url = f"https://www.oab.org.br/noticias/{pagina+1}"
            response = requests.request("GET", url)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find_all('div', class_="col11 coluna noticia-resumo")

            for noticia in noticias:
                titulo = noticia.find('h4').text.strip()
                subtitulo = noticia.find('p').text.strip()
                link = noticia.find('a').get('href')

                news_data = {
                    "title": titulo,
                    "url": link,
                    "origem": "oab_nacional"
                }
                content_data = {
                    "title": titulo,
                    "resumo": subtitulo,
                    "url": link,
                    "origem": "oab_nacional"
                }

                self.scrapNoticia(content_data, news_data)
                result = self.noticias.update_one(
                    {"url": news_data["url"]}, 
                    {"$set": news_data}, 
                    upsert=True
                )
                if result.upserted_id:
                    news_id = result.upserted_id
                else:  
                    existing_doc = self.noticias.find_one({"url": news_data["url"]})
                    news_id = existing_doc["_id"]
                content_data["id"] = news_id

                self.noticias_conteudo.update_one(
                    {"url": content_data["url"]}, 
                    {"$set": content_data}, 
                    upsert=True
                )
                print("Notícia adicionada/atualizada")
scrapRun = Base()
scrapRun.run()