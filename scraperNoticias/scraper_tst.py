from bs4 import BeautifulSoup
# import connect_local
from . import connect_local
import time
from datetime import date, datetime
import cfscrape
import concurrent.futures

class Base():
    
    def __init__(self):
        self.client = connect_local.conectarBanco()
    
    def scrape(self, url):
        try:
            headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36",
            "accept": "application/json"
            }
            scraper = cfscrape.create_scraper()
            response = scraper.get(url, headers=headers)
            # response_text = response.content
            # print(response_text)
            return BeautifulSoup(response.text, 'html.parser')
        except Exception as e:
            print(f"Erro ao tentar acessar a página: {url}", "Erro: ", e)
            return None
    # def scrape(self, url):
    #     try:
    #         headers = {
    #         "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36",
    #         # "Accept": "application/json"
    #         }
    #         scraper = cfscrape.create_scraper()
    #         proxy = "http://2da451f28dab5aab6e670c5aa1fe7617da7c01a2:premium_proxy=true&proxy_country=br@api.zenrows.com:8001"
    #         proxies = {"http": proxy, "https": proxy}
    #         response = scraper.get(url, proxies=proxies, headers=headers, verify=False)
    #         # response_text = response.content
    #         # print(response_text)
    #         return BeautifulSoup(response.text, 'html.parser')
    #     except Exception as e:
    #         print(f"Erro ao tentar acessar a página: {url}", "Erro: ", e)
    #         return None

        
    def news_list(self, noticia):
        news_data = {
            "url": "",
            "title": "",
            "date": "",
            'origem' : 'tst'
        }

        # Puxe as informações dentro de cada notícia.
        informacoes = noticia.find('div', class_="list-group-title")
        if informacoes:
            news_data['url'] = informacoes.find('a').get('href')
        
        titulo_element = noticia.find('div', class_="list-group-title")
        if titulo_element:
            news_data['title'] = titulo_element.text.strip()
                        
        data_element = noticia.find_all('p', class_="list-group-subtext")[0].find_all('span')[2].text.replace('\t', '').replace('\n', '').strip()[2:18]
        if data_element:
            dataObjeto= datetime.strptime(data_element, "%d/%m/%Y %H:%M")
            news_data['date'] = dataObjeto
        
        news_data['rodape'] =  "Escrito por: " + noticia.find_all('p', class_="list-group-subtext")[0].find_all('span')[1].find('strong').text

        return news_data
    
    def news_content(self, content_soup, content_url, news_data):
        content_data = {
            "title": news_data["title"],
            "resumo": "",
            "description": "",
            "date": news_data["date"], # "2023-01-01T21:36:00"
            "url": content_url,
            "rodape": news_data['rodape'],
            "images": {},
            "origem": news_data["origem"],
        }

        resumo = content_soup.find_all('h4', class_="news-description")
        if resumo:
            content_data['resumo'] = resumo[0].text
        else:
            print("Resumo não encontrado!")    

        conteudo = content_soup.find('div', class_="news-body")
        if conteudo:
            content_data['description'] = [str(conteudo)]
        else:
            print("Conteúdo não encontrado!")
            
        imagem = conteudo.find(class_='imagem-da-noticia')
        if imagem:
            imagemUrl = imagem.find('img')
            if imagemUrl:
                imagemUrlSrc = imagemUrl.get('src')
                content_data['images']['imagePost'] = f'https://tst.jus.br/{imagemUrlSrc}'
        else:
            content_data['images']['imagePost'] = ''

        return content_data 
    
    def run(self):
        print("Executando o método run da classe Base")
        database = self.client["database"]
        noticias_collection = database["noticias"]
        noticias_conteudo_collection = database["noticias_conteudo"] 

        pagina = 1
        stop = False

        data_atual = date.today()

        # ---------------------------------------------

        # Criando um conjunto para armazenar títulos únicos:
        unique_titles = set()

        # Criando uma lista para armazenar os documentos duplicados:
        duplicates = []

        # Verificando se existem documentos duplicados:
        for doc in noticias_collection.find():
            if doc['title'] in unique_titles:
                duplicates.append(doc)
            else:
                unique_titles.add(doc['title'])

        # Exibindo os documentos duplicados e a quantidade:
        print(f"Foram encontrados {len(duplicates)} documentos duplicados:")
        # for doc in duplicates:
        #     print(f'O documento com o título {doc["title"]} está duplicado.')
        
        # ---------------------------------------------
    
        while True:
            # url = f"https://tst.jus.br/web/guest/busca-de-noticias?modifiedFrom=2024-01-01&modifiedTo={data_atual}&delta=60&start={pagina}"
            # url = f"https://tst.jus.br/web/guest/busca-de-noticias?delta=60&modifiedFrom=2024-10-01&modifiedTo=2024-11-05&delta=60&start={pagina}"
            url = f"https://tst.jus.br/web/guest/busca-de-noticias?delta=60&modified=past-24-hours"
            response = self.scrape(url)

            pagination = response.find('ul', class_="pagination")

            print(f"Scraping da página: {pagina} / URL: {url}")

            if not response:
                print("Erro ao acessar o Site!")
                break
            
            # soup = BeautifulSoup(response.text, 'html.parser')
            noticias = response.find('div', class_="display-list").find_all('li', class_="list-group-item list-group-item-flex")
            
            if not noticias:
                print("Nenhuma notícia encontrada na página:", pagina)
                break

            for noticia in noticias:
                try:
                    news_data = self.news_list(noticia)

                    # 1. Tenta atualizar a notícia se ela já existir, usando upsert=True
                    noticia_atualizada = noticias_collection.update_one(
                        {"title": news_data['title']},  # Usando 'url' como chave única
                        {"$set": news_data},
                        upsert=True  # Insere se não existir
                    )

                    # 2. Verifica se a operação foi bem-sucedida
                    if noticia_atualizada.acknowledged:
                        if noticia_atualizada.upserted_id:
                            # 2.1. Notícia inserida, obtém o ID
                            noticia_id = noticia_atualizada.upserted_id
                            print("Notícia inserida com sucesso! ID:", noticia_id)
                        else:
                            # 2.2. Notícia já existia, obtém o ID do documento original
                            noticia_id = noticias_collection.find_one({"url": news_data['url']})['_id']
                            print("Notícia atualizada com sucesso! ID:", noticia_id)

                        # 3. Processa o conteúdo da notícia
                        content_url = news_data['url'].replace('https://', '')
                        self.timer = 0.6

                        if content_url:
                            content_soup = self.scrape("https://" + content_url)
                        else:
                            print("URL da notícia não encontrada!")

                        content_data = self.news_content(content_soup, content_url, news_data)
                        content_data['id'] = noticia_id  # Associa o conteúdo à notícia

                        # Tentando acessar a página da notícia novamente caso o detalhamento não seja salvo no banco:
                        if not content_data['description']:
                            # O loop abaixo é responsável por tentar acessar a página da notícia até 5 vezes caso o conteúdo não seja extraído corretamente:
                            for i in range(5):
                                if i > 0:
                                    print("Tentativa: ", i)
                                content_soup = self.scrape("https://" + content_url)
                                content_data = self.news_content(content_soup, content_url, noticia)
                                if content_data['description']:
                                    # content_data['id'] = id
                                    # content_db = noticias_conteudo_collection.find_one(content_data)
                                    break
                                else:
                                    time.sleep(self.timer+0.2)
                                    print(f"Erro ao consultar detalhamento da notícia. Tentando novamente...")

                        if content_data['description']:
                            # 4. Atualiza ou insere o conteúdo da notícia
                            conteudo_atualizado = noticias_conteudo_collection.update_one(
                                {"id": noticia_id},
                                {"$set": content_data},
                                upsert=True
                            )

                            if conteudo_atualizado.acknowledged:
                                print("Conteúdo da notícia atualizado/inserido com sucesso!")
                            else:
                                print("Erro ao atualizar/inserir o conteúdo da notícia.")
                        else:
                            print(f"A descrição está vazia. URL: {content_url}")
                            break

                    else:
                        print("Erro ao atualizar/inserir a notícia.")

                except Exception as e:
                    print("Erro ao processar a notícia", "Erro: ", e)
            
            # Consulta para encontrar notícias sem conteúdo
            noticias_sem_conteudo = noticias_collection.aggregate([
            {
                '$lookup': {
                'from': "noticias_conteudo",
                'localField': "_id",
                'foreignField': "id",
                'as': "conteudo"
                }
            },
            {
                '$match': {
                "conteudo": { '$size': 0 },
                "origem": "tst"
                }
            },
            {
                '$project': {
                '_id': 1,
                'title': 1,
                'url': 1,
                'date': 1,
                'rodape': 1,
                'origem': 1
                }
            }
            ])

            # Exibe as notícias sem conteúdo
            if noticias_sem_conteudo:
                print("Notícias sem conteúdo:")
            for noticia in noticias_sem_conteudo:
                try:
                    print(noticia['_id'])
                    # 3. Processa o conteúdo da notícia
                    content_url = noticia['url'].replace('https://', '')
                    self.timer = 0.6

                    if content_url:
                        content_soup = self.scrape("https://" + content_url)
                    else:
                        print("URL da notícia não encontrada!")

                    content_data = self.news_content(content_soup, content_url, noticia)
                    content_data['id'] = noticia['_id']  # Associa o conteúdo à notícia

                    if content_data['description']:
                        # 4. Atualiza ou insere o conteúdo da notícia
                        conteudo_atualizado = noticias_conteudo_collection.update_one(
                            {"id": noticia_id},
                            {"$set": content_data},
                            upsert=True
                        )

                        if conteudo_atualizado.acknowledged:
                            print("Conteúdo da notícia atualizado/inserido com sucesso!")
                        else:
                            print("Erro ao atualizar/inserir o conteúdo da notícia.")
                    else:
                        print(f"A descrição está vazia. URL: {content_url}")
                        break
                except Exception as e:
                    print("Erro ao processar a notícia", "Erro: ", e)

            # O stop abaixo é utilizado para interromper o loop caso a notícia já exista no banco
            if pagination:
                time.sleep(60)
                pagina += 1
            else:
                break

        print("Scraping concluído com sucesso.")

if __name__ == "__main__":
    scraper = Base()
    scraper.run()  