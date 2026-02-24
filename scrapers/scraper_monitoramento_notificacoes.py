import requests
from datetime import datetime
from datetime import date
from bson import ObjectId
from copy import deepcopy

from . import connect_local
# import connect_local

class Base():

    def __init__(self ,*args, **kwargs):
        self.client = self.conectarBanco()

    def conectarBanco(self):
        return connect_local.conectarBanco()

    def run(self):
        # print("Executando o método run da classe Base")

        database = self.client["database"]

        self.usuariosMonitoramentosCollection = database["usuarios_monitoramentos2"]
        self.usuariosNotificacoesCollection = database["usuarios_notificacoes2"]
        
        ############## TABLES
        self.camaraProposicaoCollection = database["camara_proposicao"]
        self.camaraProposicoesCollection = database["camara_proposicoes"]
        #Votações Câmara dos Deputados
        self.camaraProposicaoVotacoesCollection = database["camara_proposicao_votacoes"]
        #Matérias
        self.senadoMateriaCollection = database["senado_materia"]
        self.senadoMateriasCollection = database["senado_materias"]
        #Votações Senado
        self.senadoMateriaVotacoesCollection = database["senado_materia_votacoes"]
        #Discursos
        self.deputadoDiscursosCollection = database["deputado_discursos"]
        #Diário
        self.diariosCollection = database["diarios"]
        self.diarioCollection = database["diario"]
        #Apartes
        self.senadorApartesCollection = database["senador_apartes"]
        #Anac
        self.anacNormativosCollection = database["anac_normativos"]
        #Anatel
        self.anatelNormativosCollection = database["anatel_normativos"]
        #Anvisa
        self.anvisaNormativosCollection = database["anvisa_normativos"]
        #Bacen
        self.bacenNormativosCollection = database["bacen_normativos"]
        #TCU
        self.tcuNormativosCollection = database["tcu_normativos"]
        #Ans
        self.ansNormativosCollection = database["ans_normativos"]
        #Receita Federal
        self.receitaNormativosCollection = database["receita_normativos"]
        #STF
        self.STFProcessosCollection = database["stf_processos"]
        ##############

        self.consultaMonitoramentos()

    def consultaMonitoramentos(self):

        # ids = [ObjectId("64db5e08de4bfc85b1405c78"), ObjectId("64db1c37de4bfc85b1405a03"), ObjectId("64db9c9cde4bfc85b140649b"), ObjectId("64db9f9ace2ed577465f9e1a"), ObjectId("64db96d3ce2ed577465f9dd3"), ObjectId("64db9c5ede4bfc85b1406491"), ObjectId("64db35bdde4bfc85b1405a2e")]
        # ids = [ObjectId("64db1c37de4bfc85b1405a03")]
        # monitoramentos = self.usuariosMonitoramentosCollection.find({"user_id": {"$in": ids}})
        monitoramentos = self.usuariosMonitoramentosCollection.find({})

        notificacoes = []

        tipos = ["PEC", "PLP", "PL", "MPV", "PLV", "PDC", "PLN", "VET"]
        data_hoje = str(date.today())
        # print("Data: {data}".format(data=data))
        for monitoramento in monitoramentos:
            # _id = monitoramento.pop("_id")
            # user_id = monitoramento.pop("user_id")
            # print(json.dumps(monitoramento, indent=2, default=str))
            # print("mon_id: ", monitoramento["_id"])
            notificacao = {
                "nome": "",
                "categorias": {
                    "agencias_reguladoras": 0,
                    "ministerios": 0,
                    "autarquiasOrgaosSecretarias": 0,
                    "congresso": {
                        "votacoes": 0,
                        "pronunciamentos": 0,
                        "proposicoes": 0
                    },
                    "judiciario": {
                        "stf": 0
                    },
                    "diarioOficial": 0,
                    "noticias": {
                        "poder360": 0
                    }
                },
                "assuntos": [],
                "data": datetime.now(),
                "atualizacoes": 0,
                "user_id": monitoramento["user_id"],
                "mon_id": monitoramento["_id"],
                "visualizado": 0,
            }
            if monitoramento.get("nome_monitoramento") is not None:
                notificacao["nome"] = monitoramento["nome_monitoramento"]
            if monitoramento.get("assuntos") is not None:
                notificacao["assuntos"] = monitoramento["assuntos"]
            if monitoramento.get("horaNotificacao") is not None:
                notificacao["horaNotificacao"] = monitoramento["horaNotificacao"]
            else:
                notificacao["horaNotificacao"] = ""
            
            searchQuery = {"$search": {
                "index": "",
                "compound": {
                }
            }}

            if monitoramento.get("tipo_busca") is not None:
                if monitoramento["tipo_busca"] == "e":
                    must = []
                    for assunto in monitoramento["assuntos"]:
                        must.append({
                            "phrase": {
                                "query": assunto,
                                "path": { "wildcard": "*" }
                            }
                        })
                    searchQuery["$search"]["compound"]["must"] = must
                else:
                    must = [{
                        "phrase": {
                            "query": monitoramento["assuntos"],
                            "path": { "wildcard": "*" }
                        }
                    }]
                    searchQuery["$search"]["compound"]["must"] = must
            else:
                must = [{
                    "phrase": {
                        "query": monitoramento["assuntos"],
                        "path": { "wildcard": "*" }
                    }
                }]
                searchQuery["$search"]["compound"]["must"] = must

            if monitoramento.get("assuntos_exclui") is not None:
                if len(monitoramento["assuntos_exclui"]) > 0:
                    mustNot = []
                    for assunto in monitoramento["assuntos_exclui"]:
                        mustNot.append({
                            "phrase": {
                                "query": assunto,
                                "path": { "wildcard": "*" }
                            }
                        })
                    searchQuery["$search"]["compound"]["mustNot"] = mustNot
            # """
            if len(monitoramento["categorias"]["diarioOficial"]) > 0:
                exclude = []
                for item in monitoramento["acompanhar"]:
                    if item["tipo"] == "diarioOficial":
                        exclude.append(item["id"])
                tipos = []
                for secao in monitoramento["categorias"]["diarioOficial"]:
                    if secao == "1ª seção":
                        tipos = tipos + ["DO1", "DO1E", "DO1_EXTRA_A", "DO1_EXTRA_B","DO1_EXTRA_C","DO1_EXTRA_D", "DO1_EXTRA_E","DO1_EXTRA_F","DO1_EXTRA_G","DO1_EXTRA_H", "DO1ESP", "DO1A", "DO1_SUP", "ANVISA", "ORCAMENTO"]
                    elif secao == "2ª seção":
                        tipos = tipos + ["DO2", "DO2E", "DO2_EXTRA_A", "DO2_EXTRA_B", "DO2_EXTRA_C", "DO2_EXTRA_D", "DO2ESP"]
                    elif secao == "3ª seção":
                        tipos = tipos + ["DO3", "DO3E", "DO3_EXTRA_A", "DO3_EXTRA_B", "DO3_EXTRA_C", "DO3_EXTRA_D"]
                searchQueryDiarios = deepcopy(searchQuery)
                searchQueryDiarios['$search']["index"] = "DiarioSearch"
                if len(exclude) > 0:
                    if searchQueryDiarios["$search"]["compound"].get("mustNot") is not None:
                        for id in exclude:
                            searchQueryDiarios["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                    else:
                        searchQueryDiarios["$search"]["compound"]["mustNot"] = []
                        for id in exclude:
                            searchQueryDiarios["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                searchQueryDiarios["$search"]["compound"]["must"] += [
                    {"phrase": {
                        "query": tipos,
                        "path": 'pubName'
                    }},
                    {"equals": {
                        "value": data_hoje,
                        "path": "publicado_dou_data"
                    }}
                ]
                searchQueryCount = {"$searchMeta": searchQueryDiarios["$search"]}
                searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                # print(json.dumps(searchQueryCount, indent=2))
                count = self.diarioCollection.aggregate([searchQueryCount])
                for document in count:
                    notificacao["categorias"]["diarioOficial"] = document["count"]["total"]
                    notificacao["atualizacoes"] += document["count"]["total"]
                # print("Diarios: ", notificacao["categorias"]["diarioOficial"])
            
            if len(monitoramento["categorias"]["agencias_reguladoras"]) > 0:
                exclude = []
                for item in monitoramento["acompanhar"]:
                    if item["tipo"] == "agencias_reguladoras":
                        exclude.append(item["id"])
                agencias = {
                    'AEB': 'Agência Espacial Brasileira',
                    'ANA': 'Agência Nacional de Águas e Saneamento Básico',
                    'Anac': 'Agência Nacional de Aviação Civil',
                    'Anatel': 'Agência Nacional de Telecomunicações',
                    'Ancine': 'Agência Nacional do Cinema',
                    'Aneel': 'Agência Nacional de Energia Elétrica',
                    'ANM': 'Agência Nacional de Mineração',
                    'ANP': 'Agência Nacional do Petróleo, Gás Natural e Biocombustíveis',
                    'ANS': 'Agência Nacional de Saúde Suplementar',
                    'Antaq': 'Agência Nacional de Transportes Aquaviários',
                    'ANTT': 'Agência Nacional de Transportes Terrestres',
                    'Anvisa': 'Agência Nacional de Vigilância Sanitária',
                }
                filtros = []
                for agencia in monitoramento["categorias"]["agencias_reguladoras"]:
                    filtros.append(agencias[agencia])
                searchQueryAgencias = deepcopy(searchQuery)
                searchQueryAgencias['$search']["index"] = "DiarioSearch"
                if len(exclude) > 0:
                    if searchQueryAgencias["$search"]["compound"].get("mustNot") is not None:
                        for id in exclude:
                            searchQueryAgencias["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                    else:
                        searchQueryAgencias["$search"]["compound"]["mustNot"] = []
                        for id in exclude:
                            searchQueryAgencias["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                searchQueryAgencias["$search"]["compound"]["must"] += [
                    {"phrase": {
                        "query": filtros,
                        "path": 'orgao_dou_data_list', 
                    }},
                    {"equals": {
                        "value": data_hoje,
                        "path": "publicado_dou_data"
                    }}
                ]
                searchQueryCount = {"$searchMeta": searchQueryAgencias["$search"]}
                searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                count = self.diarioCollection.aggregate([searchQueryCount])
                for document in count:
                    notificacao["categorias"]["agencias_reguladoras"] = document["count"]["total"]
                    notificacao["atualizacoes"] += document["count"]["total"]
                # print("Agencias: ", notificacao["categorias"]["agencias_reguladoras"])
            
            if len(monitoramento["categorias"]["ministerios"]) > 0:
                exclude = []
                for item in monitoramento["acompanhar"]:
                    if item["tipo"] == "ministerios":
                        exclude.append(item["id"])
                ministerios = {
                    'Povos Indígenas': 'Ministério dos Povos Indígenas',
                    'Casa Civil': 'Casa Civil',
                    'Fazenda': 'Ministério da Fazenda',
                    'Justiça e Segurança Pública': 'Ministério da Justiça e Segurança Pública',
                    'Defesa': 'Ministério da Defesa',
                    'Relações Exteriores': 'Ministério das Relações Exteriores',
                    'Secretaria de Relações Institucionais da Presidência': 'Secretaria de Relações Institucionais',
                    'Secretaria de Relações Institucionais': 'Secretaria de Relações Institucionais',
                    'Secretaria-Geral da Presidência': "Secretaria-Geral",
                    'Secretaria-Geral': "Secretaria-Geral",
                    'Secretaria Geral': "Secretaria-Geral",
                    'Advocacia-Geral da União': "Advocacia-Geral da União",
                    'Saúde': 'Ministério da Saúde',
                    'Educação': 'Ministério da Educação',
                    'Gestão e da Inovação em Serviços Públicos': 'Ministério da Gestão e da Inovação em Serviços Públicos',
                    'Portos e Aeroportos': 'Ministério de Portos e Aeroportos',
                    'Ciência, Tecnologia e Inovação': 'Ministério da Ciência, Tecnologia e Inovação',
                    'Mulheres': 'Ministério das Mulheres',
                    'Desenvolvimento e Assistência Social, Família e Combate à Fome': 'Ministério do Desenvolvimento e Assistência Social, Família e Combate à Fome',
                    'Cultura': 'Ministério da Cultura',
                    'Trabalho e Emprego': 'Ministério do Trabalho e Emprego',
                    'Igualdade Racial': 'Ministério da Igualdade Racial',
                    'Direitos Humanos e da Cidadania': 'Ministério dos Direitos Humanos e da Cidadania',
                    'Desenvolvimento, Indústria, Comércio e Serviços': 'Ministério do Desenvolvimento, Indústria, Comércio e Serviços',
                    'Controladoria-Geral da União': 'Controladoria-Geral da União',
                    'Controladoria Geral da União': 'Controladoria-Geral da União',
                    'Planejamento e Orçamento': 'Ministério do Planejamento e Orçamento',
                    'Meio Ambiente e Mudança do Clima': 'Ministério do Meio Ambiente e Mudança do Clima',
                    'Esporte': 'Ministério do Esporte',
                    'Integração e do Desenvolvimento Regional': 'Ministério da Integração e do Desenvolvimento Regional',
                    'Agricultura e Pecuária (Mapa)': 'Ministério da Agricultura e Pecuária',
                    'Agricultura e Pecuária': 'Ministério da Agricultura e Pecuária',
                    'Secretaria de Comunicação Social da Presidência': 'Secretaria de Comunicação Social',
                    'Secretaria de Comunicação Social': 'Secretaria de Comunicação Social',
                    'Previdência Social': 'Ministério da Previdência Social',
                    'Pesca e Aquicultura': 'Ministério da Pesca e Aquicultura',
                    'Gabinete de Segurança Institucional (GSI)': "Gabinete de Segurança Institucional",
                    'Gabinete de Segurança Institucional': "Gabinete de Segurança Institucional",
                    'Cidades': 'Ministério das Cidades',
                    'Turismo': 'Ministério do Turismo',
                    'Minas e Energia': 'Ministério de Minas e Energia',
                    'Transportes': 'Ministério dos Transportes',
                    'Comunicações': 'Ministério das Comunicações',
                    'Desenvolvimento Agrário e Agricultura Familiar': 'Ministério do Desenvolvimento Agrário e Agricultura Familiar',
                    'Empreendedorismo, Microempresa e Empresa de Pequeno Porte': 'Ministério do Empreendedorismo, da Microempresa e da Empresa de Pequeno Porte',
                    'Empreendedorismo, da Microempresa e da Empresa de Pequeno Porte': 'Ministério do Empreendedorismo, da Microempresa e da Empresa de Pequeno Porte',
                    'Secretaria para Apoio à Reconstrução do RS': 'Secretaria Extraordinária da Presidência da República para Apoio à Reconstrução do Rio Grande do Sul'
                }
                filtros = []
                for ministerio in monitoramento["categorias"]["ministerios"]:
                    filtros.append(ministerios[ministerio])
                searchQueryMinisterios = deepcopy(searchQuery)
                searchQueryMinisterios['$search']["index"] = "DiarioSearch"
                if len(exclude) > 0:
                    if searchQueryMinisterios["$search"]["compound"].get("mustNot") is not None:
                        for id in exclude:
                            searchQueryMinisterios["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                    else:
                        searchQueryMinisterios["$search"]["compound"]["mustNot"] = []
                        for id in exclude:
                            searchQueryMinisterios["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                searchQueryMinisterios["$search"]["compound"]["must"] += [
                    {"phrase": {
                        "query": filtros,
                        "path": 'orgao_dou_data_list', 
                    }},
                    {"equals": {
                        "value": data_hoje,
                        "path": "publicado_dou_data"
                    }}
                ]
                searchQueryCount = {"$searchMeta": searchQueryMinisterios["$search"]}
                searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                count = self.diarioCollection.aggregate([searchQueryCount])
                for document in count:
                    notificacao["categorias"]["ministerios"] = document["count"]["total"]
                    notificacao["atualizacoes"] += document["count"]["total"]
                # print("Ministerios: ", notificacao["categorias"]["ministerios"])
            
            if len(monitoramento["categorias"]["autarquiasOrgaosSecretarias"]) > 0:
                exclude = []
                for item in monitoramento["acompanhar"]:
                    if item["tipo"] == "autarquiasOrgaosSecretarias":
                        exclude.append(item["id"])
                autarquiasOrgaosSecretarias = {
                    'AEB': 'Agência Espacial Brasileira',
                    'ANPD': 'Autoridade Nacional de Proteção de Dados',
                    'Banco Central': 'Banco Central do Brasil',
                    'Cade': 'Conselho Administrativo de Defesa Econômica',
                    'Capes': 'Fundação Coordenação de Aperfeiçoamento de Pessoal de Nível Superior',
                    'CNEN': 'Comissão Nacional de Energia Nuclear',
                    'Conitec': 'Secretaria de Ciência, Tecnologia, Inovação e Complexo da Saúde',
                    'CMED': 'Câmara de Regulação do Mercado de Medicamentos',
                    'CVM': 'Comissão de Valores Mobiliários',
                    'DNIT': 'Departamento Nacional de Infraestrutura de Transportes',
                    'Fundacentro': 'Fundação Jorge Duprat Figueiredo, de Segurança e Medicina do Trabalho',
                    'Ibama': 'Instituto Brasileiro do Meio Ambiente e dos Recursos Naturais Renováveis',
                    'INSS': 'Instituto Nacional do Seguro Social',
                    'TCU': 'Tribunal de Contas da União',
                    'Receita Federal': 'Secretaria Especial da Receita Federal do Brasil',
                }
                filtros = []
                existeCopom = False
                for autarquia in monitoramento["categorias"]["autarquiasOrgaosSecretarias"]:
                    if autarquia == 'Copom':
                        existeCopom = True
                    else:
                        filtros.append(autarquiasOrgaosSecretarias[autarquia])
                searchQueryAutarquias = deepcopy(searchQuery)
                searchQueryAutarquias['$search']["index"] = "DiarioSearch"
                if len(exclude) > 0:
                    if searchQueryAutarquias["$search"]["compound"].get("mustNot") is not None:
                        for id in exclude:
                            searchQueryAutarquias["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                    else:
                        searchQueryAutarquias["$search"]["compound"]["mustNot"] = []
                        for id in exclude:
                            searchQueryAutarquias["$search"]["compound"]["mustNot"].append({
                                "equals": {
                                    "value": id,
                                    "path": "id_dou"
                                }
                            })
                searchQueryAutarquias["$search"]["compound"]["must"] += [
                    {"phrase": {
                        "query": filtros,
                        "path": 'orgao_dou_data_list' 
                    }},
                    {"equals": {
                        "value": data_hoje,
                        "path": "publicado_dou_data"
                    }}
                ]
                searchQueryCount = {"$searchMeta": searchQueryAutarquias["$search"]}
                searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                count = self.diarioCollection.aggregate([searchQueryCount])
                for document in count:
                    notificacao["categorias"]["autarquiasOrgaosSecretarias"] = document["count"]["total"]
                    notificacao["atualizacoes"] += document["count"]["total"]
                # print("Autarquias: ", notificacao["categorias"]["autarquiasOrgaosSecretarias"])
            
            if len(monitoramento["categorias"]["congresso"]) > 0:
                tipos = ["PEC", "PLP", "PL", "MPV", "PLV", "PDC", "PLN", "VET"]
                congresso = monitoramento["categorias"]["congresso"]
                if 'Votações' in congresso:
                    exclude = []
                    for item in monitoramento["acompanhar"]:
                        if item["tipo"] == "Votações":
                            exclude.append(item["id"])
                    ## Camara
                    searchQueryVotacoesCamara = deepcopy(searchQuery)
                    searchQueryVotacoesCamara['$search']["index"] = "ProposicaoSearch"
                    searchQueryVotacoesCamara["$search"]["compound"]["filter"] = [
                        {"text": {
                            "path": 'siglaTipo', 
                            "query": tipos
                        }}
                    ]
                    proposicao_db = self.camaraProposicaoCollection.aggregate([
                        searchQueryVotacoesCamara,
                        {"$project": {
                            "id": 1
                        }}
                    ])
                    ids = []
                    if proposicao_db is not None:
                        for proposicao in proposicao_db:
                            ids.append(proposicao["id"])
                    if len(ids) > 0:
                        searchQueryVotacao = {
                            "$search": {
                                "index": "VotacoesProposicaoSearch",
                                "compound": {
                                    "must": []
                                }
                            }
                        }
                        for id in ids:
                            searchQueryVotacao["$search"]["compound"]["must"].append({
                                "equals": {
                                     "value": ObjectId(id),
                                     "path": "_id"
                                }
                            })
                        if len(exclude) > 0:
                            searchQueryVotacao["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryVotacao["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                        searchQueryVotacao["$search"]["compound"]["must"] += [
                            {"text": {
                                "query": data_hoje,
                                "path": 'data'
                            }}
                        ]
                        searchQueryCount = {"$searchMeta": searchQueryVotacao["$search"]}
                        searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                        count = self.camaraProposicaoVotacoesCollection.aggregate([searchQueryCount])
                        for document in count:
                            notificacao["categorias"]["congresso"]["votacoes"] = document["count"]["total"]
                            notificacao["atualizacoes"] += document["count"]["total"]
                        # print("Votações 1 ", document["count"]["total"])
                    ## Senado
                    searchQueryVotacoesSenado = deepcopy(searchQuery)
                    searchQueryVotacoesSenado['$search']["index"] = "MateriasSearch"
                    searchQueryVotacoesSenado["$search"]["compound"]["must"] += [
                        {"phrase": {
                            "query": tipos,
                            "path": 'Sigla' 
                        }}
                    ]
                    materia_db = self.senadoMateriasCollection.aggregate([
                        searchQueryVotacoesSenado,
                        {"$project": {
                            "id": 1
                        }}
                    ])
                    ids = []
                    if materia_db is not None:
                        for materia in materia_db:
                            ids.append(materia["_id"])
                    if len(ids) > 0:
                        searchQueryVotacao = {
                            "$search": {
                                "index": "VotacoesMateriaSearch",
                                "compound": {
                                    "must": []
                                }
                            }
                        }
                        for id in ids:
                            searchQueryVotacao["$search"]["compound"]["must"].append({
                                "equals": {
                                     "value": ObjectId(id),
                                     "path": "id"
                                }
                            })
                        if len(exclude) > 0:
                            searchQueryVotacao["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryVotacao["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                        searchQueryVotacao["$search"]["compound"]["must"] += [
                            {"text": {
                                "query": data_hoje,
                                "path": 'SessaoPlenaria.DataSessao', 
                            }}
                        ]
                        searchQueryCount = {"$searchMeta": searchQueryVotacao["$search"]}
                        searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                        count = self.senadoMateriaVotacoesCollection.aggregate([searchQueryCount])
                        for document in count:
                            notificacao["categorias"]["congresso"]["votacoes"] += document["count"]["total"]
                            notificacao["atualizacoes"] += document["count"]["total"]
                        # print("Votações 2 ", document["count"]["total"])
                if 'Proposições' in congresso:
                    exclude = []
                    for item in monitoramento["acompanhar"]:
                        if item["tipo"] == "Proposições":
                            exclude.append(item["id"])
                    ## Camara
                    searchQueryProposicoesCamara = deepcopy(searchQuery)
                    searchQueryProposicoesCamara['$search']["index"] = "ProposicaoSearch"
                    if len(exclude) > 0:
                        if searchQueryProposicoesCamara["$search"]["compound"].get("mustNot") is not None:
                            for id in exclude:
                                searchQueryProposicoesCamara["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "id"
                                    }
                                })
                        else:
                            searchQueryProposicoesCamara["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryProposicoesCamara["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "id"
                                    }
                                })
                    searchQueryProposicoesCamara["$search"]["compound"]["must"] += [
                        {"phrase": {
                            "query": tipos,
                            "path": 'siglaTipo' 
                        }},
                        {"regex": {
                            "path": "dataApresentacao",
                            "query": data_hoje+"(.*)",
                        }}
                    ]
                    searchQueryCount = {"$searchMeta": searchQueryProposicoesCamara["$search"]}
                    searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                    count = self.camaraProposicaoCollection.aggregate([searchQueryCount])
                    for document in count:
                        notificacao["categorias"]["congresso"]["proposicoes"] = document["count"]["total"]
                        notificacao["atualizacoes"] += document["count"]["total"]
                    # print('Proposições 1: ', document["count"]["total"])
                    ## Senado
                    searchQueryProposicoesSenado = deepcopy(searchQuery)
                    searchQueryProposicoesSenado['$search']["index"] = "MateriasSearch"
                    if len(exclude) > 0:
                        if searchQueryProposicoesSenado["$search"]["compound"].get("mustNot") is not None:
                            for id in exclude:
                                searchQueryProposicoesSenado["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                        else:
                            searchQueryProposicoesSenado["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryProposicoesSenado["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                    searchQueryProposicoesSenado["$search"]["compound"]["must"] += [
                        {"phrase": {
                            "query": tipos,
                            "path": 'Sigla' 
                        }},
                        {"equals": {
                            "value": data_hoje,
                            "path": "Data"
                        }}
                    ]
                    searchQueryCount = {"$searchMeta": searchQueryProposicoesSenado["$search"]}
                    searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                    count = self.senadoMateriasCollection.aggregate([searchQueryCount])
                    for document in count:
                        notificacao["categorias"]["congresso"]["proposicoes"] += document["count"]["total"]
                        notificacao["atualizacoes"] += document["count"]["total"]
                    # print('Proposições 2: ', document["count"]["total"])
                if 'Pronunciamentos' in congresso:
                    exclude = []
                    for item in monitoramento["acompanhar"]:
                        if item["tipo"] == "Pronunciamentos":
                            exclude.append(item["id"])
                    ## Camara
                    searchQueryPronunciamentosCamara = deepcopy(searchQuery)
                    searchQueryPronunciamentosCamara['$search']["index"] = "DiscursosSearch"
                    if len(exclude) > 0:
                        if searchQueryPronunciamentosCamara["$search"]["compound"].get("mustNot") is not None:
                            for id in exclude:
                                searchQueryPronunciamentosCamara["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                        else:
                            searchQueryPronunciamentosCamara["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryPronunciamentosCamara["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                    searchQueryPronunciamentosCamara["$search"]["compound"]["must"] += [
                        {"regex": {
                            "path": 'dataHoraInicio',
                            "query": data_hoje+"(.*)"
                        }}
                    ]
                    searchQueryCount = {"$searchMeta": searchQueryPronunciamentosCamara["$search"]}
                    searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                    count = self.deputadoDiscursosCollection.aggregate([searchQueryCount])
                    for document in count:
                        notificacao["categorias"]["congresso"]["pronunciamentos"] = document["count"]["total"]
                        notificacao["atualizacoes"] += document["count"]["total"]
                    # print('Pronunciamentos 1: ', document["count"]["total"])
                    ## Senado
                    searchQueryPronunciamentosSenado = deepcopy(searchQuery)
                    searchQueryPronunciamentosSenado['$search']["index"] = "ApartesSearch"
                    if len(exclude) > 0:
                        if searchQueryPronunciamentosSenado["$search"]["compound"].get("mustNot") is not None:
                            for id in exclude:
                                searchQueryPronunciamentosSenado["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                        else:
                            searchQueryPronunciamentosSenado["$search"]["compound"]["mustNot"] = []
                            for id in exclude:
                                searchQueryPronunciamentosSenado["$search"]["compound"]["mustNot"].append({
                                    "equals": {
                                        "value": id,
                                        "path": "_id"
                                    }
                                })
                    searchQueryPronunciamentosSenado["$search"]["compound"]["must"] += [
                        {"text": {
                            "query": data_hoje,
                            "path": 'DataPronunciamento', 
                        }}
                    ]
                    searchQueryCount = {"$searchMeta": searchQueryPronunciamentosSenado["$search"]}
                    searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                    count = self.senadorApartesCollection.aggregate([searchQueryCount])
                    for document in count:
                        notificacao["categorias"]["congresso"]["pronunciamentos"] += document["count"]["total"]
                        notificacao["atualizacoes"] += document["count"]["total"]
                    # print('Pronunciamentos 2: ', document["count"]["total"])
            
            if monitoramento["categorias"].get("judiciario") is not None:
                if len(monitoramento["categorias"]["judiciario"]) > 0:
                    judiciario = monitoramento["categorias"]["judiciario"]
                    if 'STF' in judiciario:
                        exclude = []
                        for item in monitoramento["acompanhar"]:
                            if item["tipo"] == "judiciario":
                                exclude.append(item["id"])
                        searchQuerySTFProcessos = deepcopy(searchQuery)
                        searchQuerySTFProcessos['$search']["index"] = "STFProcessosSearch"
                        if len(exclude) > 0:
                            if searchQuerySTFProcessos["$search"]["compound"].get("mustNot") is not None:
                                for id in exclude:
                                    searchQuerySTFProcessos["$search"]["compound"]["mustNot"].append({
                                        "equals": {
                                            "value": id,
                                            "path": "_id"
                                        }
                                    })
                            else:
                                searchQuerySTFProcessos["$search"]["compound"]["mustNot"] = []
                                for id in exclude:
                                    searchQuerySTFProcessos["$search"]["compound"]["mustNot"].append({
                                        "equals": {
                                            "value": id,
                                            "path": "_id"
                                        }
                                    })
                        searchQuerySTFProcessos["$search"]["compound"]["must"] += [
                            {"text": {
                                "query": data_hoje,
                                "path": 'andamentos.data' 
                            }}
                        ]
                        searchQueryCount = {"$searchMeta": searchQuerySTFProcessos["$search"]}
                        searchQueryCount["$searchMeta"]["count"] = {"type": "total"}
                        count = self.STFProcessosCollection.aggregate([searchQueryCount])
                        for document in count:
                            notificacao["categorias"]["judiciario"]["stf"] = document["count"]["total"]
                            notificacao["atualizacoes"] += document["count"]["total"]
                        # print('judiciario STF processos: ', notificacao["categorias"]["judiciario"]["stf"])

            if len(monitoramento["categorias"]["noticias"]) > 0:
                exclude = []
                for item in monitoramento["acompanhar"]:
                    if item["tipo"] == "noticias":
                        exclude.append(item["id"])
                noticias =  monitoramento["categorias"]["noticias"]
                if "Poder360" in noticias:
                    count = []
                    query = ""
                    exclude_query = ""
                    assuntos = []
                    for assunto in monitoramento["assuntos"]:
                        assuntos.append(assunto.replace(" ", "-"))
                    
                    if monitoramento.get("tipo_busca") is not None:
                        if monitoramento["tipo_busca"] == "e":
                            query = "+".join(assuntos)
                        else:
                            query = ",".join(assuntos)
                    else:
                        query = ",".join(assuntos)
                    
                    if monitoramento.get("assuntos_exclui") is not None:
                        assunto = []
                        for assunto in monitoramento["assuntos_exclui"]:
                            assuntos.append(assunto.replace(" ", "-"))
                        exclude_query = ",".join(assuntos)

                    url = "https://www.poder360.com.br/wp-json/v1/total-postagens?tag={assuntos}&date={data}".format(assuntos=query, data=data_hoje)
                    response = requests.get(url)
                    # print("noticias Poder360: ", int(response.content))
                    notificacao["categorias"]["noticias"]["poder360"] = int(response.content)
                    notificacao["atualizacoes"] += int(response.content)

            # print(json.dumps(notificacao, indent=2, default=str))
            # """
            # break
            # print("atualizacoes: ", notificacao["atualizacoes"])
            if notificacao["atualizacoes"] > 0:
                not_db = self.usuariosNotificacoesCollection.find({"mon_id": monitoramento["_id"]}).sort("_id", -1).limit(1)
                notificacao_db = None
                for notifica in not_db:
                    notificacao_db = notifica
                if notificacao_db is not None:
                    if str(notificacao["data"]).split(" ")[0] == str(notificacao_db["data"]).split(" ")[0]:
                        if notificacao["categorias"]["agencias_reguladoras"] >= notificacao_db["categorias"]["agencias_reguladoras"] or notificacao["categorias"]["ministerios"] >= notificacao_db["categorias"]["ministerios"] or notificacao["categorias"]["autarquiasOrgaosSecretarias"] >= notificacao_db["categorias"]["autarquiasOrgaosSecretarias"] or notificacao["categorias"]["diarioOficial"] >= notificacao_db["categorias"]["diarioOficial"] or notificacao["categorias"]["congresso"]["votacoes"] >= notificacao_db["categorias"]["congresso"]["votacoes"] or notificacao["categorias"]["congresso"]["pronunciamentos"] >= notificacao_db["categorias"]["congresso"]["pronunciamentos"] or notificacao["categorias"]["congresso"]["proposicoes"] >= notificacao_db["categorias"]["congresso"]["proposicoes"] or notificacao["categorias"]["judiciario"]["stf"] >= notificacao_db["categorias"]["judiciario"]["stf"] or notificacao["categorias"]["noticias"]["poder360"] >= notificacao_db["categorias"]["noticias"]["poder360"]:
                            if notificacao["categorias"]["agencias_reguladoras"] >= notificacao_db["categorias"]["agencias_reguladoras"]:
                                notificacao["categorias"]["agencias_reguladoras"] -= notificacao_db["categorias"]["agencias_reguladoras"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["agencias_reguladoras"]
                            if notificacao["categorias"]["ministerios"] >= notificacao_db["categorias"]["ministerios"]:
                                notificacao["categorias"]["ministerios"] -= notificacao_db["categorias"]["ministerios"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["ministerios"]
                            if notificacao["categorias"]["autarquiasOrgaosSecretarias"] >= notificacao_db["categorias"]["autarquiasOrgaosSecretarias"]:
                                notificacao["categorias"]["autarquiasOrgaosSecretarias"] -= notificacao_db["categorias"]["autarquiasOrgaosSecretarias"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["autarquiasOrgaosSecretarias"]
                            if notificacao["categorias"]["diarioOficial"] >= notificacao_db["categorias"]["diarioOficial"]:
                                notificacao["categorias"]["diarioOficial"] -= notificacao_db["categorias"]["diarioOficial"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["diarioOficial"]
                            if notificacao["categorias"]["congresso"]["votacoes"] >= notificacao_db["categorias"]["congresso"]["votacoes"]:
                                notificacao["categorias"]["congresso"]["votacoes"] -= notificacao_db["categorias"]["congresso"]["votacoes"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["congresso"]["votacoes"]
                            if notificacao["categorias"]["congresso"]["pronunciamentos"] >= notificacao_db["categorias"]["congresso"]["pronunciamentos"]:
                                notificacao["categorias"]["congresso"]["pronunciamentos"] -= notificacao_db["categorias"]["congresso"]["pronunciamentos"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["congresso"]["pronunciamentos"]
                            if notificacao["categorias"]["congresso"]["proposicoes"] >= notificacao_db["categorias"]["congresso"]["proposicoes"]:
                                notificacao["categorias"]["congresso"]["proposicoes"] -= notificacao_db["categorias"]["congresso"]["proposicoes"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["congresso"]["proposicoes"]
                            if notificacao["categorias"]["judiciario"]["stf"] >= notificacao_db["categorias"]["judiciario"]["stf"]:
                                notificacao["categorias"]["judiciario"]["stf"] -= notificacao_db["categorias"]["judiciario"]["stf"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["judiciario"]["stf"]
                            if notificacao["categorias"]["noticias"]["poder360"] >= notificacao_db["categorias"]["noticias"]["poder360"]:
                                notificacao["categorias"]["noticias"]["poder360"] -= notificacao_db["categorias"]["noticias"]["poder360"]
                                notificacao["atualizacoes"] -= notificacao_db["categorias"]["noticias"]["poder360"]
                            # print("teste 1: novos itens no dia")
                            # self.usuariosNotificacoesCollection.insert_one(notificacao)
                            if notificacao["atualizacoes"] > 0:
                                notificacoes.append(notificacao)
                            # else:
                            #     print("sem atualizações")
                        # else:
                        #     print("teste 2: sem diferencas")
                    elif notificacao["data"] > notificacao_db["data"]:
                        # print("teste 3: primeira notificacao do dia")
                        # self.usuariosNotificacoesCollection.insert_one(notificacao)
                        notificacoes.append(notificacao)
                    # else:
                    #     print("teste 4: nao registrou")
                else:
                    # print("teste 5: primeira notificacao do monitoramento")
                    # self.usuariosNotificacoesCollection.insert_one(notificacao)
                    notificacoes.append(notificacao)
            # else:
            #     print("teste 6: sem atualizações")
            # break

        if len(notificacoes) > 0:
            # print(notificacoes)
            response = self.usuariosNotificacoesCollection.insert_many(notificacoes)

scrapRun = Base()
scrapRun.run()