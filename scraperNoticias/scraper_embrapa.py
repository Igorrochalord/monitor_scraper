import logging
import time
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup
import pymongo
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import urljoin

from utils.logger import setup_logger
from utils.get_random_user_agent import get_random_user_agent
from connect_local import connect_db_localhost
from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href

LOGGER = setup_logger(
    name='scraper_embrapa', 
    logfile='scraper_embrapa.log', 
    level=logging.DEBUG
)

MAX_WORKERS = 10
BASE_URL = "https://www.embrapa.br"
QTDE_DIAS_RETROCEDER_NA_PRIMEIRA_EXEC = 360 # Até 1 ano atrás.

class EmbrapaScraper:
    """
    Classe adaptada a partir do padrão da segunda implementação (AlSpScraper),
    mas voltada ao site de notícias da Embrapa.
    """

    def __init__(self):
        LOGGER.debug("[Init] Conectando ao banco de dados...")
        self.client = connect_db_localhost(logging=LOGGER)
        self.timer = 0.6
        self.headers = {
            "User-Agent": get_random_user_agent(logging=LOGGER),
        }
        LOGGER.debug(f"[Init] Headers iniciais: {self.headers}")
        LOGGER.debug("[Init] Construindo sessão HTTP com retries/backoff...")
        self.session = self._build_session()
        LOGGER.debug("[Init] Sessão HTTP construída com sucesso.")

        # Define as coleções no MongoDB
        database = self.client["database"]
        self.noticias = database["noticias"]
        self.noticias_conteudo = database["noticias_conteudo"]

    def _build_session(self):
        session = requests.Session()
        retries = Retry(
            total=5,
            connect=5,
            read=5,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
            raise_on_status=False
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
        LOGGER.info("[Run] Iniciando execução do EmbrapaScraper...")

        count = self.noticias.count_documents({'origem': 'embrapa'})
        LOGGER.info(f"[Run] Notícias já salvas: {count}")

        if count == 0:
            # Primeira execução
            cutoff_date = date.today() - timedelta(days=QTDE_DIAS_RETROCEDER_NA_PRIMEIRA_EXEC)
            self.filterDate_datetime = datetime.combine(cutoff_date, datetime.min.time())
            LOGGER.info(f"[Run] Primeira execução detectada. Raspando últimos {QTDE_DIAS_RETROCEDER_NA_PRIMEIRA_EXEC} dias...")
        else:
            # Incremental: pega a data da última notícia salva
            last = self.noticias.find_one({'origem': 'embrapa'}, sort=[("date", -1)])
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

    def scrap_conteudo_noticia(self, content_data, news_data=None):
        try:
            url = content_data["url"]
            LOGGER.info(f"[scrap_conteudo_noticia] GET (sem redirect) {url}")
            # Desabilita follow-redirects para capturar possível redirecionamento para cadastro
            response = self.session.get(url, headers=self.headers, timeout=(10, 30), allow_redirects=False)
            LOGGER.debug(f"[scrap_conteudo_noticia] Código de status (sem redirect): {response.status_code}")

            if response.status_code in (301, 302):
                location = response.headers.get("Location", "")
                LOGGER.warning(f"[scrap_conteudo_noticia] Redirect detectado: {response.status_code} -> {location}")
                if "cadastro" in location:
                    LOGGER.warning(f"[scrap_conteudo_noticia] URL redireciona para cadastro. Pulando: {url}")
                    # Optamos por retornar content_data com description vazia
                    content_data["description"] = [""]
                    return content_data
                else:
                    # Segue manualmente quando o redirect não for para cadastro
                    LOGGER.info(f"[scrap_conteudo_noticia] Seguindo redirect manualmente para: {location}")
                    response = self.session.get(location, headers=self.headers, timeout=(10, 30))

            if response.status_code != 200:
                LOGGER.error(f"[scrap_conteudo_noticia] HTTP inesperado {response.status_code} para {url}")
                content_data["description"] = [""]
                return content_data

            soup = BeautifulSoup(response.text, "html.parser")

            conteudo_container = soup.find("div", class_="conteudo-noticia")
            if not conteudo_container:
                LOGGER.warning(f"[scrap_conteudo_noticia] 'div.conteudo-noticia' não encontrado em {url}")
                content_data["description"] = [""]
                return content_data
            LOGGER.debug("[scrap_conteudo_noticia] Encontrado 'div.conteudo-noticia'")

            # Extrai URLs de qualquer tag com fonte de imagem e remove-as do container
            images = extract_images_href(
                soup_container_conteudo=conteudo_container, 
                base_url=BASE_URL, 
                session=self.session,
                logging=LOGGER
            )
            
            content_data["images"] = images
            LOGGER.debug(f"[scrap_conteudo_noticia] URLs de imagens extraídas: {images}")
            if news_data is not None:
                news_data["images"] = images

            cleaned = soup_clean_container_conteudo_noticia(soup_container_conteudo=conteudo_container, logging=LOGGER)

            # Após remover tags de imagem, obtém o HTML restante
            content_data["description"] = [cleaned.decode_contents()]
            LOGGER.info(f"[scrap_conteudo_noticia] Extraído com sucesso de {url}")
            return content_data

        except Exception as e:
            LOGGER.error(f"[scrap_conteudo_noticia] Erro em {content_data['url']}: {e}", exc_info=True)
            content_data["description"] = [""]
            return content_data

    def scrape_listagem_noticias(self):
        """
        Raspagem da página de listagem de notícias da Embrapa.
        Usa ThreadPoolExecutor para processar cada link de notícia em paralelo.
        """
        LOGGER.info("[scrape_listagem_noticias] Iniciando scraping da listagem de notícias com threads...")
        pagina = 1  # começa na primeira página (p_p_cur=1)
        stop_pagination = False

        while True:
            list_url = (
                "https://www.embrapa.br/agencia-de-noticias-embrapa?"
                "p_p_id=101_INSTANCE_Z21l4wm7Rt97&p_p_lifecycle=0&p_p_state=normal"
                f"&p_p_mode=view&p_p_col_id=column-1&p_p_col_pos=2&p_p_col_count=3"
                f"&_101_INSTANCE_Z21l4wm7Rt97_delta=20&_101_INSTANCE_Z21l4wm7Rt97_keywords="
                f"&_101_INSTANCE_Z21l4wm7Rt97_advancedSearch=false&_101_INSTANCE_Z21l4wm7Rt97_andOperator=true"
                f"&p_r_p_564233524_resetCur=false&_101_INSTANCE_Z21l4wm7Rt97_cur={pagina}"
            )

            LOGGER.info(f"[scrape_listagem_noticias] GET {list_url}")

            try:
                response = self.session.get(list_url, headers=self.headers, timeout=(10, 30))
                LOGGER.debug(f"[scrape_listagem_noticias] Código de status da listagem: {response.status_code}")
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                cards = soup.find_all("div", class_="tp-card-corpo")
                LOGGER.info(f"[scrape_listagem_noticias] {len(cards)} cards encontrados")

                if not cards:
                    LOGGER.info("[scrape_listagem_noticias] Sem cards — finalizando.")
                    break

                with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                    future_to_data = {}

                    for idx, card in enumerate(cards, start=1):
                        LOGGER.debug(f"[scrape_listagem_noticias] Processando card #{idx}")
                        title_tag = card.find("h4", class_="tp-card-titulo")
                        date_tag = card.find("p", class_="tp-card-chapeu")
                        link_tag = title_tag.find("a") if title_tag else None


                        if not (title_tag and date_tag and link_tag):
                            LOGGER.warning(f"[scrape_listagem_noticias] Card {idx} incompleto — pulando")
                            continue

                        title = title_tag.get_text(strip=True)

                        # 1) Tentar remover o <strong>Notícia</strong> se ele existir
                        strong_tag = date_tag.find("strong")
                        if strong_tag:
                            strong_tag.decompose()
                            LOGGER.debug(f"[scrape_listagem_noticias] <strong> removido para o card #{idx}")

                        # 2) Extrair o texto e garantir que não reste "Notícia"
                        raw_date = date_tag.get_text(strip=True).replace("Notícia", "").strip()
                        LOGGER.debug(f"[scrape_listagem_noticias] Extraindo data do card: {raw_date}")

                        try:
                            noticia_datetime = datetime.strptime(raw_date, "%d/%m/%Y")
                        except ValueError as ve:
                            LOGGER.warning(f"[scrape_listagem_noticias] Data inválida '{raw_date}': {ve}")
                            continue

                        # Se a notícia for de dia anterior ao filtro, sinaliza parada e sai
                        if noticia_datetime.date() < self.filterDate_datetime.date():
                            LOGGER.info(
                                "[scrape_listagem_noticias] "
                                f"Notícia de {noticia_datetime.date()} é anterior ao filtro "
                                f"{self.filterDate_datetime.date()}; finalizando paginação."
                            )
                            stop_pagination = True
                            break

                        # 2) Monta URL completa
                        href = link_tag["href"].strip()
                        full_url = href if href.startswith("http") else urljoin(BASE_URL, href)

                        # 3) Se já existe no DB, ignora (evita duplicata)
                        if self.noticias.find_one({"url": full_url, "origem": "embrapa"}):
                            LOGGER.debug(f"[scrape_listagem_noticias] Já existe: {full_url}")
                            continue

                        LOGGER.info(f"[scrape_listagem_noticias] [{idx}] {title} | {raw_date}")
                        news_data = {
                            "url": full_url,
                            "title": title,
                            "date": noticia_datetime,
                            "date_str": raw_date,
                            "origem": "embrapa",
                            "images": []
                        }

                        content_data = {
                            "url": full_url,
                            "title": title,
                            "date": noticia_datetime,
                            "date_str": raw_date,
                            "origem": "embrapa",
                            "images": []
                        }

                        # Enfileira scrap_conteudo_noticia
                        future = executor.submit(self.scrap_conteudo_noticia, content_data, news_data)
                        future_to_data[future] = news_data

                    # Processa os resultados das threads
                    for future in as_completed(future_to_data):
                        news_data = future_to_data[future]
                        content_data = future.result()
                        url = news_data["url"]
                        LOGGER.debug(f"[scrape_listagem_noticias] Atualizando banco para URL: {url}")
                        self.noticias.update_one({"url": url}, {"$set": news_data}, upsert=True)
                        self.noticias_conteudo.update_one({"url": url}, {"$set": content_data}, upsert=True)
                        LOGGER.info(f"[scrape_listagem_noticias] Inserido/atualizado: {url}")

                if stop_pagination:
                    LOGGER.info("[scrape_listagem_noticias] Paginação interrompida conforme critério de data.")
                    return

                pagina += 1
                LOGGER.info(f"[scrape_listagem_noticias] Dormindo {self.timer}s antes da próxima página")
                time.sleep(self.timer)

            except Exception as e:
                LOGGER.error(f"[scrape_listagem_noticias] Erro ao acessar {list_url}: {e}", exc_info=True)
                break


if __name__ == "__main__":
    scraper = EmbrapaScraper()
    scraper.run()
