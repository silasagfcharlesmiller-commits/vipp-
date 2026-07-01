# C:\Users\acfov\Desktop\django\expedicao\views.py
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import threading
import os
import json
import requests
import urllib.parse
import xml.etree.ElementTree as ET
from ftplib import FTP
import io

try:
    from .tasks import enqueue_chave, register_processed_callback, FILA_BIPES
    from .services import processar_xml_conteudo, obter_maior_valor_xml, simplificar_para_comparacao
except ImportError:
    from expedicao.tasks import enqueue_chave, register_processed_callback, FILA_BIPES
    from expedicao.services import processar_xml_conteudo, obter_maior_valor_xml, simplificar_para_comparacao

CONFIG_FILE = r"C:\Users\acfov\Desktop\django\config_sistema.json"
ALT_CONFIG_FILE = os.path.join(os.path.dirname(CONFIG_FILE), "config_sisema.json")
NOTAS_GRID_GLOBAL = []

DEFAULT_FTP_CONFIG = {
    "PAC": {"user": "vipp_001252", "pass": "123456"},
    "Sedex Comum": {"user": "vipp_001251", "pass": "123456"},
    "Sedex 12/10": {"user": "vipp_001253", "pass": "123456"}
}

DEFAULT_CONFIG = {
    "url_site": "https://consultadanfe.com/",
    "css_campo_chave": "#accessKey",
    "css_btn_imprimir": "#main-content > section.relative.min-h-screen.pt-36.sm\\:pt-44.pb-16.overflow-hidden > div.container.mx-auto.px-6.lg\\:px-8 > div > div.animate-fade-in-up.glass-strong.soft-shadow.rounded-2xl.p-8.mb-20 > form.mb-8 > div > button",
    "css_btn_baixar": "body > div.fixed.inset-0.z-50.flex.items-center.justify-center > div.relative.bg-white.rounded-md.shadow-xl.w-full.mx-4.max-h-\\[90vh\\].flex.flex-col.overflow-hidden.max-w-xl > div > div.mt-6.space-y-4 > div:nth-child(2) > button",
    "css_btn_fechar": "body > div.fixed.inset-0.z-50.flex.items-center.justify-center > div.relative.bg-white.rounded-md.shadow-xl.w-full.mx-4.max-h-\\[90vh\\].flex.flex-col.overflow-hidden.max-w-xl > button > svg > path:nth-child(1)",
    "pasta_rede": "C:/Users/acfov/Desktop/django/nf",
    "ftp_host": "vipp.visualset.com.br",
    "ftp_credenciais": DEFAULT_FTP_CONFIG.copy()
}

def _consolidar_arquivo_config():
    if os.path.exists(CONFIG_FILE):
        if os.path.exists(ALT_CONFIG_FILE):
            try:
                os.replace(ALT_CONFIG_FILE, ALT_CONFIG_FILE + ".bak")
            except Exception:
                pass
        return
    if os.path.exists(ALT_CONFIG_FILE):
        try:
            os.replace(ALT_CONFIG_FILE, CONFIG_FILE)
        except Exception:
            pass


def carregar_config():
    _consolidar_arquivo_config()
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    merged = DEFAULT_CONFIG.copy()
    merged.update(cfg)

    if isinstance(cfg.get("ftp_credenciais"), dict):
        merged["ftp_credenciais"] = DEFAULT_FTP_CONFIG.copy()
        for servico, creds in cfg["ftp_credenciais"].items():
            merged["ftp_credenciais"][servico] = {
                "user": creds.get("user", DEFAULT_FTP_CONFIG.get(servico, {}).get("user", "")),
                "pass": creds.get("pass", DEFAULT_FTP_CONFIG.get(servico, {}).get("pass", ""))
            }

    return merged


def salvar_config(nova_config):
    _consolidar_arquivo_config()
    atual = carregar_config()
    pasta_rede = nova_config.get("pasta_rede", "").strip()
    if pasta_rede:
        atual["pasta_rede"] = pasta_rede

    ftp_host = nova_config.get("ftp_host", "").strip()
    if ftp_host:
        atual["ftp_host"] = ftp_host

    if isinstance(nova_config.get("ftp_credenciais"), dict):
        if not isinstance(atual.get("ftp_credenciais"), dict):
            atual["ftp_credenciais"] = DEFAULT_FTP_CONFIG.copy()
        for servico, creds in nova_config["ftp_credenciais"].items():
            if servico not in atual["ftp_credenciais"]:
                atual["ftp_credenciais"][servico] = {"user": "", "pass": ""}
            user = creds.get("user", "").strip()
            senha = creds.get("pass", "").strip()
            if user:
                atual["ftp_credenciais"][servico]["user"] = user
            if senha:
                atual["ftp_credenciais"][servico]["pass"] = senha

    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(atual, f, indent=4, ensure_ascii=False)
    except Exception:
        raise
    return atual

@csrf_exempt
def configuracoes(request):
    if request.method == "GET":
        return JsonResponse(carregar_config())

    if request.method == "POST":
        try:
            dados = json.loads(request.body.decode("utf-8"))
            if not isinstance(dados, dict):
                raise ValueError("Dados de configuração inválidos")
            config_salva = salvar_config(dados)
            return JsonResponse({"sucesso": True, "config": config_salva})
        except Exception as e:
            return JsonResponse({"sucesso": False, "erro": str(e)})

def painel_expedicao(request):
    config = carregar_config()
    return render(request, 'expedicao/unificado.html', {"config": config, "config_json": json.dumps(config)})

def bipar_chave_danfe(request):
    chave = request.GET.get('chave', '').strip()
    if len(chave) != 44:
        return JsonResponse({"sucesso": False, "erro": "Chave inválida."})

    config_atual = carregar_config()

    # registra callback para receber dados processados pelo worker (apenas uma vez é suficiente)
    def _on_processed(dados_nota):
        try:
            chave_proc = dados_nota.get('chave')
            if chave_proc:
                FILA_BIPES[chave_proc] = "📂 Lendo dados do XML..."
                # valida/processa via services (mantendo lógica existente)
                try:
                    with open(dados_nota.get('xml_path'), 'r', encoding='utf-8', errors='ignore') as f:
                        conteudo_xml = f.read()
                    dados_ajustados = processar_xml_conteudo(conteudo_xml, chave_proc)
                    if dados_ajustados:
                        dados_nota.update(dados_ajustados)
                except Exception:
                    pass

                dados_nota['rua_comparacao'] = simplificar_para_comparacao(dados_nota.get('rua', ''))
                dados_nota['bairro_comparacao'] = simplificar_para_comparacao(dados_nota.get('bairro', ''))
                NOTAS_GRID_GLOBAL.insert(0, dados_nota)
                FILA_BIPES[chave_proc] = '✅ Pronta'
        except Exception:
            pass

    try:
        register_processed_callback(_on_processed)
    except Exception:
        pass

    # enfileira e retorna imediatamente
    enqueue_chave(chave, config_atual)
    return JsonResponse({"sucesso": True})

def atualizar_status_fila(request):
    """Atualiza a fila e garante que todas as notas do grid usem a simplificação de endereços"""
    global NOTAS_GRID_GLOBAL, FILA_BIPES
    config_atual = carregar_config()
    pasta_rede = config_atual.get("pasta_rede")

    for nota in NOTAS_GRID_GLOBAL:
        if nota.get("chave") and nota.get("xml_path") and os.path.exists(nota["xml_path"]):
            try:
                mtime_atual = os.path.getmtime(nota["xml_path"])
                if nota.get("xml_mtime") != mtime_atual:
                    with open(nota["xml_path"], "r", encoding="utf-8", errors="ignore") as f:
                        conteudo_xml = f.read()
                    dados_ajustados = processar_xml_conteudo(conteudo_xml, nota["chave"])
                    if dados_ajustados:
                        dados_ajustados["xml_mtime"] = mtime_atual
                        dados_ajustados["xml_path"] = nota["xml_path"]
                        nota.update(dados_ajustados)
            except Exception:
                pass

        # Garante que o servidor sempre re-simplifica para comparações de rua/bairro atualizadas
        nota["rua_comparacao"] = simplificar_para_comparacao(nota.get("rua", ""))
        nota["bairro_comparacao"] = simplificar_para_comparacao(nota.get("bairro", ""))
        
    return JsonResponse({"fila": FILA_BIPES, "notas": NOTAS_GRID_GLOBAL})


@csrf_exempt
def remover_nota(request):
    if request.method != 'POST':
        return JsonResponse({'sucesso': False, 'erro': 'Método inválido'}, status=405)
    try:
        dados = json.loads(request.body)
        chave = dados.get('chave')
        deletar_xml = bool(dados.get('deletar_xml', True))
        if not chave:
            return JsonResponse({'sucesso': False, 'erro': 'Chave não informada'})

        global NOTAS_GRID_GLOBAL
        NOTAS_GRID_GLOBAL = [n for n in NOTAS_GRID_GLOBAL if n.get('chave') != chave]

        try:
            if chave in FILA_BIPES:
                del FILA_BIPES[chave]
        except Exception:
            pass

        if deletar_xml:
            try:
                cfg = carregar_config()
                caminho = os.path.join(cfg.get('pasta_rede'), f"{chave}.xml")
                if os.path.exists(caminho):
                    os.remove(caminho)
            except Exception:
                pass

        return JsonResponse({'sucesso': True})
    except Exception as e:
        return JsonResponse({'sucesso': False, 'erro': 'str(e)'})

def api_consultar_cep(request):
    cep = request.GET.get('cep', '').replace("-", "").strip()
    if len(cep) != 8:
        return JsonResponse({"sucesso": False, "erro": "CEP Inválido"})
    
    # 🧠 FUNÇÃO INTERNA PARA FACILITAR O RETORNO PADRONIZADO COM AS CHAVES BLINDADAS
    def montar_resposta_cep(rua, bairro, cidade, uf):
        return JsonResponse({
            "sucesso": True,
            "rua": rua.upper(),
            "bairro": bairro.upper(),
            "cidade": cidade.upper(),
            "uf": uf.upper(),
            # 🎯 INJETA AS CHAVES LIMPAS COMPATÍVEIS COM O NOVO SERVICES.PY
            "rua_comparacao": simplificar_para_comparacao(rua),
            "bairro_comparacao": simplificar_para_comparacao(bairro)
        })

    try:
        r = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=5)
        if r.status_code == 200 and "erro" not in r.json():
            res = r.json()
            return montar_resposta_cep(
                res.get("logradouro", ""),
                res.get("bairro", ""),
                res.get("localidade", ""),
                res.get("uf", "")
            )
    except Exception:
        pass

    try:
        r = requests.get(f"https://brasilapi.com.br/api/cep/v1/{cep}", timeout=5)
        if r.status_code == 200:
            res = r.json()
            return montar_resposta_cep(
                res.get("street", ""),
                res.get("neighborhood", ""),
                res.get("city", ""),
                res.get("state", "")
            )
    except Exception:
        pass

    return JsonResponse({"sucesso": False, "erro": "CEP não localizado"})


def api_buscar_endereco(request):
    uf = request.GET.get('uf', '').strip().upper()
    cidade = request.GET.get('cidade', '').strip()
    rua = request.GET.get('rua', '').strip()
    if not uf or not cidade or not rua:
        return JsonResponse({"sucesso": False, "erro": "UF, cidade e rua são obrigatórios."})

    try:
        query = urllib.parse.quote(rua)
        cidade_enc = urllib.parse.quote(cidade)
        r = requests.get(f"https://viacep.com.br/ws/{uf}/{cidade_enc}/{query}/json/", timeout=8)
        if r.status_code == 200:
            resultados = []
            data = r.json()
            if isinstance(data, list):
                for item in data:
                    if item.get('erro'):
                        continue
                    resultados.append({
                        "cep": item.get('cep', ''),
                        "logradouro": item.get('logradouro', ''),
                        "bairro": item.get('bairro', ''),
                        "cidade": item.get('localidade', ''),
                        "uf": item.get('uf', ''),
                        # 🎯 ADICIONA PARA BUSCAS AVANÇADAS TAMBÉM
                        "rua_comparacao": simplificar_para_comparacao(item.get('logradouro', '')),
                        "bairro_comparacao": simplificar_para_comparacao(item.get('bairro', ''))
                    })
            if resultados:
                return JsonResponse({"sucesso": True, "resultados": resultados})
    except Exception:
        pass

    return JsonResponse({"sucesso": False, "erro": "Nenhum endereço encontrado."})


@csrf_exempt
def transmitir_vipp_ftp(request):
    if request.method != "POST":
        return JsonResponse({"sucesso": False, "erro": "Método inválido"}, status=405)
    
    try:
        dados_front = json.loads(request.body)
        chave = dados_front.get("chave")
        servico = dados_front.get("servico", "Sedex Comum")
        
        config = carregar_config()
        caminho_xml = os.path.join(config.get("pasta_rede"), f"{chave}.xml")
        
        if not os.path.exists(caminho_xml):
            return JsonResponse({"sucesso": False, "erro": "Arquivo XML físico não encontrado na pasta local."})
        
        # 🛡️ MODO TANQUE DE GUERRA: Abre como texto puro e limpa sujeiras antes do ElementTree rodar
        with open(caminho_xml, "r", encoding="utf-8", errors="ignore") as f:
            conteudo_xml = f.read()
            
        conteudo_xml_limpo = conteudo_xml.replace("\xa0", " ").replace("&nbsp;", " ")
        
        # 🔥 TRATAMENTO HISTÓRICO: Corrige o '&' solto no nome do cliente antes que o ElementTree quebre
        import re
        conteudo_xml_limpo = re.sub(r'&(?!amp;|lt;|gt;|apos;|quot;|#[0-9]+;)', '&amp;', conteudo_xml_limpo)
        
        # Remove a declaração do cabeçalho xml para evitar estouro ao processar como string
        if conteudo_xml_limpo.strip().startswith("<?xml"):
            conteudo_xml_limpo = re.sub(r'^<\?xml.*?\?>', '', conteudo_xml_limpo).strip()
            
        ET.register_namespace('', "http://www.portalfiscal.inf.br/nfe")
        
        # Alimenta o ElementTree com a string sanitizada e reconstrói a árvore em memória
        root = ET.fromstring(conteudo_xml_limpo)
        tree = ET.ElementTree(root)
        
        ns = {"ns": "http://www.portalfiscal.inf.br/nfe"}
        
        dest = root.find('.//ns:dest', ns)
        if dest is not None:
            xNome = dest.find('ns:xNome', ns)
            if xNome is not None: xNome.text = dados_front.get("cliente").upper()
            
            enderDest = dest.find('ns:enderDest', ns)
            if enderDest is not None:
                if enderDest.find('ns:xLgr', ns) is not None: enderDest.find('ns:xLgr', ns).text = dados_front.get("rua").upper()
                if enderDest.find('ns:nro', ns) is not None: enderDest.find('ns:nro', ns).text = dados_front.get("numero").upper()
                if enderDest.find('ns:xBairro', ns) is not None: enderDest.find('ns:xBairro', ns).text = dados_front.get("bairro").upper()
                if enderDest.find('ns:CEP', ns) is not None: enderDest.find('ns:CEP', ns).text = dados_front.get("cep").replace("-", "")
                complemento_xml = dados_front.get("complemento", "")
                if complemento_xml:
                    if enderDest.find('ns:xCpl', ns) is not None:
                        enderDest.find('ns:xCpl', ns).text = complemento_xml.upper()
                    else:
                        ET.SubElement(enderDest, '{http://www.portalfiscal.inf.br/nfe}xCpl').text = complemento_xml.upper()
        
        valor_limpo = None
        try:
            valor_limpo = dados_front.get("valor_total", "").replace("R$", "").replace(".", "").replace(",", ".").strip()
            if valor_limpo:
                float(valor_limpo)
        except Exception:
            valor_limpo = None

        maior_valor = None
        if valor_limpo:
            maior_valor = float(valor_limpo)
        else:
            maior_valor = obter_maior_valor_xml(root, ns)

        if maior_valor is None:
            maior_valor = 0.00

        texto_valor = f"{maior_valor:.2f}"
        for tag_nome in ["vNF", "vNFTot"]:
            for elemento in root.findall(f'.//ns:{tag_nome}', ns):
                elemento.text = texto_valor

        total_icms = root.find('.//ns:vICMSTot', ns)
        if total_icms is not None:
            elemento_vprod = total_icms.find('ns:vProd', ns)
            if elemento_vprod is not None:
                elemento_vprod.text = texto_valor
            else:
                ET.SubElement(total_icms, '{http://www.portalfiscal.inf.br/nfe}vProd').text = texto_valor
        
        xml_em_memoria = io.BytesIO()
        tree.write(xml_em_memoria, encoding="utf-8", xml_declaration=True)
        xml_em_memoria.seek(0)
        
        ftp_host = config.get("ftp_host", DEFAULT_CONFIG["ftp_host"]) or DEFAULT_CONFIG["ftp_host"]
        ftp_credenciais = config.get("ftp_credenciais", DEFAULT_FTP_CONFIG)
        credenciais = ftp_credenciais.get(servico) or ftp_credenciais.get("Sedex Comum") or DEFAULT_FTP_CONFIG["Sedex Comum"]

        if not ftp_host:
            return JsonResponse({"sucesso": False, "erro": "Host FTP não configurado."})
        if not credenciais or not credenciais.get("user") or not credenciais.get("pass"):
            return JsonResponse({"sucesso": False, "erro": f"Credenciais FTP para {servico} não configuradas."})

        ftp = FTP(ftp_host)
        ftp.login(user=credenciais["user"], passwd=credenciais["pass"])
        
        nome_arquivo_ftp = f"{chave}.xml"
        ftp.storbinary(f"STOR {nome_arquivo_ftp}", xml_em_memoria)
        ftp.quit()
        
        global NOTAS_GRID_GLOBAL
        NOTAS_GRID_GLOBAL = [n for n in NOTAS_GRID_GLOBAL if n["chave"] != chave]
        
        return JsonResponse({"sucesso": True, "chave": chave})
        
    except Exception as e:
        return JsonResponse({"sucesso": False, "erro": f"Falha no processamento/FTP: {str(e)}"})
