from celery.schedules import crontab  # pyright: ignore[reportMissingImports]
from datetime import timedelta

# celery -A celery_scrap beat --loglevel=info --scheduler=celery.beat.PersistentScheduler
# or
# python3 -m celery -A celery_scrap beat --loglevel=info --scheduler=celery.beat.PersistentScheduler

beat_schedule = {
    #Diário Oficial da União
    'task_scraperDou1': {
        'task': 'celery_scrap.tasks.task_scraperDou1',
        'schedule': crontab(minute=0, hour='5, 16', day_of_week='mon-fri'),
    },
    'task_scraperDou2': {
        'task': 'celery_scrap.tasks.task_scraperDou2',
        'schedule': crontab(minute=0, hour='5, 16', day_of_week='mon-fri'),
    },
    'task_scraperDou3': {
        'task': 'celery_scrap.tasks.task_scraperDou3',
        'schedule': crontab(minute=0, hour='5, 16', day_of_week='mon-fri'),
    },
    'task_scraperDou1Extras': {
        'task': 'celery_scrap.tasks.task_scraperDou1Extras',
        'schedule': crontab(minute=0, hour='3', day_of_week='2-6'),
    },
    'task_scraperDou2Extras': {
        'task': 'celery_scrap.tasks.task_scraperDou2Extras',
        'schedule': crontab(minute=0, hour='3', day_of_week='2-6'),
    },
    'task_scraperDou3Extras': {
        'task': 'celery_scrap.tasks.task_scraperDou3Extras',
        'schedule': crontab(minute=0, hour='3', day_of_week='2-6'),
    },
    # Anatel
    'task_ScraperAnatel': {
        'task': 'celery_scrap.tasks.task_ScraperAnatel',
        'schedule': crontab(minute=0, hour=12),
    },
    #Bacen 
    #Normativos
    'task_ScraperBacenNormativos': {
        'task': 'celery_scrap.tasks.task_ScraperBacenNormativos',
        'schedule': crontab(minute=0, hour='16'),
    },
    #Copom Normativos
    'task_ScraperBacenCopomNormativos': {
        'task': 'celery_scrap.tasks.task_ScraperBacenCopomNormativos',
        'schedule': crontab(minute=0, hour='17'),
    },
    #Agendas
    'task_ScraperAgendaCompromisso': {
        'task': 'celery_scrap.tasks.task_ScraperAgendaCompromisso',
        'schedule': crontab(minute=15, hour="5,10,15"),
    },
    #Agenda do Planalto
    'task_ScraperPlanalto': {
        'task': 'celery_scrap.tasks.task_ScraperPlanalto',
        'schedule': crontab(minute=0, hour="*/4"),
    },
    #Normativos de órgão e agências 
    'task_ScraperAnacNormativas': {                    
        'task': 'celery_scrap.tasks.task_ScraperAnacNormativas',
        'schedule': crontab(minute='0', hour='12,23'),
    },
    'task_ScraperAnacUltimosAtos': {
        'task': 'celery_scrap.tasks.task_ScraperAnacUltimosAtos',
        'schedule': crontab(minute='0', hour='1', day_of_week='sun,fri'),
    },
    #REVISA <-- 
    'task_scraperAns': {
        'task': 'celery_scrap.tasks.task_scraperAns',   
        'schedule': crontab(minute='0', hour='2', day_of_week='sunday'),
    },
    'task_scraperAnvisa': {
        'task': 'celery_scrap.tasks.task_scraperAnvisa',
        'schedule': crontab(minute='0', hour='1', day_of_week='sun,thu,sat'),
    },
    'task_scraperReceitaNormativos': {
        'task': 'celery_scrap.tasks.task_scraperReceitaNormativos',
        'schedule': crontab(minute='0', hour='11,23'),
    },
    #REVISA <-- BLOQUEADO PELO TCU
    'task_scraperTCU': {   
        'task': 'celery_scrap.tasks.task_scraperTCU',     
        'schedule': crontab(minute='0', hour='5', day_of_week='sunday'),
    },
    'task_scraperDetalhamentoEmendasParlamentares': {    
        'task': 'celery_scrap.tasks.task_scraperDetalhamentoEmendasParlamentares',
        'schedule': crontab(minute='0', hour='14'),
    },
    #Câmara dos Deputados
    'task_CamaraProposicoes': {
        'task': 'celery_scrap.tasks.task_CamaraProposicoes',
        'schedule': crontab(minute=0, hour='*/4', day_of_week='mon-fri'),
    },
    'task_CamaraAtualizaVotacao': {
        'task': 'celery_scrap.tasks.task_CamaraAtualizaVotacao',
        'schedule': crontab(minute='30', hour='3', day_of_week='mon-fri'),
    },
    'task_CamaraProcuraVotacao': {
        'task': 'celery_scrap.tasks.task_CamaraProcuraVotacao',
        'schedule': crontab(minute='30', hour='4', day_of_week='mon-fri'),
    },
    'task_CamaraVotacao': {
        'task': 'celery_scrap.tasks.task_CamaraBaixaVotacao',
        'schedule': crontab(minute='30', hour='*/4', day_of_week='mon-fri'),
    },
    'task_CamaraBaixaBancadas': {
        'task': 'celery_scrap.tasks.task_CamaraBaixaBancadas',
        'schedule': crontab(minute='30', hour='5'),
    },
    'task_CamaraDetalhamentoDeputados': {
        'task': 'celery_scrap.tasks.task_CamaraDetalhamentoDeputados',
        'schedule': crontab(minute='0', hour='23', day_of_week='tue,sun'),
    },
    'task_CamaraAtualizaDeputados': {
        'task': 'celery_scrap.tasks.task_CamaraAtualizaDeputados',
        'schedule': crontab(minute='0', hour='1', day_of_week='tue,sun'),
    },
    'task_CamaraDespesas': {
        'task': 'celery_scrap.tasks.task_CamaraDespesas',
        'schedule': crontab(minute='0', hour='1', day_of_week='mon-fri'),
    },
    'task_CamaraDiscursos': {
        'task': 'celery_scrap.tasks.task_CamaraDiscursos',
        'schedule': crontab(minute='0', hour='11,23', day_of_week='mon-fri'),
    },
    'task_CamaraEventos': {
        'task': 'celery_scrap.tasks.task_CamaraEventos',
        'schedule': crontab(minute='0', hour='3,18', day_of_week='mon-fri'),
    },
    'task_CamaraFrentes': {
        'task': 'celery_scrap.tasks.task_CamaraFrentes',
        'schedule': crontab(minute='0', hour='17', day_of_week='tue-thu'),
    },
    'task_CamaraLegislatura': {
        'task': 'celery_scrap.tasks.task_CamaraLegislatura',
        'schedule': crontab(minute='0', hour='19', day_of_week='tue,thu'),
    },
    'task_CamaraOrgaos': {
        'task': 'celery_scrap.tasks.task_CamaraOrgaos',
        'schedule': crontab(minute='0', hour='19', day_of_week='tue,thu'),
    },
    'task_CamaraPartidos': {
        'task': 'celery_scrap.tasks.task_CamaraPartidos',
        'schedule': crontab(minute='0', hour='7,19', day_of_week='sat'),
    },
    #Senado
    # 'task_SenadoMateria': {
    #     'task': 'celery_scrap.tasks.task_SenadoMateria',
    #     'schedule': crontab(minute=0, hour='10,18', day_of_week='mon-fri'),
    # },
    'task_SenadoMateriaAtualiza': {
        'task': 'celery_scrap.tasks.task_SenadoMateriaAtualiza',
        'schedule': crontab(minute=0, hour='*/4', day_of_week='mon-fri'),
    },
    'task_SenadoBaixaBancadas': {
        'task': 'celery_scrap.tasks.task_SenadoBaixaBancadas',
        'schedule': crontab(minute=0, hour='5'),
    },
    'task_SenadoAgendaPlenario': {
        'task': 'celery_scrap.tasks.task_SenadoAgendaPlenario',
        'schedule': crontab(minute=0, hour='14,19', day_of_week='mon-fri'),
    },
    'task_SenadoSenadorApartesDiscursos': {
        'task': 'celery_scrap.tasks.task_SenadoSenadorApartesDiscursos',
        'schedule': crontab(minute=0, hour='11,15', day_of_week='mon-fri'),
    },
    'task_SenadoComissaoTemporaria': {
        'task': 'celery_scrap.tasks.task_SenadoComissaoTemporaria',
        'schedule': crontab(minute=0, hour='20', day_of_week='sun,wed'),
    },
    'task_SenadoComissao': {
        'task': 'celery_scrap.tasks.task_SenadoComissao',
        'schedule': crontab(minute=0, hour='16', day_of_week='mon-fri'),
    },
    'task_SenadoColegiados': {
        'task': 'celery_scrap.tasks.task_SenadoColegiados',
        'schedule': crontab(minute=0, hour='16', day_of_week='mon-fri'),
    },
    'task_SenadoDetalhamentoSenadores': {
        'task': 'celery_scrap.tasks.task_SenadoDetalhamentoSenadores',
        'schedule': crontab(minute='0', hour='23', day_of_week='tue,sun'),
    },
    'task_SenadoAtualizaSenadores': {
        'task': 'celery_scrap.tasks.task_SenadoAtualizaSenadores',
        'schedule': crontab(minute='0', hour='1', day_of_week='tue,sun'),
    },
    'task_SenadoAtualizaSituacaoSenadores': {
        'task': 'celery_scrap.tasks.task_SenadoAtualizaSituacaoSenadores',
        'schedule': crontab(minute='0', hour='3', day_of_week='tue,sun'),
    },
    'task_SenadoComplemento': {
        'task': 'celery_scrap.tasks.task_SenadoComplemento',
        'schedule': crontab(minute='0', hour='8,20', day_of_week='mon-fri'),
    },
    # STF
    'task_RepercussaoGeralSTF': {
        'task': 'celery_scrap.tasks.task_RepercussaoGeralSTF',
        'schedule': crontab(minute='0', hour='3', day_of_week='mon-fri'),
    },
    'task_AgendaSTF': {
        'task': 'celery_scrap.tasks.task_AgendaSTF',
        'schedule': crontab(minute='0', hour='5', day_of_week='mon-fri'),
    },
    'task_InformativosSTF': {
        'task': 'celery_scrap.tasks.task_InformativosSTF',
        'schedule': crontab(minute='0', hour='6', day_of_week='sat'),
    },
    'task_MinistrosSTF': {
        'task': 'celery_scrap.tasks.task_MinistrosSTF',
        'schedule': crontab(minute='0', hour='6', day_of_month=1),
    },
    'task_PautaSTF': {
        'task': 'celery_scrap.tasks.task_PautaSTuF',
        'schedule': crontab(minute='0', hour='4', day_of_week='mon-fri'),
    },
    # 'task_ProcessosSTF': {
    #     'task': 'celery_scrap.tasks.task_ProcessosSTF',
    #     'schedule': crontab(minute='0', hour='23', day_of_week='mon-fri'),
    # },
    # 'task_ProcessosSTF_RG': {
    #     'task': 'celery_scrap.tasks.task_ProcessosSTF_RG',
    #     'schedule': crontab(minute='0', hour='23', day_of_week='mon-fri'),
    # },
    # 'task_ProcessosSTF_Informativos': {
    #     'task': 'celery_scrap.tasks.task_ProcessosSTF_Informativos',
    #     'schedule': crontab(minute='0', hour='1', day_of_week='sun'),
    # },
    # 'task_ProcessosSTF_AcervoAtivos': {
    #     'task': 'celery_scrap.tasks.task_ProcessosSTF_AcervoAtivos',
    #     'schedule': crontab(minute='0', hour='23', day_of_week='mon-fri'),
    # },
    # 'task_ProcessosSTF_Decisoes': {
    #     'task': 'celery_scrap.tasks.task_ProcessosSTF_Decisoes',
    #     'schedule': crontab(minute='0', hour='18', day_of_week='mon-fri'),
    # },
    'task_ProcessosSTF_DJe': {
        'task': 'celery_scrap.tasks.task_ProcessosSTF_DJe',
        'schedule': crontab(minute='0', hour='1', day_of_week='tue-sat'),
    },
    # Usuarios
    'task_UsuariosNotificacoesMonitoramento': {
        'task': 'celery_scrap.tasks.task_UsuariosNotificacoesMonitoramento',
        'schedule': crontab(minute='0', hour='7,12'),
    },
    'task_UsuariosNotificacoesEmail_8': {
        'task': 'celery_scrap.tasks.task_UsuariosNotificacoesEmail_8',
        'schedule': crontab(minute='0', hour='8', day_of_week='mon-fri'),
    },
    'task_UsuariosNotificacoesEmail_13': {
        'task': 'celery_scrap.tasks.task_UsuariosNotificacoesEmail_13',
        'schedule': crontab(minute='0', hour='13', day_of_week='mon-fri'),
    },
    'task_AlertaAbandonoCarrinhoEmail': {
        'task': 'celery_scrap.tasks.task_AlertaAbandonoCarrinhoEmail',
        'schedule': crontab(minute='0', hour='15', day_of_week='mon,wed,fri'),
    },
    ## Scrapers Agências de Noticias
    'task_ScrapersNoticiasCamara': {
        'task': 'celery_scrap.tasks.task_ScrapersNoticiasCamara',
        'schedule': crontab(minute='0', hour='13,20', day_of_week='mon-fri'),
    },
    'task_ScrapersNoticiasSenado': {
        'task': 'celery_scrap.tasks.task_ScrapersNoticiasSenado',
        'schedule': crontab(minute='0', hour='13,20', day_of_week='mon-fri'),
    },
    'task_ScraperCIDH': {
        'task': 'celery_scrap.tasks.task_ScraperCIDH',
        'schedule': crontab(minute='0', hour='12,19'),
    },
    'task_ScraperTSTNoticias': {
        'task': 'celery_scrap.tasks.task_ScraperTSTNoticias',
        'schedule': crontab(minute='0', hour='8,18'),
    },
    ## Scrapers arquivos da home
    'task_ScrapersArquivosHomeDesktop': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeDesktop',
        'schedule': crontab(minute='0', hour='6,8,10,12,14,16,18,20,22'),
    },
    'task_ScrapersArquivosHomeDesktop2355': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeDesktop',
        'schedule': crontab(minute='55', hour='23'),
    },
    'task_ScrapersArquivosHomeTablet': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeTablet',
        'schedule': crontab(minute='0', hour='6,8,10,12,14,16,18,20,22'),
    },
    'task_ScrapersArquivosHomeTablet2355': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeTablet',
        'schedule': crontab(minute='55', hour='23'),
    },
    'task_ScrapersArquivosHomeMobile': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeMobile',
        'schedule': crontab(minute='0', hour='6,8,10,12,14,16,18,20,22'),
    },
    'task_ScrapersArquivosHomeMobile2355': {
        'task': 'celery_scrap.tasks.task_ScrapersArquivosHomeMobile',
        'schedule': crontab(minute='55', hour='23'),
    },
    # NOTICIAS
    # 'task_ScraperAgenciaBrasil': {
    #     'task': 'celery_scrap.tasks.task_ScraperAgenciaBrasil',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperAgenciaCamaraDeputados': {
    #     'task': 'celery_scrap.tasks.task_ScraperAgenciaCamaraDeputados',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperCIDH': {
    #     'task': 'celery_scrap.tasks.task_ScraperCIDH',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperCNJ': {
    #     'task': 'celery_scrap.tasks.task_ScraperCNJ',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperDPU': {
    #     'task': 'celery_scrap.tasks.task_ScraperDPU',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperFDUSP': {
    #     'task': 'celery_scrap.tasks.task_ScraperFDUSP',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperOABNacional': {
    #     'task': 'celery_scrap.tasks.task_ScraperOABNacional',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperPF': {
    #     'task': 'celery_scrap.tasks.task_ScraperPF',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperSenadoNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperSenadoNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperSTFNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperSTFNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperSTJNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperSTJNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperSTM': {
    #     'task': 'celery_scrap.tasks.task_ScraperSTM',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTCUNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTCUNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJDFTNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJDFTNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJESNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJESNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJMGNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJMGNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJPRNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJPRNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJRJNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJRJNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJRSNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJRSNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJSCNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJSCNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTJSPNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTJSPNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTRF1Noticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTRF1Noticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTRF2Noticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTRF2Noticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTRF4Noticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTRF4Noticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTRF5Noticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTRF5Noticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTRF6Noticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTRF6Noticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTSENoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTSENoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    # 'task_ScraperTSTNoticias': {
    #     'task': 'celery_scrap.tasks.task_ScraperTSTNoticias',
    #     'schedule': crontab(minute='0', hour='8,18'),
    # },
    
    # MOEDAS (DOOH)
    'task_moeda_bolsa_valores': {
        'task': 'celery_scrap.tasks.task_moeda_bolsa_valores',
        'schedule': crontab(minute='*/5'),
    },
    'task_moeda_bovespa': {
        'task': 'celery_scrap.tasks.task_moeda_bovespa',
        'schedule': crontab(minute='*/5'),
    },
    'task_moeda_londres': {
        'task': 'celery_scrap.tasks.task_moeda_londres',
        'schedule': crontab(minute='*/5'),
    },
    'task_moeda_nasdaq': {
        'task': 'celery_scrap.tasks.task_moeda_nasdaq',
        'schedule': crontab(minute='*/5'),
    },
    'task_moeda_temperatura': {
        'task': 'celery_scrap.tasks.task_moeda_temperatura',
        'schedule': crontab(minute='*/5'),
    },
    'task_moeda_xangai': {
        'task': 'celery_scrap.tasks.task_moeda_xangai',
        'schedule': crontab(minute='*/5'),
    }
}
