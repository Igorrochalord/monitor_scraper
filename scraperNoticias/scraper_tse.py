from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from pymongo import ReturnDocument
from connect_local import *
import time
import requests
import urllib
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

def get_random_user_agent():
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

def process_noticia(noticia, noticias_collection, noticias_conteudo_collection, headers):
    """
    Processa uma notícia individual: faz o parse da página, extrai informações adicionais
    e insere/atualiza os registros no MongoDB.
    """
    noticia_obj = {
        'url': noticia['url'],
        'title': noticia['title'],
        'resumo': noticia['description'],
        'date': datetime.fromisoformat(noticia['date_effective']),
        'images': [noticia.get('media', {}).get('streaming', '')],
        'origem': 'tse'
    }
    
    noticia_conteudo_obj = noticia_obj.copy()
    
    try:
        response_conteudo = requests.get(noticia_obj['url'], headers=headers)
        soup = BeautifulSoup(response_conteudo.text, 'html.parser')

        imagem_noticia = soup.find(id='imagem-principal-texto')
        noticia_conteudo_obj['images'] = [str(imagem_noticia.find('img'))] if imagem_noticia else ""
        noticia_conteudo_obj['description'] = [str(soup.find(class_='texto-noticias-internas'))]

        response_db = noticias_collection.find_one_and_update(
            {'url': noticia_obj['url']},
            {'$set': noticia_obj},
            upsert=True,
            return_document=ReturnDocument.AFTER
        )
        noticia_conteudo_obj['id'] = response_db['_id']

        noticias_conteudo_collection.update_one(
            {'url': noticia_conteudo_obj['url']},
            {'$set': noticia_conteudo_obj},
            upsert=True
        )
        print(f"A notícia {noticia_obj['title']} foi inserida no banco")
    except Exception as e:
        print(f"Erro ao processar a notícia {noticia_obj['title']}: {e}")

def puxa_dados(max_pages=1):
    client = conectarBanco()
    database = client["database"]
    noticias_collection = database["noticias"]
    noticias_conteudo_collection = database["noticias_conteudo"]
    hoje = datetime.today()
    hoje_str = hoje.strftime('%Y-%m-%d')

    processed_pages = 0
    with ThreadPoolExecutor(max_workers=10) as executor:
        while True:
            url_base = "https://www.tse.jus.br/comunicacao/noticias/@listnews"
            params = {
                "url": "https://www.tse.jus.br/comunicacao/noticias",
                "path": "/portalje/tse/comunicacao/noticias",
                "dt_end": hoje_str,
                "dt_start": '2024-11-02',
                "remove_listing": "false"
            }
            url_codificada = urllib.parse.urlencode(params)
            url = f"{url_base}?{url_codificada}"

            headers = {
                "user-agent": get_random_user_agent(),
                "accept": "application/json"
            }

            response = requests.get(url, headers=headers)

            if response.status_code == 200:
                data = response.json()

                if not data or params["dt_end"] == '2024-11-01' or response.status_code == 204:
                    print(f"Nenhuma notícia encontrada em {hoje_str}. Encerrando busca.")
                    break

                futures = []
                for noticia in data:
                    future = executor.submit(process_noticia, noticia, noticias_collection, noticias_conteudo_collection, headers)
                    futures.append(future)

                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception as exc:
                        print(f"Erro no processamento: {exc}")

                print(hoje_str)
                print("-" * 20)
                processed_pages += 1
                if processed_pages >= max_pages:
                    break

                hoje -= timedelta(days=1)
                hoje_str = hoje.strftime('%Y-%m-%d')
                time.sleep(1)

            else:
                print(f"Erro ao acessar a URL: {url}. Status code: {response.status_code}")
                break

if __name__ == "__main__":
    puxa_dados(1)
