import os

try:
	from .scraperNoticias.connect_local import conectarBanco
except Exception:
	from scraperNoticias.connect_local import conectarBanco


try:
	_client = conectarBanco()
	db = _client[os.getenv("MONGO_DB_NAME", "database")]
except Exception:
	db = None

