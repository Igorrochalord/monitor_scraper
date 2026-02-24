import logging
import time
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor, as_completed

from playwright.sync_api import sync_playwright, TimeoutError
from bs4 import BeautifulSoup
from urllib3.util.retry import Retry
from urllib.parse import urljoin

# from utils.logger import setup_logger
from .utils.get_random_user_agent import get_random_user_agent
# from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href

from .connect_local import connect_db_localhost

import logging
import sys

def setup_logger(name="metrics_report", logfile="report.log", level=logging.INFO):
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

class Base:

    def __init__(self):
        LOGGER.debug("[Init] Conectando ao MongoDB...")
        self.client = connect_db_localhost(LOGGER)
        self.timer = 0.6  # intervalo entre páginas de listagem
        self.headers = {
            'User-Agent': get_random_user_agent(logging=LOGGER),
        }

        # Define as coleções no MongoDB
        database = self.client["database"]
        self.news_collection = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]

    def run(self):
        LOGGER.info("[Run] Iniciando TJRSScraper...")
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
                # fallback: últimos 2 dias
                cutoff = date.today() - timedelta(days=2)
                self.filterDate = datetime.combine(cutoff, datetime.min.time())
                LOGGER.warning("[Run] Data inválida no DB; usando últimos 2 dias como filtro.")
        self.scrape_news()
        LOGGER.info("[Run] Execução finalizada.")
    
    # def scrape_news_content(self, content_data, news_data=None):
    #     """
    #     Faz GET na URL da notícia para extrair o conteúdo principal.
    #     Seleciona o segundo <div class="views-element-container">, se existir,
    #     e extrai o texto limpo.
    #     """
    #     try:
    #         url = content_data["url"]
    #         LOGGER.info(f"[scrape_news_content] GET {url}")
    #         response = self.session.get(url, allow_redirects=True, headers=self.headers, timeout=(10, 30))

    #         LOGGER.debug(f"[scrape_news_content] Código de status: {response.status_code}")

    #         if response.status_code != 200:
    #             LOGGER.error(f"[scrape_news_content] HTTP inesperado {response.status_code} para {url}")
    #             content_data["description"] = ""
    #             return content_data

    #         soup = BeautifulSoup(response.text, "html.parser")
    #         conteudo_container = soup.find("div", class_="group-footer")
    #         if conteudo_container:
    #             resumo = conteudo_container.find("div", class_="field--type-text-with-summary")
    #             if resumo:
    #                 # Extrai URLs de qualquer tag com fonte de imagem e remove-as do container
    #                 images = extract_images_href(
    #                     soup_container_conteudo=resumo, 
    #                     base_url=BASE_URL, 
    #                     session=self.session,
    #                     logging=LOGGER
    #                 )
    #                 content_data["images"] = images
    #                 LOGGER.debug(f"[scrape_news_content] URLs de imagens extraídas: {images}")
    #                 if news_data is not None:
    #                     news_data["images"] = images

    #                 # depois limpe tudo:
    #                 cleaned = soup_clean_container_conteudo_noticia(soup_container_conteudo=resumo, logging=LOGGER)

    #                 # manter o HTML interno:
    #                 content_data["description"] = cleaned.decode_contents()
    #                 LOGGER.debug(f"[scrape_news_content] Descrição extraída de group-footer: {len(content_data['description'])} caracteres")

    #                 if news_data is not None:
    #                     news_data["description"] = cleaned.decode_contents()
    #             else:
    #                 LOGGER.warning("[scrape_news_content] Não encontrou div.field--type-text-with-summary dentro de group-footer")
    #                 content_data["description"] = ""
    #         else:
    #             LOGGER.warning(f"[scrape_news_content] Não encontrou div.group-footer na url {url}")
    #             content_data["description"] = ""

    #         return content_data

    #     except Exception as e:
    #         LOGGER.error(f"[scrape_news_content] Erro em {content_data['url']}: {e}", exc_info=True)
    #         content_data["description"] = ""
    #         return content_data

    def scrape_news(self):
        """
        Raspagem dinâmica das listagens de notícias do TRF2 com Playwright.
        Interrompe apenas após processar todas as notícias novas e, então,
        caso encontre uma notícia antiga já gravada, encerra a paginação.
        """
        LOGGER.info("[scrape_news] Iniciando scraping de listagem de notícias com Playwright...")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page()
            page.set_default_navigation_timeout(60000)
            page.set_extra_http_headers(self.headers)

            try:
                page.goto(f"{BASE_URL}/noticias", timeout=60000)
                LOGGER.info("[scrape_news] Página inicial carregada.")
            except TimeoutError:
                LOGGER.error("[scrape_news] Timeout ao carregar a página inicial. Abortando.")
                browser.close()
                return

            seen_items = set()
            pagina_num = 1

            while True:
                LOGGER.info(f"[scrape_news] Processando listagem, página {pagina_num}...")
                time.sleep(1)  # garante carregamento completo

                soup = BeautifulSoup(page.content(), "html.parser")
                LOGGER.warning(f"[scrape_news] Soup carregado com pasge content do driver...")
                # 1) Encontra o root da área principal
                root = soup.select_one("div.conteudo-principal")
                if not root:
                    LOGGER.warning("[scrape_news] Root '.conteudo-principal' NÃO encontrado. Encerrando.")
                    break

                # 2) Primeira div (em qualquer nível) dentro de .conteudo-principal
                #    que possua as duas classes: v-col-md-8 e v-col-12
                container = root.select_one("div.v-col-md-8.v-col-12")

                # 2b) Fallback sem CSS AND (caso a versão do soupsieve seja antiga)
                if not container:
                    container = next(
                        (
                            d for d in root.find_all("div")
                            if d.has_attr("class") and {"v-col-md-8", "v-col-12"}.issubset(set(d["class"]))
                        ),
                        None
                    )

                if not container:
                    LOGGER.warning("[scrape_news] Container principal das notícias NÃO encontrado.")
                    break

                LOGGER.info(f"[scrape_news] Container principal das notícias encontrado :>> {container}")
            
                noticias_rows = container.select("div.v-row.mb-2.noticias")
                LOGGER.info(f"[scrape_news] Encontradas {len(noticias_rows)} noticias nesta página.")

                # itens_para_scrap = []
                # stop_pagination = False

                # for idx, row in enumerate(noticias_rows, start=1):
                #     time_tag = row.find("time")
                #     link_tag = row.find("a", href=True)
                #     if not time_tag or not link_tag:
                #         continue

                #     raw_date = time_tag["datetime"].strip()
                #     try:
                #         noticia_datetime = datetime.fromisoformat(raw_date).replace(tzinfo=None)
                #     except Exception as e:
                #         LOGGER.warning(f"[scrape_news] Data inválida '{raw_date}': {e}")
                #         continue

                #     href = link_tag["href"].strip()
                #     full_url = href if href.startswith("http") else urljoin(BASE_URL, href)

                #     if full_url in seen_items:
                #         continue
                #     seen_items.add(full_url)

                #     LOGGER.debug(
                #         f"[scrape_news] Comparando datas: noticia={noticia_datetime}  filtro={self.filterDate_datetime}"
                #     )
                #     exists = self.news_collection.find_one({"url": full_url})

                #     # Se já existe e for antiga, sinaliza para parar depois
                #     if exists and noticia_datetime <= self.filterDate_datetime:
                #         LOGGER.info(
                #             "[scrape_news] Encontrou notícia já processada E anterior ao filtro; "
                #             "irá finalizar paginação após processar itens novos."
                #         )
                #         stop_pagination = True
                #         break

                #     # Se já existe mas for nova, apenas pula
                #     if exists:
                #         LOGGER.info(f"[scrape_news] Já existe no DB (nova): {full_url}")
                #         continue

                #     # É efetivamente nova: adiciona para scrap de conteúdo
                #     title = link_tag.get_text(strip=True)
                #     LOGGER.info(f"[scrape_news] [{idx}] {title} | {raw_date} | {full_url}")

                #     news_data = {
                #         "url": full_url,
                #         "title": title,
                #         "date": noticia_datetime,
                #         "date_str": raw_date,
                #         "origem": "trf2",
                #         "description": "",
                #         "images": []
                #     }

                #     content_data = {
                #         "url": full_url,
                #         "title": title,
                #         "date": noticia_datetime,
                #         "date_str": raw_date,
                #         "origem": "trf2",
                #         "description": "",
                #         "images": []
                #     }

                #     itens_para_scrap.append((content_data, news_data))


                # # Processa todas as notícias novas em paralelo
                # if itens_para_scrap:
                #     with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                #         future_to_news = {
                #             executor.submit(self.scrape_news_content, c, n): n
                #             for c, n in itens_para_scrap
                #         }
                #         for future in as_completed(future_to_news):
                #             news_data = future_to_news[future]
                #             content_data = future.result()
                #             url = news_data["url"]
                #             self.news_collection.update_one({"url": url}, {"$set": news_data}, upsert=True)
                #             self.content_collection.update_one({"url": url}, {"$set": content_data}, upsert=True)
                #             LOGGER.info(f"[scrape_news] Inserido/atualizado no DB: {url}")

                # # Se sinalizou parada, encerra aqui
                # if stop_pagination:
                #     browser.close()
                #     LOGGER.info("[scrape_news] Paginação encerrada conforme flag de parada.")
                #     return

                # # Caso contrário, tenta avançar página
                # next_link = page.query_selector("a[rel='next']")
                # if not next_link:
                #     LOGGER.info("[scrape_news] Sem link 'Próxima'. Scraping concluído.")
                #     break

                # active_li = page.query_selector("li.page-item.active span.page-link")
                # if not active_li:
                #     LOGGER.error("[scrape_news] Não encontrou página ativa. Abortando paginação.")
                #     break
                # current_page = int(active_li.inner_text().strip())

                # next_link.click()
                # LOGGER.info(f"[scrape_news] Indo para página {current_page + 1}.")
                # page.wait_for_function(
                #     "(prev) => document.querySelector('li.page-item.active span.page-link') && "
                #     "parseInt(document.querySelector('li.page-item.active span.page-link').textContent) !== prev",
                #     arg=current_page,
                #     timeout=20000
                # )

                time.sleep(self.timer)
                pagina_num += 1

            browser.close()
            LOGGER.info("[scrape_news] Browser fechado. Scraping concluído.")

if __name__ == "__main__":
    scraper = Base()
    scraper.run()
