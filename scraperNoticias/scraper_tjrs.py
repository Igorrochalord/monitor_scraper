import requests 
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import date, datetime, timedelta
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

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
        count = self.noticias.count_documents({'origem': 'tjrs'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(40)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia):
        response = requests.get(conteudoNoticia['url'], verify=False)
        soup = BeautifulSoup(response.text, 'html.parser')
        conteudo = soup.find('div', class_="row conteudo")
        conteudoNoticia['description'] = str(conteudo)


    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)
        for pagina in range(num_paginas):
            print("pagina:: ", pagina*20)
            url = f"https://www.tjrs.jus.br/novo/wp-admin/admin-ajax.php?q=&requiredfields=&as_q=inmeta%3Adata_publicacao%3Adaterange%3A..&site=wp_noticias&client=json&return=json&sort=date%3AD%3AR%3Ad1&proxystylesheet=json&lr=lang_pt&oe=UTF-8&ie=UTF-8&getfields=*&filter=0&num=20&start={pagina*20}&action=BuscarNoticias"
            response = requests.request("GET", url, verify=False).json()

            for noticia in response:
                categoria = noticia['categoria']
                titulo = noticia['MT']['titulo']
                data = noticia['MT']['data_publicacao']
                imgThumb = noticia['MT']['imagem']
                link = noticia['MT']['url']

                news_data = {
                    'url': link,
                    'title': titulo,
                    'date': data,
                    'origem': 'tjrs'
                }
                content_data = {
                    'url': link,
                    'title': titulo,
                    'date': data,
                    'categoria': categoria,
                    'image': imgThumb,
                    'origem': 'tjrs'
                }

                self.scrapNoticia(content_data)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")

scrapRun = Base()
scrapRun.run()    