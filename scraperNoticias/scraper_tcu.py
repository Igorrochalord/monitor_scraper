import requests
import connect_local
from datetime import datetime
import concurrent.futures
import random

class Base():
    
    def __init__(self, *args, **kwargs):        
        self.client = self.conectarBanco()
    
    def conectarBanco(self):
        return connect_local.conectarBanco()

    def get_random_user_agent(self):
        chrome_versions = [f"{major}.{minor}.0.0" for major in range(100, 125) for minor in range(0, 5)]
        firefox_versions = [f"{major}.0" for major in range(90, 120)]
        safari_versions = [f"{major}.{minor}" for major in range(14, 17) for minor in range(0, 6)]
        edge_versions = [f"{major}.{minor}.{patch}.{build}" for major in range(100, 125) for minor in range(0, 5) for patch in range(1000, 1100) for build in range(50, 70)]

        platforms = {
            "Windows": [
                "Windows NT 10.0; Win64; x64",
                "Windows NT 10.0; Win64",
                "Windows NT 10.0"
            ],
            "Mac": [
                "Macintosh; Intel Mac OS X 10_15_7",
                "Macintosh; Intel Mac OS X 11_6_5",
                "Macintosh; Intel Mac OS X 12_4",
                "Macintosh; Intel Mac OS X 13_3"
            ],
            "Linux": [
                "X11; Linux x86_64",
                "X11; Ubuntu; Linux x86_64",
                "X11; Fedora; Linux x86_64"
            ],
            "Android": [
                "Linux; Android 13; SM-G998B",
                "Linux; Android 12; Pixel 6 Pro",
                "Linux; Android 11; OnePlus 8T",
                "Linux; Android 10; Mi 10"
            ],
            "iPhone": [
                "iPhone; CPU iPhone OS 16_6_1 like Mac OS X",
                "iPhone; CPU iPhone OS 15_4_1 like Mac OS X"
            ]
        }

        browser_choice = random.choice(["Chrome", "Firefox", "Safari", "Edge", "Mobile"])
        
        if browser_choice == "Chrome":
            platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
            version = random.choice(chrome_versions)
            return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Safari/537.36"

        elif browser_choice == "Firefox":
            platform = random.choice(platforms["Windows"] + platforms["Mac"] + platforms["Linux"])
            version = random.choice(firefox_versions)
            return f"Mozilla/5.0 ({platform}; rv:{version}) Gecko/20100101 Firefox/{version}"

        elif browser_choice == "Safari":
            platform = random.choice(platforms["Mac"])
            version = random.choice(safari_versions)
            return f"Mozilla/5.0 ({platform}) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/{version} Safari/605.1.15"

        elif browser_choice == "Edge":
            platform = random.choice(platforms["Windows"])
            version = random.choice(edge_versions)
            return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version.split('.')[0]}.0.0.0 Safari/537.36 Edg/{version}"

        elif browser_choice == "Mobile":
            platform = random.choice(platforms["Android"] + platforms["iPhone"])
            version = random.choice(chrome_versions)
            return f"Mozilla/5.0 ({platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Mobile Safari/537.36"

    def get_random_headers(self):
        return {
            # 'User-Agent': random.choice(USER_AGENTS),
            'User-Agent': self.get_random_user_agent(),
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,application/json,image/webp,*/*;q=0.8',
            'Referer': 'https://www.google.com/'
        }
        
    def run(self):

        client = self.client
        self.timer = 0.6
        database = client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"] 
        count = self.noticias.count_documents({'origem': 'tcu'})
        if count == 0:
            # print("Primeira execução, raspando todas as notícias")
            self.scraperNoticias(20)
        else:
            self.scraperNoticias(5)

    def scraperNoticias(self, num_paginas):
        num_paginas = min(num_paginas, 1)
        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
            executor.map(self.processar_pagina, range(num_paginas))

    def processar_pagina(self, pagina):
        url = f"https://pesquisa.apps.tcu.gov.br/rest/publico/base/noticia/documentosResumidos?termo=*&ordenacao=DTRELEVANCIA%20desc&quantidade=50&inicio={pagina*50}"
        print(url)
        response = requests.request("GET", url, headers=self.get_random_headers(), timeout=5000).json()

        for noticia in response['documentos']:

            data = f"{noticia['DATAPUBLICACAO'][6:9]}/{noticia['DATAPUBLICACAO'][4:6]}/{noticia['DATAPUBLICACAO'][0:4]}"
            print(data)

            date_obj = datetime.strptime(data, "%d/%m/%Y")

            news_data = {
                'title': noticia['NOME'],
                'url': noticia['LINK'],
                'date': date_obj,
                'origem': 'tcu'
            }
            content_data = {
                'title': noticia['NOME'],
                'url': noticia['LINK'],
                'date': date_obj,
                'resumo': noticia['RESUMO'],
                'images': [],
                'description': [noticia['TEXTO']],
                'origem': 'tcu'
            }

            if noticia['IMAGEM']:
                image_data = {
                        "imageName": "",
                        "imageThumbnail": "",
                        "imageMedium": "",
                        "imagePost": noticia['IMAGEM']
                    }
                content_data["images"].append(image_data)                
            else:
                content_data["images"] = []

            result = self.noticias.update_one({"url": news_data["url"]}, 
                        {"$set": news_data}, upsert=True)

            if result.upserted_id is not None:
                news_id = result.upserted_id
            else:
                document = self.noticias.find_one({"url": news_data["url"]})
                news_id = document["_id"]

            content_data["id"] = news_id
            self.noticias_conteudo.update_one({"url": content_data["url"]}, 
                        {"$set": content_data}, upsert=True)

scrapRun = Base()
scrapRun.run()