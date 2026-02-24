import requests
from datetime import date, datetime
from bs4 import BeautifulSoup
import connect_local

class Base():

    def __init__(self, *args, **kwargs):
        self.client = self.conectarBanco()
        self.database = self.client["database"]
        self.statusScraperCollection = self.database["status_scraper"]
        self.agendaPlanaltoCollection = self.database["agenda_planalto"]

    def conectarBanco(self):
        return connect_local.conectarBanco()

    def run(self):
        print("Executando o método run da classe Base")
        hoje = str(date.today())
        print("Baixando agenda do planalto na data: " + hoje)
        self.consultaPlanalto(hoje)

    def consultaPlanalto(self, data):
        url = f"https://www.gov.br/planalto/pt-br/acompanhe-o-planalto/agenda-do-presidente-da-republica-lula/agenda-do-presidente-da-republica/{data}"
        proxy_url = "http://2da451f28dab5aab6e670c5aa1fe7617da7c01a2:@proxy.zenrows.com:8001"
        proxies = {
            "http": proxy_url, 
            "https": proxy_url
        }

        print(f"Acessando via Proxy: {url}")

        try:
            # verify=False proxy SSL
            response = requests.get(url, proxies=proxies, verify=False, timeout=60)
            
            if response.status_code != 200:
                print(f"Erro Status Code: {response.status_code}")
                self.statusScraper("erro_http")
                return

        except Exception as e:
            print(f"Erro fatal na conexão com Proxy: {e}")
            self.statusScraper("erro_conexao")
            return

        # PARSING
        try:
            soup = BeautifulSoup(response.content, 'html.parser')
            itens_compromissos = soup.find_all(class_="item-compromisso")

            if not itens_compromissos:
                if "TSPD" in response.text or "cookies" in response.text.lower():
                    print("BLOQUEIO DETECTADO: O site pediu verificação de segurança/cookie.")
                    self.statusScraper("bloqueado")
                else:
                    print(f"Agenda realmente vazia para o dia: {data}!")
                    self.statusScraper("sem_agenda")
                return False
            
            novos_itens = 0

            for compromisso in itens_compromissos:
                compromisso_object = {
                    "data": data,
                    "hora": "",
                    "descricao": "",
                    "local": "",
                }
                
                elem_hora = compromisso.find(class_="compromisso-inicio")
                if elem_hora:
                    # Sem .strip(), virá com espaços e \n
                    compromisso_object["hora"] = elem_hora.text 
                
                elem_titulo = compromisso.find(class_="compromisso-titulo")
                if elem_titulo:   
                    compromisso_object["descricao"] = elem_titulo.text
                
                elem_local = compromisso.find(class_="compromisso-local")
                if elem_local:
                    compromisso_object["local"] = elem_local.text

                query = {
                    "data": data,
                    "hora": compromisso_object["hora"],
                    "descricao": compromisso_object["descricao"]
                }

                compromisso_db = self.agendaPlanaltoCollection.find_one(query)

                if compromisso_db is None:
                    self.agendaPlanaltoCollection.insert_one(compromisso_object)
                    novos_itens += 1
                    
                    print(f"Salvo: {compromisso_object['descricao'][:20]}...")
                else:
                    print(f"Já existe: {compromisso_db['_id']}")

            print(f"Sucesso. {novos_itens} itens processados.")
            self.statusScraper("finalizado")

        except Exception as e:
            print(f"Erro no processamento: {e}")
            self.statusScraper("erro_html")

    def statusScraper(self, status):
        current_dateTime = datetime.now()
        self.statusScraperCollection.insert_one({
            "nome": "scraper_Planalto",
            "data": current_dateTime,
            "status": status,
        })

if __name__ == "__main__":
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    
    scrapRun = Base()
    scrapRun.run()