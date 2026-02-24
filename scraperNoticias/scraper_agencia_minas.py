import requests
from bs4 import BeautifulSoup
from datetime import datetime
import time
# from connect_local import conectarBanco
from .connect_local import conectarBanco

class ScraperAgenciaMinas:
    def __init__(self, max_pages=1, request_delay=1):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER AGENCIA MINAS -----")
        
        self.BASE_URL = 'https://www.agenciaminas.mg.gov.br'
        self.MAX_PAGES = max_pages
        self.REQUEST_DELAY = request_delay
        self.ORIGEM = "agencia_minas"
        
        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.db = self.client['database']
            self.noticias_collection = self.db['noticias']
            self.conteudo_collection = self.db['noticias_conteudo']
            print("[INFO] Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"[ERRO] Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _parse_date(self, date_str):
        meses = {
            'janeiro': 1, 'fevereiro': 2, 'março': 3, 'abril': 4,
            'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
            'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
        }
        
        parts = date_str.split()
        if len(parts) < 3:
            print(f"[WARN] Data '{date_str}' está em formato inválido. Retornando None.")
            return None
        
        try:
            dia = int(parts[1])
            mes = meses[parts[2].lower()]
            ano = datetime.now().year
            return datetime(ano, mes, dia)
        except Exception as e:
            print(f"[WARN] Erro ao parsear data '{date_str}': {e}. Retornando None.")
            return None

    def _get_page_url(self, page_number):
        return f"{self.BASE_URL}/noticias?page={page_number}" if page_number > 1 else f"{self.BASE_URL}/noticias"

    def _extract_news_from_page(self, soup):
        news_list = []
        main_block = soup.find('main', id='blocknews')
        
        if not main_block:
            print("[INFO] Bloco principal de notícias 'blocknews' não encontrado.")
            return news_list
            
        news_sections = main_block.find_all('section', class_='row')
        
        for section in news_sections:
            try:
                link = section.find('a', class_='link-container')
                if not link:
                    print("[WARN] Link de notícia não encontrado em um bloco. Pulando.")
                    continue
                
                news_url = self.BASE_URL + link['href']
                
                title_tag = section.find('h1', class_='text-title-2')
                title = title_tag.get_text(strip=True) if title_tag else None
                
                date = None
                time_tag = section.find('time', class_='text-date')
                if time_tag:
                    date_parts = list(time_tag.stripped_strings)
                    date_str = date_parts[0]
                    date = self._parse_date(date_str)
                    
                    if date and len(date_parts) > 1 and ':' in date_parts[1]:
                        hora = date_parts[1]
                        hora_parts = hora.split(':')
                        date = date.replace(hour=int(hora_parts[0]), minute=int(hora_parts[1]))
                
                if not title or not news_url or not date:
                    print(f"[WARN] Notícia incompleta (título/URL/data) encontrada. Pulando: {news_url}")
                    continue

                news_data = {
                    'url': news_url,
                    'date': date,
                    'origem': self.ORIGEM,
                    'title': title
                }
                news_list.append(news_data)
                
            except Exception as e:
                print(f"[ERRO] Erro ao processar notícia: {e}")
                continue
        
        return news_list

    def _extract_news_content(self, news_url):
        try:
            response = requests.get(news_url)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            title_tag = soup.find('h1', class_='text-title-2')
            title = title_tag.get_text(strip=True) if title_tag else None
            
            date = None
            time_tag = soup.find('time', class_='text-date')
            if time_tag:
                date_parts = list(time_tag.stripped_strings)
                date_str = date_parts[0]
                date = self._parse_date(date_str)
                
                if date and len(date_parts) > 1 and ':' in date_parts[1]:
                    hora = date_parts[1]
                    hora_parts = hora.split(':')
                    date = date.replace(hour=int(hora_parts[0]), minute=int(hora_parts[1]))
            
            resumo_tag = soup.find('h2', class_='text-subtitle')
            resumo = resumo_tag.get_text(strip=True) if resumo_tag else None
            
            content_div = soup.find('div', class_='clear')
            description = []
            if content_div:
                related_section = content_div.find('section', class_='news-related')
                if related_section:
                    related_section.decompose()
                description = [str(content_div)]
            
            images = []
            content_imgs = soup.find_all('img')
            for img in content_imgs:
                if 'src' in img.attrs:
                    images.append(self.BASE_URL + img['src'])
            
            return {
                'url': news_url,
                'date': date,
                'description': description,
                'images': images,
                'origem': self.ORIGEM,
                'resumo': resumo,
                'title': title
            }
        except Exception as e:
            print(f"[ERRO] Erro ao extrair conteúdo de {news_url}: {e}")
            return None

    def _scrape_all_pages(self):
        all_news = []
        page = 1
        
        while page <= self.MAX_PAGES:
            url = self._get_page_url(page)
            print(f"[INFO] Coletando página {page}: {url}")
            
            try:
                response = requests.get(url)
                soup = BeautifulSoup(response.text, 'html.parser')
                page_news = self._extract_news_from_page(soup)
                
                if not page_news:
                    print("[INFO] Nenhuma notícia encontrada na página. Encerrando raspagem da listagem.")
                    break
                    
                all_news.extend(page_news)
                print(f"[INFO] Encontradas {len(page_news)} notícias na página {page}")
                
                nav = soup.find('nav', class_='padding-y-3')
                if not nav:
                    print("[INFO] Navegação de página não encontrada. Encerrando raspagem da listagem.")
                    break
                    
                next_page = nav.find('a', {'rel': 'next'})
                if not next_page:
                    print("[INFO] Não há mais páginas. Fim da raspagem da listagem.")
                    break
                    
                page += 1
                time.sleep(self.REQUEST_DELAY)
                
            except Exception as e:
                print(f"[ERRO] Erro na página {page}: {e}. Encerrando raspagem da listagem.")
                break
        
        return all_news

    def run(self):
        print("Iniciando coleta de notícias...")
        
        all_news = self._scrape_all_pages()
        print(f"\n[INFO] Total de notícias coletadas: {len(all_news)}")
        
        for idx, news in enumerate(all_news, 1):
            try:
                print(f"\n[INFO] [{idx}/{len(all_news)}] Processando: {news['title']}")
                
                content = self._extract_news_content(news['url'])
                if not content:
                    print("[WARN] Não foi possível extrair conteúdo. Pulando.")
                    continue
                
                content['title'] = news['title']
                
                news_result = self.noticias_collection.update_one(
                    {'url': news['url']},
                    {'$set': news},
                    upsert=True
                )
                
                if news_result.upserted_id:
                    news_id = news_result.upserted_id
                    print(f"[OK] Notícia básica inserida: {news['title']}")
                else:
                    existing_news = self.noticias_collection.find_one({'url': news['url']})
                    news_id = existing_news['_id']
                    print(f"[SKIP] Notícia básica já existe: {news['title']}")

                content['id'] = news_id
                self.conteudo_collection.update_one(
                    {'url': content['url']},
                    {'$set': content},
                    upsert=True
                )
                
                print(f"[OK] Conteúdo salvo para: {news['title']}")
                
            except Exception as e:
                print(f"[ERRO] Erro ao processar notícia: {e}. URL: {news.get('url')}")
                continue
        
        self.client.close()
        print("\n[INFO] Coleta concluída com sucesso!")

if __name__ == '__main__':
    try:
        scraper = ScraperAgenciaMinas()
        scraper.run()
    except Exception as e:
        print(f"[ERRO] Ocorreu um erro fatal durante a execução: {e}")