# Documentação scrapers

## API Câmara dos Deputados

https://www.camara.leg.br/busca-api/api/v1/busca/noticias/_search

Payload exemplo:

{
    "order": "data",
    "pagina": 2,
    "q": "*",
    "tiposDeProposicao": ""
    // "ano": 2023
    // "temaPortal" : "Agropecuária"
}

## API STJ

https://res.stj.jus.br/hrestp-c-portalp/UltimasNoticias.json?m=2401

m = AAMM (ano, mês)

## API TCU

https://pesquisa.apps.tcu.gov.br/rest/publico/base/noticia/documentosResumidos?termo=*&ordenacao=DTRELEVANCIA%20desc&quantidade=20&inicio=0

## API CNJ

https://www.cnj.jus.br/wp-json/wp/v2/posts?categories=1416&page=1

## API DPU

https://direitoshumanos.dpu.def.br/wp-json/wp/v2/posts?page=
