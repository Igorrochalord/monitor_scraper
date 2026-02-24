import requests
from bs4 import BeautifulSoup
import connect_local
from datetime import datetime
import xmltodict
import json

# Conecta ao banco de dados
client = connect_local.conectarBanco()
database = client["database"]
noticias_collection = database["noticias"]
noticias_conteudo_collection = database["noticias_conteudo"]

def parse_date(data_hora_str):
    try:
        return datetime.strptime(data_hora_str.strip(), "%d/%m/%Y %H:%M")  # Remove espaços em branco
    except Exception as e:
        raise ValueError(f"Formato de data inválido: {data_hora_str}")

def extrair_data_noticia(url_noticia):
    response = requests.get(url_noticia)
    if response.status_code == 200:
        soup = BeautifulSoup(response.content, 'html.parser')
        data_element = soup.find('div', class_='col-12', id='pstj_elContCampoDataConteudo')
        if data_element:
            data_hora_str = data_element.get_text(strip=True).split()[0] + " " + data_element.get_text(strip=True).split()[1]
            return parse_date(data_hora_str)  # Converte para datetime
        else:
            raise ValueError(f"Elemento de data não encontrado na página: {url_noticia}")
    else:
        raise ValueError(f"Erro ao acessar a página da notícia: {url_noticia}")

def scraper_noticias():
    url = 'https://res.stj.jus.br/hrestp-c-portalp/RSS.xml'
    response = requests.get(url)

    if response.status_code == 200:
        xml_dict = xmltodict.parse(response.content)
        json_noticias = json.dumps(xml_dict, indent=4)
        json_noticias = json.loads(json_noticias)

        for noticia in json_noticias['rss']['channel']['item']:
            try:
                link = noticia['link']
                titulo = noticia['title']
                descricao = noticia['description']
                conteudo_html = noticia['content:encoded']
                dt_hora = extrair_data_noticia(link)
                news_data = {
                    "url": link,
                    "title": titulo,
                    "date": dt_hora,  
                    "origem": "stj",
                }
                content_data = {
                    "url": link,
                    "title": titulo,
                    "date": dt_hora, 
                    "description": [conteudo_html],  
                    "images": [],
                    "origem": "stj",
                    "resumo": descricao, 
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
                content_data["id"] = news_id
                noticias_conteudo_collection.update_one(
                    {"url": content_data["url"]},
                    {"$set": content_data},
                    upsert=True
                )
                print(f"Notícia adicionada/atualizada: {titulo}")
            except Exception as e:
                print(f"Erro ao processar notícia: {e}")
    else:
        print(f"Erro ao acessar o feed RSS: {response.status_code}")

if __name__ == "__main__":
    scraper_noticias()