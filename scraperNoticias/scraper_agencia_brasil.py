from math import ceil
import random
import requests 
from bs4 import BeautifulSoup
import connect_local
from urllib3.exceptions import InsecureRequestWarning
from urllib3 import disable_warnings
import time
from datetime import date, datetime, timedelta
import json
import re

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

        count = self.noticias.count_documents({'origem': 'agenciabrasil'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(500)
        else:
            self.scraperNoticias(1)

    def scrapNoticia(self, link):
        response = requests.get(link)
        soup = BeautifulSoup(response.text, 'html.parser')
        titulo = soup.find('h1', class_="titulo-materia").text
        subtitulo = soup.find('div', class_="linha-fina-noticia").text
        conteudo = soup.find('div', class_="conteudo-noticia")
        editor = soup.find('div', class_="nome-editor").text.strip()
        # if ":" in editor:
        #     editor = editor.text.split(":")[1].strip()

        data = soup.find('div', class_="container-data rowflex").find('div', class_="data").text
        print(data)
        pattern = r'(\d{2}/\d{2}/\d{4}) - (\d{2}:\d{2})'
        match = re.search(pattern, data)
        if match:
            date_str = match.group(1)
            time_str = match.group(2)
            date_time_str = f"{date_str} {time_str}"
            date_time_obj = datetime.strptime(date_time_str, "%d/%m/%Y %H:%M")

        news_data = {
            "url": link,
            "title": titulo,
            "date": date_time_obj,
            'origem' : 'agenciabrasil'
        }

        content_data = {
            "url": link,
            "title": titulo,
            "resumo": subtitulo,
            "description": str(conteudo),
            "date": date_time_obj,
            "rodape": editor,
            'origem' : 'agenciabrasil'
        }

        return news_data, content_data

    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)
        for pagina in range(num_paginas):
            print(f"Pagina: {pagina}")
            url = "https://agenciabrasil.ebc.com.br/views/ajax"

            payload = {'page': pagina,
            'view_name': 'ultimas',
            'view_display_id': 'pagina_ultimas'}

            response = requests.request("POST", url, data=payload, files=[])
            json_response = json.loads(response.text)
            # print(json_response[1]['data'])

            soup = BeautifulSoup(json_response[1]['data'], 'html.parser')
            time.sleep(0.8)

            urls = soup.find_all('a', class_='titulo-noticia')
            for url in urls:
                link = "https://agenciabrasil.ebc.com.br" + url['href']
                print(link)
                news_data, content_data = self.scrapNoticia(link)

                self.noticias.update_one({"url": news_data["url"]}, {"$set": news_data}, upsert=True)
                inserted_id = self.noticias.find_one(news_data)["_id"]
                content_data["id"] = inserted_id

                self.noticias_conteudo.update_one({"url": content_data["url"]}, {"$set": content_data}, upsert=True)
                print("Notícia adicionada/atualizada")

scrapRun = Base()
scrapRun.run()    