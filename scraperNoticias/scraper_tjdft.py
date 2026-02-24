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
        conteudo = soup.find('div', id="parent-fieldname-text")
        autor = soup.find('span', class_="documentAuthor").text.replace('—','').replace('por', '').replace(' ','')
        conteudoNoticia['description'] = str(conteudo)
        conteudoNoticia['autor'] = autor
        
    def run(self):

        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"] 
        pagina = 0
        count = self.noticias.count_documents({'origem': 'tjdft'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            filterDate = date.today() - timedelta(days=360)
        else:
            filterDate = date.today() - timedelta(days=2)
        filterDate = filterDate.strftime("%d/%m/%Y")
        filterDate_date = datetime.strptime(filterDate, "%d/%m/%Y").date()

        while True:
            url = f"https://www.tjdft.jus.br/institucional/imprensa/noticias/?b_start:int={pagina}"
            print("pagina: ", pagina)
            response = requests.get(url)
            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find_all('article', class_="entry")

            for noticia in noticias:
                noticia_date = noticia.find('a').text.strip()[:10]
                noticiaDate_date = datetime.strptime(noticia_date, "%d/%m/%Y").date()
                print(noticiaDate_date, filterDate_date)
                
                if noticiaDate_date <= filterDate_date:
                    print("Scraping concluído com sucesso.")
                    return
                
                link = noticia.find('a').get('href')
                titulo = noticia.find('a').text.strip()[12:]

                news_data = {
                    "url": link,
                    "title": titulo,
                    "date": noticia_date,
                    'origem' : 'tjdft'
                }
                content_data = {
                    "url": link,
                    "title": titulo,
                    "date": noticia_date,
                    'origem' : 'tjdft'
                }

                self.scrapNoticia(content_data)
                # print(conteudoNoticia)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")

            pagina += 30


 







scrapRun = Base()
scrapRun.run()    