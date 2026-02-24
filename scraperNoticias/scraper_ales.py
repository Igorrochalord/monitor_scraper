import requests
from bs4 import BeautifulSoup
from datetime import datetime
import time
# import connect_local
from .connect_local import conectarBanco
import urllib3
from concurrent.futures import ThreadPoolExecutor, as_completed

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ScraperALES:
    def __init__(self):

        print("Iniciando a configuração do scraper da ALES...")

        # Conexão com o banco de dados MongoDB
        self.client = conectarBanco()
        if not self.client:
            raise Exception("Não foi possível conectar ao banco de dados.")
        
        self.db = self.client["database"]
        self.noticias_collection = self.db["noticias"]
        self.noticias_conteudo_collection = self.db["noticias_conteudo"]

        # Configurações de scraping
        self.BASE_URL = "https://www.al.es.gov.br"
        self.LISTA_URL = f"{self.BASE_URL}/Comunicacao/Noticias"
        self.ORIGEM = "ales"
        self.MAX_WORKERS = 10
        self.HEADERS = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0"
        }

        print("Configuração concluída com sucesso.")

    def _parse_data(self, data_str):
        try:
            return datetime.strptime(data_str.strip(), "%d/%m/%Y")
        except:
            return datetime.utcnow()

    def _coletar_listagem(self, pagina=1):
        url = f"{self.LISTA_URL}?page={pagina}"
        print(f"[INFO] Coletando página {pagina}: {url}")
        
        try:
            resp = requests.get(url, headers=self.HEADERS, verify=False)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, 'html.parser')
        except Exception as e:
            print(f"[ERRO] Falha ao acessar a URL {url}: {e}")
            return []

        tabela = soup.find('table', id='tblNoticias')
        noticias = tabela.find_all('tr') if tabela else []

        tarefas = []

        for noticia in noticias:
            a_tag = noticia.find('a', class_='fonte-lista-noticia')
            if not a_tag:
                continue
            titulo = a_tag.get_text(strip=True)
            href = a_tag['href']
            link = self.BASE_URL + href

            resumo_div = noticia.find('div', class_='fonte-lista-noticia-resumo')
            resumo = resumo_div.get_text(strip=True) if resumo_div else ""

            data_raw = noticia.find('b')
            data = self._parse_data(data_raw.get_text(strip=True)) if data_raw else datetime.utcnow()

            img_tag = noticia.find('img', src=True)
            imagem = self.BASE_URL + img_tag['src'] if img_tag else ""

            if self.noticias_collection.find_one({"url": link}):
                print(f"[SKIP] Notícia já cadastrada: {titulo}")
                continue

            result = self.noticias_collection.insert_one({
                "url": link,
                "date": data,
                "origem": self.ORIGEM,
                "title": titulo,
            })

            tarefas.append((link, data, titulo, resumo, imagem, result.inserted_id))
            print(f"[OK] Notícia inserida: {titulo}")
        
        return tarefas

    def _coletar_conteudo(self, link, data, titulo, resumo, imagem, noticia_id):
        if self.noticias_conteudo_collection.find_one({"id": noticia_id}):
            print(f"[SKIP] Conteúdo já existe: {titulo}")
            return

        try:
            resp = requests.get(link, headers=self.HEADERS, verify=False)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, 'html.parser')

            resumo_tag = soup.find('p', class_='fonte-resumo-noticia')
            resumo_interno = resumo_tag.get_text(strip=True) if resumo_tag else ""

            content_div = soup.find('div', id='content')
            description_html = ""
            if content_div:
                paragraphs = content_div.find_all('p')
                html = '\n'.join([str(p) for p in paragraphs])
                description_html = f'<div style="word-wrap: break-word;">\n{html}\n</div>'
            else:
                print(f"[WARN] Conteúdo não encontrado em {link}")

            content_data = {
                "url": link,
                "date": data,
                "title": titulo,
                "resumo": resumo_interno,
                "description": [description_html],
                "images": [imagem] if imagem else [],
                "origem": self.ORIGEM,
                "id": noticia_id
            }

            self.noticias_conteudo_collection.update_one({"id": noticia_id}, {"$set": content_data}, upsert=True)
            print(f"[OK] Conteúdo salvo: {titulo}")

        except Exception as e:
            print(f"[ERRO] Falha ao coletar conteúdo de {link}: {e}")

    def run(self, paginas_para_raspar=50):
        todas_tarefas = []
        for pagina in range(1, paginas_para_raspar + 1):
            tarefas = self._coletar_listagem(pagina=pagina)
            todas_tarefas.extend(tarefas)
            time.sleep(0.5)

        print(f"[INFO] Total de conteúdos a processar: {len(todas_tarefas)}")

        with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as executor:
            futuros = [executor.submit(self._coletar_conteudo, *args) for args in todas_tarefas]
            for future in as_completed(futuros):
                pass
        
        self.client.close()
        print("✅ Finalizado.")

if __name__ == "__main__":
    try:
        scraper = ScraperALES()
        scraper.run(paginas_para_raspar=3) 
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")