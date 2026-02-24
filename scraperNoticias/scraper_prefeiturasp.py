import requests
from bs4 import BeautifulSoup
from datetime import datetime
from bson import ObjectId
import connect_local
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import time
import random
import re
import json

class ScraperPrefeituraSP:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER PREFEITURA SP -----")

        self.BASE_URL = "https://prefeitura.sp.gov.br"
        self.API_LISTING_URL = f"{self.BASE_URL}/o/headless-delivery/v1.0/content-structures/79914/structured-contents"
        self.API_PAGE_SIZE = 10
        self.ORIGEM = "prefeitura_sp"
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "application/json"
        }
        self.MAX_PAGINAS_PARA_RASPAR = 50
        self.MAX_WORKERS_PAGINAS = 5
        self.SEMAFORO_GLOBAL = threading.Semaphore(20)

        self._connect_to_database()

        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Não foi possível conectar ao banco de dados. Saindo.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            print("Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _request_with_retry(self, url, tentativas=3, timeout=20):
        for i in range(tentativas):
            try:
                with self.SEMAFORO_GLOBAL:
                    resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if resp.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    return resp
                else:
                    print(f"[WARN] URL: {url} retornou status {resp.status_code}. Tentativa {i+1}/{tentativas}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na tentativa {i+1} para {url}: {e}")
            time.sleep(2 + i * 2)
        return None

    def _get_content_field_value(self, content_fields, name):
        for field in content_fields:
            if field.get('name') == name:
                field_value = field.get('contentFieldValue')
                return field_value.get('data') if isinstance(field_value, dict) else field_value
        return None

    def _get_content_field_image_url(self, content_fields, name):
        for field in content_fields:
            if field.get('name') == name:
                image_info = field.get('contentFieldValue', {}).get('image')
                if image_info:
                    return image_info.get('contentUrl')
        return None

    def _process_news_item(self, item_json):
        try:
            titulo = item_json.get('title', 'Sem título')
            friendly_url_path = item_json.get('friendlyUrlPath')
            if friendly_url_path:
                link = f"{self.BASE_URL}/{friendly_url_path}"
            else:
                print(f"[WARN] Notícia '{titulo}' sem friendlyUrlPath, pulando item.")
                return False

            data_publicacao_str = item_json.get('datePublished')
            data = datetime.fromisoformat(data_publicacao_str.replace('Z', '+00:00')) if data_publicacao_str else datetime.utcnow()
            
            existing_noticia = self.noticias_collection.find_one({"url": link})
            noticia_id = None
            if existing_noticia:
                print(f"[SKIP] Notícia básica já existe: {link}")
                noticia_id = existing_noticia["_id"]
            else:
                noticia_data = {
                    "url": link,
                    "date": data,
                    "origem": self.ORIGEM,
                    "title": titulo
                }
                result = self.noticias_collection.insert_one(noticia_data)
                noticia_id = result.inserted_id
                print(f"[OK] Notícia básica inserida: {titulo}")

            content_fields = item_json.get('contentFields', [])
            resumo = self._get_content_field_value(content_fields, 'description')
            if resumo is None or resumo == "null":
                resumo = ""

            corpo_html = self._get_content_field_value(content_fields, 'content')
            paragrafos_html = []
            if corpo_html:
                soup_corpo = BeautifulSoup(corpo_html, 'html.parser')
                for element in soup_corpo.contents:
                    if element.name or str(element).strip():
                        paragrafos_html.append(str(element).strip())
            
            imagens = []
            main_image_relative_url = self._get_content_field_image_url(content_fields, 'image')
            if main_image_relative_url:
                main_image_url = f"{self.BASE_URL}{main_image_relative_url}" if not main_image_relative_url.startswith('http') else main_image_relative_url
                imagens.append(main_image_url)
            
            if corpo_html:
                soup_images_in_content = BeautifulSoup(corpo_html, 'html.parser')
                for img_tag in soup_images_in_content.find_all('img'):
                    src = img_tag.get('src')
                    if src and src not in imagens:
                        src = f"{self.BASE_URL}{src}" if not src.startswith('http') else src
                        imagens.append(src)

            if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
                print(f"[SKIP] Conteúdo já existe para notícia ID: {noticia_id}")
                return False

            conteudo_data = {
                "url": link,
                "date": data,
                "description": paragrafos_html,
                "id": noticia_id,
                "images": imagens,
                "origem": self.ORIGEM,
                "resumo": resumo,
                "title": titulo
            }
            self.noticias_conteudo_collection.insert_one(conteudo_data)
            print(f"[OK] Conteúdo inserido para: {titulo}")
            return True

        except Exception as e:
            print(f"[ERRO] Erro ao processar item de notícia: {e} - Item JSON: {item_json.get('title', 'N/A')}")
            return False

    def _search_and_process_page_api(self, numero_pagina):
        url_api_pagina = f"{self.API_LISTING_URL}?page={numero_pagina}&pageSize={self.API_PAGE_SIZE}"
        print(f"[INFO] Buscando página da API {numero_pagina}: {url_api_pagina}")

        resp = self._request_with_retry(url_api_pagina)
        if not resp:
            print(f"[ERRO] Falha ao acessar API na página {numero_pagina}.")
            return 0, 0

        try:
            json_data = resp.json()
        except requests.exceptions.JSONDecodeError as e:
            print(f"[ERRO] Falha ao decodificar JSON da página {numero_pagina}: {e}.")
            return 0, 0

        total_pages = json_data.get('lastPage', 0)
        items = json_data.get('items', [])
        novos_conteudos_processados = 0

        if not items:
            print(f"[INFO] Nenhuma notícia encontrada na Página {numero_pagina} da API.")
            return total_pages, 0

        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_itens:
            futuros_itens = [
                executor_itens.submit(self._process_news_item, item) for item in items
            ]
            for future_item in as_completed(futuros_itens):
                if future_item.result():
                    novos_conteudos_processados += 1

        print(f"[INFO] Página {numero_pagina} processada. Itens encontrados: {len(items)}, Novos conteúdos inseridos: {novos_conteudos_processados}.")
        return total_pages, novos_conteudos_processados

    def run(self):
        print("[INFO] Iniciando o processo de scraping da Prefeitura de SP via API...")

        total_paginas_api, novos_na_primeira_pagina = self._search_and_process_page_api(1)
        
        if total_paginas_api == 0:
            print("[ERRO] Não foi possível determinar o número total de páginas da API ou erro na primeira página. Saindo.")
            self.client.close()
            return

        num_paginas_a_raspar = min(total_paginas_api, self.MAX_PAGINAS_PARA_RASPAR)
        print(f"[INFO] Total de páginas estimadas pela API: {total_paginas_api}. Raspando até {num_paginas_a_raspar} páginas.")

        total_geral_novos_conteudos = novos_na_primeira_pagina

        if num_paginas_a_raspar > 1:
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
                futuros_paginas = {
                    executor_paginas.submit(self._search_and_process_page_api, i): i
                    for i in range(2, num_paginas_a_raspar + 1)
                }

                for future_pagina in as_completed(futuros_paginas):
                    page_number = futuros_paginas[future_pagina]
                    try:
                        _, novos_da_pagina = future_pagina.result()
                        total_geral_novos_conteudos += novos_da_pagina
                    except Exception as e:
                        print(f"[ERRO] Erro ao buscar/processar página {page_number}: {e}")
        else:
            print("[INFO] Apenas a primeira página foi processada.")

        print(f"[INFO] Scraper da Prefeitura de SP concluído! Total de novos conteúdos inseridos: {total_geral_novos_conteudos}")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperPrefeituraSP()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")