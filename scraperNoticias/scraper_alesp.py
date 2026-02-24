import requests
from bs4 import BeautifulSoup
import pymongo
import time
import logging
import random
from datetime import datetime, timedelta, date
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from concurrent.futures import ThreadPoolExecutor, as_completed

from utils.logger import setup_logger
from utils.get_random_user_agent import get_random_user_agent
from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href

from connect_local import connect_db_localhost

LOGGER = setup_logger(
    name='scraper_alesp', 
    logfile='scraper_alesp.log', 
    level=logging.DEBUG
)

MAX_WORKERS = 10
BASE_URL = "https://www.al.sp.gov.br"

class AlSpScraper:

    def __init__(self):
        LOGGER.debug("[Init] Conectando ao banco de dados...")
        self.client = connect_db_localhost(LOGGER)
        self.timer = 0.6
        self.headers = {
            "User-Agent": get_random_user_agent(LOGGER),
        }
        # Construir session com retries e backoff
        self.session = self._build_session()
        LOGGER.debug("[Init] Sessão HTTP construída com retries/backoff")

        # Define as coleções no MongoDB
        database = self.client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]

    def _build_session(self):
        session = requests.Session()
        retries = Retry(
            total=3,
            backoff_factor=1,                # 1s, 2s, 4s…
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"]
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        LOGGER.debug("[BuildSession] HTTPAdapter montado com Retry")
        return session

    def run(self):
        """
        Inicia o processo de scraping.
        Define a data de filtro (incremental ou primeira execução)
        e chama scrape_listagem_noticias.
        """
        LOGGER.info("[Run] Iniciando execução do TRF2Scraper...")

        count = self.noticias.count_documents({'origem': 'alesp'})
        LOGGER.info(f"[Run] Notícias já salvas: {count}")

        if count == 0:
            # Primeira execução: pega últimos 360 dias
            cutoff_date = date.today() - timedelta(days=360)
            self.filterDate_datetime = datetime.combine(cutoff_date, datetime.min.time())
            LOGGER.info("[Run] Primeira execução detectada. Raspando últimos 360 dias...")
        else:
            # Incremental: pega a data da última notícia salva
            last = self.noticias.find_one({'origem': 'alesp'}, sort=[("date", -1)])
            if last and isinstance(last.get("date"), datetime):
                self.filterDate_datetime = last["date"]
                LOGGER.info(f"[Run] Execução incremental: raspando desde {self.filterDate_datetime!r}")
                LOGGER.info(f"[Run] Execução incremental para: {last['title']}")
            else:
                # fallback seguro
                cutoff_date = date.today() - timedelta(days=2)
                self.filterDate_datetime = datetime.combine(cutoff_date, datetime.min.time())
                LOGGER.warning("[Run] Não foi possível ler última data do DB; usando últimos 2 dias como filtro.")

        LOGGER.debug(f"[Run] Filter datetime configurado: {self.filterDate_datetime}")
        self.scrape_listagem_noticias()
        LOGGER.info("[Run] Execução finalizada.")

    def scrap_conteudo_noticia(self, noticias_conteudo, noticias=None):
        try:
            LOGGER.info(f"[scrap_conteudo_noticia] GET {noticias_conteudo['url']}")
            response = self.session.get(noticias_conteudo['url'], headers=self.headers, timeout=(5, 30))
            LOGGER.debug(f"[scrap_conteudo_noticia] Código de status da resposta: {response.status_code}")
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")

            conteudo_container = soup.find("div", id="conteudo")
            if not conteudo_container:
                LOGGER.warning(f"[scrap_conteudo_noticia] '#conteudo' não encontrado em {noticias_conteudo['url']}")
                noticias_conteudo["description"] = ""
                return noticias_conteudo
            LOGGER.debug("[scrap_conteudo_noticia] Found 'div#conteudo'")

            conteudo_container = conteudo_container.select_one("div.row > div.col-lg-8")
            if not conteudo_container:
                LOGGER.warning(f"[scrap_conteudo_noticia] Estrutura interna não encontrada em {noticias_conteudo['url']}")
                noticias_conteudo["description"] = ""
                return noticias_conteudo
            LOGGER.debug("[scrap_conteudo_noticia] Found 'div.row > div.col-lg-8'")

            # Extrai URLs de qualquer tag com fonte de imagem e remove-as do container
            images = extract_images_href(
                soup_container_conteudo=conteudo_container, 
                base_url=BASE_URL, 
                session=self.session,
                logging=LOGGER
            )
            noticias_conteudo["images"] = images
            LOGGER.debug(f"[scrap_conteudo_noticia] URLs de imagens extraídas: {images}")
            if noticias is not None:
                noticias["images"] = images
            
            cleaned = soup_clean_container_conteudo_noticia(soup_container_conteudo=conteudo_container, logging=LOGGER)

            # Após remover tags de imagem, obtém o HTML restante
            noticias_conteudo["description"] = cleaned.decode_contents()
            LOGGER.debug(f"[scrap_conteudo_noticia] Descrição extraída de group-footer: {len(noticias_conteudo['description'])} caracteres")
            if noticias is not None:
                noticias["description"] = cleaned.decode_contents()

            return noticias_conteudo

        except Exception as e:
            LOGGER.error(f"[scrap_conteudo_noticia] Erro em {noticias_conteudo['url']}: {e}")
            noticias_conteudo["description"] = ""
            return noticias_conteudo

    def scrape_listagem_noticias(self):
        LOGGER.info("[scrape_listagem_noticias] Iniciando scraping de listagem com threads...")
        pagina = 0

        while True:
            list_url = f"{BASE_URL}/noticias/?inicio={pagina}&fim={pagina+20}"
            LOGGER.info(f"[scrape_listagem_noticias] GET {list_url}")

            try:
                resp = self.session.get(list_url, headers=self.headers, timeout=(5,15))
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, 'html.parser')
                cards = soup.find_all('div', class_='card-body')
                LOGGER.info(f"[scrape_listagem_noticias] {len(cards)} cards encontrados")

                if not cards:
                    LOGGER.info("[scrape_listagem_noticias] Sem cards — finalizando.")
                    break

                stop = False
                tasks = []
                for idx, card in enumerate(cards, start=1):
                    date_tag = card.find('label', class_='data-publicacao')
                    link_el = card.find('h6', class_='card-text')
                    link_tag = link_el.find('a') if link_el else None

                    if not (date_tag and link_tag):
                        LOGGER.warning(f"[scrape_listagem_noticias] Card {idx} incompleto — pulando")
                        continue

                    raw_date = date_tag.get_text(strip=True).replace('Publicado em:','').strip()
                    try:
                        noticia_dt = datetime.strptime(raw_date, '%d/%m/%Y %H:%M')
                    except Exception as ve:
                        LOGGER.warning(f"[scrape_listagem_noticias] Data inválida '{raw_date}': {ve}")
                        continue

                    full_url = BASE_URL + link_tag['href']
                    exists = self.noticias.find_one({'url': full_url, 'origem': 'alesp'})

                    # critério de parada: antiga já processada
                    if exists and noticia_dt <= self.filterDate_datetime:
                        LOGGER.info(f"[scrape_listagem_noticias] Notícia antiga já processada ({noticia_dt} ≤ {self.filterDate_datetime}) — encerrando.")
                        stop = True
                        break

                    # Se já existir mas for nova, apenas pular
                    if exists:
                        LOGGER.info(f"[scrape_listagem_noticias] Já existe no DB (nova): {full_url}")
                        continue

                    # agendar scraping de conteúdo
                    title = link_tag.get_text(strip=True)
                    LOGGER.info(f"[scrape_listagem_noticias] [{idx}] {title} | {raw_date} | {full_url}")
                    noticias = {
                        'url': full_url,
                        'title': title,
                        'date': noticia_dt,
                        'date_str': raw_date,
                        'origem': 'alesp',
                        'images': []
                    }
                    noticias_conteudo = {
                        'url': full_url,
                        "title": title,
                        'date': noticia_dt,
                        "date_str": raw_date,
                        "origem": "alesp",
                        "images": []
                    }

                    tasks.append((noticias_conteudo, noticias))

                # processar todas as tarefas agendadas
                if tasks:
                    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                        futures = {executor.submit(self.scrap_conteudo_noticia, c, n): n for c, n in tasks}
                        for future in as_completed(futures):
                            noticias = futures[future]
                            noticias_conteudo = future.result()
                            self.noticias.update_one({'url': noticias['url']}, {'$set': noticias}, upsert=True)
                            self.noticias_conteudo.update_one({'url': noticias['url']}, {'$set': noticias_conteudo}, upsert=True)
                            LOGGER.info(f"[scrape_listagem_noticias] Inserido/atualizado: {noticias['url']}")

                if stop:
                    break

                pagina += 20
                LOGGER.info(f"[scrape_listagem_noticias] Dormindo {self.timer}s antes da próxima página")
                time.sleep(self.timer)

            except Exception as e:
                LOGGER.error(f"[scrape_listagem_noticias] Erro ao acessar {list_url}: {e}")
                break

        LOGGER.info("[scrape_listagem_noticias] Concluído.")

if __name__ == "__main__":
    scraper = AlSpScraper()
    scraper.run()
