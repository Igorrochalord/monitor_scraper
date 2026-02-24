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
    
    def scrapNoticia(self, conteudoNoticia):
        response = requests.get(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')
        conteudo = soup.find('div', class_="noticia-content clearfix")
        conteudoNoticia['description'] = str(conteudo)
        
    def run(self):

        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"] 
        pagina = 1
        count = self.noticias.count_documents({'origem': 'tjsp'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            filterDate = date.today() - timedelta(days=360)
        else:
            filterDate = date.today() - timedelta(days=2)
        filterDate = filterDate.strftime("%d/%m/%Y")
        filterDate_date = datetime.strptime(filterDate, "%d/%m/%Y").date()

        while True:
            url = f"https://www.tjsp.jus.br/Noticias?pagina={pagina}"
            print("pagina: ", pagina)
            response = requests.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find_all('article', class_="noticia-item row")

            for noticia in noticias:
                noticia_date = noticia.find('a', class_="noticia-description").find('time').text
                noticiaDate_date = datetime.strptime(noticia_date, "%d/%m/%Y").date()
                print(noticiaDate_date, filterDate_date)
                
                if noticiaDate_date <= filterDate_date:
                    print("Scraping concluído com sucesso.")
                    return

                noticia_url = "https://www.tjsp.jus.br" + noticia.find('a', class_="noticia-description").get('href').split("&pagina")[0]
                noticia_title = noticia.find('a', class_="noticia-description").find('h1').text
                noticia_subtitle = noticia.find('a', class_="noticia-description").find('p', class_="text-justify").text

                news_data = {
                    "url": noticia_url,
                    "title": noticia_title,
                    "date": noticia_date,
                    'origem' : 'tjsp'
                }
                content_data = {
                    "url": noticia_url,
                    "title": noticia_title,
                    "subtitle": noticia_subtitle,
                    "date": noticia_date,
                    'origem' : 'tjsp'
                }

                self.scrapNoticia(content_data)
                # print(conteudoNoticia)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")

            pagina += 1



 







scrapRun = Base()
scrapRun.run()    