import os
import json
import subprocess
import requests
from urllib.parse import urlparse, quote
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import base64
import re

# Lista global para registrar questões com erro de imagem base64
QUESTOES_IMAGEM_BASE64_ERRO = []

def baixar_imagem(url, pasta_destino, nome_arquivo_custom=None, question_id=None):
    """
    Baixa uma imagem de uma URL para a pasta de destino.
    Retorna o caminho local salvo, ou None se falhar.
    Tenta contornar erros 403/401 usando headers de navegador.
    Suporta também imagens em formato data:image/base64.
    Também tenta corrigir URLs com espaços não escapados.
    """
    if not url:
        return None
    try:
        os.makedirs(pasta_destino, exist_ok=True)
        # Detecta se é uma imagem base64 embutida (data:image/...)
        if url.startswith("data:image/"):
            # Exemplo: data:image/png;base64,iVBORw0KGgoAAAANS...
            match = re.match(r"data:image/(?P<ext>\w+);base64,(?P<data>.+)", url)
            if not match:
                print(f"Erro ao processar imagem base64: formato inválido: {url[:60]}...")
                if question_id is not None:
                    QUESTOES_IMAGEM_BASE64_ERRO.append((question_id, url[:80]))
                return None
            ext = match.group("ext")
            data = match.group("data")
            if nome_arquivo_custom:
                nome_arquivo = nome_arquivo_custom
            else:
                nome_arquivo = f"img_base64.{ext}"
            caminho_local = os.path.join(pasta_destino, nome_arquivo)
            if os.path.exists(caminho_local):
                return caminho_local
            try:
                with open(caminho_local, "wb") as f:
                    f.write(base64.b64decode(data))
                return caminho_local
            except Exception as e:
                print(f"Erro ao salvar imagem base64: {e}")
                if question_id is not None:
                    QUESTOES_IMAGEM_BASE64_ERRO.append((question_id, url[:80]))
                return None

        # Caso normal: baixar de URL
        if nome_arquivo_custom:
            nome_arquivo = nome_arquivo_custom
        else:
            nome_arquivo = os.path.basename(urlparse(url).path)
        caminho_local = os.path.join(pasta_destino, nome_arquivo)
        if os.path.exists(caminho_local):
            return caminho_local

        # Tenta baixar normalmente
        try:
            resp = requests.get(url, timeout=20)
            resp.raise_for_status()
        except requests.exceptions.HTTPError as e:
            # Se erro 403/401, tenta novamente com headers de navegador
            if hasattr(resp, "status_code") and resp.status_code in (401, 403):
                headers = {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/122.0.0.0 Safari/537.36"
                    ),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.5",
                    "Referer": url,  # Ajuda em alguns servidores
                    "Connection": "keep-alive",
                    "DNT": "1",
                    "Upgrade-Insecure-Requests": "1",
                }
                # Tenta novamente com headers
                try:
                    resp = requests.get(url, timeout=20, headers=headers)
                    resp.raise_for_status()
                except Exception as e2:
                    # Se falhar, tenta corrigir espaços não escapados na URL
                    parsed = urlparse(url)
                    if " " in parsed.path:
                        fixed_path = quote(parsed.path)
                        fixed_url = parsed._replace(path=fixed_path).geturl()
                        try:
                            resp = requests.get(fixed_url, timeout=20, headers=headers)
                            resp.raise_for_status()
                            url = fixed_url  # Para mensagem de erro correta
                        except Exception as e3:
                            print(f"Erro ao baixar imagem {url[:80]}: {e3}")
                            return None
                    else:
                        print(f"Erro ao baixar imagem {url[:80]}: {e2}")
                        return None
            else:
                # Se não for 401/403, tenta corrigir espaços não escapados na URL
                parsed = urlparse(url)
                if " " in parsed.path:
                    fixed_path = quote(parsed.path)
                    fixed_url = parsed._replace(path=fixed_path).geturl()
                    try:
                        resp = requests.get(fixed_url, timeout=20)
                        resp.raise_for_status()
                        url = fixed_url  # Para mensagem de erro correta
                    except Exception as e2:
                        print(f"Erro ao baixar imagem {url[:80]}: {e2}")
                        return None
                else:
                    print(f"Erro ao baixar imagem {url[:80]}: {e}")
                    return None
        except Exception as e:
            # Tenta corrigir espaços não escapados na URL
            parsed = urlparse(url)
            if " " in parsed.path:
                fixed_path = quote(parsed.path)
                fixed_url = parsed._replace(path=fixed_path).geturl()
                try:
                    resp = requests.get(fixed_url, timeout=20)
                    resp.raise_for_status()
                    url = fixed_url  # Para mensagem de erro correta
                except Exception as e2:
                    print(f"Erro ao baixar imagem {url[:80]}: {e2}")
                    return None
            else:
                print(f"Erro ao baixar imagem {url[:80]}: {e}")
                return None

        with open(caminho_local, "wb") as f:
            f.write(resp.content)
        return caminho_local
    except Exception as e:
        print(f"Erro ao baixar imagem {url[:80]}: {e}")
        if url.startswith("data:image/") and question_id is not None:
            QUESTOES_IMAGEM_BASE64_ERRO.append((question_id, url[:80]))
        return None

def get_question_id(q, idx):
    return q.get('settings', {}).get('payload_extra', {}).get('question_id', f'q{idx}')

def baixar_imagens_questao(q, idx, pasta_destino="imagens"):
    """
    Baixa todas as imagens do enunciado e alternativas da questão.
    Retorna um dicionário com os mapeamentos de URL para caminho local.
    O nome do arquivo baixado referencia se é do enunciado ou alternativa, o question_id e o índice.
    """
    imagens_baixadas = {}
    question = q["question"]
    question_id = get_question_id(q, idx)
    # Enunciado
    statement_images = question.get("statementImages", [])
    for i, url in enumerate(statement_images):
        # Para base64, tenta extrair extensão, senão usa .jpg
        if url.startswith("data:image/"):
            ext_match = re.match(r"data:image/(?P<ext>\w+);base64,", url)
            ext = f".{ext_match.group('ext')}" if ext_match else ".jpg"
        else:
            ext = os.path.splitext(urlparse(url).path)[1] or ".jpg"
        nome_arquivo = f"q_{question_id}_enunciado_img{i+1}{ext}"
        local = baixar_imagem(url, pasta_destino, nome_arquivo, question_id=question_id)
        if local:
            imagens_baixadas[url] = local
    # Alternativas
    for alt in question.get("alternatives", []):
        alt_letter = alt.get("item", "X")
        for j, url in enumerate(alt.get("itemImages", [])):
            if url.startswith("data:image/"):
                ext_match = re.match(r"data:image/(?P<ext>\w+);base64,", url)
                ext = f".{ext_match.group('ext')}" if ext_match else ".jpg"
            else:
                ext = os.path.splitext(urlparse(url).path)[1] or ".jpg"
            nome_arquivo = f"q_{question_id}_alt_{alt_letter}_img{j+1}{ext}"
            local = baixar_imagem(url, pasta_destino, nome_arquivo, question_id=question_id)
            if local:
                imagens_baixadas[url] = local
    return imagens_baixadas

def substituir_urls_por_locais(html, imagens_baixadas):
    """
    Substitui as URLs das imagens no HTML pelos caminhos locais baixados.
    """
    for url, local in imagens_baixadas.items():
        html = html.replace(url, local.replace("\\", "/"))
    return html

def montar_html_questao(q, idx, imagens_baixadas):
    """
    Monta o HTML da questão, referenciando imagens locais.
    """
    statement = q["question"]["statement"]
    alternatives = q["question"]["alternatives"]
    disciplina = q["question"].get("discipline", "")
    subject = q["question"].get("subject", "")

    # Substitui URLs por caminhos locais no statement
    statement_local = substituir_urls_por_locais(statement, imagens_baixadas)

    alt_html = '<div class="alternatives">'
    for alt in alternatives:
        letter = alt["item"]
        txt = alt["itemStatement"]
        # Substitui URLs por caminhos locais nas alternativas
        txt_local = substituir_urls_por_locais(txt, imagens_baixadas)
        correct = alt.get("correctAnswer", False)
        alt_html += f'<div class="alt">{"<b>✅" if correct else ""}{letter}) {txt_local}{"</b>" if correct else ""}</div>'
    alt_html += '</div>'

    html_template = f"""
    <html>
    <head>
    <meta charset="utf-8">
    <style>
    body {{ font-family: Arial, sans-serif; margin: 40px; }}
    .question {{ border: 1px solid #ddd; padding: 24px; border-radius: 12px; max-width: 900px; margin: auto; background: #fff; }}
    .question img {{ max-width: 600px; display: block; margin: 20px auto; }}
    .alternatives {{ margin-top: 20px; }}
    .alt {{ margin-bottom: 10px; }}
    .header {{ color: #333; margin-bottom: 16px; }}
    </style>
    </head>
    <body>
    <div class="question">
    <div class="header"><b>{disciplina} – {subject}</b></div>
    {statement_local}
    {alt_html}
    </div>
    </body>
    </html>
    """
    return html_template

def process_question(args):
    """
    Baixa as imagens da questão, gera o HTML e salva o screenshot como imagem.
    Só salva a imagem da questão se todas as imagens necessárias foram baixadas com sucesso.
    """
    q, idx, screenshots_dir, imagens_dir = args
    question_id = get_question_id(q, idx)
    imagens_baixadas = baixar_imagens_questao(q, idx, imagens_dir)

    # Verifica se todas as imagens necessárias foram baixadas
    question = q["question"]
    statement_images = question.get("statementImages", [])
    all_alt_images = []
    for alt in question.get("alternatives", []):
        all_alt_images.extend(alt.get("itemImages", []))
    todas_imagens = statement_images + all_alt_images

    # Se houver imagens e alguma não foi baixada, não salva a imagem da questão
    if todas_imagens:
        imagens_faltando = [url for url in todas_imagens if url and url not in imagens_baixadas]
        if imagens_faltando:
            print(f"Questão {question_id}: não foi possível baixar todas as imagens, não será salva.")
            return None

    html_str = montar_html_questao(q, idx, imagens_baixadas)
    out_img = os.path.join(screenshots_dir, f"questao_{question_id}_fullpage.png")
    if os.path.exists(out_img):
        print(f"Imagem já existe: {out_img}")
        return out_img

    temp_html = f"temp_{question_id}.html"
    with open(temp_html, "w", encoding="utf-8") as f:
        f.write(html_str)

    try:
        subprocess.run([
            "node", "-e",
            f"""
            const puppeteer = require('puppeteer');
            (async () => {{
                const browser = await puppeteer.launch({{ headless: true }});
                const page = await browser.newPage();
                await page.goto('file://{os.path.abspath(temp_html)}', {{ waitUntil: 'networkidle0' }});
                await page.screenshot({{ path: '{out_img}', fullPage: true }});
                await browser.close();
            }})();
            """
        ], check=True)
        print(f"Imagem gerada: {out_img}")
    except subprocess.CalledProcessError as e:
        print(f"Erro ao gerar imagem para {question_id}: {e}")
    finally:
        try:
            os.remove(temp_html)
        except Exception:
            pass

    return out_img

def load_questions(file_path):
    """
    Carrega as questões de um arquivo JSON.
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def main():
    """
    Baixa as imagens das questões, monta o HTML e salva screenshots como imagens.
    Ao final, exibe as questões que tiveram erro ao processar imagens base64.
    Só salva a imagem da questão se todas as imagens necessárias foram baixadas com sucesso.
    """
    json_file = 'questions_details_images_url__2025-05-21.json'
    # json_file = 'teste.json'
    questoes = load_questions(json_file)
    screenshots_dir = 'screenshots'
    imagens_dir = 'imagens'
    os.makedirs(screenshots_dir, exist_ok=True)
    os.makedirs(imagens_dir, exist_ok=True)
    NUM_WORKERS = min(4, os.cpu_count() or 4)  # Reduzido para evitar travamento

    tasks = [(q, idx, screenshots_dir, imagens_dir) for idx, q in enumerate(questoes)]

    # Usar ThreadPoolExecutor para evitar problemas de travamento com ProcessPoolExecutor e subprocessos
    with ThreadPoolExecutor(max_workers=NUM_WORKERS) as executor:
        futures = [executor.submit(process_question, t) for t in tasks]
        for future in as_completed(futures):
            try:
                _ = future.result()
            except Exception as e:
                print(f"Erro em uma questão: {e}")

    # Ao final, exibe as questões com erro de imagem base64
    if QUESTOES_IMAGEM_BASE64_ERRO:
        print("\nQuestões com erro ao processar imagens base64:")
        for question_id, url in QUESTOES_IMAGEM_BASE64_ERRO:
            print(f"  - Questão: {question_id} | url: {url}")

if __name__ == "__main__":
    main()