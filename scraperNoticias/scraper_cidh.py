import requests 
from bs4 import BeautifulSoup
# import connect_local
from . import connect_local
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
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3'
        }
        count = self.noticias.count_documents({'origem': 'cidh'})
        print(count)
        if count == 0:
            print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(getAllData=True)
        else:
            self.scraperNoticias(getAllData=False)

    def scrapNoticia(self, conteudoNoticia):
        time.sleep(5)
        response = requests.get(conteudoNoticia['url'], headers=self.header)
        soup = BeautifulSoup(response.text, 'html.parser')
        conteudo = soup.find('div', id="rightmaincomunicados")
        conteudoNoticia['description'] = [str(conteudo)]

    def scraperNoticias(self, getAllData):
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
            "dezembro": "12",
            "zembro": "12"
        }

        today = date.today()
        anoAtual = today.year
        mesAtual = today.month

        while True:

            if getAllData:
                url = f"https://www.oas.org/pt/cidh/prensa/comunicados.asp?Year={anoAtual}"
            else:
                url = f"https://www.oas.org/pt/cidh/prensa/comunicados.asp?Year={anoAtual}&MO={mesAtual}"

            time.sleep(5)
            response = requests.request("GET", url, headers=self.header)

            soup = BeautifulSoup(response.text, 'html.parser')

            noticias = soup.find('div', id="comunicados").find_all('li')
            # comunicados_div = soup.find('div', id="comunicados")
            # if comunicados_div:
            #     noticias = comunicados_div.find_all('li')
            # else:
            #     print("Elemento 'div' com id='comunicados' não encontrado.") 

            # if not noticias:
            #     print("Nenhuma notícia encontrada")
            #     break  # Sai do loop se não houver notícias

            for noticia in noticias:
                titulo_elemento = noticia.find('a')
                subtitulo_elemento = noticia.find('span')

                if titulo_elemento:
                    titulo = titulo_elemento.text.strip()
                else:
                    titulo = "Título não encontrado"  # Ou algum outro valor padrão

                if subtitulo_elemento:
                    subtitulo = subtitulo_elemento.text.strip()
                else:
                    subtitulo = "Subtítulo não encontrado"  # Ou algum outro valor padrão

                link = titulo_elemento.get('href') if titulo_elemento else None

                ## data = subtitulo.split(",")[-1].split("de")
                # data = subtitulo.split(",")[-1].strip().split(" ")
                # data = [i for i in data if i != 'de']
                # print(data)

                # data = f"{data[0].strip().zfill(2)}/{meses[data[1].strip()]}/{data[2].strip()}"

                # date_obj = datetime.strptime(data['date_str'], "%Y-%m-%dT%H:%M:%S")

                data = subtitulo.split(",")[-1].strip().split(" ")
                data = [i for i in data if i != 'de']
                print(data)

                data = f"{data[0].strip().zfill(2)}/{meses[data[1].strip()]}/{data[2].strip()}"

                # Corrigindo a linha com erro
                date_obj = datetime.strptime(data, "%d/%m/%Y") 

                news_data = {
                    "url": "https://www.oas.org/" + link,
                    "title": titulo,
                    "date": date_obj,
                    "origem": "cidh",
                }

                content_data = {
                    "url": "https://www.oas.org/" + link,
                    "title": titulo,
                    "resumo": subtitulo,
                    "date": date_obj,
                    "origem": "cidh",
                }

                self.scrapNoticia(content_data)
                # Inserindo news_data e obtendo o ID gerado
                result = self.noticias.update_one({"title": news_data["title"]}, 
                                                {"$set": news_data}, upsert=True)

                # Verificando se a inserção foi um upsert (novo documento)
                if result.upserted_id:
                    # Adicionando o ID ao content_data
                    content_data["id"] = result.upserted_id

                # Inserindo content_data com o ID da news_data
                self.noticias_conteudo.update_one({"title": content_data["title"]}, 
                                                {"$set": content_data}, upsert=True)
                print("Notícia adicionada/atualizada")

            if not getAllData:
                break
            if anoAtual == 2022:
                break
            else:
                anoAtual -= 1

scrapRun = Base()
scrapRun.run()    