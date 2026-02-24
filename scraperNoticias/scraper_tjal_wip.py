import logging
import time
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor, as_completed

from playwright.sync_api import sync_playwright, TimeoutError
from bs4 import BeautifulSoup
from urllib3.util.retry import Retry
from urllib.parse import urljoin

# from utils.logger import setup_logger
from utils.get_random_user_agent import get_random_user_agent
# from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href

from connect_local import connect_db_localhost

import logging
import sys

def setup_logger(name="scraper_tjal", logfile="scraper_tjal.log", level=logging.INFO):
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    if not logger.handlers:
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        

        if logfile:
            file_handler = logging.FileHandler(logfile)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        
    return logger

LOGGER = setup_logger(
    name='scraper_tjal', 
    logfile='scraper_tjal.log', 
    level=logging.DEBUG
)

BASE_URL = "https://www.tjal.jus.br"
MAX_WORKERS = 5
NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION=210

import re
import time
import requests
from datetime import datetime, date, timedelta
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

# ======= Constantes da API =======
BASE_API = "https://noticias.tjal.jus.br/api/portal"
LIST_ENDPOINT = f"{BASE_API}/noticias"
DETAIL_ENDPOINT_TMPL = BASE_API + "/noticias/{id}"  # tenta pegar conteúdo detalhado
PUBLIC_NEWS_URL_TMPL = "https://noticias.tjal.jus.br/portal/noticias/{slug}"  # ajuste se necessário

# Coloque em variável de ambiente em produção
API_KEY = "70a9fec550fb7e6a07327ab1f0260be831cfa235091a127bc753fc1b6253bfed323368b9c182c696"

# ======= Classe =======
class Base:

    def __init__(self):
        LOGGER.debug("[Init] Conectando ao MongoDB...")
        self.client = connect_db_localhost(LOGGER)
        self.timer = 0.6  # intervalo entre páginas de listagem

        # Define as coleções no MongoDB
        database = self.client["database"]
        self.news_collection = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]

        # sessão HTTP com retries
        self.session = self._make_session()

    # -------- Sessão HTTP / retries --------
    def _make_session(self):
        s = requests.Session()
        retries = Retry(
            total=5,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
            raise_on_status=False,
        )
        s.mount("https://", HTTPAdapter(max_retries=retries))
        # Headers: mantenho origin/referer pois o backend pode validar
        s.headers.update({
            "accept": "application/json, text/plain, */*",
            "user-agent": get_random_user_agent(logging=LOGGER),
            "api-key": API_KEY,
            "origin": "https://www.tjal.jus.br",
            "referer": "https://www.tjal.jus.br/",
            "connection": "keep-alive",
        })
        return s

    # -------- Utilidades --------
    @staticmethod
    def _parse_dt_br(dt_str: str) -> datetime:
        # Ex.: "18/08/2025 19:40"
        return datetime.strptime(dt_str.strip(), "%d/%m/%Y %H:%M")

    @staticmethod
    def _extract_id_from_capa(capa_url: str):
        # Ex.: https://noticias.tjal.jus.br/api/portal/noticias/23941/capa
        if not capa_url:
            return None
        m = re.search(r"/(\d+)/capa(?:\?.*)?$", capa_url)
        return int(m.group(1)) if m else None

    def _fetch_detail_html(self, news_id: int) -> str:
        """
        Tenta buscar o detalhe da notícia para obter HTML/descrição.
        Como o schema exato pode variar, usamos heurísticas de chaves.
        """
        if not news_id:
            return ""
        url = DETAIL_ENDPOINT_TMPL.format(id=news_id)
        try:
            resp = self.session.get(url, timeout=30)
            if resp.status_code != 200:
                LOGGER.warning(f"[_fetch_detail_html] HTTP {resp.status_code} em {url}")
                return ""
            data = resp.json() or {}

            # heurística de campos possíveis para o corpo em HTML
            for key in ("conteudo_html", "conteudo", "texto", "body", "descricao_html", "descricao"):
                html = data.get(key)
                if isinstance(html, str) and html.strip():
                    return html
            return ""
        except Exception as e:
            LOGGER.error(f"[_fetch_detail_html] Erro em {url}: {e}", exc_info=True)
            return ""

    # -------- Orquestração --------
    def run(self):
        LOGGER.info("[Run] Iniciando TJRSScraper (via API TJAL)...")
        count = self.news_collection.count_documents({'origem': 'tjal'})

        if count == 0:
            # primeira execução: busca notícias dos últimos NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION dias
            cutoff = date.today() - timedelta(days=NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION)
            self.filterDate = datetime.combine(cutoff, datetime.min.time())
            LOGGER.info(f"[Run] Primeira execução: raspando notícias desde {self.filterDate:%Y-%m-%d}")
        else:
            # incremental: pega a última data salva
            last = self.news_collection.find_one({'origem': 'tjal'}, sort=[('date', -1)])
            if last and isinstance(last.get('date'), datetime):
                self.filterDate = last['date']
                LOGGER.info(f"[Run] Execução incremental desde {self.filterDate!r}")
            else:
                cutoff = date.today() - timedelta(days=2)
                self.filterDate = datetime.combine(cutoff, datetime.min.time())
                LOGGER.warning("[Run] Data inválida no DB; usando últimos 2 dias como filtro.")

        self.scrape_news()  # agora usa API, não Selenium
        LOGGER.info("[Run] Execução finalizada.")

    # -------- Coletor via API --------
    def scrape_news(self):
        """
        Coleta da listagem de notícias do TJAL via endpoint JSON.
        Pagina até não haver itens novos. Aplica filtro por data (self.filterDate).
        """
        LOGGER.info("[scrape_news] Iniciando coleta via API...")
        page = 1
        total_upserts = 0

        while True:
            try:
                params = {"page": page, "titulo": ""}
                resp = self.session.get(LIST_ENDPOINT, params=params, timeout=30)
                if resp.status_code != 200:
                    LOGGER.error(f"[scrape_news] HTTP {resp.status_code} em {LIST_ENDPOINT} page={page}. Encerrando.")
                    break

                payload = resp.json() or {}
                items = payload.get("data") or []
                if not items:
                    LOGGER.info(f"[scrape_news] Página {page} vazia. Encerrando.")
                    break

                LOGGER.info(f"[scrape_news] Página {page} retornou {len(items)} itens.")

                page_new = 0
                stop_by_date = False

                for it in items:
                    try:
                        titulo = (it.get("titulo") or "").strip()
                        subtitulo = (it.get("subtitulo") or "").strip()
                        slug = (it.get("slug") or "").strip().strip("/")
                        capa = (it.get("capa") or "").strip()
                        categoria = (it.get("categoria") or "").strip()
                        dt_str = (it.get("data_hora_publicacao") or "").strip()
                        if not dt_str or not titulo:
                            continue

                        dt_publicacao = self._parse_dt_br(dt_str)

                        # Filtro de data: apenas > self.filterDate
                        if dt_publicacao <= self.filterDate:
                            stop_by_date = True
                            continue

                        # URL pública (ajuste o template se necessário)
                        public_url = PUBLIC_NEWS_URL_TMPL.format(slug=slug) if slug else None

                        # Documento de listagem
                        images = [capa] if capa else []
                        doc_listagem = {
                            "url": public_url,
                            "slug": slug,
                            "title": titulo,
                            "subtitle": subtitulo,
                            "date": dt_publicacao,
                            "date_str": dt_str,
                            "category": categoria,
                            "origem": "tjal",
                            "images": images
                        }

                        # Upsert na coleção de notícias
                        filtro = {"slug": slug} if slug else {"url": public_url}
                        self.news_collection.update_one(filtro, {"$set": doc_listagem}, upsert=True)

                        # Busca detalhe (opcional) para descrição HTML
                        news_id = self._extract_id_from_capa(capa)
                        descricao_html = self._fetch_detail_html(news_id) if news_id else ""

                        # Documento de conteúdo
                        doc_conteudo = {
                            "url": public_url,
                            "slug": slug,
                            "title": titulo,
                            "date": dt_publicacao,
                            "date_str": dt_str,
                            "origem": "tjal",
                            "description": descricao_html,
                            "images": images
                        }
                        self.noticias_conteudo.update_one(filtro, {"$set": doc_conteudo}, upsert=True)

                        page_new += 1
                        total_upserts += 1

                        LOGGER.info(f"[scrape_news] Upsert OK (slug={slug or '—'}) | {dt_publicacao} | {public_url}")

                    except Exception as e_item:
                        LOGGER.error(f"[scrape_news] Erro ao processar item da página {page}: {e_item}", exc_info=True)
                        continue

                # Paradas
                if page_new == 0:
                    LOGGER.info(f"[scrape_news] Página {page} sem novos itens. Encerrando.")
                    break

                if stop_by_date:
                    LOGGER.info("[scrape_news] Itens antigos encontrados (<= filtro). Encerrando paginação.")
                    break

                page += 1
                time.sleep(self.timer)

            except Exception as e_page:
                LOGGER.error(f"[scrape_news] Erro na página {page}: {e_page}", exc_info=True)
                break

        LOGGER.info(f"[scrape_news] Finalizado. Upserts: {total_upserts}.")

if __name__ == "__main__":
    scraper = Base()
    scraper.run()
