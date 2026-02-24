import random
import threading
import requests
from bs4 import BeautifulSoup
import connect_local
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperAgenciaBrasilia:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER AGENCIA BRASILIA -----")
        
        self.BASE_URL = "https://www.agenciabrasilia.df.gov.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/noticias"
        self.ORIGIN = "agencia_brasilia"
        self.ITEMS_PER_PAGE = 10
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.8,en-US;q=0.5,en;q=0.3",
            "Referer": self.NOTICIAS_LISTING_URL_BASE
        }
        self.MAX_PAGINAS_TO_SCRAPE = 50
        self.MAX_WORKERS_PAGINAS = 3
        self.MAX_WORKERS_CONTEUDO = 8
        self.GLOBAL_SEMAFORO = threading.Semaphore(10)
        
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

    def _request_with_retry(self, url, attempts=3, timeout=10):
        for i in range(attempts):
            try:
                with self.GLOBAL_SEMAFORO:
                    response = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if response.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    print(f"[SUCCESS] - {response.status_code} - Conectado :: URL: {url}")
                    return response
                print(f"[WARN] - {response.status_code} - Tentativa {i+1}/{attempts} :: URL: {url}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_date_agencia_brasilia(self, date_string_full):
        if not date_string_full:
            return None

        try:
            main_date_part = date_string_full.split(' - ')[0].strip().replace('h', ':')
            dt_obj = datetime.strptime(main_date_part, "%d/%m/%Y às %H:%M")
            return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
        
        except ValueError as e:
            try:
                date_only_part = date_string_full.split(' ')[0].strip()
                dt_obj = datetime.strptime(date_only_part, "%d/%m/%Y")
                return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
            except Exception as e_fallback:
                print(f"[WARN] Erro ao parsear data '{date_string_full}': {e_fallback}. Retornando None.")
                return None
        except Exception as e:
            print(f"[WARN] Erro inesperado ao parsear data '{date_string_full}': {e}. Retornando None.")
            return None

    def _scrape_news_detailed_content(self, link, date_obj_from_list, title, summary_listing, news_id):
        if self.noticias_conteudo_collection.find_one({"id": news_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {news_id}")
            return False

        response = self._request_with_retry(link)
        if not response:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(response.text, 'html.parser')
        
        description_html_array = []
        images_list = []

        summary_internal_div = soup.find('div', class_='sutia')
        summary_final = ""
        if summary_internal_div and summary_internal_div.find('p'):
            summary_final = summary_internal_div.find('p').get_text(strip=True)
        
        if not summary_final:
            summary_final = summary_listing

        text_content_div = soup.find('div', class_='text-content') 
        
        if text_content_div:
            paragraphs_html = ""
            for element in text_content_div.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'span', 'b', 'i', 'strong', 'figure', 'img', 'div']):
                if element.name == 'figure' and element.find('img'):
                    img_tag = element.find('img', src=True)
                    if img_tag:
                        image_src = img_tag['src']
                        if not image_src.startswith('http'):
                            image_src = f"{self.BASE_URL}{image_src}"
                        if image_src not in images_list:
                            images_list.append(image_src)
                elif element.name == 'img' and element.get('src'):
                    image_src = element['src']
                    if not image_src.startswith('http'):
                        image_src = f"{self.BASE_URL}{image_src}"
                    if image_src not in images_list:
                        images_list.append(image_src)
                else:
                    paragraphs_html += str(element).strip() + "\n"
            
            description_html_array.append(f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>')
        else:
            print(f"[WARN] Contêiner 'text-content' não encontrado para {link}. Descrição vazia.")
        
        date_obj_final = date_obj_from_list
        
        content_data = {
            "url": link,
            "date": date_obj_final,
            "description": description_html_array,
            "id": news_id,
            "images": images_list,
            "origem": self.ORIGIN,
            "resumo": summary_final,
            "title": title
        }

        self.noticias_conteudo_collection.update_one({"id": news_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {title}")
        return True

    def _process_listing_page_agencia_brasilia(self, page_num):
        full_listing_url = (
            f"{self.NOTICIAS_LISTING_URL_BASE}"
            "?p_p_id=com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_HQqYoQU8Abwm"
            "&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view&p_r_p_resetCur=false"
            "&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_HQqYoQU8Abwm_redirect=%2Fnoticias%2F"
            f"&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_HQqYoQU8Abwm_delta={self.ITEMS_PER_PAGE}"
            f"&_com_liferay_asset_publisher_web_portlet_AssetPublisherPortlet_INSTANCE_HQqYoQU8Abwm_cur={page_num}"
        )
        
        print(f"\n[INFO] Buscando página de listagem: {full_listing_url}")
        
        response = self._request_with_retry(full_listing_url)
        if not response:
            print(f"[ERRO] Falha ao acessar página {page_num}. Pulando.")
            return []

        soup = BeautifulSoup(response.text, 'html.parser')
        tasks_for_page = []
        news_blocks = soup.find_all('a', class_=lambda c: c and 'row' in c and 'mb-4' in c and 'card-result' in c)

        if not news_blocks:
            print(f"[INFO] Nenhuma notícia (a.card-result) encontrada na página {page_num}. Fim do conteúdo.")
            return []

        for block in news_blocks:
            link_full = block['href']
            title_tag = block.find('h3')
            title = title_tag.get_text(strip=True) if title_tag else "Sem Título"
            summary_tag = block.find('p', class_=lambda c: c and 'font-weight-regular' in c and 'text-truncate-3' in c)
            summary_listing = summary_tag.get_text(strip=True) if summary_tag else ""
            date_label_tag = block.find('label', class_=lambda c: c and 'my-2' in c and 'd-flex' in c)
            date_string_full = date_label_tag.get_text(strip=True) if date_label_tag else ""
            date_obj_from_list = self._parse_date_agencia_brasilia(date_string_full)
            
            if date_obj_from_list is None:
                print(f"[WARN] Data de listagem para '{title}' está vazia ou no formato inválido. Usando data UTC atual zerada como fallback.")
                date_obj_from_list = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

            news_data = {
                "url": link_full,
                "date": date_obj_from_list,
                'origem' : self.ORIGIN,
                "title": title,
            }
            
            existing_news_doc = self.noticias_collection.find_one({"url": news_data["url"]})
            if existing_news_doc:
                news_id = existing_news_doc["_id"]
                print(f"[SKIP] Notícia básica já existe: {title}")
            else:
                result = self.noticias_collection.insert_one(news_data)
                news_id = result.inserted_id
                print(f"[OK] Notícia básica inserida: {title}")
            
            tasks_for_page.append((link_full, date_obj_from_list, title, summary_listing, news_id))

        return tasks_for_page

    def run(self):
        print("----- INICIANDO SCRAPER AGENCIA BRASILIA (DF) -----")
        
        count_news_agencia_brasilia = self.noticias_collection.count_documents({'origem': self.ORIGIN})
        initial_pages_to_scrape = 12
        subsequent_pages_to_scrape = 2
        
        if count_news_agencia_brasilia == 0:
            num_pages_to_scrape = min(initial_pages_to_scrape, self.MAX_PAGINAS_TO_SCRAPE)
            print(f"Execução: Primeira, raspando até {num_pages_to_scrape} páginas.")
        else:
            num_pages_to_scrape = min(subsequent_pages_to_scrape, self.MAX_PAGINAS_TO_SCRAPE)
            print(f"Execução: Subsequente, raspando até {num_pages_to_scrape} páginas.")

        all_content_tasks = []
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_pages:
            for i in range(1, num_pages_to_scrape + 1): 
                future = executor_pages.submit(self._process_listing_page_agencia_brasilia, i)
                try:
                    tasks_from_page = future.result()
                    if not tasks_from_page:
                        print(f"[INFO] Página {i} não retornou notícias. Assumindo fim da paginação. Parando busca de listagens.")
                        break
                    all_content_tasks.extend(tasks_from_page)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar página {i}: {e}")
                time.sleep(random.uniform(0.5, 1.0))
        
        if all_content_tasks:
            print(f"\n[INFO] Total de {len(all_content_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")
            
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTEUDO) as executor_content:
                futures_content = [
                    executor_content.submit(
                        self._scrape_news_detailed_content, 
                        link, date_obj_from_list, title, summary_listing, news_id
                    ) for link, date_obj_from_list, title, summary_listing, news_id in all_content_tasks
                ]
                
                processed_content_count = 0
                for future in as_completed(futures_content):
                    if future.result():
                        processed_content_count += 1
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER AGENCIA BRASILIA CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperAgenciaBrasilia()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")