import random
import threading
import requests
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import json

class ScraperALERJ:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALERJ -----")
        
        self.BASE_URL = "https://www.alerj.rj.gov.br"
        self.API_LISTING_URL = f"{self.BASE_URL}/Listar/ConsultarNoticias"
        self.ORIGEM = "alerj"
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "pt-BR,pt;q=0.8,en-US;q=0.5,en;q=0.3",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{self.BASE_URL}/Comunicacao/SalaDeImprensa/Noticias"
        }
        self.MAX_PAGINAS_API = 50
        self.MAX_WORKERS_CONTEUDO = 8
        self.SEMAFORO_GLOBAL = threading.Semaphore(10)
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            print("Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _request_with_retry(self, url, tentativas=3, timeout=10):
        for i in range(tentativas):
            try:
                with self.SEMAFORO_GLOBAL:
                    resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if resp.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    return resp
                print(f"[WARN] URL: {url} status {resp.status_code}. Tentativa {i+1}/{tentativas}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_datetime_alerj(self, datetime_str):
        try:
            return datetime.strptime(datetime_str.strip(), "%d.%m.%Y - %H:%M")
        except ValueError as e:
            print(f"[WARN] Erro ao parsear datetime '{datetime_str}': {e}. Retornando data UTC atual.")
        return datetime.utcnow()

    def _scrap_news_detailed_content(self, conteudo_url, data_obj, titulo, resumo, noticia_id):
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_with_retry(conteudo_url)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {conteudo_url}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')

        description_html_array = []
        images_list = []
        main_content_area = soup.find('div', class_="conteudo")

        word_wrap_div = None
        if main_content_area:
            word_wrap_div = main_content_area.find('div', style=lambda s: s and 'word-wrap: break-word' in s)

        if not word_wrap_div:
            word_wrap_div = soup.find('div', style=lambda s: s and 'word-wrap: break-word' in s)

        if word_wrap_div:
            all_p_tags = word_wrap_div.find_all('p', class_='margintop11')
            if not all_p_tags:
                print(f"[WARN] Nenhum <p class='margintop11'> encontrado dentro da div word-wrap para {conteudo_url}.")
            paragraphs_html = '\n'.join([str(p_tag).strip() for p_tag in all_p_tags])
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)

            for img_tag in word_wrap_div.find_all('img', src=True):
                src = img_tag['src']
                if src:
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    images_list.append(src)
        elif main_content_area:
            print(f"[WARN] Div word-wrap não encontrada em {conteudo_url}, usando fallback com todos os parágrafos da div.conteudo.")
            all_p_tags_fallback = main_content_area.find_all('p')
            paragraphs_html_fallback = '\n'.join([str(p_tag).strip() for p_tag in all_p_tags_fallback])
            formatted_description_fallback = f'<div style="word-wrap: break-word;">\n{paragraphs_html_fallback}\n</div>'
            description_html_array.append(formatted_description_fallback)

            for img_tag in main_content_area.find_all('img', src=True):
                src = img_tag['src']
                if src:
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    images_list.append(src)
        else:
            print(f"[WARN] Nenhuma div de conteúdo encontrada para {conteudo_url}.")
            description_html_array.append("")

        resumo_final = ""
        content_data = {
            "url": conteudo_url,
            "date": data_obj,
            "description": description_html_array,
            "id": noticia_id,
            "images": [],
            "origem": self.ORIGEM,
            "resumo": resumo_final,
            "title": titulo
        }

        self.noticias_conteudo_collection.update_one({"id": noticia_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {titulo}")
        return True

    def _process_page_api_alerj(self, pagina_num, limite_por_pagina=10):
        timestamp_param = int(time.time() * 1000)
        url_api = (
            f"{self.API_LISTING_URL}?pagina={pagina_num}&limite={limite_por_pagina}&order=1+ASC"
            f"&consultar=true&_={timestamp_param}"
        )
        print(f"\n[INFO] Buscando página da API: {url_api}")
        
        resp = self._request_with_retry(url_api)
        if not resp:
            print(f"[ERRO] Falha ao acessar API na página {pagina_num}. Retornando lista vazia.")
            return [], 0

        try:
            json_data = resp.json()
            noticias_api_list = json_data.get("Lista", [])
            total_noticias_api = json_data.get("Total", 0)
        except json.JSONDecodeError as e:
            print(f"[ERRO] Falha ao decodificar JSON da API na página {pagina_num}: {e}. Conteúdo: {resp.text[:200]}...")
            return [], 0

        tarefas_conteudo_para_pagina = []
        if not noticias_api_list:
            print(f"[INFO] Nenhuma notícia encontrada na API da página {pagina_num}.")
            return [], total_noticias_api

        for noticia_json in noticias_api_list:
            titulo = noticia_json.get("NmTitulo", "Sem Título").strip()
            link_relativo = noticia_json.get("NmLink")
            resumo = noticia_json.get("NmDescricao", "").strip()
            data_str = noticia_json.get("DataHoraPublicacao", "").strip()
            link_completo = f"{self.BASE_URL}/{link_relativo}" if link_relativo else None

            if not link_completo:
                print(f"[WARN] Link não encontrado para a notícia '{titulo}'. Pulando.")
                continue

            data_obj = self._parse_datetime_alerj(data_str)
            news_data = {
                "url": link_completo,
                "date": data_obj,
                'origem' : self.ORIGEM,
                "title": titulo,
            }
            
            existing_news_doc = self.noticias_collection.find_one({"url": news_data["url"]})
            if existing_news_doc:
                news_id = existing_news_doc["_id"]
                print(f"[SKIP] Notícia básica já existe: {titulo}")
            else:
                result = self.noticias_collection.insert_one(news_data)
                news_id = result.inserted_id
                print(f"[OK] Notícia básica inserida: {titulo}")
            
            tarefas_conteudo_para_pagina.append((link_completo, data_obj, titulo, resumo, news_id))
        
        return tarefas_conteudo_para_pagina, total_noticias_api

    def run(self):
        print("----- INICIANDO SCRAPER ALERJ (API JSON) -----")
        
        count_noticias_alerj = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        print(f"Execução: {'Primeira' if count_noticias_alerj == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks_from_api = []
        total_noticias_disponiveis = 0

        primeira_pagina_tasks, total_noticias_disponiveis = self._process_page_api_alerj(1, limite_por_pagina=10)
        all_content_tasks_from_api.extend(primeira_pagina_tasks)

        if total_noticias_disponiveis > 0:
            total_paginas_reais = (total_noticias_disponiveis + 9) // 10
            num_paginas_a_raspar = min(num_paginas_a_raspar, total_paginas_reais)
            print(f"Total de notícias na API: {total_noticias_disponiveis}. Total de páginas reais: {total_paginas_reais}. Raspando até {num_paginas_a_raspar} páginas.")
        else:
            print("Não foi possível determinar o total de notícias da API. Limitando a 1 página ou erro.")
            num_paginas_a_raspar = 1
        
        if num_paginas_a_raspar > 1:
            for pagina_num in range(2, num_paginas_a_raspar + 1):
                tasks_from_page, _ = self._process_page_api_alerj(pagina_num, limite_por_pagina=10)
                if not tasks_from_page:
                    print(f"Nenhuma notícia retornada pela API na página {pagina_num}. Fim do conteúdo.")
                    break
                all_content_tasks_from_api.extend(tasks_from_page)
                time.sleep(random.uniform(0.5, 1.0))
        
        if all_content_tasks_from_api:
            print(f"\nTotal de {len(all_content_tasks_from_api)} notícias coletadas das listagens API para extrair conteúdo detalhado.")
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTEUDO) as executor_conteudo:
                futuros_conteudo = [
                    executor_conteudo.submit(
                        self._scrap_news_detailed_content, 
                        link_completo, data_obj, titulo, resumo, news_id
                    ) for link_completo, data_obj, titulo, resumo, news_id in all_content_tasks_from_api
                ]
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER ALERJ CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperALERJ()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")