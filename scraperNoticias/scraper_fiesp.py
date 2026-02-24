import requests
from bs4 import BeautifulSoup
from datetime import datetime
from urllib.parse import urljoin, parse_qs
import time
import connect_local

class ScraperFIESP:
    def __init__(self):
        print("----- INICIANDO CONFIGURAÇÃO DO SCRAPER FIESP -----")
        
        self.BASE_URL = "https://www.fiesp.com.br"
        self.DB_NAME = "database"
        self.MAX_PAGES = 1
        self.DELAY = 2
        self.ORIGEM = 'fiesp'
        self.HEADERS = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        self._connect_to_database()
        
        print("Configuração concluída com sucesso.")

    def _connect_to_database(self):
        try:
            self.client = connect_local.conectarBanco()
            if not self.client:
                raise Exception("Erro: Não foi possível conectar ao banco de dados.")
            
            self.db = self.client[self.DB_NAME]
            self.noticias_col = self.db['noticias']
            self.conteudo_col = self.db['noticias_conteudo']
            print("[INFO] Conexão com o banco de dados e coleções estabelecidas.")
        except Exception as e:
            print(f"[ERRO] Erro ao conectar ou inicializar o banco de dados: {e}")
            raise

    def _clean_image_url(self, img_url):
        if not img_url:
            return None
        if 'thumb.php?src=' in img_url:
            params = parse_qs(img_url.split('?')[1])
            original_url = params.get('src', [''])[0]
            return original_url if original_url.startswith('http') else urljoin(self.BASE_URL, original_url)
        return img_url if img_url.startswith('http') else urljoin(self.BASE_URL, img_url)

    def _parse_date(self, date_time_str):
        meses = {
            'janeiro': 1, 'fevereiro': 2, 'março': 3, 'abril': 4,
            'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
            'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
        }
        
        try:
            return datetime.strptime(date_time_str.strip(), '%d/%m/%Y %H:%M')
        except ValueError:
            try:
                return datetime.strptime(date_time_str.strip(), '%d/%m/%Y')
            except ValueError:
                try:
                    parts = date_time_str.strip().lower().split()
                    dia = int(parts[0])
                    mes = meses[parts[2]]
                    ano = int(parts[4])
                    return datetime(ano, mes, dia)
                except:
                    print(f"[WARN] Erro ao parsear data '{date_time_str}': Retornando data atual.")
                    return datetime.now()

    def _extract_title_from_listing(self, block):
        title_element = block.find('a', class_='noticia-title')
        if title_element:
            return title_element.get('title', '').strip() or title_element.text.strip()
        return ''

    def _extract_url_from_listing(self, block):
        link_element = block.find('a', class_='noticia-title')
        if link_element and link_element.get('href'):
            return urljoin(self.BASE_URL, link_element['href'])
        return None

    def _extract_date_from_listing(self, block):
        date_element = block.find('span', class_='data')
        if date_element:
            date_str = date_element.text.strip().split('-')[0].strip()
            return self._parse_date(date_str)
        return datetime.now()

    def _extract_img_from_listing(self, block):
        img_element = block.find('img')
        if img_element and img_element.get('src'):
            return self._clean_image_url(img_element['src'])
        return None
    
    def _extract_resumo(self, soup):
        try:
            resumo_div = soup.find('div', class_='col').find('p', class_='lead fst-italic text-center')
            if resumo_div:
                return resumo_div.get_text(strip=True)
            conteudo_principal = soup.find('div', id='conteudo')
            if conteudo_principal:
                primeiro_p = conteudo_principal.find('p', class_='linha-fina')
                if primeiro_p:
                    return primeiro_p.get_text(strip=True)
            return ''
        except Exception as e:
            return ''

    def _extract_date_from_content(self, soup):
        try:
            date_span = soup.find('span', class_='entry-date')
            if date_span:
                date_str = date_span.get_text(strip=True).split('-')[0].strip()
                return datetime.strptime(date_str, '%d/%m/%Y %H:%M')
            return datetime.now()
        except Exception as e:
            print(f"[ERRO] Erro ao extrair data: {e}")
            return datetime.now()

    def _scrape_noticia_completa(self, url, notice_id, data_listagem, titulo_listagem, img_principal):
        try:
            print(f"[INFO] Acessando notícia completa: {url[:80]}...")
            response = requests.get(url, headers=self.HEADERS, timeout=20)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')
            
            conteudo = soup.find('div', id='conteudo', class_='internas-texto')
            html_content = [str(conteudo)] if conteudo else []

            imagens = []
            if img_principal:
                imagens.append(img_principal)
            
            if conteudo:
                for img in conteudo.find_all('img'):
                    img_src = self._clean_image_url(img.get('src', ''))
                    if img_src and img_src not in imagens:
                        imagens.append(img_src)

            resumo = self._extract_resumo(soup)
            date = self._extract_date_from_content(soup)
            
            self.noticias_col.update_one(
                {'_id': notice_id},
                {'$set': {'date': date}}
            )

            conteudo_data = {
                'url': url,
                'date': date,
                'description': html_content,
                'id': notice_id,
                'images': imagens,
                'origem': self.ORIGEM,
                'resumo': resumo,
                'title': titulo_listagem
            }
            self.conteudo_col.insert_one(conteudo_data)
            print(f"[OK] Conteúdo salvo para: {titulo_listagem[:60]}...")

        except Exception as e:
            print(f"[ERRO] Erro no conteúdo de {url}: {str(e)}")

    def _process_listing_page(self, page_number):
        url = f"{self.BASE_URL}/noticias/page/{page_number}/"
        print(f"[INFO] Processando página {page_number}/{self.MAX_PAGES}")
        
        try:
            response = requests.get(url, headers=self.HEADERS, timeout=15)
            if response.status_code != 200:
                print(f"[WARN] Página {page_number} não encontrada. Código: {response.status_code}")
                return 0

            soup = BeautifulSoup(response.text, 'html.parser')
            conteudo_full = soup.find('div', id='conteudo-full')
            if not conteudo_full:
                print(f"[INFO] Conteúdo principal não encontrado na página {page_number}. Fim da paginação.")
                return 0

            secoes = conteudo_full.find_all('div', class_='chamadas-noticias')
            if not secoes:
                print(f"[INFO] Nenhuma seção de notícias encontrada na página {page_number}.")
                return 0

            total_novas = 0
            for secao in secoes:
                artigos = secao.find_all(['p', 'div'], recursive=False)
                print(f"[INFO] Encontrados {len(artigos)} itens nesta seção.")
                for artigo in artigos:
                    try:
                        titulo = self._extract_title_from_listing(artigo)
                        url_noticia = self._extract_url_from_listing(artigo)
                        if not url_noticia or not titulo:
                            continue

                        if self.noticias_col.count_documents({'url': url_noticia}, limit=1) > 0:
                            print(f"[SKIP] Notícia já existe: {titulo[:60]}...")
                            continue

                        data = self._extract_date_from_listing(artigo)
                        img_url = self._extract_img_from_listing(artigo)

                        noticia_data = {
                            'url': url_noticia,
                            'date': data,
                            'origem': self.ORIGEM,
                            'title': titulo
                        }
                        inserted = self.noticias_col.insert_one(noticia_data)
                        print(f"[OK] Notícia básica inserida: {titulo[:60]}...")
                        self._scrape_noticia_completa(url_noticia, inserted.inserted_id, data, titulo, img_url)
                        total_novas += 1
                    except Exception as e:
                        print(f"[ERRO] Erro ao processar artigo: {str(e)}")
            
            return total_novas

        except Exception as e:
            print(f"[ERRO] Erro na página {page_number}: {str(e)}")
            return 0

    def run(self):
        print("Iniciando scraping da FIESP")
        start_time = datetime.now()
        
        for page in range(1, self.MAX_PAGES + 1):
            novos_itens = self._process_listing_page(page)
            if novos_itens == 0:
                print("[INFO] Nenhum item novo encontrado na página, encerrando.")
                break
            print(f"Pausa de {self.DELAY} segundos...")
            time.sleep(self.DELAY)
        
        total_noticias = self.noticias_col.count_documents({})
        total_conteudos = self.conteudo_col.count_documents({})
        elapsed = datetime.now() - start_time
        
        print(f"\n{'='*50}")
        print(f"Scraping concluído em {elapsed.total_seconds():.2f} segundos")
        print(f"Notícias coletadas: {total_noticias}")
        print(f"Conteúdos salvos: {total_conteudos}")
        print(f"{'='*50}")
        self.client.close()

if __name__ == '__main__':
    try:
        scraper = ScraperFIESP()
        scraper.run()
    except Exception as e:
        print(f"Ocorreu um erro fatal durante a execução: {e}")