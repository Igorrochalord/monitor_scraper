from bs4 import Comment
from urllib.parse import urljoin
from requests import RequestException

from utils.get_random_user_agent import get_random_user_agent

def soup_clean_container_conteudo_noticia(soup_container_conteudo, logging):
    """
    Remove de `soup_container_conteudo`:
    1. Todas as tags vazias (sem texto não-whitespace nem filhos que tenham texto).
    Retorna o próprio `soup_container_conteudo` limpo para você chamar `.decode_contents()` ou `.get_text()`.
    2. Tags de script, style e noscript.
    3. Comentários HTML.
    """
    # Remove todas tags sem conteúdos
    # .find_all(True) traz todas as tags, em ordem de documento; inverter para processar os filhos primeiro
    for tag in soup_container_conteudo.find_all(True)[::-1]:
        # get_text(strip=True) retorna '' se não houver texto não-whitespace em nenhum descendente
        if not tag.get_text(strip=True):
            logging.debug(f"[soup_clean_container_conteudo_noticia] Removendo tag vazia: <{tag.name}>")
            tag.decompose()
    
    # Remove Script / style / noscript
    for tag in soup_container_conteudo.find_all(['script', 'style', 'noscript']):
        tag.decompose()

    # Remove Comentários
    for comment in soup_container_conteudo.find_all(text=lambda t: isinstance(t, Comment)):
        comment.extract()
    
    return soup_container_conteudo

def extract_images_href(soup_container_conteudo, base_url, session, logging):
    """
    Função auxiliar para extrair URLs de qualquer tag que contenha fonte de imagem (src ou data-src)
    mesmo quando não há extensão no final da URL.
    soup_container_conteudo: objeto BeautifulSoup que contém o HTML a ser “limpo” de tags <img> etc.
    base_url: string como "https://www.trf2.jus.br" ou o domínio do site que você está raspando.
    """
    logging.debug("[extract_images] Iniciando extração de imagens")
    image_urls = []

    img_exts = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg')
    content_type_map = {
        'image/jpeg': '.jpg',
        'image/png':  '.png',
        'image/gif':  '.gif',
        'image/webp': '.webp',
        'image/svg+xml': '.svg',
    }

    tags = soup_container_conteudo.find_all(lambda t: t.has_attr('src') or t.has_attr('data-src'))
    logging.debug(f"[extract_images] Encontradas {len(tags)} tags com 'src' ou 'data-src'")

    for tag in tags:
        src = tag.get('src') or tag.get('data-src')
        if not src:
            continue

        if src.startswith('/'):
            src = urljoin(base_url, src)
        logging.debug(f"[extract_images] Verificando URL: {src}")

        if any(src.lower().endswith(ext) for ext in img_exts):
            image_urls.append(src)
            logging.debug(f"[extract_images] Adicionada (extensão conhecida): {src}")
        else:
            try:
                headers = {
                    "User-Agent": get_random_user_agent(logging),
                }
                resp = session.head(src, allow_redirects=True, headers=headers, timeout=(10, 30))
                ctype = resp.headers.get('Content-Type', '').split(';')[0].lower()
                logging.debug(f"[extract_images] HEAD {src} → Content-Type: {ctype}")

                if ctype.startswith('image/'):
                    ext = content_type_map.get(ctype, '')
                    final_url = src + ext if ext and not src.lower().endswith(ext) else src
                    image_urls.append(final_url)
                    logging.debug(f"[extract_images] Adicionada (via Content-Type): {final_url}")
            except RequestException as e:
                logging.debug(f"[extract_images] Erro no HEAD {src}: {e}")

    # Após extração do href, remove elas da descrição da notícia.
    image_tags = ['img', 'picture', 'figure', 'figcaption', 'svg', 'source']
    for img_tag in soup_container_conteudo.find_all(image_tags):
        logging.debug(f"[extract_images] Removendo tag de imagem: <{img_tag.name}>")
        img_tag.decompose()

    logging.debug(f"[extract_images] Total de imagens extraídas: {len(image_urls)}")
    return image_urls