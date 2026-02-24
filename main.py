import os
import asyncio
import logging
import atexit
import fcntl
import inspect
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Bibliotecas de agendamento e Bot
from apscheduler.schedulers.background import BackgroundScheduler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# Seus módulos locais
from connect_local import db
import tasks as tasks_module

# Configuração de Ambiente e Logs
load_dotenv()
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', 
    level=logging.INFO
)
logger = logging.getLogger(__name__)

_lock_fp = None


def acquire_single_instance_lock(lock_path="/tmp/monitor_scraper_telegram_bot.lock"):
    global _lock_fp
    _lock_fp = open(lock_path, "w")
    try:
        fcntl.flock(_lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _lock_fp.write(str(os.getpid()))
        _lock_fp.flush()
        return True
    except BlockingIOError:
        logger.error("❌ Já existe outra instância do bot em execução (lock ativo).")
        return False


def release_single_instance_lock():
    global _lock_fp
    if _lock_fp is None:
        return
    try:
        fcntl.flock(_lock_fp, fcntl.LOCK_UN)
        _lock_fp.close()
    except Exception:
        pass
    _lock_fp = None


atexit.register(release_single_instance_lock)

# --- FUNÇÕES DE APOIO ---

PAGE_SIZE = 12


def _discover_task_functions():
    task_funcs = {}
    for name, func in inspect.getmembers(tasks_module, inspect.isfunction):
        if not name.startswith("task_"):
            continue
        task_funcs[name] = func
    return task_funcs


TASK_FUNCTIONS = _discover_task_functions()


def _task_button_label(task_name):
    base = task_name.replace("task_", "").replace("_", " ")
    return f"🚀 {base[:30]}"


def build_scraper_menu(page=0):
    all_task_names = sorted(TASK_FUNCTIONS.keys())
    start = page * PAGE_SIZE
    end = start + PAGE_SIZE
    current_page_tasks = all_task_names[start:end]

    keyboard = []
    for task_name in current_page_tasks:
        keyboard.append([InlineKeyboardButton(_task_button_label(task_name), callback_data=f"run:{task_name}")])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"page:{page-1}"))
    if end < len(all_task_names):
        nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"page:{page+1}"))
    if nav:
        keyboard.append(nav)

    keyboard.append([InlineKeyboardButton("🏠 Voltar", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


def run_task_by_name(task_name):
    task_fn = TASK_FUNCTIONS.get(task_name)
    if task_fn is None:
        logger.error(f"Task não encontrada: {task_name}")
        return
    return task_fn()


async def execute_task_and_notify(context: ContextTypes.DEFAULT_TYPE, chat_id: int, task_name: str):
    started_at = datetime.now()
    task_fn = TASK_FUNCTIONS.get(task_name)

    if task_fn is None:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ Task não encontrada: {task_name}",
        )
        return

    status = "Sucesso"
    quantidade = 0
    error_text = ""

    try:
        result = await asyncio.to_thread(task_fn)
        if isinstance(result, int):
            quantidade = result
        elif isinstance(result, dict):
            quantidade = result.get("quantidade", 0)
        elif result is not None:
            try:
                quantidade = int(result)
            except Exception:
                quantidade = 0
    except Exception as exc:
        status = "Erro"
        error_text = str(exc)

    ended_at = datetime.now()
    duration = ended_at - started_at

    status_emoji = "✅" if status == "Sucesso" else "❌"
    pretty_task_name = task_name.replace("task_", "").replace("_", " ")
    duration_text = str(duration).split('.')[0]

    message = (
        f"{status_emoji} *Execução Finalizada*\n\n"
        f"*Scraper:* `{pretty_task_name}`\n"
        f"*Status:* `{status}`\n"
        f"*Itens adicionados:* *{quantidade}*\n\n"
        "*Log da execução*\n"
        "```\n"
        f"Início : {started_at.strftime('%d/%m/%Y %H:%M:%S')}\n"
        f"Fim    : {ended_at.strftime('%d/%m/%Y %H:%M:%S')}\n"
        f"Duração: {duration_text}\n"
    )

    if error_text:
        message += f"Erro   : {error_text}\n"

    message += "```"

    await context.bot.send_message(
        chat_id=chat_id,
        text=message,
        parse_mode='Markdown'
    )

def get_monitor_data():
    """Busca no MongoDB o status de todos os scrapers"""
    return list(db.monitoramento.find())

# --- HANDLERS DO TELEGRAM ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Menu principal com botões"""
    keyboard = [
        [InlineKeyboardButton("📊 Status Geral", callback_data='view_status')],
        [InlineKeyboardButton("🚀 Rodar Planalto", callback_data='run_planalto')],
        [InlineKeyboardButton("🚀 Rodar Monitoramento", callback_data='run_monitoramento')],
        [InlineKeyboardButton("🚀 Rodar DOU", callback_data='run_dou')],
        [InlineKeyboardButton("📚 Outros Scrapers", callback_data='show_scrapers')],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "🛠️ *Painel de Controle de Dados*\n"
        "Selecione uma opção para gerenciar os scrapers:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Gerencia os cliques nos botões"""
    query = update.callback_query
    await query.answer()

    if query.data == 'view_status':
        stats = get_monitor_data()
        if not stats:
            await query.edit_message_text("❌ Nenhum log encontrado no MongoDB.")
            return

        report = "📊 *Relatório de Monitoramento*\n\n"
        for s in stats:
            report += (
                f"🔍 *Scraper:* {s['nome']}\n"
                f"📦 *Dados:* {s.get('quantidade', 0)}\n"
                f"🕒 *Execução:* {s['ultima_execucao'].strftime('%d/%m %H:%M')}\n"
                f"⏭️ *Próxima:* {s['proxima_execucao'].strftime('%d/%m %H:%M')}\n"
                f"────────────────\n"
            )
        await query.edit_message_text(report, parse_mode='Markdown')

    elif query.data == 'run_planalto':
        await query.message.reply_text("⚡ Comando recebido: Iniciando Planalto...")
        context.application.create_task(
            execute_task_and_notify(context, query.message.chat_id, "task_ScraperPlanalto")
        )

    elif query.data == 'run_monitoramento':
        await query.message.reply_text("⚡ Comando recebido: Iniciando Monitoramento...")
        context.application.create_task(
            execute_task_and_notify(context, query.message.chat_id, "task_ScraperMonitoramentoNotificacoes")
        )

    elif query.data == 'run_dou':
        await query.message.reply_text("⚡ Comando recebido: Iniciando DOU...")
        context.application.create_task(
            execute_task_and_notify(context, query.message.chat_id, "task_ScraperDou")
        )

    elif query.data == 'show_scrapers':
        await query.edit_message_text(
            "🧩 *Lista de Scrapers*\nEscolha uma task para executar:",
            parse_mode='Markdown',
            reply_markup=build_scraper_menu(page=0)
        )

    elif query.data.startswith('page:'):
        page = int(query.data.split(':', 1)[1])
        await query.edit_message_reply_markup(reply_markup=build_scraper_menu(page=page))

    elif query.data.startswith('run:'):
        task_name = query.data.split(':', 1)[1]
        await query.message.reply_text(f"⚡ Comando recebido: Iniciando {task_name}...")
        context.application.create_task(
            execute_task_and_notify(context, query.message.chat_id, task_name)
        )

    elif query.data == 'menu:home':
        keyboard = [
            [InlineKeyboardButton("📊 Status Geral", callback_data='view_status')],
            [InlineKeyboardButton("🚀 Rodar Planalto", callback_data='run_planalto')],
            [InlineKeyboardButton("🚀 Rodar Monitoramento", callback_data='run_monitoramento')],
            [InlineKeyboardButton("🚀 Rodar DOU", callback_data='run_dou')],
            [InlineKeyboardButton("📚 Outros Scrapers", callback_data='show_scrapers')],
        ]
        await query.edit_message_text(
            "🛠️ *Painel de Controle de Dados*\nSelecione uma opção para gerenciar os scrapers:",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

# --- CONFIGURAÇÃO DO AGENDADOR (REPLACING CELERY) ---

scheduler = BackgroundScheduler(timezone="America/Sao_Paulo")

# Agendamentos Automáticos (Ex: a cada 6 horas)
#scheduler.add_job(tasks_module.task_ScraperPlanalto, 'interval', hours=6, id='job_planalto')
#scheduler.add_job(tasks_module.task_ScraperMonitoramentoNotificacoes, 'interval', hours=6, id='job_monitoramento')
#scheduler.add_job(tasks_module.task_ScraperDou, 'interval', hours=6, id='job_dou')

# --- INICIALIZAÇÃO DO SERVIÇO ---

def main():
    if not acquire_single_instance_lock():
        return

    # 1. Inicia o agendador de tarefas
    scheduler.start()
    logger.info("📅 Agendador de tarefas iniciado com sucesso.")

    # 2. Configura o Bot do Telegram
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("❌ TELEGRAM_BOT_TOKEN não encontrado no arquivo .env")
        return

    application = Application.builder().token(token).build()

    # Adiciona os comandos
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button_callback))

    logger.info("🤖 Bot do Telegram está online e aguardando comandos.")
    
    # 3. Inicia o loop do Bot
    application.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    main()