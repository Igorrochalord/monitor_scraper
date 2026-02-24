import pymongo
import urllib.parse
import os


def conectarBanco():
    try:
        clientProd = pymongo.MongoClient(os.getenv("MONGO_URI_LOCAL"))
        print("Conexão ao banco bem sucedida!!")
        return clientProd
    except:
        print("Erro ao conectar ao banco")
