import random
import threading
import requests
from bs4 import BeautifulSoup
# import connect_local
from .connect_local import conectarBanco
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

class ScraperALRS:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER ALRS -----")
        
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

        self.BASE_URL = "https://ww4.al.rs.gov.br"
        self.NOTICIAS_LISTING_URL_BASE = f"{self.BASE_URL}/noticias/ver-todas"
        self.ORIGEM = "alrs"
        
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
        """Método auxiliar para fazer requisições HTTP com retentativas e semáforo."""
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

    def _parse_datetime_alrs(self, datetime_str):
        """Método auxiliar para converter a string de data/hora para um objeto datetime, zerando a hora."""
        try:
            clean_dt_str = datetime_str.replace('•', ' ').strip()
            dt_obj = datetime.strptime(clean_dt_str, "%d/%m/%Y %H:%M")
            return dt_obj.replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError as e:
            print(f"[WARN] Erro ao parsear data '{datetime_str}': {e}. Retornando data UTC atual zerada.")
            return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    def _scrap_noticia_conteudo_detalhado(self, link, data_obj_only_date, titulo, resumo_listagem, noticia_id, imagem_listagem_url):
        """Método para coletar o conteúdo detalhado de uma notícia e o salvar no DB."""
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo detalhado já existe para ID: {noticia_id}")
            return False

        resp = self._request_com_retry(link)
        if not resp:
            print(f"[ERRO] Falha ao acessar o conteúdo de {link}")
            return False

        soup = BeautifulSoup(resp.text, 'html.parser')
        body_content_div = soup.find('div', class_='clearfix text-formatted field field--name-body field--type-text-with-summary field--label-hidden field__item')
        
        description_html_array = []
        images_list = []

        if body_content_div:
            all_p_tags = body_content_div.find_all('p') 
            paragraphs_html = '\n'.join([str(p_tag).strip() for p_tag in all_p_tags])
            formatted_description = f'<div style="word-wrap: break-word;">\n{paragraphs_html}\n</div>'
            description_html_array.append(formatted_description)
        else:
            print(f"[WARN] Contêiner de corpo 'clearfix text-formatted field' não encontrado para {link}. Descrição vazia.")
        
        if imagem_listagem_url:
            images_list.append(imagem_listagem_url)

        resumo_final = resumo_listagem
        
        content_data = {
            "url": link,
            "date": data_obj_only_date,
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

    def _processar_pagina_listagem_alrs(self, pagina_num):
        """Método que coleta a lista de notícias de uma página e insere as notícias novas no DB."""
        page_param = pagina_num - 1 
        url_listagem = f"{self.NOTICIAS_LISTING_URL_BASE}?page={page_param}"
        
        print(f"\n[INFO] Buscando página de listagem: {url_listagem}")
        
        resp = self._request_com_retry(url_listagem)
        if not resp:
            print(f"[ERRO] Falha ao acessar página {pagina_num}. Pulando.")
            return []

        soup = BeautifulSoup(resp.text, 'html.parser')
        
        noticia_blocos = soup.find_all('div', class_='materia-col')

        tarefas_conteudo_para_pagina = []

        if not noticia_blocos:
            print(f"[INFO] Nenhuma notícia encontrada na página {pagina_num}. Fim do conteúdo?")
            return []

        for bloco in noticia_blocos:
            headline_div = bloco.find('div', class_='materia-headline')
            link_tag = headline_div.find('a', href=True) if headline_div else None
            
            titulo = link_tag.get_text(strip=True) if link_tag else "Sem Título"
            link_relativo = link_tag['href'] if link_tag else None
            
            link_completo = f"{self.BASE_URL}{link_relativo}" if link_relativo and not link_relativo.startswith('http') else link_relativo

            if not link_completo:
                print(f"[WARN] Link não encontrado para '{titulo}'. Pulando.")
                continue
            
            resumo_listagem = ""

            data_div = bloco.find('div', class_='materia-data')
            data_str_full = data_div.get_text(strip=True) if data_div else ""
            
            data_obj_only_date = self._parse_datetime_alrs(data_str_full)

            imagem_listagem_url = None
            materia_wrapper_div = bloco.find('div', class_='materia-wrapper')
            if materia_wrapper_div:
                img_tag_listagem = materia_wrapper_div.find('img', src=True)
                if img_tag_listagem:
                    src = img_tag_listagem['src']
                    if not src.startswith('http'):
                        src = f"{self.BASE_URL}{src}"
                    imagem_listagem_url = src

            news_data = {
                "url": link_completo,
                "date": data_obj_only_date,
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
            
            tarefas_conteudo_para_pagina.append((link_completo, data_obj_only_date, titulo, resumo_listagem, news_id, imagem_listagem_url))

        return tarefas_conteudo_para_pagina

    def run(self):
        """
        Método principal que orquestra todo o processo de raspagem.
        """
        print("----- INICIANDO SCRAPER ALRS (Assembleia Legislativa do Rio Grande do Sul) -----")
        
        count_noticias_alrs = self.noticias_collection.count_documents({'origem': self.ORIGEM})
        num_paginas_a_raspar = 1
        
        print(f"Execução: {'Primeira' if count_noticias_alrs == 0 else 'Subsequente'}, raspando {num_paginas_a_raspar} páginas.")

        all_content_tasks = []
        
        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS_PAGINAS) as executor_paginas:
            futuros_paginas = {
                executor_paginas.submit(self._processar_pagina_listagem_alrs, i): i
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
                        link, data_obj_only_date, titulo, resumo_listagem, news_id, imagem_listagem_url 
                    ) for link, data_obj_only_date, titulo, resumo_listagem, news_id, imagem_listagem_url in all_content_tasks 
                ]
                
                conteudos_processados_count = 0
                for future in as_completed(futuros_conteudo):
                    if future.result():
                        conteudos_processados_count += 1
                
        else:
            print("Nenhuma notícia coletada para extrair conteúdo detalhado. Scraper encerrado.")

        self.client.close()
        print("----- SCRAPER ALRS CONCLUÍDO -----")

if __name__ == "__main__":
    try:
        scraper = ScraperALRS()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")