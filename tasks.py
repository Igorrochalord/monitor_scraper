# pyright: reportMissingImports=false
import logging
import os
from datetime import datetime, timedelta

try:
    from .connect_local import db
except Exception:
    from connect_local import db

logger = logging.getLogger(__name__)


def _force_single_page_on_instance(run_callable):
    instance = getattr(run_callable, "__self__", None)
    if instance is None:
        return

    for attr_name in dir(instance):
        upper_attr = attr_name.upper()
        if "PAGE" not in upper_attr and "PAGINA" not in upper_attr:
            continue
        try:
            current_value = getattr(instance, attr_name)
        except Exception:
            continue
        if isinstance(current_value, int) and current_value > 1:
            try:
                setattr(instance, attr_name, 1)
            except Exception:
                pass


def monitor_wrapper(scraper_id, run_callable):
    start_time = datetime.now()
    logger.info(f"🚀 Executando: {scraper_id}")

    noticias_before = None
    conteudo_before = None
    if db is not None:
        try:
            noticias_before = db["noticias"].count_documents({})
            conteudo_before = db["noticias_conteudo"].count_documents({})
        except Exception:
            noticias_before = None
            conteudo_before = None

    try:
        os.environ["SCRAPER_PAGE_LIMIT"] = "1"
        _force_single_page_on_instance(run_callable)
        run_callable()
        status = "Sucesso"
    except Exception as e:
        logger.error(f"❌ Erro em {scraper_id}: {str(e)}")
        status = f"Erro: {str(e)}"

    quantidade = 0
    try:
        if db is not None:
            noticias_after = db["noticias"].count_documents({})
            conteudo_after = db["noticias_conteudo"].count_documents({})

            if noticias_before is not None:
                quantidade = max(noticias_after - noticias_before, 0)

            if quantidade == 0 and conteudo_before is not None:
                quantidade = max(conteudo_after - conteudo_before, 0)

            db.monitoramento.update_one(
                {"nome": scraper_id},
                {
                    "$set": {
                        "quantidade": quantidade,
                        "ultima_execucao": start_time,
                        "status": status,
                        "proxima_execucao": datetime.now() + timedelta(hours=6),
                    }
                },
                upsert=True,
            )
    except Exception as e:
        logger.error(f"❌ Falha ao atualizar monitoramento de {scraper_id}: {str(e)}")

    return quantidade


def task_Agencia_Publica():
    try:
        from .scraperNoticias.scraper_Agencia_Publica import ScraperAgenciaPublica
    except Exception:
        from scraperNoticias.scraper_Agencia_Publica import ScraperAgenciaPublica
    return monitor_wrapper("Agencia_Publica", ScraperAgenciaPublica().run)


def task_Agencia_Brasil():
    try:
        from .scraperNoticias.scraper_agencia_brasil import Base
    except Exception:
        from scraperNoticias.scraper_agencia_brasil import Base
    return monitor_wrapper("Agencia_Brasil", Base().run)


def task_Agencia_DF():
    try:
        from .scraperNoticias.scraper_agencia_df import ScraperAgenciaBrasilia
    except Exception:
        from scraperNoticias.scraper_agencia_df import ScraperAgenciaBrasilia
    return monitor_wrapper("Agencia_DF", ScraperAgenciaBrasilia().run)


def task_Agencia_GOV():
    try:
        from .scraperNoticias.scraper_agencia_gov import Base
    except Exception:
        from scraperNoticias.scraper_agencia_gov import Base
    return monitor_wrapper("Agencia_GOV", Base().run)


def task_Agencia_IBGE():
    try:
        from .scraperNoticias.scraper_agencia_ibge import ScraperIBGE
    except Exception:
        from scraperNoticias.scraper_agencia_ibge import ScraperIBGE
    return monitor_wrapper("Agencia_IBGE", ScraperIBGE().run)


def task_Agencia_Minas():
    try:
        from .scraperNoticias.scraper_agencia_minas import ScraperAgenciaMinas
    except Exception:
        from scraperNoticias.scraper_agencia_minas import ScraperAgenciaMinas
    return monitor_wrapper("Agencia_Minas", ScraperAgenciaMinas().run)


def task_Agencia_SP():
    try:
        from .scraperNoticias.scraper_agencia_sp import Base
    except Exception:
        from scraperNoticias.scraper_agencia_sp import Base
    return monitor_wrapper("Agencia_SP", Base().run)


def task_ALAC():
    try:
        from .scraperNoticias.scraper_alac import Base
    except Exception:
        from scraperNoticias.scraper_alac import Base
    return monitor_wrapper("ALAC", Base().run)


def task_ALEGO():
    try:
        from .scraperNoticias.scraper_alego import ScraperALEGO
    except Exception:
        from scraperNoticias.scraper_alego import ScraperALEGO
    return monitor_wrapper("ALEGO", ScraperALEGO().run)


def task_ALEMA():
    try:
        from .scraperNoticias.scraper_alema import AlemaScraper
    except Exception:
        from scraperNoticias.scraper_alema import AlemaScraper
    return monitor_wrapper("ALEMA", AlemaScraper().run)


def task_ALEPI():
    try:
        from .scraperNoticias.scraper_alepi import AlpiScraper
    except Exception:
        from scraperNoticias.scraper_alepi import AlpiScraper
    return monitor_wrapper("ALEPI", AlpiScraper().run)


def task_ALERJ():
    try:
        from .scraperNoticias.scraper_alerj import ScraperALERJ
    except Exception:
        from scraperNoticias.scraper_alerj import ScraperALERJ
    return monitor_wrapper("ALERJ", ScraperALERJ().run)


def task_ALES():
    try:
        from .scraperNoticias.scraper_ales import ScraperALES
    except Exception:
        from scraperNoticias.scraper_ales import ScraperALES
    return monitor_wrapper("ALES", ScraperALES().run)


def task_ALESC():
    try:
        from .scraperNoticias.scraper_alesc import ScraperALSC
    except Exception:
        from scraperNoticias.scraper_alesc import ScraperALSC
    return monitor_wrapper("ALESC", ScraperALSC().run)


def task_ALESP():
    try:
        from .scraperNoticias.scraper_alesp import AlSpScraper
    except Exception:
        from scraperNoticias.scraper_alesp import AlSpScraper
    return monitor_wrapper("ALESP", AlSpScraper().run)


def task_ALMG():
    try:
        from .scraperNoticias.scraper_almg import ScraperALMG
    except Exception:
        from scraperNoticias.scraper_almg import ScraperALMG
    return monitor_wrapper("ALMG", ScraperALMG().run)


def task_ALMS():
    try:
        from .scraperNoticias.scraper_alms import ScraperALMS
    except Exception:
        from scraperNoticias.scraper_alms import ScraperALMS
    return monitor_wrapper("ALMS", ScraperALMS().run)


def task_ALRN():
    try:
        from .scraperNoticias.scraper_alrn import AleceScraper
    except Exception:
        from scraperNoticias.scraper_alrn import AleceScraper
    return monitor_wrapper("ALRN", AleceScraper().run)


def task_ALRO():
    try:
        from .scraperNoticias.scraper_alro import AleroScraper
    except Exception:
        from scraperNoticias.scraper_alro import AleroScraper
    return monitor_wrapper("ALRO", AleroScraper().run)


def task_ALRS():
    try:
        from .scraperNoticias.scraper_alrs import ScraperALRS
    except Exception:
        from scraperNoticias.scraper_alrs import ScraperALRS
    return monitor_wrapper("ALRS", ScraperALRS().run)


def task_ALTO():
    try:
        from .scraperNoticias.scraper_alto import AltoScraper
    except Exception:
        from scraperNoticias.scraper_alto import AltoScraper
    return monitor_wrapper("ALTO", AltoScraper().run)


def task_ANPR():
    try:
        from .scraperNoticias.scraper_anpr import ScraperANPR
    except Exception:
        from scraperNoticias.scraper_anpr import ScraperANPR
    return monitor_wrapper("ANPR", ScraperANPR().run)


def task_Camara_BH():
    try:
        from .scraperNoticias.scraper_camara_BH import CmbhScraper
    except Exception:
        from scraperNoticias.scraper_camara_BH import CmbhScraper
    return monitor_wrapper("Camara_BH", CmbhScraper().run)


def task_CIDH():
    try:
        from .scraperNoticias.scraper_cidh import Base
    except Exception:
        from scraperNoticias.scraper_cidh import Base
    return monitor_wrapper("CIDH", Base().run)


def task_CNJ():
    try:
        from .scraperNoticias.scraper_cnj import Base
    except Exception:
        from scraperNoticias.scraper_cnj import Base
    return monitor_wrapper("CNJ", Base().run)


def task_DPU():
    try:
        from .scraperNoticias.scraper_dpu import Base
    except Exception:
        from scraperNoticias.scraper_dpu import Base
    return monitor_wrapper("DPU", Base().run)


def task_Embrapa():
    try:
        from .scraperNoticias.scraper_embrapa import EmbrapaScraper
    except Exception:
        from scraperNoticias.scraper_embrapa import EmbrapaScraper
    return monitor_wrapper("Embrapa", EmbrapaScraper().run)


def task_FDUSP():
    try:
        from .scraperNoticias.scraper_fdusp import Base
    except Exception:
        from scraperNoticias.scraper_fdusp import Base
    return monitor_wrapper("FDUSP", Base().run)


def task_FIESP():
    try:
        from .scraperNoticias.scraper_fiesp import ScraperFIESP
    except Exception:
        from scraperNoticias.scraper_fiesp import ScraperFIESP
    return monitor_wrapper("FIESP", ScraperFIESP().run)


def task_OAB_Nacional():
    try:
        from .scraperNoticias.scraper_oab_nacional import Base
    except Exception:
        from scraperNoticias.scraper_oab_nacional import Base
    return monitor_wrapper("OAB_Nacional", Base().run)


def task_PF():
    try:
        from .scraperNoticias.scraper_pf import Base
    except Exception:
        from scraperNoticias.scraper_pf import Base
    return monitor_wrapper("PF", Base().run)


def task_PrefeituraSP():
    try:
        from .scraperNoticias.scraper_prefeiturasp import ScraperPrefeituraSP
    except Exception:
        from scraperNoticias.scraper_prefeiturasp import ScraperPrefeituraSP
    return monitor_wrapper("PrefeituraSP", ScraperPrefeituraSP().run)


def task_Senado_Noticias():
    try:
        from .scraperNoticias.scraper_senado_noticias import Base
    except Exception:
        from scraperNoticias.scraper_senado_noticias import Base
    return monitor_wrapper("Senado_Noticias", Base().run)


def task_STF_Noticias():
    try:
        from .scraperNoticias.scraper_stf_noticias import Base
    except Exception:
        from scraperNoticias.scraper_stf_noticias import Base
    return monitor_wrapper("STF_Noticias", Base().run)


def task_STJ_Noticias():
    try:
        from .scraperNoticias.scraper_stj_noticias import scraper_noticias
    except Exception:
        from scraperNoticias.scraper_stj_noticias import scraper_noticias
    return monitor_wrapper("STJ_Noticias", scraper_noticias)


def task_STM():
    try:
        from .scraperNoticias.scraper_stm import ScraperSTM
    except Exception:
        from scraperNoticias.scraper_stm import ScraperSTM
    return monitor_wrapper("STM", ScraperSTM().run)


def task_TCU():
    try:
        from .scraperNoticias.scraper_tcu import Base
    except Exception:
        from scraperNoticias.scraper_tcu import Base
    return monitor_wrapper("TCU", Base().run)


def task_TJAL_WIP():
    try:
        from .scraperNoticias.scraper_tjal_wip import Base
    except Exception:
        from scraperNoticias.scraper_tjal_wip import Base
    return monitor_wrapper("TJAL_WIP", Base().run)


def task_TJAL_WIP_Navegacao_Primeiro_Nivel_Comentarios():
    try:
        from .scraperNoticias.scraper_tjal_wip_navegacao_primeiro_nivel_comentarios import Base
    except Exception:
        from scraperNoticias.scraper_tjal_wip_navegacao_primeiro_nivel_comentarios import Base
    return monitor_wrapper("TJAL_WIP_Comentarios", Base().run)


def task_TJAM():
    try:
        from .scraperNoticias.scraper_tjam import ScraperTJAM
    except Exception:
        from scraperNoticias.scraper_tjam import ScraperTJAM
    return monitor_wrapper("TJAM", ScraperTJAM().run)


def task_TJDFT():
    try:
        from .scraperNoticias.scraper_tjdft import Base
    except Exception:
        from scraperNoticias.scraper_tjdft import Base
    return monitor_wrapper("TJDFT", Base().run)


def task_TJES():
    try:
        from .scraperNoticias.scraper_tjes import scraperNoticias
    except Exception:
        from scraperNoticias.scraper_tjes import scraperNoticias
    return monitor_wrapper("TJES", scraperNoticias)


def task_TJGO_WIP():
    try:
        from .scraperNoticias.scraper_tjgo_wip import Base
    except Exception:
        from scraperNoticias.scraper_tjgo_wip import Base
    return monitor_wrapper("TJGO_WIP", Base().run)


def task_TJMG():
    try:
        from .scraperNoticias.scraper_tjmg import Base
    except Exception:
        from scraperNoticias.scraper_tjmg import Base
    return monitor_wrapper("TJMG", Base().run)


def task_TJPI():
    try:
        from .scraperNoticias.scraper_tjpi import ScraperTJPI
    except Exception:
        from scraperNoticias.scraper_tjpi import ScraperTJPI
    return monitor_wrapper("TJPI", ScraperTJPI().run)


def task_TJPR():
    try:
        from .scraperNoticias.scraper_tjpr import Base
    except Exception:
        from scraperNoticias.scraper_tjpr import Base
    return monitor_wrapper("TJPR", Base().run)


def task_TJRN():
    try:
        from .scraperNoticias.scraper_tjrn import ScraperTJRN
    except Exception:
        from scraperNoticias.scraper_tjrn import ScraperTJRN
    return monitor_wrapper("TJRN", ScraperTJRN().run)


def task_TJRS():
    try:
        from .scraperNoticias.scraper_tjrs import Base
    except Exception:
        from scraperNoticias.scraper_tjrs import Base
    return monitor_wrapper("TJRS", Base().run)


def task_TJSC():
    try:
        from .scraperNoticias.scraper_tjsc import Base
    except Exception:
        from scraperNoticias.scraper_tjsc import Base
    return monitor_wrapper("TJSC", Base().run)


def task_TJSP():
    try:
        from .scraperNoticias.scraper_tjsp import Base
    except Exception:
        from scraperNoticias.scraper_tjsp import Base
    return monitor_wrapper("TJSP", Base().run)


def task_TRF1():
    try:
        from .scraperNoticias.scraper_trf1 import Base
    except Exception:
        from scraperNoticias.scraper_trf1 import Base
    return monitor_wrapper("TRF1", Base().run)


def task_TRF2():
    try:
        from .scraperNoticias.scraper_trf2 import TRF2Scraper
    except Exception:
        from scraperNoticias.scraper_trf2 import TRF2Scraper
    return monitor_wrapper("TRF2", TRF2Scraper().run)


def task_TRF4():
    try:
        from .scraperNoticias.scraper_trf4 import scraper_noticias
    except Exception:
        from scraperNoticias.scraper_trf4 import scraper_noticias
    return monitor_wrapper("TRF4", lambda: scraper_noticias(1))


def task_TRF5():
    try:
        from .scraperNoticias.scraper_trf5 import scraper_noticias
    except Exception:
        from scraperNoticias.scraper_trf5 import scraper_noticias
    return monitor_wrapper("TRF5", lambda: scraper_noticias(1))


def task_TRF6():
    try:
        from .scraperNoticias.scraper_trf6 import ScraperTRF6
    except Exception:
        from scraperNoticias.scraper_trf6 import ScraperTRF6
    return monitor_wrapper("TRF6", ScraperTRF6().run)


def task_TSE():
    try:
        from .scraperNoticias.scraper_tse import puxa_dados
    except Exception:
        from scraperNoticias.scraper_tse import puxa_dados
    return monitor_wrapper("TSE", puxa_dados)


def task_TST():
    try:
        from .scraperNoticias.scraper_tst import Base
    except Exception:
        from scraperNoticias.scraper_tst import Base
    return monitor_wrapper("TST", Base().run)


def task_ScraperPlanalto():
    try:
        from .scrapers.scraperPlanalto import Base
    except Exception:
        from scrapers.scraperPlanalto import Base
    return monitor_wrapper("Planalto", Base().run)


def task_ScraperMonitoramentoNotificacoes():
    try:
        from .scrapers.scraper_monitoramento_notificacoes import Base
    except Exception:
        from scrapers.scraper_monitoramento_notificacoes import Base
    return monitor_wrapper("Monitoramento_Notificacoes", Base().run)


def task_ScraperDou():
    try:
        from .scrapers.scraperDou import Base
    except Exception:
        from scrapers.scraperDou import Base
    return monitor_wrapper("DOU", Base().run)
