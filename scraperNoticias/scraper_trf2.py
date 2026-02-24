import logging
import time
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from playwright.sync_api import sync_playwright, TimeoutError
from bs4 import BeautifulSoup, Comment
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import urljoin

from utils.logger import setup_logger
from utils.get_random_user_agent import get_random_user_agent
from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href

from connect_local import connect_db_localhost

LOGGER = setup_logger(
    name='scraper_trf2', 
    logfile='scraper_trf2.log', 
    level=logging.DEBUG
)

BASE_URL = "https://www.trf2.jus.br"
MAX_WORKERS = 10

class TRF2Scraper:
    """
    Classe de scraping para o site de notícias do TRF2.
    Segue o padrão da implementação EmbrapaScraper,
    mas utiliza Playwright para carregar listagens dinâmicas.
    """

    def __init__(self):
        LOGGER.debug("[Init] Conectando ao MongoDB...")
        self.client = connect_db_localhost(LOGGER)
        self.timer = 0.6  # intervalo entre páginas de listagem
        self.headers = {"User-Agent": get_random_user_agent(logging=LOGGER)}
        LOGGER.debug(f"[Init] Headers iniciais: {self.headers}")

        # Construir session com retries e backoff
        self.session = self._build_session()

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
        return session

    def run(self):
        """
        Inicia o processo de scraping.
        Define a data de filtro (incremental ou primeira execução)
        e chama scrape_listagem_noticias.
        """
        LOGGER.info("[Run] Iniciando execução do TRF2Scraper...")

        count = self.noticias.count_documents({'origem': 'trf2'})
        LOGGER.info(f"[Run] Notícias já salvas: {count}")

        if count == 0:
            # Primeira execução: pega últimos 360 dias
            cutoff_date = date.today() - timedelta(days=360)
            self.filterDate_datetime = datetime.combine(cutoff_date, datetime.min.time())
            LOGGER.info("[Run] Primeira execução detectada. Raspando últimos 360 dias...")
        else:
            # Incremental: pega a data da última notícia salva
            last = self.noticias.find_one({'origem': 'trf2'}, sort=[("date", -1)])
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
        """
        Faz GET na URL da notícia para extrair o conteúdo principal.
        Seleciona o segundo <div class="views-element-container">, se existir,
        e extrai o texto limpo.
        """
        try:
            url = noticias_conteudo["url"]
            LOGGER.info(f"[scrap_conteudo_noticia] GET {url}")
            response = self.session.get(url, allow_redirects=True, headers=self.headers, timeout=(10, 30))

            LOGGER.debug(f"[scrap_conteudo_noticia] Código de status: {response.status_code}")

            if response.status_code != 200:
                LOGGER.error(f"[scrap_conteudo_noticia] HTTP inesperado {response.status_code} para {url}")
                noticias_conteudo["description"] = ""
                return noticias_conteudo

            soup = BeautifulSoup(response.text, "html.parser")
            conteudo_container = soup.find("div", class_="group-footer")
            if conteudo_container:
                resumo = conteudo_container.find("div", class_="field--type-text-with-summary")
                if resumo:
                    # Extrai URLs de qualquer tag com fonte de imagem e remove-as do container
                    images = extract_images_href(
                        soup_container_conteudo=resumo, 
                        base_url=BASE_URL, 
                        session=self.session,
                        logging=LOGGER
                    )
                    noticias_conteudo["images"] = images
                    LOGGER.debug(f"[scrap_conteudo_noticia] URLs de imagens extraídas: {images}")
                    if noticias is not None:
                        noticias["images"] = images

                    # depois limpe tudo:
                    cleaned = soup_clean_container_conteudo_noticia(soup_container_conteudo=resumo, logging=LOGGER)

                    # manter o HTML interno:
                    noticias_conteudo["description"] = cleaned.decode_contents()
                    LOGGER.debug(f"[scrap_conteudo_noticia] Descrição extraída de group-footer: {len(noticias_conteudo['description'])} caracteres")

                    if noticias is not None:
                        noticias["description"] = cleaned.decode_contents()
                else:
                    LOGGER.warning("[scrap_conteudo_noticia] Não encontrou div.field--type-text-with-summary dentro de group-footer")
                    noticias_conteudo["description"] = ""
            else:
                LOGGER.warning(f"[scrap_conteudo_noticia] Não encontrou div.group-footer na url {url}")
                noticias_conteudo["description"] = ""

            return noticias_conteudo

        except Exception as e:
            LOGGER.error(f"[scrap_conteudo_noticia] Erro em {noticias_conteudo['url']}: {e}", exc_info=True)
            noticias_conteudo["description"] = ""
            return noticias_conteudo

    def scrape_listagem_noticias(self):
        """
        Raspagem dinâmica das listagens de notícias do TRF2 com Playwright.
        Interrompe apenas após processar todas as notícias novas e, então,
        caso encontre uma notícia antiga já gravada, encerra a paginação.
        """
        LOGGER.info("[scrape_listagem_noticias] Iniciando scraping de listagem de notícias com Playwright...")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_default_navigation_timeout(60000)
            page.set_extra_http_headers(self.headers)

            try:
                page.goto(f"{BASE_URL}/trf2/tag-noticia/trf2", timeout=60000)
                LOGGER.info("[scrape_listagem_noticias] Página inicial carregada.")
            except TimeoutError:
                LOGGER.error("[scrape_listagem_noticias] Timeout ao carregar a página inicial. Abortando.")
                browser.close()
                return

            seen_items = set()
            pagina_num = 1

            while True:
                LOGGER.info(f"[scrape_listagem_noticias] Processando listagem, página {pagina_num}...")
                time.sleep(1)  # garante carregamento completo

                soup = BeautifulSoup(page.content(), "html.parser")
                candidates = soup.find_all("div", class_="views-element-container")
                best = max(candidates, key=lambda c: len(c.select("div.row.fiotopo")), default=None)
                if not best or len(best.select("div.row.fiotopo")) <= 10:
                    container = soup.select_one("div.view-content.row")
                    LOGGER.warning("[scrape_listagem_noticias] Fallback para 'div.view-content.row'.")
                else:
                    container = best

                if not container:
                    LOGGER.error("[scrape_listagem_noticias] Container de notícias não encontrado. Abortando.")
                    break

                rows = container.select("div.row.fiotopo")
                LOGGER.info(f"[scrape_listagem_noticias] Encontradas {len(rows)} linhas nesta página.")

                itens_para_scrap = []
                stop_pagination = False

                for idx, row in enumerate(rows, start=1):
                    time_tag = row.find("time")
                    link_tag = row.find("a", href=True)
                    if not time_tag or not link_tag:
                        continue

                    raw_date = time_tag["datetime"].strip()
                    try:
                        noticia_datetime = datetime.fromisoformat(raw_date).replace(tzinfo=None)
                    except Exception as e:
                        LOGGER.warning(f"[scrape_listagem_noticias] Data inválida '{raw_date}': {e}")
                        continue

                    href = link_tag["href"].strip()
                    full_url = href if href.startswith("http") else urljoin(BASE_URL, href)

                    if full_url in seen_items:
                        continue
                    seen_items.add(full_url)

                    LOGGER.debug(
                        f"[scrape_listagem_noticias] Comparando datas: noticia={noticia_datetime}  filtro={self.filterDate_datetime}"
                    )
                    exists = self.noticias.find_one({"url": full_url})

                    # Se já existe e for antiga, sinaliza para parar depois
                    if exists and noticia_datetime <= self.filterDate_datetime:
                        LOGGER.info(
                            "[scrape_listagem_noticias] Encontrou notícia já processada E anterior ao filtro; "
                            "irá finalizar paginação após processar itens novos."
                        )
                        stop_pagination = True
                        break

                    # Se já existe mas for nova, apenas pula
                    if exists:
                        LOGGER.info(f"[scrape_listagem_noticias] Já existe no DB (nova): {full_url}")
                        continue

                    # É efetivamente nova: adiciona para scrap de conteúdo
                    title = link_tag.get_text(strip=True)
                    LOGGER.info(f"[scrape_listagem_noticias] [{idx}] {title} | {raw_date} | {full_url}")

                    noticias = {
                        "url": full_url,
                        "title": title,
                        "date": noticia_datetime,
                        "date_str": raw_date,
                        "origem": "trf2",
                        "description": "",
                        "images": []
                    }

                    noticias_conteudo = {
                        "url": full_url,
                        "title": title,
                        "date": noticia_datetime,
                        "date_str": raw_date,
                        "origem": "trf2",
                        "description": "",
                        "images": []
                    }

                    itens_para_scrap.append((noticias_conteudo, noticias))

                # Processa todas as notícias novas em paralelo
                if itens_para_scrap:
                    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                        future_to_news = {
                            executor.submit(self.scrap_conteudo_noticia, c, n): n
                            for c, n in itens_para_scrap
                        }
                        for future in as_completed(future_to_news):
                            noticias = future_to_news[future]
                            noticias_conteudo = future.result()
                            url = noticias["url"]
                            self.noticias.update_one({"url": url}, {"$set": noticias}, upsert=True)
                            self.noticias_conteudo.update_one({"url": url}, {"$set": noticias_conteudo}, upsert=True)
                            LOGGER.info(f"[scrape_listagem_noticias] Inserido/atualizado no DB: {url}")

                # Se sinalizou parada, encerra aqui
                if stop_pagination:
                    browser.close()
                    LOGGER.info("[scrape_listagem_noticias] Paginação encerrada conforme flag de parada.")
                    return

                # Caso contrário, tenta avançar página
                next_link = page.query_selector("a[rel='next']")
                if not next_link:
                    LOGGER.info("[scrape_listagem_noticias] Sem link 'Próxima'. Scraping concluído.")
                    break

                active_li = page.query_selector("li.page-item.active span.page-link")
                if not active_li:
                    LOGGER.error("[scrape_listagem_noticias] Não encontrou página ativa. Abortando paginação.")
                    break
                current_page = int(active_li.inner_text().strip())

                next_link.click()
                LOGGER.info(f"[scrape_listagem_noticias] Indo para página {current_page + 1}.")
                page.wait_for_function(
                    "(prev) => document.querySelector('li.page-item.active span.page-link') && "
                    "parseInt(document.querySelector('li.page-item.active span.page-link').textContent) !== prev",
                    arg=current_page,
                    timeout=20000
                )
                time.sleep(self.timer)
                pagina_num += 1

            browser.close()
            LOGGER.info("[scrape_listagem_noticias] Browser fechado. Scraping concluído.")

if __name__ == "__main__":
    scraper = TRF2Scraper()
    scraper.run()
