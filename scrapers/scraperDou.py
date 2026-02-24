#!/usr/bin/env python3
import cfscrape #pip install cfscrape  # pyright: ignore[reportMissingImports]
import json
import time
from bs4 import BeautifulSoup  # pyright: ignore[reportMissingImports]
from datetime import date, datetime, timedelta
import concurrent.futures

from . import connect_local
# import connect_local

class Base():

    def __init__(self, tipo=None, *args, **kwargs):
        self.client = self.conectarBanco()
        self.hoje = kwargs.get("hoje", date.today().strftime("%d-%m-%Y"))
        yesterday = datetime.now() - timedelta(1)
        self.ontem = kwargs.get("ontem", datetime.strftime(yesterday, '%d-%m-%Y'))
        self.getDou = kwargs.get("getDou", "all")
        if tipo is not None:
            self.getDou = tipo

    def conectarBanco(self):
        return connect_local.conectarBanco()

    def run(self):
        print("Executando o método run da classe Base")

        client = connect_local.conectarBanco()
        self.database = client["database"]
        
        self.timer = 0.6

        self.headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36"
        }

        # hoje = date.today().strftime("%d-%m-%Y")
        # hoje = "11-10-2023"

        if self.getDou == "all":
            for secao in range(1,4):
                print("Baixando diários da data "+self.hoje+" seção dou"+str(secao))
                self.consultarDou(self.hoje, "do"+str(secao))
                self.consultarDou(self.hoje, f"do{str(secao)}e")
                self.consultarDou(self.hoje, f"do{str(secao)}a")
                self.consultarDou(self.hoje, f"do{str(secao)}esp")

        elif self.getDou == "do1":
            print("Baixando diários da data "+self.hoje+" seção dou1")
            self.consultarDou(self.hoje, "do1")
            print("Baixando diários da data "+self.hoje+" seção dou1e")
            self.consultarDou(self.hoje, "do1e")
            print("Baixando diários da data "+self.hoje+" seção dou1a")
            self.consultarDou(self.hoje, "do1a")
            print("Baixando diários da data "+self.hoje+" seção dou1esp")
            self.consultarDou(self.hoje, "do1esp")

        elif self.getDou == "do1extras":
            print("Baixando diários da data "+self.ontem+" seção dou1e")
            self.consultarDou(self.ontem, "do1e")
            print("Baixando diários da data "+self.ontem+" seção dou1a")
            self.consultarDou(self.ontem, "do1a")
            print("Baixando diários da data "+self.ontem+" seção dou1esp")
            self.consultarDou(self.ontem, "do1esp")

        elif self.getDou == "do2":
            print("Baixando diários da data "+self.hoje+" seção dou2")
            self.consultarDou(self.hoje, "do2")
            print("Baixando diários da data "+self.hoje+" seção dou2e")
            self.consultarDou(self.hoje, "do2e")
            print("Baixando diários da data "+self.hoje+" seção dou2a")
            self.consultarDou(self.hoje, "do2a")
            print("Baixando diários da data "+self.hoje+" seção dou2esp")
            self.consultarDou(self.hoje, "do2esp")

        elif self.getDou == "do2extras":
            print("Baixando diários da data "+self.ontem+" seção dou2e")
            self.consultarDou(self.ontem, "do2e")
            print("Baixando diários da data "+self.ontem+" seção dou2a")
            self.consultarDou(self.ontem, "do2a")
            print("Baixando diários da data "+self.ontem+" seção dou2esp")
            self.consultarDou(self.ontem, "do2esp")

        elif self.getDou == "do3":
            print("Baixando diários da data "+self.hoje+" seção dou3")
            self.consultarDou(self.hoje, "do3")
            print("Baixando diários da data "+self.hoje+" seção dou3e")
            self.consultarDou(self.hoje, "do3e")
            print("Baixando diários da data "+self.hoje+" seção dou3a")
            self.consultarDou(self.hoje, "do3a")
            print("Baixando diários da data "+self.hoje+" seção dou3esp")
            self.consultarDou(self.hoje, "do3esp")
        
        elif self.getDou == "do3extras":
            print("Baixando diários da data "+self.ontem+" seção dou3e")
            self.consultarDou(self.ontem, "do3e")
            print("Baixando diários da data "+self.ontem+" seção dou3a")
            self.consultarDou(self.ontem, "do3a")
            print("Baixando diários da data "+self.ontem+" seção dou3esp")
            self.consultarDou(self.ontem, "do3esp")

    def consultaDetalhamento(self, dou, scraper, diariosCollection):
        date_format = '%Y-%m-%d'
        dou["pubDate"] = "-".join(dou["pubDate"].split("/")[::-1])
        dou["pubDateObj"] = datetime.strptime(dou["pubDate"], date_format)

        dou_db = diariosCollection.find_one(dou)

        if dou_db is None:
            response = diariosCollection.insert_one(dou)
            _id = response.inserted_id
            print("Diario registrado no banco! ID: ", _id)
        else:
            _id = dou_db.pop("_id")
            print("Diario já registrado no banco! ID: ", _id)
        
        time.sleep(self.timer)
        
        url = "https://www.in.gov.br/web/dou/-/"+dou["urlTitle"]
        # print(url)

        for i in range(5):
            try:
                response = scraper.get(url ,verify=False , headers=self.headers)
            except:
                print(" ### USA PROXIE ### ")
                proxy = "http://2da451f28dab5aab6e670c5aa1fe7617da7c01a2:@proxy.zenrows.com:8001"
                proxies = {"http": proxy, "https": proxy}
                response = scraper.get(url, proxies=proxies, verify=False)
            # print(response.status_code)

            soup = BeautifulSoup(response.text, 'html.parser')
            
            if soup.find(id="versao-certificada") is not None:
                break
            else:
                time.sleep(self.timer+0.1)
                print("Erro ao consultar detalhamento do diário! Continuando...")

        versao_certificada = soup.find(id="versao-certificada").get("href")

        douElem = soup.find(id="materia")    
        publicado_dou_data = '-'.join(douElem.find(class_="publicado-dou-data").text.split('/')[::-1])
        edicao_dou_data = douElem.find(class_="edicao-dou-data").text
        secao_dou_data = douElem.find(class_="secao-dou-data").text
        orgao_dou_data = douElem.find(class_="orgao-dou-data").text
        orgao_dou_data_list = douElem.find(class_="orgao-dou-data").text.split('/')
        title = douElem.find(class_="identifica").text

        paragraphs = []
        somat = 0
        aux = False
        for p in soup.find_all('p', class_='dou-paragraph'):
            if p.find_parent('table') is None:
                paragraphs.append(p.get_text())
                aux = False
            else:
                if aux == False:
                    somat += 1
                    paragraphs.append(f"!table{somat}!")
                    aux = True

        table_data = []
        table = soup.find_all('table', class_='dou-table')
        for t in table:
            table_data.append(str(t))
        # print('TABLE DATA:', table_data)

        for i in range(len(paragraphs)):
            if paragraphs[i].startswith("!table"):
                paragraphs[i] = table_data[int(paragraphs[i][6:-1])-1]
        # print(paragraphs)

        # div = soup.find('div', class_='texto-dou')
        # for e in div:
        #     if e.name == 'table':
        #         print('TABLE DATA:')
        #         rows = e.find_all('tr')
        #         for row in rows:
        #             cols = row.find_all('td')
        #             cols = [col.text.strip() for col in cols]
        #             print([col for col in cols if col])
        #     elif e.name == 'p':
        #         print('PARAGRAPH:', e.get_text())


        # paragrafos = []
        # paragraphs = douElem.find_all(class_="dou-paragraph")
        # print(paragraphs)
        # for paragraph in paragraphs:
        #     # print(paragraph.text)
        #     if paragraph.text != "":
        #         paragrafos.append(paragraph.text)
        
        try:
            assina = douElem.find(class_="assina").text
        except:
            assina = ""

        try:
            cargo = douElem.find(class_="cargo").text
        except:
            cargo = ""
        
        douClass = {
            "id_dou": _id,
            "versao_certificada": versao_certificada,
            "publicado_dou_data": publicado_dou_data,
            "publicado_dou_data_obj": datetime.strptime(publicado_dou_data, date_format),
            "edicao_dou_data": edicao_dou_data,
            "secao_dou_data": secao_dou_data,
            "orgao_dou_data": orgao_dou_data,
            "orgao_dou_data_list": orgao_dou_data_list,
            "title": title,
            "paragrafos": paragraphs,
            "assina": assina,
            "cargo": cargo,
            "pubName": dou["pubName"]
        }
        
        diarioCollection = self.database["diario"]

        douClass_db = diarioCollection.find_one({"id_dou": _id})
        
        if douClass_db is None:
            response = diarioCollection.insert_one(douClass)
            _id = response.inserted_id
            print("Detalhamento diário registrado no banco! ID: ", _id)
        else:
            _id = douClass_db.pop("_id")
            print("Detalhamento diário já registrado no banco! ID: ", _id)

    def consultarDou(self, dataConsulta, douTipo):
        # try:
            scraper = cfscrape.create_scraper()
            data = dataConsulta
            secao = douTipo

            self.statusScraperCollection = self.database["status_scraper"]

            diariosCollection = self.database["diarios"]

            url = "https://www.in.gov.br/leiturajornal?data="+data+"&secao="+secao
            print(url)
            for i in range(5):
                # try:
                response = scraper.get(url ,verify=False , headers=self.headers, )
                # except:
                #     print(" ### USA PROXIE ### ")
                #     proxy = "http://2da451f28dab5aab6e670c5aa1fe7617da7c01a2:@proxy.zenrows.com:8001"
                #     proxies = {"http": proxy, "https": proxy}
                #     response = scraper.get(url, proxies=proxies, verify=False)
                soup = BeautifulSoup(response.text, 'html.parser')
                if soup.find(id="params") is not None:
                    break
                else:
                    time.sleep(self.timer+0.1)
                    print("Erro ao consultar listagem do diário! Continuando...")

            script = soup.find(id='params').text
            dou_json_raw = json.loads(script)
            dou_json = dou_json_raw["jsonArray"]

            with concurrent.futures.ThreadPoolExecutor() as executor:
                futures = []
                for dou in dou_json:
                    futures.append(executor.submit(self.consultaDetalhamento, dou, scraper, diariosCollection))
                # for future in concurrent.futures.as_completed(futures):
                    #     print(future.result())

            print("Consulta ao DOU finalizada!")
            self.statusScraper("finalizado")
        # except:
        #     self.statusScraper("erro")

    def statusScraper (self, status):
        current_dateTime = datetime.now()

        scraper = {
            "nome": "scraper_Dou",
            "data": current_dateTime,
            "status": status,
        }

        self.statusScraperCollection.insert_one(scraper)


if __name__ == "__main__":
    # data = datetime(2023, 9, 23).strftime("%d-%m-%Y")
    # dou = "do3"
    scrapRun = Base()
    scrapRun.run()