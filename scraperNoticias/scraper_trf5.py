import requests
import connect_local
from datetime import datetime
from bs4 import BeautifulSoup

# Conecta ao banco de dados
client = connect_local.conectarBanco()
database = client["database"]
noticias_collection = database["noticias"]
noticias_conteudo_collection = database["noticias_conteudo"]

def extrair_data_noticia(soup):
    data_element = soup.find('small', class_="ultima-atualizacao")
    if data_element:
        data_texto = data_element.get_text(strip=True)
        data_str = data_texto.replace("Última atualização: ", "").strip()
        try:
            return datetime.strptime(data_str, "%d/%m/%Y às %H:%M:%S")
        except Exception as e:
            print(f"Erro ao converter data: {e}")
    return None

def scrap_noticia(url):
    try:
        response = requests.get(url)
        response.raise_for_status()  
        soup = BeautifulSoup(response.text, 'html.parser')
        data_publicacao = extrair_data_noticia(soup)
        conteudo_div = soup.find('div', class_="resolucao-leitura resolucao-leitura-texto")
        if conteudo_div:
            description = str(conteudo_div)  
        else:
            description = ""

        return description, data_publicacao
    except Exception as e:
        print(f"Erro ao acessar a notícia {url}: {e}")
        return "", None

def scraper_noticias(num_paginas):
    for pagina in range(num_paginas):
        url = f"https://trf5.jus.br/templates/portalImprensa/includes/noticias.php"
        payload = f"limite=0&pagina={pagina*12}&qtdRegistros=0&banner=true&txtTextoPesquisa=&txtDataInicio=&txtDataFim="
        headers = {
            'Accept': '*/*',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'Origin': 'https://trf5.jus.br',
            'Referer': 'https://trf5.jus.br/index.php/noticias'
        }
        try:
            response = requests.post(url, headers=headers, data=payload)
            response.raise_for_status()  
            noticias = response.json()
        except Exception as e:
            print(f"Erro ao acessar a página {pagina + 1}: {e}")
            continue

        # Itera sobre as notícias
        for noticia in noticias.get("listaNoticias", []):
            try:
                idNoticia = noticia.get("id")
                titulo = noticia.get("titulo")
                conteudo = noticia.get("texto", "")
                url_noticia = f"https://trf5.jus.br/index.php/noticias/leitura-de-noticias?/id={idNoticia}"
                description, data_publicacao = scrap_noticia(url_noticia)
                if not data_publicacao:
                    data_str = noticia.get("data")
                    if data_str:
                        try:
                            data_publicacao = datetime.strptime(data_str, "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            print(f"Formato de data inválido para a notícia {idNoticia}: {data_str}")
                            data_publicacao = datetime.utcnow()  
                    else:
                        data_publicacao = datetime.utcnow()  

                anexos = noticia.get("anexos", [])
                legendas = []
                urls_anexo = []
                tipos_anexo = []

                if isinstance(anexos, list):
                    for anexo in anexos:
                        legendas.append(anexo.get("legenda", ""))
                        urls_anexo.append(anexo.get("url", ""))
                        tipos_anexo.append(anexo.get("tipo", ""))
                elif isinstance(anexos, dict):
                    legendas.append(anexos.get("legenda", ""))
                    urls_anexo.append(anexos.get("url", ""))
                    tipos_anexo.append(anexos.get("tipo", ""))
                    
                resumo = ", ".join(filter(None, legendas))  

                news_data = {
                    "url": url_noticia,
                    "title": titulo,
                    "date": data_publicacao,  # Usa a data do post
                    "origem": "trf5",
                }
                content_data = {
                    "url": url_noticia,
                    "title": titulo,
                    "date": data_publicacao,  # Usa a data do post
                    "description": [description],  
                    "images": urls_anexo,  
                    "origem": "trf5",
                    "resumo": resumo,  
                }

                # Insere ou atualiza a notícia na coleção `noticias`
                result = noticias_collection.update_one(
                    {"url": news_data["url"]},
                    {"$set": news_data},
                    upsert=True
                )

                # Obtém o ID da notícia
                if result.upserted_id:
                    news_id = result.upserted_id
                else:
                    existing_doc = noticias_collection.find_one({"url": news_data["url"]})
                    news_id = existing_doc["_id"]

                # Adiciona o ID ao conteúdo da notícia
                content_data["id"] = news_id
                noticias_conteudo_collection.update_one(
                    {"url": content_data["url"]},
                    {"$set": content_data},
                    upsert=True
                )
                print(f"Notícia adicionada/atualizada: {titulo}")
            except Exception as e:
                print(f"Erro ao processar notícia {idNoticia}: {e}")

if __name__ == "__main__":
    scraper_noticias(1)