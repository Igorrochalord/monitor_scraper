import requests
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime
import time

client = connect_local.conectarBanco()
database = client["database"]
noticias_collection = database["noticias"]
noticias_conteudo_collection = database["noticias_conteudo"]

def scrap_noticia(url):
    response = requests.get(url)
    soup = BeautifulSoup(response.text, 'html.parser')
    
    # Extrai a imagem principal
    imagem_principal = soup.find('img', id="imgPrincipal")
    images = [imagem_principal['src']] if imagem_principal and 'src' in imagem_principal.attrs else []
    conteudo = soup.find('div', id="divTextoNoticia")
    description = [str(conteudo)] if conteudo else []
    
    return {
        "images": images,
        "description": description
    }
def scraper_noticias(num_paginas):
    for pagina in range(num_paginas):
        url = f"https://www.trf4.jus.br/trf4/controlador.php?acao=noticia_listar&tipo=I&pg_navegacao={pagina + 1}"
        print(f"Acessando página {pagina + 1}: {url}")
        response = requests.get(url)
        soup = BeautifulSoup(response.text, 'html.parser')

        noticias = soup.find('ul', id="ulListaNoticias")
        if not noticias:
            print(f"Nenhuma notícia encontrada na página {pagina + 1}.")
            continue

        noticias = noticias.find_all('li')
        for noticia in noticias:
            try:
                titulo = noticia.find('div', class_="DadosNoticia").find('div', class_="TituloNoticia").text.strip()
                data = noticia.find('div', class_="DadosNoticia").find('div', class_="DataNoticia").text.strip().split("-")[0]
                hora = noticia.find('div', class_="DadosNoticia").find('div', class_="DataNoticia").text.strip().split("-")[1]
                tagNoticia = noticia.find('div', class_="DadosNoticia").find('span', class_="CartolaNoticia").text.strip()
                orgaoNoticia = noticia.find('div', class_="DadosNoticia").find('span', class_="OrgaoNoticia").text.strip()
                link = "https://www.trf4.jus.br/trf4/" + noticia.find('a').get('href')
                data_obj = datetime.strptime(f"{data} {hora}", "%d/%m/%Y %H:%M")
                if "TRF4" not in titulo and "TRF4" not in orgaoNoticia:
                    continue
                news_data = {
                    "url": link,
                    "title": titulo, 
                    "date": data_obj,
                    "origem": "trf4",
                }
                content_data = {
                    "url": link,
                    "title": titulo,
                    "date": datetime.utcnow(),
                    "description": [],
                    "images": [],
                    "origem": "trf4",
                    "resumo": tagNoticia,
                }
                conteudo_detalhado = scrap_noticia(link)
                content_data.update(conteudo_detalhado)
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

                content_data["id"] = news_id
                noticias_conteudo_collection.update_one(
                    {"url": content_data["url"]},
                    {"$set": content_data},
                    upsert=True
                )
                print(f"Notícia adicionada/atualizada: {titulo}")
            except Exception as e:
                print(f"Erro ao processar notícia na página {pagina + 1}: {e}")
        time.sleep(2) 
if __name__ == "__main__":
    scraper_noticias(1)