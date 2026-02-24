import requests 
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import date, datetime, timedelta
from google.cloud import storage
import base64
from io import BytesIO
from PIL import Image

class Base():
    
    def __init__(self, *args, **kwargs):        
        self.client = self.conectarBanco()
        self.storage_client = storage.Client.from_service_account_json(
        'scrapers/celery_scrap/scrapers/scraperSTF/google-cloud-key.json')
        self.buckets = list(self.storage_client.list_buckets())
        self.bucket = self.storage_client.get_bucket('podermonitor-static')
    
    def conectarBanco(self):
        return connect_local.conectarBanco()
        
    def run(self):

        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"] 
        count = self.noticias.count_documents({'origem': 'trf1'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(25)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia):
        response = requests.get(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')

        imgs = soup.find_all('img', src=lambda x: x and (x.startswith('data:image/png;base64,') or x.startswith('data:image/jpeg;base64,') or x.startswith('data:image/jpg;base64,')))

        for i, img in enumerate(imgs):
            id = f"{conteudoNoticia['origem']}_{conteudoNoticia['url'].split('/')[-1]}_{i+1}"  
            base64_data = img['src'].split(',')[1]
            image_data = base64.b64decode(base64_data)
            # image = Image.open(BytesIO(image_data))
            img_format = img['src'].split(',')[0].split('/')[1].split(';')[0]
            image_filename = f"podermonitoradmin/img/trf1/images/{id}.{img_format}"
            blob = self.bucket.blob(image_filename)
            blob.upload_from_file(BytesIO(image_data), content_type='image/png')
            img['src'] = image_filename

        conteudo = soup.find_all('div', class_="row clearfix")
        conteudo = [str(i) for i in conteudo]
        conteudoNoticia['description'] = conteudo


    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)

        for pagina in range(num_paginas):
            url = f"https://www.trf1.jus.br/trf1/noticias/?secao_id=165&pagina_atual_Lista_noticias={pagina+1}"
            response = requests.request("GET", url)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find('div', id="blog").find_all('div', class_="row margin-top40")

            for noticia in noticias:
                titulo = noticia.find('div', class_="col-md-9").find('h4').text.strip()
                link = noticia.find('div', class_="col-md-9").find('h4').find('a').get('href')
                data_subtitulo = noticia.find('div', class_="col-md-9").find_all('p')
                data = data_subtitulo[0].text.strip().split(" ")[0]
                subtitulo = data_subtitulo[1].text.strip()

                news_data = {
                    "title": titulo,
                    "url": "https://www.trf1.jus.br" + link,
                    "date": data,
                    "origem": "trf1",
                }
                content_data = {
                    "title": titulo,
                    "subtitle": subtitulo,
                    "url": "https://www.trf1.jus.br" + link,
                    "date": data,
                    "origem": "trf1",
                }

                self.scrapNoticia(content_data)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")
                

scrapRun = Base()
scrapRun.run()    