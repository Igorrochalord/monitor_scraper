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
        count = self.noticias.count_documents({'origem': 'tjpr'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(50)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia):
        response = requests.get(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')
        conteudo = soup.find('div', id="modelo_noticia")
        conteudoNoticia['description'] = str(conteudo)

    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)
        for pagina in range(num_paginas):
            url = f"https://www.tjpr.jus.br/noticias?p_p_id=com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_9jZB&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_9jZB_redirect=%2Fnoticias&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_9jZB_delta=10&p_r_p_resetCur=false&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_9jZB_cur={pagina+1}"
            response = requests.request("GET", url)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find_all('div', class_="asset-abstract mb-2")

            for noticia in noticias:
                titulo = noticia.find('a', class_="asset-title d-inline").text.strip()
                link = noticia.find('a', class_="asset-title d-inline").get('href').split('?')[0]
                data = noticia.find('span', class_="date-info").text.strip()
                imgThumb = "https://www.tjpr.jus.br" + noticia.find('div', class_="imagem_abstract_asset thumbnail").find('img').get('src')
                subtitulo = noticia.find('div', class_="asset-summary d-flex row").text.strip()

                news_data = {
                    "title": titulo,
                    "date": data,
                    "url": link,
                    "origem": "tjpr"
                }
                content_data = {
                    "title": titulo,
                    "subtitle": subtitulo,
                    "date": data,
                    "url": link,
                    "image": imgThumb,
                    "origem": "tjpr"
                }

                self.scrapNoticia(content_data)
                self.noticias.update_one({"url": news_data["url"]}, 
                                         {"$set": news_data}, upsert=True )
                self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                                         {"$set": content_data}, upsert=True )
                print("Notícia adicionada/atualizada")

scrapRun = Base()
scrapRun.run()    