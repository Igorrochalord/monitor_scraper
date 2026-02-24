from math import ceil
import requests 
from bs4 import BeautifulSoup
import connect_local
from urllib3.exceptions import InsecureRequestWarning
from urllib3 import disable_warnings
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
        count = self.noticias.count_documents({'origem': 'tjmg'})
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(60)
        else:
            self.scraperNoticias(2)

    def scrapNoticia(self, conteudoNoticia, news_data):
        response = requests.get(conteudoNoticia['url'])
        soup = BeautifulSoup(response.text, 'html.parser')

        data = soup.find('div', class_="article-header").find('span', class_="datetime").find_all('time')[1].text.split(' ')[0]
        conteudoNoticia['date'] = data
        news_data['date'] = data
        conteudo = soup.find('div', class_="article-body")
        conteudoNoticia['description'] = str(conteudo)

    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)

        for pagina in range(num_paginas):
            print("Página: ", pagina)
            url = "https://www.tjmg.jus.br/lumis/portal/controller/html/ServiceInterfaceInstanceControllerHtml.jsp?lumPageId=40288A815A00592F015A006EBAD70270&lumPageCacheId=8A80E40A5CD0EFBA015CD13F467354A4&lumScript=1&lumRenderII=8A80E40B5DCD848C015E04BC2B417048&lumReferer=https%3A%2F%2Fwww.tjmg.jus.br%2Fportal-tjmg%2Fnoticias%2F"
            payload = f'lumNewParams=%3Cparameters%20destId%3D%228A80E40B5DCD848C015E04BC2B417048%22%20destType%3D%22lumII%22%3E%3Cp%20n%3D%22lumFormAction%22%3Ehttps%3A%2F%2Fwww.tjmg.jus.br%2Fmain.jsp%3FlumPageId%3D40288A815A00592F015A006EBAD70270%26amp%3BlumA%3D1%26amp%3BlumII%3D8A80E40B5DCD848C015E04BC2B417048%3C%2Fp%3E%3Cp%20n%3D%22lumClientRendered%22%3E1%3C%2Fp%3E%3Cp%20n%3D%22doui_fromForm%22%3EForm_8A80E40B5DCD848C015E04BC2B417048%3C%2Fp%3E%3Cp%20n%3D%22doui_storedValues%22%3Edoui_SourceParameter.news.doui_startAt%3D1%3C%2Fp%3E%3Cp%20n%3D%22lumII%22%3E8A80E40B5DCD848C015E04BC2B417048%3C%2Fp%3E%3Cp%20n%3D%22lum_list.pagination%22%3E{pagina}%3C%2Fp%3E%3C%2Fparameters%3E'
            headers = {'Content-Type': 'application/x-www-form-urlencoded'}
            response = requests.request("POST", url, headers=headers, data=payload)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find_all('div', class_="list-news")

            for noticia in noticias:
                imagemThumb = noticia.find('div', class_="card-image").find('img').get('src').replace('../../', 'https://www.tjmg.jus.br/')
                titulo = noticia.find('h3', class_="card-title").text
                link = noticia.find('h3', class_="card-title").find('a').get('href').replace('../../', 'https://www.tjmg.jus.br/')
                try:
                    categoria = noticia.find('div', class_="card-content").find('small', class_="category").text
                except:
                    categoria = ''
                subtitulo = noticia.find('div', class_="card-content").find('p', class_="paragraph").text

                news_data = {
                    "url": link,
                    "title": titulo,
                    'origem' : 'tjmg'
                }
                content_data = {
                    "url": link,
                    "title": titulo,
                    "subtitle": subtitulo,
                    "image": imagemThumb,
                    "categoria": categoria,
                    'origem' : 'tjmg'
                }

                self.scrapNoticia(content_data, news_data)
                # print(conteudoNoticia)
                self.noticias.update_one({'url': news_data['url']}, 
                                         {'$set': news_data}, upsert=True)
                self.noticias_conteudo.update_one({'url': content_data['url']}, 
                                         {'$set': content_data}, upsert=True)
                print("Notícia adicionada/atualizada")


scrapRun = Base()
scrapRun.run()    