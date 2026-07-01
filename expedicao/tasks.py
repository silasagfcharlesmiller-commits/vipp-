# C:\Users\acfov\Desktop\django\expedicao\tasks.py
import os
import time
import logging
import threading
import collections
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from .services import processar_xml_conteudo

# Status compartilhado com a UI
FILA_BIPES = {}

# Fila FIFO de chaves: cada item é dict {chave, config, tentativas, enqueued_at}
_QUEUE = collections.deque()
_QUEUE_COND = threading.Condition()
_WORKER_THREAD = None
_STOP_WORKER = False
_PROCESSED_CALLBACK = None

LOG_FILE = os.path.join(os.path.dirname(__file__), "expedicao_worker.log")
logger = logging.getLogger("expedicao.tasks")
if not logger.handlers:
    fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.setLevel(logging.INFO)


def register_processed_callback(cb):
    """Registra callback que receberá `dados_nota` após processamento bem-sucedido."""
    global _PROCESSED_CALLBACK
    _PROCESSED_CALLBACK = cb


def enqueue_chave(chave, config):
    """Adiciona chave na fila e inicia worker se necessário."""
    global _WORKER_THREAD
    item = {"chave": chave, "config": config, "tentativas": 0, "enqueued_at": time.time()}
    with _QUEUE_COND:
        _QUEUE.append(item)
        FILA_BIPES[chave] = "📥 Na fila..."
        _QUEUE_COND.notify()

    if _WORKER_THREAD is None or not _WORKER_THREAD.is_alive():
        _WORKER_THREAD = threading.Thread(target=_worker_loop, daemon=True)
        _WORKER_THREAD.start()


def _worker_loop():
    """Worker único que mantém um browser e uma página Playwright abertos.
    Processa a fila sequencialmente até que esteja vazia e o sistema seja parado.
    """
    global _STOP_WORKER
    logger.info("Worker iniciado")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Bloqueia imagens para performance
            try:
                page.route("**/*.{png,jpg,jpeg,gif,svg,webp}", lambda route: route.abort())
            except Exception:
                pass

            while True:
                with _QUEUE_COND:
                    while not _QUEUE and not _STOP_WORKER:
                        _QUEUE_COND.wait(timeout=1)
                    if _STOP_WORKER and not _QUEUE:
                        break
                    if not _QUEUE:
                        continue
                    item = _QUEUE.popleft()

                chave = item.get("chave")
                cfg = item.get("config") or {}
                tentativas = item.get("tentativas", 0) or 0
                pasta_downloads = cfg.get("pasta_rede", os.path.join(os.path.dirname(__file__), "..", "nf"))
                url_site = cfg.get("url_site", "https://consultadanfe.com/")
                campo_chave = cfg.get("css_campo_chave", "#accessKey")
                btn_imprimir = cfg.get("css_btn_imprimir")
                btn_baixar = cfg.get("css_btn_baixar")
                btn_fechar = cfg.get("css_btn_fechar", "body > div.fixed.inset-0.z-50.flex.items-center.justify-center > div.relative.bg-white.rounded-md.shadow-xl.w-full.mx-4.max-h-\\[90vh\\].flex.flex-col.overflow-hidden.max-w-xl > button")

                start_time = time.time()
                tentativa_atual = tentativas + 1
                FILA_BIPES[chave] = f"⏳ Processando (tentativa {tentativa_atual})"
                logger.info(f"Iniciando {chave} tentativa={tentativa_atual}")

                # Garantir pasta
                try:
                    os.makedirs(pasta_downloads, exist_ok=True)
                except Exception:
                    logger.exception("Erro ao criar pasta de downloads")

                caminho_final = os.path.join(pasta_downloads, f"{chave}.xml")
                try:
                    # Se o XML já existe, reutiliza
                    if os.path.exists(caminho_final):
                        tamanho = os.path.getsize(caminho_final)
                        logger.info(f"XML já existe para {chave} ({tamanho} bytes). Reutilizando.")
                        FILA_BIPES[chave] = "✅ XML reutilizado"
                        with open(caminho_final, "r", encoding="utf-8", errors="ignore") as f:
                            conteudo = f.read()
                        dados_nota = processar_xml_conteudo(conteudo, chave)
                        if dados_nota:
                            dados_nota["status"] = "VALIDANDO"
                            dados_nota["chave"] = chave
                            dados_nota["xml_path"] = caminho_final
                            dados_nota["xml_tamanho"] = len(conteudo)
                            _notify_processed(dados_nota)
                            FILA_BIPES[chave] = "✅ Concluído"
                        continue

                    # Navegar para o site base se necessário
                    try:
                        page.goto(url_site, timeout=30000)
                    except Exception:
                        logger.exception(f"Falha ao acessar {url_site} para {chave}")

                    # Preencher campo
                    page.wait_for_selector(campo_chave, timeout=10000)
                    page.fill(campo_chave, chave)

                    # Clicar em imprimir
                    if btn_imprimir:
                        page.wait_for_selector(btn_imprimir, timeout=10000)
                        page.click(btn_imprimir)

                    # Esperar botão baixar
                    if btn_baixar:
                        page.wait_for_selector(btn_baixar, timeout=15000)

                    # Capturar download
                    with page.expect_download(timeout=30000) as dl:
                        page.click(btn_baixar)
                    download = dl.value
                    download.save_as(caminho_final)
                    tamanho = os.path.getsize(caminho_final) if os.path.exists(caminho_final) else 0
                    logger.info(f"Download concluído para {chave}: {tamanho} bytes")

                    # clicar botão fechar do modal e validar
                    closed = False
                    try:
                        # tenta fechar com seletor configurado
                        if btn_fechar:
                            try:
                                page.wait_for_selector(btn_fechar, timeout=5000)
                                page.click(btn_fechar)
                                page.wait_for_selector(btn_fechar, state='hidden', timeout=5000)
                                closed = True
                            except Exception:
                                # tentar fechar pelo botão pai (sem svg)
                                try:
                                    simple_close = btn_fechar.split('>')[0].strip()
                                    page.click(simple_close)
                                    closed = True
                                except Exception:
                                    closed = False
                        if not closed:
                            # fallback: pressionar Escape
                            try:
                                page.keyboard.press('Escape')
                                closed = True
                            except Exception:
                                closed = False
                    except Exception:
                        logger.exception(f"Erro ao tentar fechar modal para {chave}")

                    if not closed:
                        logger.warning(f"Modal de {chave} pode não ter sido fechado. Tentando recuperar fluxo.")

                    # limpar campo e posicionar cursor
                    try:
                        page.fill(campo_chave, "")
                        page.click(campo_chave)
                    except Exception:
                        logger.exception(f"Falha ao limpar/focar campo para {chave}")

                    # Processar XML baixado
                    if os.path.exists(caminho_final):
                        with open(caminho_final, "r", encoding="utf-8", errors="ignore") as f:
                            conteudo = f.read()
                        dados_nota = processar_xml_conteudo(conteudo, chave)
                        if dados_nota:
                            dados_nota["status"] = "VALIDANDO"
                            dados_nota["chave"] = chave
                            dados_nota["xml_path"] = caminho_final
                            dados_nota["xml_tamanho"] = len(conteudo)
                            FILA_BIPES[chave] = "📂 Lendo dados do XML..."
                            _notify_processed(dados_nota)
                            FILA_BIPES[chave] = "✅ Concluído"

                except Exception as e:
                    logger.exception(f"Erro processando {chave} na tentativa {tentativa_atual}: {e}")
                    # retry
                    if tentativa_atual < 5:
                        item["tentativas"] = tentativa_atual
                        with _QUEUE_COND:
                            _QUEUE.append(item)
                            FILA_BIPES[chave] = f"↩️ Reenfileirado (tentativa {tentativa_atual})"
                            _QUEUE_COND.notify()
                        time.sleep(0.5)
                    else:
                        FILA_BIPES[chave] = f"❌ Falhou após {tentativa_atual} tentativas"
                        logger.error(f"{chave} falhou definitivamente após {tentativa_atual} tentativas")
                finally:
                    elapsed = time.time() - start_time
                    logger.info(f"Fim processamento {chave} tentativas={tentativa_atual} tempo={elapsed:.2f}s")

    except Exception:
        logger.exception("Worker terminou com erro inesperado")
    finally:
        try:
            browser.close()
        except Exception:
            pass
        logger.info("Worker finalizado")


def _notify_processed(dados_nota):
    try:
        if _PROCESSED_CALLBACK:
            try:
                _PROCESSED_CALLBACK(dados_nota)
            except Exception:
                logger.exception("Callback de processed falhou")
    except Exception:
        logger.exception("Erro ao notificar processed")


def stop_worker():
    global _STOP_WORKER
    _STOP_WORKER = True
    with _QUEUE_COND:
        _QUEUE_COND.notify_all()
