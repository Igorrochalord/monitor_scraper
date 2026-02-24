import time
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from urllib3.util.retry import Retry
from requests.exceptions import ChunkedEncodingError
from urllib3.exceptions import ProtocolError
import requests
import random
from datetime import datetime, date, timedelta
from requests.adapters import HTTPAdapter
from urllib.parse import urljoin

from pymongo import ReturnDocument

from utils.get_random_user_agent import get_random_user_agent
from utils.soup_utils import soup_clean_container_conteudo_noticia, extract_images_href
import connect_local

class Base:

    def __init__(self):
        print("[Init] Conectando ao MongoDB...")
        self.client = connect_local.conectarBanco()
        self.timer = 0.6  # intervalo entre páginas de listagem

        # Define as coleções no MongoDB
        database = self.client["database"]
        self.news_collection = database["noticias"]
        self.content_collection = database["noticias_conteudo"]

        self.MAX_WORKERS = 5
        self.NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION = 30

        self.BASE_URL = "https://www.tjgo.jus.br"
        self.ORIGIN = "tjgo"

        # sessão HTTP com retries
        self.session = self._build_session()

        # CSS selectors alternativos (ordem de preferência)  # FIX: fallback
        self.CONTENT_SELECTORS = [
            'div[itemprop="articleBody"]',
        ]

        # Tamanho do passo da paginação (offset)
        self.PAGE_STEP = 4

        # A cada N páginas, renova a sessão para evitar sockets “cansados”
        self.SESSION_RENEW_INTERVAL = 50

    def _build_session(self):
        s = requests.Session()
        retries = Retry(
            total=8,             # cobre erros variados
            connect=8,           # conexão
            read=8,              # <- importante p/ ChunkedEncodingError
            status=3,            # 5xx/429 com backoff
            backoff_factor=0.7,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods={"GET"},
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retries, pool_connections=10, pool_maxsize=10)
        s.mount("https://", adapter)
        s.mount("http://", adapter)

        # headers com “cara de navegador”
        s.headers.update({
            "User-Agent": get_random_user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            # Evite 'br' se não tiver brotli instalado
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "DNT": "1",
        })
        return s

    def _renew_session(self):
        """Fecha e recria a sessão + warm-up de cookies."""
        try:
            self.session.close()
        except Exception:
            pass
        self.session = self._build_session()
        self._warm_cookies()

    def _warm_cookies(self):
        base = urljoin(self.BASE_URL, "/")
        list_url = urljoin(self.BASE_URL, "/index.php/agencia-de-noticias/noticias-ccs")
        # home → lista (seta cookies/sessão do Joomla/WAF)
        self.session.get(base, timeout=(10, 30))
        self.session.get(list_url, timeout=(10, 30), headers={"Referer": base})

    def _get_soup_requests(self, page_offset: int, tries: int = 3):
        """
        Busca HTML com retentativas específicas para corrigir:
        - 'Response ended prematurely' (ChunkedEncodingError/ProtocolError)
        Na 2ª+ tentativa: força Connection: close + Accept-Encoding: identity
        e recria a sessão (novo pool de conexões) + warm-up.
        """
        base_list = urljoin(self.BASE_URL, "/index.php/agencia-de-noticias/noticias-ccs")
        url = f"{base_list}?start={page_offset}"

        last_err = None
        for attempt in range(1, tries + 1):
            try:
                extra_headers = {"Referer": base_list}
                if attempt >= 2:
                    extra_headers.update({"Connection": "close", "Accept-Encoding": "identity"})

                r = self.session.get(url, timeout=(10, 30), headers=extra_headers)
                if r.status_code == 403:
                    return None
                r.raise_for_status()
                return BeautifulSoup(r.text, "html.parser")

            except (ChunkedEncodingError, ProtocolError) as e:
                last_err = e
                LOGGER.warning(
                    "[_get_soup_requests] %s em start=%s (tentativa %d/%d). "
                    "Forçando Connection: close + Accept-Encoding: identity e renovando sessão...",
                    e.__class__.__name__, page_offset, attempt, tries,
                )
                # Backoff com jitter
                time.sleep(0.7 * attempt + random.uniform(0, 0.3))
                # Sessão nova para limpar socket quebrado
                self._renew_session()

            except Exception:
                # Outros erros: repropaga (tratados acima)
                raise

        # Se chegou aqui, falhou todas as tentativas
        raise last_err if last_err else RuntimeError("Falha ao obter página")

    def run(self):
        LOGGER.info("[Run] Iniciando Scraper TJGO...")
        count = self.news_collection.count_documents({'origem': self.ORIGIN})
        if count == 0:
            # primeira execução: busca notícias dos últimos NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION dias
            cutoff = date.today() - timedelta(days=self.NUM_DAYS_TO_GO_BACK_ON_FIRST_EXECUTION)
            self.filterDate = datetime.combine(cutoff, datetime.min.time())
            LOGGER.info(f"[Run] Primeira execução: raspando notícias desde {self.filterDate:%Y-%m-%d}")
        else:
            # incremental: pega a última data salva
            last = self.news_collection.find_one({'origem': self.ORIGIN}, sort=[('date', -1)])
            if last and isinstance(last.get('date'), datetime):
                self.filterDate = last['date']
                LOGGER.info(f"[Run] Execução incremental desde {self.filterDate!r}")
            else:
                cutoff = date.today() - timedelta(days=2)
                self.filterDate = datetime.combine(cutoff, datetime.min.time())
                LOGGER.warning("[Run] Data inválida no DB; usando últimos 2 dias como filtro.")

        self.scrape_news()
        LOGGER.info("[Run] Execução finalizada.")

    @staticmethod
    def _select_news_items(soup):
        # Pega todos os cards de notícia, independente da linha (2 em 2)
        items = soup.select('.blog .items-row .item[itemprop="blogPost"]')
        if not items:
            # Fallbacks para variações de template
            items = soup.select('.blog .item[itemprop="blogPost"], .blog article[itemprop="blogPost"]')
        return items

    def _parse_list_card(self, item):
        a = item.select_one('.page-header h2 a[itemprop="url"], .page-header h2 a')
        url = urljoin(self.BASE_URL, a.get('href', '')) if a else None
        title = a.get_text(strip=True) if a else None

        t = item.select_one('dd.published time[datetime]')
        published_at = datetime.fromisoformat(t['datetime']).replace(tzinfo=None) if t and t.has_attr('datetime') else None

        # primeiro <p> de texto (ignora <p> que só tem <img>)
        summary = None
        for p in item.select('p'):
            if p.find('img'): 
                continue
            summary = p.get_text(" ", strip=True)
            break

        return {
            "title": title,
            "url": url,
            "published_at": published_at,
            "summary": summary,
        }

    def _get_noticia_detail_soup_requests(self, url, tries: int = 3):
        last_err = None
        for attempt in range(1, tries + 1):
            try:
                extra_headers = {"Referer": url}
                if attempt >= 2:
                    extra_headers.update({"Connection": "close", "Accept-Encoding": "identity"})

                r = self.session.get(url, timeout=(10, 30), headers=extra_headers)
                if r.status_code == 403:
                    return None
                r.raise_for_status()
                return BeautifulSoup(r.text, "html.parser")

            except (ChunkedEncodingError, ProtocolError) as e:
                last_err = e
                LOGGER.warning(
                    "[_get_soup_requests] %s na tentativa %d/%d. "
                    "Forçando Connection: close + Accept-Encoding: identity e renovando sessão...",
                    e.__class__.__name__, attempt, tries,
                )
                # Backoff com jitter
                time.sleep(0.7 * random.uniform(0, 0.3))
                # Sessão nova para limpar socket quebrado
                self._renew_session()

            except Exception:
                # Outros erros: repropaga (tratados acima)
                raise

        # Se chegou aqui, falhou todas as tentativas
        raise last_err if last_err else RuntimeError("Falha ao obter página")
    
    def scrape_news_content(self, content_data: dict) -> dict:
        """
        Lê uma página pública de notícia e extrai o HTML limpo dentro do container de texto.
        SEM usar atributos de instância compartilhados, para evitar condições de corrida.
        Retorna também 'ok' indicando se a extração teve sucesso.
        """
        url = content_data['url']
        LOGGER.info(f"[scraper_news_content] GET {url}")

        soup = self._get_noticia_detail_soup_requests(url)
        if soup is None:
            LOGGER.warning(f"[scraper_news_content] Sem HTML retornado em {url}")
            content_data["description"] = [""]
            content_data["ok"] = False
            return content_data

        conteudo_container = None
        for css in self.CONTENT_SELECTORS:
            conteudo_container = soup.select_one(css)
            if conteudo_container:
                LOGGER.debug(f"[scraper_news_content] Encontrado conteudo_container via seletor: '{css}'")
                break

        if not conteudo_container:
            LOGGER.warning(f"[scraper_news_content] conteudo_container não encontrado em {url}")
            content_data["description"] = [""]
            content_data["ok"] = False
            return content_data

        try:
            # Extrai URLs de qualquer tag com fonte de imagem e remove-as do container
            images = extract_images_href(
                soup_container_conteudo=conteudo_container, 
                base_url=self.BASE_URL, 
                session=self.session,
                logging=LOGGER
            )

            content_data["images"] = images
            LOGGER.debug(f"[scraper_news_content] URLs de imagens extraídas: {images}")

            cleaned = soup_clean_container_conteudo_noticia(
                soup_container_conteudo=conteudo_container, logging=LOGGER
            )
            html = cleaned.decode_contents().strip()
            content_data["description"] = [html]

            # heurística simples de sucesso: precisa ter texto visível
            ok = bool(BeautifulSoup(html, 'html.parser').get_text(strip=True))
            content_data["ok"] = ok

            if ok:
                LOGGER.info(f"[scraper_news_content] Extraído com sucesso de {url}")
            else:
                LOGGER.warning(f"[scraper_news_content] HTML extraído vazio em {url}")

        except Exception as e:
            LOGGER.error(f"[scraper_news_content] Erro limpando HTML em {url}: {e}", exc_info=True)
            content_data["description"] = [""]
            content_data["ok"] = False

        return content_data
        
    def scrape_news(self):
        LOGGER.info("[scrape_news] Iniciando coleta...")
        self._renew_session()  # garante sessão “fresca” + cookies

        page = 0
        stop = False

        while not stop:
            try:
                # renova a sessão periodicamente
                if page > 0 and page % self.SESSION_RENEW_INTERVAL == 0:
                    LOGGER.info("[scrape_news] Marco página %d → renovando sessão", page)
                    self._renew_session()
                    time.sleep(1.0)

                offset = page * self.PAGE_STEP
                soup = self._get_soup_requests(offset)

                if soup is None:
                    LOGGER.error("[scrape_news] 403 persistente em start=%s. Encerrando.", offset)
                    break

                LOGGER.info("[scrape_news] Página %d (start=%d) OK", page, offset)
                
                noticias_card_list = self._select_news_items(soup)
                if not noticias_card_list:
                    LOGGER.info("[scrape_news] Nenhuma notícia encontrada — encerrando.")
                    break
                LOGGER.debug("[scrape_news] Encontrados %d cards na página=%d start=%d", len(noticias_card_list), page, offset)

                futures = {}
                with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
                    for noticia_card in noticias_card_list:
                        data = self._parse_list_card(noticia_card)
                        LOGGER.debug(f"[scrape_news] noticia_card data :>> {data}")

                        url_detail = (data.get("url") or "").strip()
                        titulo = (data.get("title") or "").strip()
                        dt_publicacao_obj = data.get("published_at")
                        
                        if not dt_publicacao_obj or not titulo:
                            continue

                        if dt_publicacao_obj <= self.filterDate:
                            stop = True
                            break

                        content_data = {
                            "url": url_detail,
                            "date": dt_publicacao_obj,
                            "origem": self.ORIGIN,
                            "title": titulo,
                        }
                        f = executor.submit(self.scrape_news_content, content_data)
                        futures[f] = url_detail

                    # Persistência só após sucesso na extração
                    for f in as_completed(futures):
                        url = futures[f]
                        try:
                            content_data = f.result()
                        except Exception as e_item:
                            LOGGER.error(f"[scrape_news] Falha extraindo conteúdo de {url}: {e_item}", exc_info=True)
                            continue

                        if not content_data.get("ok"):
                            LOGGER.warning(f"[scrape_news] Conteúdo inválido/ vazio — não será inserido: {url}")
                            continue

                        # Agora sim: grava 'noticias' e pega o _id
                        try:
                            news_data = {
                                "url": content_data["url"],
                                "date": content_data["date"],
                                "origem": content_data["origem"],
                                "title": content_data["title"],
                                "images": content_data["images"],
                            }
                            doc = self.news_collection.find_one_and_update(
                                {"url": news_data["url"], "origem": news_data["origem"]},
                                {
                                    "$set": news_data,
                                },
                                upsert=True,
                                return_document=ReturnDocument.AFTER,
                            )
                            news_id = doc["_id"]
                        except Exception as e_upsert:
                            LOGGER.error(f"[scrape_news] Erro upsert em 'noticias' para {url}: {e_upsert}", exc_info=True)
                            continue  # não tente salvar conteúdo sem FK
                        
                        content_data.pop("ok", None) #Remove flag utilizada apenas para controlar se deu certo as duas extrações ai sim faz insert
                        # Salva/atualiza 'noticias_conteudo' com FK
                        try:
                            content_data["id"] = news_id
                            self.content_collection.update_one(
                                {"id": news_id},
                                {"$set": content_data},
                                upsert=True
                            )
                            LOGGER.info(f"[scrape_news] Conteúdo salvo (news_id={news_id}): {content_data['url']}")
                        except Exception as e_db:
                            LOGGER.error(f"[scrape_news] Erro salvando conteúdo de {url}: {e_db}", exc_info=True)

                if not stop:
                    page += 1
                    LOGGER.debug(f"[scrape_news] Próxima página ({page}), dormindo {self.timer}s")
                    # jitter p/ não acionar WAF
                    time.sleep(self.timer + random.uniform(0, 0.4))

            except Exception as e_page:
                LOGGER.error("[scrape_news] Erro na página %d: %s", page, e_page, exc_info=True)
                break

if __name__ == "__main__":
    scraper = Base()
    scraper.run()
