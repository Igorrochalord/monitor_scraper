import random
import threading
import requests
from bs4 import BeautifulSoup

#from connect_local import conectarBanco
from .connect_local import conectarBanco

import time
from datetime import datetime, date
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperTJAM:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER TJAM -----")
        
        try:
            self.client = conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados. Saindo.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

        self.BASE_URL = "https://www.tjam.jus.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/index.php/menu/sala-de-imprensa"
        self.ORIGEM = "tjam"
        self.ITENS_POR_PAGINA = 10
        
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.8,en-US;q=0.5,en;q=0.3",
            "Referer": self.BASE_URL
        }
        
        self.MAX_PAGINAS_RASPAR = 50 
        self.MAX_WORKERS_PAGINAS = 3
        self.MAX_WORKERS_CONTEUDO = 8
        self.SEMAFORO_GLOBAL = threading.Semaphore(10)
        
        print("Configuração concluída com sucesso.")

    def _request_with_retry(self, url, attempts=3, timeout=10):
        """Método auxiliar para fazer requisições HTTP com retentativas e semáforo."""
        for i in range(attempts):
            try:
                with self.SEMAFORO_GLOBAL:
                    resp = requests.get(url, headers=self.HEADERS, timeout=timeout)
                if resp.status_code == 200:
                    time.sleep(random.uniform(0.5, 1.5))
                    return resp
                print(f"[WARN] URL: {url} status {resp.status_code}. Tentativa {i+1}/{attempts}.")
            except requests.exceptions.RequestException as e:
                print(f"[ERRO] Tentativa {i+1} para {url}: {e}")
            except Exception as e:
                print(f"[ERRO] Erro inesperado na Tentativa {i+1} para {url}: {e}")
            time.sleep(1 + i)
        return None

    def _parse_tjam_date(self, date_string):
        """Método auxiliar para converter a string de data para um objeto datetime."""
        try:
            parts = date_string.split(',')
            if len(parts) > 1:
                date_time_part = parts[1].strip()
                dt_obj = datetime.strptime(date_time_part, "%d/%m/%Y %H:%M")
                return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
            
            dt_obj = datetime.strptime(date_string.strip(), "%d/%m/%Y").replace(hour=0, minute=0, second=0, microsecond=0)
            return dt_obj
        except ValueError as e:
            print(f"[WARN] Erro ao parsear data '{date_string}': {e}. Retornando data UTC atual zerada.")
            return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    def _scrape_detailed_news_content(self, link, date_obj_only_date, title, listing_summary, news_id):
        """Método para coletar o conteúdo detalhado de uma notícia e o salvar no DB."""
        if self.noticias_conteudo_collection.find_one({"id": news_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {news_id}")
            return False

        resp = self._request_with_retry(link)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        article_body_div = soup.find('div', itemprop='articleBody') 
        
        description_html_array = []
        images_list = []

        if article_body_div:
            content_elements = article_body_div.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'span', 'b', 'i', 'strong']) 
            
            paragraphs_html = '\n'.join([str(el).strip() for el in content_elements])
            
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)

            first_img_tag = article_body_div.find('img', src=True)
            if first_img_tag:
                image_src = first_img_tag['src']
                if not image_src.startswith('http'):
                    image_src = f"{self.BASE_URL}{image_src}"
                images_list.append(image_src)
            else:
                print(f"[INFO] Nenhuma imagem encontrada dentro de 'articleBody' para {link}. Imagens listará vazia.")
        else:
            print(f"[WARN] Contêiner 'articleBody' não encontrado para {link}. Descrição e imagens vazias.")
        
        final_summary = listing_summary
        
        content_data = {
            "url": link,
            "date": date_obj_only_date,
            "description": description_html_array,
            "id": news_id,
            "images": images_list,
            "origem": self.ORIGEM,
            "resumo": final_summary,
            "title": title
        }

        self.noticias_conteudo_collection.update_one({"id": news_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {title}")
        return True

    def _process_listing_page_tjam(self, page_num):
        """Método que coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        start_param = (page_num - 1) * self.ITENS_POR_PAGINA
        listing_url = f"{self.NOTICIAS_LISTING_URL_BASE}?start={start_param}" if start_param > 0 else self.NOTICIAS_LISTING_URL_BASE
        
        print(f"\n[INFO] Buscando página de listagem: {listing_url}")
        
        resp = self._request_with_retry(listing_url)
        if not resp:
            print(f"[ERRO] Falha ao acessar página {page_num}. Retornando lista vazia.")
            return []

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        news_blocks = []
        news_table_tbody = soup.select_one('table.category.table tbody') 
        
        if news_table_tbody:
            news_blocks = news_table_tbody.find_all('tr', class_=lambda c: c and 'cat-list-row' in c)
        else:
            print(f"[INFO] Tabela de notícias ou tbody não encontrada na página {page_num}. Fim do conteúdo?")
            return []

        content_tasks_for_page = []
        
        if not news_blocks:
            print(f"[INFO] Nenhuma notícia (tr.cat-list-row) encontrada na página {page_num}. Fim do conteúdo?")
            return []

        for block in news_blocks:
            list_title_td = block.find('td', class_='list-title')
            link_tag = list_title_td.find('a', href=True) if list_title_td else None
            
            title = link_tag.get_text(strip=True) if link_tag else "Sem Título"
            full_link = link_tag['href'] if link_tag else None

            if not full_link:
                print(f"[WARN] Link não encontrado para '{title}'. Pulando.")
                continue
            
            if not full_link.startswith('http'):
                full_link = f"{self.BASE_URL}{full_link}"
            
            listing_summary = ""

            date_td = block.find('td', class_='list-date')
            date_str_full = date_td.get_text(strip=True) if date_td else ""
            
            date_obj_only_date = self._parse_tjam_date(date_str_full)

            listing_image_url = None 

            news_data = {
                "url": full_link,
                "date": date_obj_only_date,
                'origem' : self.ORIGEM,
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
            
            content_tasks_for_page.append((full_link, date_obj_only_date, title, listing_summary, news_id))

        return content_tasks_for_page

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER TJAM (Tribunal de Justiça do Estado do Amazonas) -----")
        
        count_noticias_tjam = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        
        print(f"Execução: {'Primeira' if count_noticias_tjam == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
            futuros_paginas = {
                executor_paginas.submit(self._process_listing_page_tjam, i): i
                for i in range(1, num_paginas_a_raspar + 1)
            }

            for future in as_completed(futuros_paginas):
                page_num = futuros_paginas[future]
                try:
                    tasks_from_page = future.result()
                    if not tasks_from_page:
                        print(f"[INFO] Página {page_num} não retornou notícias. Possível fim da paginação ou erro.")
                    all_content_tasks.extend(tasks_from_page)
                except Exception as e:
                    print(f"[ERRO] Erro ao processar página {page_num}: {e}")
                time.sleep(random.uniform(0.5, 1.0))
        
        if all_content_tasks:
            print(f"\n[INFO] Total de {len(all_content_tasks)} notícias coletadas das listagens para extrair conteúdo detalhado.")
            
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_CONTEUDO) as executor_conteudo:
                futuros_conteudo = [
                    executor_conteudo.submit(
                        self._scrape_detailed_news_content, 
                        link, date_obj_only_date, title, listing_summary, news_id
                    ) for link, date_obj_only_date, title, listing_summary, news_id in all_content_tasks
                ]
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
                
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER TJAM CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperTJAM()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")