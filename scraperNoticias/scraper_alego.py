import random
import threading
import requests
from bs4 import BeautifulSoup

#from connect_local import conectarBanco
from .connect_local import conectarBanco

import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed


class ScraperALEGO:

    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALEGO -----")
        
        try:
            self.client = conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados. Saindo.")
            
            self.database = self.client["database"]
            self.noticias_collection = self.database["noticias"]
            self.noticias_conteudo_collection = self.database["noticias_conteudo"]
            
        except Exception as e:
            print(f"Erro ao conectar ou inicializar o banco de dados: {e}")
            raise # Relança a exceção para que o programa pare.

        self.BASE_URL = "https://portal.al.go.leg.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/noticias"
        self.ORIGEM = "alego"
        self.ITENS_POR_PAGINA = 20
        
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

    def _request_com_retry(self, url, tentativas=3, timeout=10):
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

    def _parse_date_alego(self, date_str_ddmmyyyy):
        try:
            dt_obj = datetime.strptime(date_str_ddmmyyyy.strip(), "%d/%m/%Y")
            return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError as e:
            print(f"[WARN] Erro ao parsear data '{date_str_ddmmyyyy}': {e}. Retornando data UTC atual zerada.")
            return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    def _scrap_noticia_conteudo_detalhado(self, link, data_obj_combined, titulo, resumo_listagem, noticia_id):
        """Método para coletar o conteúdo detalhado de uma notícia e o salvar no DB."""
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_com_retry(link)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        noticia_texto_section = soup.find('section', class_='noticia__texto') 
        
        description_html_array = []
        images_list = [] 

        if noticia_texto_section:
            content_elements = noticia_texto_section.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'span', 'b', 'i', 'strong']) 
            
            paragraphs_html = '\n'.join([str(el).strip() for el in content_elements])
            
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)
            
            figure_img_tag = soup.find('figure', class_='noticia__figure')
            if figure_img_tag:
                img_tag_src = figure_img_tag.find('img', src=True)
                if img_tag_src:
                    src = img_tag_src['src']
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    images_list.append(src)
            else:
                print(f"[INFO] Figura de imagem 'noticia__figure' não encontrada para {link}.")
        else:
            print(f"[WARN] Contêiner 'noticia__texto' não encontrado para {link}. Descrição e imagens vazias.")
        
        resumo_final = resumo_listagem
        
        content_data = {
            "url": link,
            "date": data_obj_combined,
            "description": description_html_array,
            "id": noticia_id,
            "images": images_list, 
            "origem": self.ORIGEM,
            "resumo": resumo_final,
            "title": titulo
        }

        self.noticias_conteudo_collection.update_one({"id": noticia_id}, {"$set": content_data}, upsert=True)
        print(f"[OK] Conteúdo detalhado adicionado/atualizado para: {titulo}")
        return True

    def _processar_pagina_listagem_alego(self, pagina_num):
        """Método que coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        url_listagem = f"{self.NOTICIAS_LISTING_URL_BASE}?page={pagina_num}&qtd_por_pagina={self.ITENS_POR_PAGINA}"
        
        print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
        
        resp = self._request_com_retry(url_listagem)
        if not resp:
            print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
            return []

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        daily_news_blocks = soup.find_all('div', class_='noticias__dia')

        tarefas_conteudo_para_pagina = []
        
        if not daily_news_blocks:
            print(f"[INFO] Nenhuma seção de notícias diárias encontrada na página {pagina_num}. Fim do conteúdo?")
            return []

        for day_block in daily_news_blocks:
            date_span = day_block.find('p', class_='data-hora').find('span')
            date_str_group = date_span.get_text(strip=True) if date_span else ""
            
            parsed_date_part = self._parse_date_alego(date_str_group)

            news_links_in_day = day_block.find_all('a', class_='noticia', href=True)

            for news_link_tag in news_links_in_day:
                link_completo = news_link_tag['href']
                if not link_completo.startswith('http'):
                    link_completo = f"{self.BASE_URL}{link_completo}"

                time_span = news_link_tag.find('div', class_='data-hora').find('span')
                time_str_hhmm = time_span.get_text(strip=True) if time_span else "00:00"

                titulo_tag = news_link_tag.find('h5', class_='titulo')
                titulo = titulo_tag.get_text(strip=True) if titulo_tag else "Sem Título"
                
                resumo_texto_div = news_link_tag.find('div', class_='noticia__texto')
                resumo_p = resumo_texto_div.find('p') if resumo_texto_div else None
                resumo_listagem = resumo_p.get_text(strip=True) if resumo_p else ""
                
                try:
                    time_obj = datetime.strptime(time_str_hhmm, "%H:%M").time()
                    combined_datetime = datetime.combine(parsed_date_part.date(), time_obj)
                    data_obj_combined = combined_datetime.replace(hour=0, minute=0, second=0, microsecond=0)
                except ValueError:
                    data_obj_combined = parsed_date_part 

                news_data = {
                    "url": link_completo,
                    "date": data_obj_combined,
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
                
                tarefas_conteudo_para_pagina.append((link_completo, data_obj_combined, titulo, resumo_listagem, news_id))

        return tarefas_conteudo_para_pagina

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER ALEGO (Assembleia Legislativa do Estado de Goiás) -----")
        
        count_noticias_alego = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        
        print(f"Execução: {'Primeira' if count_noticias_alego == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
            futuros_paginas = {
                executor_paginas.submit(self._processar_pagina_listagem_alego, i): i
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
                        self._scrap_noticia_conteudo_detalhado, 
                        link, data_obj_combined, titulo, resumo_listagem, news_id
                    ) for link, data_obj_combined, titulo, resumo_listagem, news_id in all_content_tasks
                ]
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
                
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        print("----- SCRAPER ALEGO CONCLUÍDO -----")
        self.client.close()

if __name__ == "__main__":
    try:
        scraper = ScraperALEGO()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")