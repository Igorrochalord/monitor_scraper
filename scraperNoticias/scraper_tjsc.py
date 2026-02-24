import requests 
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import date, datetime, timedelta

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
        count = self.noticias.count_documents({'origem': 'tjsc'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(70)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia):
        response = requests.get(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')
        conteudo = soup.find('div', class_="journal-content-article").find('div', class_="mb-3")
        conteudoNoticia['description'] = str(conteudo)


    def scraperNoticias(self, num_paginas):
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
            num_paginas = min(num_paginas, 1)

        for pagina in range(num_paginas):
            url = f"https://www.tjsc.jus.br/web/imprensa/noticias?p_p_id=com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_GP1QtxFaSsX0&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_GP1QtxFaSsX0_delta=20&p_r_p_resetCur=false&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_GP1QtxFaSsX0_cur={pagina+1}"
            response = requests.request("GET", url)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find('div', class_="tjsc-asset-publisher-list-asset-entries").find_all('div', class_="container-fluid")

            for noticia in noticias:
                data = noticia.find('span', class_="tjsc-asset-publisher-list-asset-entry-date-time-date").text.strip()
                tag = noticia.find('div', class_="tjsc-asset-publisher-list-asset-entry-categories text-uppercase").text.strip()
                titulo = noticia.find('div', class_="tjsc-asset-publisher-list-asset-entry-title").text.strip()
                link = noticia.find('div', class_="tjsc-asset-publisher-list-asset-entry-title").find('a').get('href')
                subtitulo = noticia.find('div', class_="tjsc-asset-publisher-list-asset-entry-description").text.strip()
                imgThumb = "https://www.tjsc.jus.br/" + noticia.find('div', class_="tjsc-asset-publisher-list-asset-entry-image").find('img').get('src')

                data = data.split(' ')
                data = f"{data[0]}/{meses[data[1].lower()]}/{data[2]}"

                news_data = {
                    "url": link,
                    "title": titulo,
                    "date": data,
                    'origem' : 'tjsc',
                }
                content_data = {
                    "url": link,
                    "title": titulo,
                    "date": data,
                    'origem' : 'tjsc',
                    'tag': tag,
                    'subtitle': subtitulo,
                    'image': imgThumb
                }

                self.scrapNoticia(content_data)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")

scrapRun = Base()
scrapRun.run()    