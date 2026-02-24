import requests
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime

client = connect_local.conectarBanco()
database = client["database"]
noticias_collection = database["noticias"]
noticias_conteudo_collection = database["noticias_conteudo"]

def scrapNoticia(url):
    response = requests.get(url)
    soup = BeautifulSoup(response.text, 'html.parser')
    conteudo = soup.find('div', class_="entry-content")
    imgThumb = soup.find('div', class_="entry-thumbnail").find('img').get('src')
    return str(conteudo), imgThumb

def scraperNoticias(max_pages=1):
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
        "dezembro": "12"
    }

    url_base = "https://www.tjes.jus.br/category/ultimasnoticias/"
    proxima_pagina = url_base

    page_count = 0
    while proxima_pagina and page_count < max_pages:
        print(f"Processando página: {proxima_pagina}")
        response = requests.get(proxima_pagina)

        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            noticias = soup.find('div', class_="page-category").find_all('article', class_="col-sm-3")

            for noticia in noticias:
                try:
                    data = noticia.find('div', class_="post-date text-uppercase").text.strip()
                    link = noticia.find('a', class_="article-titulo").get('href')
                    titulo = noticia.find('a', class_="article-titulo").text.strip()
                    subtitulo = noticia.find('div', class_="intro-text").text.strip()

                    dia, mes_str, ano = data.split(" de ")
                    mes = meses[mes_str.lower()]
                    data_str = f"{dia.zfill(2)}/{mes}/{ano}"
                    data_dt = datetime.strptime(data_str, "%d/%m/%Y")

                    news_data = {
                        "url": link,
                        "date": data_dt,
                        "origem": "tjes",
                        "title": titulo
                    }

                    result = noticias_collection.update_one(
                        {"url": news_data["url"]},
                        {"$set": news_data},
                        upsert=True
                    )

                    if result.upserted_id:
                        news_id = result.upserted_id
                    else:
                        existing_doc = noticias_collection.find_one({"url": news_data["url"]})
                        news_id = existing_doc["_id"]

                    description, imgThumb = scrapNoticia(link)

                    content_data = {
                        "url": link,
                        "date": data_dt,
                        "description": [description],
                        "id": news_id,
                        "images": [imgThumb],
                        "origem": "tjes",
                        "resumo": subtitulo,
                        "title": titulo
                    }

                    noticias_conteudo_collection.update_one(
                        {"url": content_data["url"]},
                        {"$set": content_data},
                        upsert=True
                    )

                    print(f"Notícia adicionada/atualizada: {titulo}")
                except Exception as e:
                    print(f"Erro ao processar notícia: {e}")

            paginacao = soup.find('ul', class_="pagination")
            if paginacao:
                link_proxima_pagina = paginacao.find('a', class_="next page-numbers")
                if link_proxima_pagina:
                    proxima_pagina = link_proxima_pagina['href']
                else:
                    proxima_pagina = None
            else:
                print("Paginação não encontrada. Encerrando...")
                break
            page_count += 1
        else:
            print(f"Erro ao acessar a página: {response.status_code}")
            break

if __name__ == "__main__":
    scraperNoticias(1)