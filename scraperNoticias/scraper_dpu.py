from datetime import datetime
import requests 
import connect_local
import logging
from pymongo import ReplaceOne, ReturnDocument, UpdateOne
import concurrent.futures
import threading
import random
import bs4
import re

class Base():
    
    def __init__(self, *args, **kwargs):        
        self.client = self.conectarBanco()
        self.stop_scraping = threading.Event()  # Event to signal stopping
    
    def conectarBanco(self):
        try:
            client = connect_local.conectarBanco()
            return client
        except Exception as e:
            print(f"Erro ao conectar ao banco: {e}")
            return None
        
    def run(self):        
        self.timer = 0.6
        database = self.client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]
        self.run_scraper()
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
    
    def request(self, url, is_json=True):
        try:
            response = requests.get(url, headers=self.get_random_headers(), timeout=5000)         
            response.raise_for_status()
            if is_json:
                return response.json()
            return response
        except requests.exceptions.RequestException as e:
            retries = 3
            for i in range(retries):
                try:
                    response = requests.get(url, headers=self.get_random_headers(), timeout=5000)            
                    response.raise_for_status()
                    if is_json:
                        return response.json()
                    return response
                except requests.exceptions.RequestException as e:
                    logging.error(f"Erro ao tentar acessar a página {url}: {e}")
        
    def scraperNoticias(self, page):
        if self.stop_scraping.is_set():
            return []
        
        url = f"https://direitoshumanos.dpu.def.br/wp-json/wp/v2/posts?page={page}"
        response = self.request(url)
        if response is None:
            return []
        
        news_list = []

        for noticia in response:
            date_str = noticia["date"]
            date_obj = datetime.strptime(date_str, "%Y-%m-%dT%H:%M:%S")
            
            if date_obj.year <= 2023:
                self.stop_scraping.set()  # Signal to stop scraping
                return news_list
            
            news_data = {
                "id": noticia["id"],
                "title": noticia["title"]["rendered"],
                "resumo": noticia["excerpt"]["rendered"],
                "description": noticia["content"]["rendered"],
                "date": date_obj,  # "2023-01-01T21:36:00"
                "url": noticia["link"],
                # "video": "",
                "origem": "dpu"
            }
            
            # news_data["images"] = []
            # if noticia["custom_featured_images"]:
            #     image = noticia["custom_featured_images"]
            #     image_data = {
            #         "imageThumbnail": image["thumbnail"].get("src", ""),
            #         "imageMedium": image["medium"].get("src", ""),
            #         "imagePost": image["medium_large"].get("src", "")
            #     }
            #     news_data["images"].append(image_data)
            # else:
            #     content_response = self.request(noticia["link"], is_json=False)
            #     content_soup = bs4.BeautifulSoup(content_response.text, 'html.parser')
            #     video_iframe = content_soup.find('iframe')
            #     if video_iframe:
            #         video_id = video_iframe.get('src').split('/')[-1]
            #         if video_id:
            #             news_data['video'] = f'https://www.youtube.com/watch?v={video_id}'
            news_list.append(news_data)

        return news_list

    def run_scraper(self):
        max_pages = 1
        bulk_operations_news_conteudo = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=25) as executor:
            futures = [executor.submit(self.scraperNoticias, page) for page in range(1, max_pages + 1)]
            for future in concurrent.futures.as_completed(futures):
                news_list = future.result()
                for news_data in news_list:
                    news = { 
                        "id": news_data["id"],
                        "title": news_data["title"],
                        "resumo": news_data["resumo"],
                        "date": news_data["date"],  # "2023-01-01T21:36:00"
                        "url": news_data["url"],
                        "origem": news_data["origem"],
                    }
                    update_news = self.noticias.find_one_and_update(
                        {"id": news["id"]},
                        {"$set": news}, 
                        upsert=True, 
                        return_document=ReturnDocument.AFTER  # Retorna o documento atualizado
                    )

                    description_soup = bs4.BeautifulSoup(news_data["description"], 'html.parser')
                    content = ''.join(str(tag) for tag in description_soup.find_all('p'))

                    if content == '':
                        infografico_iframe = description_soup.find("iframe")
                        news_data_conteudo = {
                            "id": update_news["_id"],
                            "title": news_data["title"],
                            "resumo": news_data["resumo"],
                            "infografico_iframe": str(infografico_iframe) if infografico_iframe else "",
                            "date": news_data["date"],  # "2023-01-01T21:36:00"
                            "url": news_data["url"],
                            "origem": news_data["origem"],
                        }
                    else:
                        content = re.sub(r'<p style="font-weight: 400; text-align: right;">\d{2}/\d{2}/\d{4}</p>', '', content)
                        content = re.sub(r'<p style="font-weight: 400;">Leia: <a href=.*?</a></p>', '', content)

                        for a_tag in description_soup.find_all('a', href=True):
                            a_tag.decompose()

                        for p_tag in description_soup.find_all('p'):
                            if p_tag.find('em') and p_tag.find('a', href=True):
                                p_tag.decompose()
                            elif p_tag.find('img'):
                                p_tag.decompose()

                        news_data_conteudo = {
                            "id": update_news["_id"],
                            "title": news_data["title"],
                            "resumo": news_data["resumo"],
                            "description": [content],
                            "date": news_data["date"],  # "2023-01-01T21:36:00"
                            "url": news_data["url"],
                            "origem": news_data["origem"],
                        }

                    bulk_operations_news_conteudo.append(
                        ReplaceOne(
                            {"id": news_data_conteudo['id']},
                            news_data_conteudo,
                            upsert=True
                        )
                    )
        
        tamanho_bulk = 1000
        
        for i in range(0, len(bulk_operations_news_conteudo), tamanho_bulk):
            bloco_conteudo = bulk_operations_news_conteudo[i:i+tamanho_bulk]
            self.noticias_conteudo.bulk_write(bloco_conteudo)
        
# Example usage:
base = Base()
base.run()