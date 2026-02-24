import random
import cfscrape 
from bs4 import BeautifulSoup
import connect_local
from urllib3.exceptions import InsecureRequestWarning
from urllib3 import disable_warnings
import time
from datetime import date, datetime, timedelta
import boto3
import json

class Base():
    
    def __init__(self, *args, **kwargs):        
        self.client = self.conectarBanco()

        self.lambda_client = boto3.client("lambda", region_name="sa-east-1")
        self.lambda_function = 'selenium-0'
        self.num_proxies = 100
        self.round_robin = 0
    
    def conectarBanco(self):
        return connect_local.conectarBanco()
        
    def run(self):

        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"] 
        self.scraper = cfscrape.create_scraper()
        self.scraperNoticias(1)

    def scraperNoticias(self, pagina = 1):
        pagina = pagina
        self.timer = 0.6
        while True:
            url = "https://portal.stf.jus.br/listagem/listarNoticias.asp?paginaAtual=" + str(pagina)

            user_agents = ['Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/88.0.4324.182 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.82 Safari/537.36', 
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/90.0.4430.212 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/88.0.4324.192 Safari/537.36', 
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/89.0.4389.82 Safari/537.36'
            ]
            headers = {
                "Accept": "text/html, */*; q=0.01",
                "User-Agent": random.choice(user_agents),
                "Accept-Encoding": "gzip, deflate, br",
                "Accept-Language": "pt-BR,pt;q=0.9"
                }

            disable_warnings(InsecureRequestWarning)
            # response = self.scraper.get(url, headers=headers, verify=False)

            response = json.loads(
                        self.lambda_client.invoke(
                                        FunctionName=(f"selenium-{self.round_robin}"),
                                        InvocationType="RequestResponse",
                                        Payload=json.dumps({"url": url, "tipoExec": "html"})
                                    )["Payload"].read()
                    )
            self.round_robin = (self.round_robin + 1) % self.num_proxies
            soup = BeautifulSoup(response['html'], 'html.parser') 
            # soup = BeautifulSoup(response.text.encode('latin-1').decode('utf-8'), 'html.parser')
            captcha = soup.find(attrs={'id':'captcha-container'})
            if captcha:
                time.sleep(10)
                self.scraperNoticias(pagina)
                return False
            noticias = soup.find_all(class_='noticias m-b-48')

            for noticia in noticias:

                noticiasDetalha = {
                'url' : '',    
                'title' : '',
                'data' : '',
                'date' : '',
                'hora' : '',
                'image' : '',
                'origem' : 'STF'
                }
                titulo= noticia.find('a').text
                noticiasDetalha['title'] = titulo

                informacoes = noticia.find('a')
                if informacoes:
                    noticiasDetalha['url'] = "https://portal.stf.jus.br/" + informacoes.get('href')
                
                
                imagens = noticia.find_all(class_='noticia-imagem')
                if imagens:
                    for imagem in imagens:
                        img_tag = imagem.find('img')
                        if img_tag:
                            noticiasDetalha['image'] = img_tag.get('src')
                
                date = noticia.find_all(class_='noticia-compartilhar')
                if date:
                    for data in date:
                        data_tag = data.find('span').text
                        if data_tag:
                            date_format = '%d/%m/%Y %H:%M'
                            noticiasDetalha['data'] = data_tag.split(" ")[0]
                            noticiasDetalha['hora']= data_tag.split(" ")[1]
                            noticiasDetalha['date'] = datetime.strptime(data_tag, date_format)
                

                detalhe_db = self.noticias.find_one(noticiasDetalha)
                if not detalhe_db:
                    response = self.noticias.insert_one(noticiasDetalha)
                    _id = response.inserted_id
                else:
                    _id = detalhe_db["_id"]
                    return False

                conteudo_detalhado = self.conteudo(noticiasDetalha['url'], _id)
                print(conteudo_detalhado)
                if not detalhe_db:
                    self.noticias_conteudo.insert_one(conteudo_detalhado)

            paginacaoSoup = soup.find(class_ ="d-flex justify-content-center")
            paginacao = paginacaoSoup.find('ul')
            li_elements = paginacao.find_all("li")
            for li in li_elements[::-1]:
                if li.get("class") is not None:
                    if li.get("class")[0] == "disabled": 
                        return False    
                    break
            pagina += 1
                
    def conteudo(self, link, _id):
        res = json.loads(
                    self.lambda_client.invoke(
                                    FunctionName=(f"selenium-{self.round_robin}"),
                                    InvocationType="RequestResponse",
                                    Payload=json.dumps({"url": link, "tipoExec": "html"})
                                )["Payload"].read()
                )
        self.round_robin = (self.round_robin + 1) % self.num_proxies
        soupNoticia = BeautifulSoup(res['html'], 'html.parser') 
        # res = self.scraper.get(link)
        # soupNoticia = BeautifulSoup(res.text.encode('latin-1').decode('utf-8'), 'html.parser')
        captcha = soupNoticia.find(attrs={'id':'captcha-container'})
        if captcha:
            time.sleep(10)
            return self.conteudo(link, _id)
        conteudo_detalhado = {
            'title' : '',
            'description' : '',
            'data' : '',
            'date': '',
            'hora' : '',
            'image' : '',
            'video' : '',
            'id' : _id,
            'origem' : 'STF' 
        }
        conteudo_detalhado["title"] = soupNoticia.find(class_='noticia-titulo').text.strip()
    
        conteudo_detalhado['description'] = soupNoticia.find(class_='noticia-conteudo p-l-8 p-r-8 m-t-16').text.strip()

        imagemConteudo = soupNoticia.find(class_='noticia-imagem-materia')
        if imagemConteudo:
            image_url = imagemConteudo.find('img')
            if image_url:
                conteudo_detalhado['image']= image_url.get('src')
            else:
                video_iframe = soupNoticia.find('iframe')
                if video_iframe:
                    conteudo_detalhado['video'] = video_iframe.get('src')
            
        data = soupNoticia.find(class_='hora-atualizacao').text
        if data:
            date_format = '%d/%m/%Y %Hh%M'
            conteudo_detalhado['data'] = data.split(" ")[0]
            conteudo_detalhado['hora']= data.split(" ")[1]
            conteudo_detalhado['date']= datetime.strptime(data, date_format)

        return conteudo_detalhado

scrapRun = Base()
scrapRun.run()    