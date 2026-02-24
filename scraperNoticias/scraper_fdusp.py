import requests 
from bs4 import BeautifulSoup
import connect_local
import logging
import random
import re
import concurrent.futures as futures
from pymongo import ReplaceOne, ReturnDocument, UpdateOne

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
        self.scraperNoticias()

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
    
    def request(self, url):
        try:
            response = requests.get(url, headers=self.get_random_headers(), timeout=5000)            
            response.raise_for_status()
            return BeautifulSoup(response.text, 'html.parser')
        except requests.exceptions.RequestException as e:
            retries = 3
            for i in range(retries):
                try:
                    response = requests.get(url, headers=self.get_random_headers(), timeout=5000)            
                    response.raise_for_status()
                    return BeautifulSoup(response.text, 'html.parser')
                except requests.exceptions.RequestException as e:
                    logging.error(f"Erro ao tentar acessar a página {url}: {e}")

    def scrapContentNoticia(self, conteudo_url, content_title, news_id):
        soup = self.request(conteudo_url)
        noticia_texto = soup.find('div', class_="noticia_texto")
        imageThumb = noticia_texto.find_all('img')
        for div in noticia_texto.find_all('div', class_=["noticia_caixa_share", "noticia_share_bt", "espaco20"]):
            div.decompose()
        content = str(noticia_texto)
        content_data = {
                'url': conteudo_url,
                'description': [content],
                'images': [],
                'title': content_title,
                'origem': 'fdusp'
            }
        if len(imageThumb) > 3:
            image_data = {
                "imageMedium": imageThumb[3].get('src')
            }
            content_data["images"].append(image_data)

        self.noticias_conteudo.find_one_and_update( 
            {"id": news_id},
            {"$set": content_data},
            upsert=True,
            return_document=ReturnDocument.AFTER
        )
    
    def scraperNoticias(self):
        url = "https://direito.usp.br/noticias"
        soup = self.request(url)
        noticias = soup.find_all('div', class_="noticia_caixa")[-1].find_all('a')
        news_list = []
        for noticia in noticias:
            link = noticia.get('href')
            imageThumb = noticia.find('div', class_="noticias_foto").get('style','')
            match = re.search(r'background:\s*url\((.*?)\);', imageThumb)
            if match:
                image_url = match.group(1)
                if image_url == "imagens/sem-foto.png":
                    image_url = ''
            tag = noticia.find('div', class_="noticias_noticia_caixa").text.strip()
            titulo = noticia.find('div', class_="noticia_noticia_texto").text.strip()
            news_data = {
                'title': titulo,
                'tag': tag,
                'origem': 'fdusp'
            }
            news_data["images"] = []
            if image_url:
                image_data = {
                    "imageMedium": image_url
                }
                news_data["images"].append(image_data)
            update_news = self.noticias.find_one_and_update(
                        {"url": "https://direito.usp.br/" + link},
                        {"$set": news_data}, 
                        upsert=True, 
                        return_document=ReturnDocument.AFTER
                    )
            
            news_data["id"] = update_news["_id"]
            news_data["url"] = "https://direito.usp.br/" + link
            news_list.append(news_data)
            # self.scrapContentNoticia(news_data['url'], news_data['title'], news_data["id"])
        with futures.ThreadPoolExecutor() as executor:
            [executor.submit(self.scrapContentNoticia, news_data['url'], news_data['title'], news_data["id"]) for news_data in news_list]
       
scrapRun = Base()
scrapRun.run()    