import random
import concurrent.futures
import requests 
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime
import time
import logging
from pymongo import ReturnDocument, UpdateOne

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
        self.executar_paginas_simultaneamente(10)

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
            'User-Agent': self.get_random_user_agent(),
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,application/json,image/webp,*/*;q=0.8',
            'Referer': 'https://www.google.com/'
        }
    
    def request(self, url):
        retries = 5
        for i in range(retries):
            try:
                response = requests.get(url, headers=self.get_random_headers(), timeout=5000)            
                response.raise_for_status()
                return BeautifulSoup(response.text, 'html.parser')
            except requests.exceptions.RequestException as e:
                logging.error(f"Erro ao tentar acessar a página {url}: {e}")
                wait_time = (2 ** i) + random.random()
                time.sleep(wait_time)
        return None

    def scraperContentNoticia(self, conteudoNoticia):
        response = self.request(conteudoNoticia['url'])
        if response is None:
            return None
        subtitulo = response.find('div', class_='documentDescription')
        imagemThumbnail = response.find('div', id='viewlet-above-content-body').find_all('img')
        imagemThumbnail = [img['src'] for img in imagemThumbnail]
        conteudo = response.find('div', id="content-core")
        conteudoNoticia['subtitle'] = subtitulo.text if subtitulo else ''
        conteudoNoticia['image'] = imagemThumbnail if imagemThumbnail else ''
        conteudoNoticia['description'] = [str(conteudo)]
        return UpdateOne({"_id": conteudoNoticia['id']}, {"$set": conteudoNoticia}, upsert=True)

    def executar_paginas_simultaneamente(self, total_paginas, pagina_inicial=60, incremento=60):
        paginas = [pagina_inicial + incremento * i for i in range(total_paginas)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(self.processar_pagina, pagina) for pagina in paginas]
            for future in concurrent.futures.as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logging.error(f"Erro ao processar página: {e}")

    def processar_pagina(self, numero_pagina):
        url = f"https://www.gov.br/pf/pt-br/assuntos/noticias/ultimas-noticias?b_start:int={numero_pagina}"
        response = self.request(url)
        if response is None:
            return
        noticias = response.find_all("article", class_='tileItem visualIEFloatFix tile-collective-nitf-content')
        with concurrent.futures.ThreadPoolExecutor(max_workers=15) as executor:   
            futures = [executor.submit(self.processar_noticia, item) for item in noticias]
            bulk_operations_news_conteudo = []
            for future in concurrent.futures.as_completed(futures):
                try:
                    result = future.result()
                    if result:
                        bulk_operations_news_conteudo.append(result)
                except Exception as e:
                    logging.error(f"Erro ao processar notícia: {e}")
        tamanho_bulk = 30

        if bulk_operations_news_conteudo:
            for i in range(0, len(bulk_operations_news_conteudo), tamanho_bulk):
                bloco_conteudo = bulk_operations_news_conteudo[i:i+tamanho_bulk]
                print("Salva o bloco de conteúdo", len(bloco_conteudo))
                self.noticias_conteudo.bulk_write(bloco_conteudo)

    def processar_noticia(self, item):
        try:
            link = item.find('a', class_='summary url').get('href')
            subscription = item.find('span', class_='description').text if item.find('span', 'description') else 'Descrição não encontrada'
            data_obj = datetime.strptime(str(item.find('span', class_='summary-view-icon').text.strip()), "%d/%m/%Y")
            tags = item.find('span', class_='subtitle').text if item.find('span', 'subtitle') else 'Resumo não encontrado'
            title = item.find('h2', class_='tileHeadline').text.strip() if item.find('h2', 'tileHeadline') else ''
            image = None
            image_tag = item.find('div', class_='tileImage')
            if image_tag:
                image_anchor = image_tag.find('a')
                if image_anchor:
                    image = image_anchor.find('img')['src']

            news_data = {
                "title": title,
                "resumo": subscription,
                "date": data_obj,
                "url": link,
                "origem": 'pf',
                "tags": tags,
                "image": [image]
            }

            content_data = {
                'url': link,
                'title': title,
                'date': data_obj,
                'origem': 'pf'
            }

            update_news = self.noticias.find_one_and_update(
                {"url": news_data["url"]},
                {"$set": news_data},
                upsert=True,
                return_document=ReturnDocument.AFTER
            )
            content_data['id'] = update_news['_id']

            return self.scraperContentNoticia(content_data)
        except Exception as e:
            logging.error(f"Erro ao processar notícia: {e}")
            return None
        
scrapRun = Base()
scrapRun.run()