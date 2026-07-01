# C:\Users\acfov\Desktop\django\expedicao\services.py
import xml.etree.ElementTree as ET
import re
import unicodedata
import difflib
import requests

def _normalizar_texto(texto):
    if not texto: 
        return ""
    texto = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texto.strip().upper())


def _limpar_texto_para_similaridade(texto):
    if not texto:
        return ""
    texto = _normalizar_texto(texto)
    texto = re.sub(r"[^A-Z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _calcular_similaridade(texto_a, texto_b):
    if not texto_a or not texto_b:
        return 0.0
    return difflib.SequenceMatcher(None, texto_a, texto_b).ratio()


def _extrair_apenas_nome_rua(texto):
    """
    Extrai somente o nome principal da rua ignorando:
    - tipo de logradouro
    - títulos/prefixos
    - complemento
    - pontuação
    - diferenças entre:
        R.03 / RUA 3 / RUA TRES
    """

    if not texto:
        return ""

    # Normaliza
    texto = _normalizar_texto(texto)

    # Separa letras de números
    # Ex:
    # R.03 -> R 03
    # AV02 -> AV 02
    texto = re.sub(r"([A-Z])(\d)", r"\1 \2", texto)
    texto = re.sub(r"(\d)([A-Z])", r"\1 \2", texto)

    # Remove complementos comuns
    texto = re.split(
        r"\b(APTO|APARTAMENTO|CASA|SALA|LOJA|FUNDOS|BLOCO|ANDAR|GALPAO|QD|QUADRA|LT|LOTE)\b",
        texto
    )[0]

    # Converte números por extenso
    numeros_extenso = {
        "ZERO": "0",
        "UM": "1",
        "UMA": "1",
        "DOIS": "2",
        "DUAS": "2",
        "TRES": "3",
        "TRÊS": "3",
        "QUATRO": "4",
        "CINCO": "5",
        "SEIS": "6",
        "SETE": "7",
        "OITO": "8",
        "NOVE": "9",
        "DEZ": "10"
    }

    palavras_temp = []

    for p in texto.split():
        palavras_temp.append(numeros_extenso.get(p, p))

    texto = " ".join(palavras_temp)

    # Remove zeros à esquerda
    # 03 -> 3
    texto = re.sub(r"\b0+(\d)\b", r"\1", texto)

    # Remove números grandes (provável número da casa)
    # Mantém números pequenos da rua
    texto = re.sub(r"\b\d{3,}\b", " ", texto)

    # Remove símbolos/pontuação
    texto = re.sub(r"[^A-Z0-9\s]", " ", texto)

    palavras = texto.split()

    # Palavras ignoradas
    ignorar = {
        # Tipos de logradouro
        "RUA",
        "R",
        "AV",
        "AVENIDA",
        "TRAV",
        "TRAVESSA",
        "TRV",
        "AL",
        "ALAMEDA",
        "ESTRADA",
        "EST",
        "ROD",
        "RODOVIA",
        "PRAÇA",
        "PRACA",
        "PC",

        # Títulos
        "PREFEITO",
        "VEREADOR",
        "DR",
        "DOUTOR",
        "DRA",
        "DOUTORA",
        "PROF",
        "PROFESSOR",
        "PROFESSORA",
        "ENG",
        "ENGENHEIRO",
        "GENERAL",
        "CORONEL",
        "MAJOR",
        "CAPITAO",
        "TENENTE",
        "COMENDADOR",
        "SENADOR",
        "DEPUTADO",
        "PRESIDENTE",
        "GOVERNADOR",
        "MINISTRO",
        "DOM",
        "MONSENHOR",
        "PADRE",
        "SAO",
        "SANTO",
        "SANTA"
    }

    palavras_filtradas = [
        p for p in palavras
        if p not in ignorar
    ]

    return "".join(palavras_filtradas).strip()

def _buscar_endereco_por_cep(cep):
    cep = re.sub(r"\D", "", str(cep or ""))
    if len(cep) != 8:
        return {}

    providers = [
        f"https://viacep.com.br/ws/{cep}/json/",
        f"https://brasilapi.com.br/api/cep/v1/{cep}"
    ]

    for url in providers:
        try:
            res = requests.get(url, timeout=5)
            if res.status_code != 200:
                continue
            data = res.json()
            if not isinstance(data, dict):
                continue
            if data.get("erro"):
                continue

            return {
                "rua": (data.get("logradouro") or data.get("street") or "").strip().upper(),
                "bairro": (data.get("bairro") or data.get("neighborhood") or "").strip().upper(),
                "cidade": (data.get("localidade") or data.get("city") or "").strip().upper(),
                "uf": (data.get("uf") or data.get("state") or "").strip().upper()
            }
        except Exception:
            continue

    return {}


def _extrair_trecho_entrega(texto_obs):
    if not texto_obs:
        return ""

    texto = texto_obs.upper().replace("\xa0", " ").replace("&nbsp;", " ")
    texto = re.sub(r"\s+", " ", texto).strip()
    match = re.search(r"\bENTREGA\b\s*[:\-]?\s*(.+?)(?=\bEMAIL\b|\bDESTINAT[ÁA]RIO\b|\bDESTINATARIO\b|$)", texto, flags=re.I)
    if not match:
        return ""

    bloco = re.sub(r"[\r\n]+", " ", match.group(1)).strip()
    partes = re.split(r"\s*-\s*", bloco)
    if partes:
        return partes[0].strip()
    return bloco


def _extrair_rua_do_trecho_observacao(trecho_entrega):
    if not trecho_entrega:
        return ""
    rua = re.sub(r"\b\d.*", "", trecho_entrega).strip()
    rua = re.sub(r"[,\.;]+$", "", rua).strip()
    return rua


def _extrair_numero_complemento(texto_obs, rua_trecho):
    resultado = {"numero": "", "complemento": ""}
    if not texto_obs:
        return resultado

    texto = texto_obs.upper().replace("\xa0", " ").replace("&nbsp;", " ")
    texto = re.sub(r"\s+", " ", texto).strip()
    trecho = _extrair_trecho_entrega(texto)
    if not trecho:
        trecho = texto

    trecho = re.sub(r"\b\d{1,2}/\d{1,2}\b", "", trecho)
    trecho_norm = _limpar_texto_para_similaridade(trecho)
    rua_norm = _limpar_texto_para_similaridade(rua_trecho)

    if rua_norm and rua_norm in trecho_norm:
        trecho_norm = trecho_norm[trecho_norm.index(rua_norm) + len(rua_norm):]

    match = re.search(r"(?<![A-Z0-9])(\d+[A-Z0-9\/-]*)\b", trecho_norm)
    if not match:
        return resultado

    numero = match.group(1).strip()
    complemento = trecho_norm[match.end():]
    complemento = re.split(r"\s*-\s*", complemento)[0].strip()
    complemento = re.sub(r"^[,\.\s]+", "", complemento).strip()

    resultado["numero"] = numero
    resultado["complemento"] = complemento
    return resultado


def _extrair_cep_da_observacao(texto_obs):
    if not texto_obs:
        return ""

    texto = texto_obs.upper().replace("\xa0", " ").replace("&nbsp;", " ")
    texto = re.sub(r"\s+", " ", texto).strip()

    # Prioriza o CEP que aparece no bloco de ENTREGA. Se não encontrar, busca em todo o texto.
    cep = ""
    entrega_match = re.search(r"ENTREGA\s*[:\-]?\s*(.+?)(?=\bEMAIL\b|\bDESTINAT[ÁA]RIO\b|\bDESTINATARIO\b|$)", texto, flags=re.I)
    if entrega_match:
        bloco_entrega = entrega_match.group(1)
        ceps = re.findall(r"\b\d{5}-?\d{3}\b", bloco_entrega)
        if ceps:
            cep = ceps[0]

    if not cep:
        ceps = re.findall(r"\b\d{5}-?\d{3}\b", texto)
        if ceps:
            cep = ceps[0]

    return re.sub(r"\D", "", cep) if cep else ""


def _extrair_entrega_com_regex(texto_obs):
    if not texto_obs:
        return {}

    texto = texto_obs.upper().replace("\xa0", " ").replace("&nbsp;", " ")
    texto = re.sub(r"\s+", " ", texto).strip()

    # Isola o trecho após a palavra ENTREGA
    match = re.search(r"ENTREGA\s*[:\-]?\s*(.+?)(?=\bEMAIL\b|\bDESTINAT[ÁA]RIO\b|\bDESTINATARIO\b|$)", texto, flags=re.I)
    if not match:
        return {}

    bloco = re.sub(r"[\r\n]+", " ", match.group(1)).strip()
    
    # Divide o bloco pelos hífens " - "
    partes = [p.strip(" .,:;") for p in re.split(r"\s*-\s*", bloco) if p.strip()]
    
    # O padrão correto possui no mínimo: Rua/Num - Cidade - UF - Bairro - CEP (5 partes)
    if len(partes) >= 5:
        cep = re.sub(r"\D", "", partes[-1])
        bairro = partes[-2]
        uf = partes[-3].strip()[:2]
        cidade = partes[-4]
        
        # Tudo o que sobrou para trás dos 4 últimos itens é o bloco da Rua + Número
        bloco_rua = " - ".join(partes[:-4]).strip()
        
        rua = bloco_rua
        numero = ""
        complemento = ""
        
        # Se houver vírgula separando o número (Ex: "RUA MARECHAL ANDREA 238, LOJA A")
        if "," in bloco_rua:
            antes, depois = [p.strip() for p in bloco_rua.split(",", 1)]
            # Tenta pegar o número logo após a vírgula
            num_match = re.match(r"^(\d+)\s*(.*)$", depois)
            if num_match:
                # O número estava depois da vírgula
                rua = antes
                numero = num_match.group(1).strip()
                complemento = num_match.group(2).strip()
            else:
                # O número está grudado antes da vírgula (Ex: "RUA ANDREA 238, LOJA A")
                complemento = depois
                num_rua_match = re.search(r"(\d+)\s*$", antes)
                if num_rua_match:
                    numero = num_rua_match.group(1)
                    rua = antes[:num_rua_match.start()].strip()
        else:
            # Se não tem vírgula (Ex: "TRAV. WE-04-B, 01 CIDADE NOVA IX" -> se virou "TRAV. WE-04-B 01 CIDADE NOVA IX")
            # Procura pelo primeiro número isolado que encontrar no bloco
            num_match = re.search(r"\b(\d+)\b", bloco_rua)
            if num_match:
                numero = num_match.group(1)
                posicao = num_match.start()
                rua = bloco_rua[:posicao].strip()
                complemento = bloco_rua[num_match.end():].strip()

        return {
            "rua": re.sub(r"\s+", " ", rua).strip(),
            "numero": re.sub(r"\s+", " ", numero).strip(),
            "complemento": re.sub(r"\s+", " ", complemento).strip(),
            "bairro": re.sub(r"\s+", " ", bairro).strip(),
            "cidade": re.sub(r"\s+", " ", cidade).strip(),
            "uf": uf,
            "cep": cep
        }
        
    return {}


def simplificar_para_comparacao(texto):
    """Simplifica strings de endereços para evitar falsos-positivos na validação do painel"""
    if not texto:
        return ""
    
    import unicodedata
    import re
    
    # 1. Converte para maiúsculo e remove acentos/caracteres especiais
    texto = texto.upper().strip()
    texto = ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn')
    
    # 2. Remove pontuações comuns (pontos, vírgulas, traços)
    texto = texto.replace(".", " ").replace(",", " ").replace("-", " ")
    
    # 3. Transforma múltiplos espaços em um espaço simples
    texto = re.sub(r'\s+', ' ', texto).strip()
    
    # 4. Quebra o texto em palavras para fazer as substituições cirúrgicas de abreviações
    palavras = texto.split(" ")
    
    # Dicionário de equivalência de termos logradouros e títulos
    substituicoes = {
        # Fix para Vereador
        "VER": "VEREADOR",
        "VEREAD": "VEREADOR",
        
        # Fix para Avenida / Alameda
        "AV": "AVENIDA",
        "AVEN": "AVENIDA",
        "AL": "ALAMEDA",
        
        # Fix para Doutor / Professor / Engenheiro
        "DR": "DOUTOR",
        "DRA": "DOUTORA",
        "PROF": "PROFESSOR",
        "ENG": "ENGENHEIRO",
        
        # Outros comuns
        "R": "RUA",
        "TRAV": "TRAVESSA",
        "TRV": "TRAVESSA",
    }
    
    # Substitui as palavras se elas baterem exatamente com as chaves do dicionário
    palavras_convertidas = [substituicoes.get(p, p) for p in palavras]
    
    # Junta tudo de volta e remove espaços extras
    resultado_final = "".join(palavras_convertidas).replace(" ", "")
    
    return resultado_final

def obter_maior_valor_xml(root, ns):
    """Varre os totais e o XML para capturar o maior valor financeiro disponível."""
    valores_encontrados = []
    tags_interesse = ["vNF", "vNFTot", "vProd"]

    # 1. Busca direto no grupo de totais (Mais rápido e performático)
    total_icms = root.find('.//ns:vICMSTot', ns)
    if total_icms is not None:
        for tag_nome in tags_interesse:
            elemento = total_icms.find(f'ns:{tag_nome}', ns)
            if elemento is not None and elemento.text:
                try:
                    valores_encontrados.append(float(elemento.text))
                except ValueError:
                    pass

    # 2. Fallback: Busca global no XML se não achou nada nos totais
    if not valores_encontrados:
        for tag_nome in tags_interesse:
            for elemento in root.findall(f'.//ns:{tag_nome}', ns):
                if elemento.text:
                    try:
                        valores_encontrados.append(float(elemento.text))
                    except ValueError:
                        pass

    return max(valores_encontrados) if valores_encontrados else 0.00




def processar_xml_conteudo(conteudo_xml, chave_nota=""):
    """Lê o XML dando prioridade TOTAL ao endereço de ENTREGA e garante a extração da NF direto da Chave"""
    try:
        ns = {"ns": "http://www.portalfiscal.inf.br/nfe"}
        
        # 🛡️ MODO TANQUE DE GUERRA: Tratamento de bytes brutos se o arquivo vier sem decodificar
        if isinstance(conteudo_xml, bytes):
            conteudo_xml = conteudo_xml.replace(b'\xc2\xa0', b' ')
            conteudo_xml = conteudo_xml.decode('utf-8', errors='ignore')
        
        # Garante que temos uma string e limpa todas as variações de espaços invisíveis
        conteudo_xml_limpo = str(conteudo_xml)
        conteudo_xml_limpo = conteudo_xml_limpo.replace("\xa0", " ")
        conteudo_xml_limpo = conteudo_xml_limpo.replace("&nbsp;", " ")
        
        # 🔥 CRÍTICO: Corrige o '&' solto (ex: TAIRA & ANTONIUCCI) para '&amp;' antes que o ElementTree quebre
        conteudo_xml_limpo = re.sub(r'&(?!amp;|lt;|gt;|apos;|quot;|#[0-9]+;)', '&amp;', conteudo_xml_limpo)
        
        # Remove a declaração do topo se houver, evitando conflitos com string pura
        if conteudo_xml_limpo.strip().startswith("<?xml"):
            conteudo_xml_limpo = re.sub(r'^<\?xml.*?\?>', '', conteudo_xml_limpo).strip()

        # Agora passamos o texto totalmente blindado para o ElementTree
        root = ET.fromstring(conteudo_xml_limpo)
        
        # 🎯 SEGURANÇA MÁXIMA PARA O NÚMERO DA NF
        if chave_nota and len(chave_nota) == 44:
            num_bruto = chave_nota[25:34]
            numero_nf = str(int(num_bruto))  # Remove os zeros à esquerda
        else:
            ide = root.find('.//ns:ide', ns)
            numero_nf = "S/N"
            if ide is not None:
                el_nnf = ide.find('ns:nNF', ns)
                if el_nnf is not None and el_nnf.text:
                    numero_nf = el_nnf.text
        
        # 1. MOTOR DE CAPTURA DO MAIOR VALOR FINANCEIRO
        maior_valor = obter_maior_valor_xml(root, ns)
        valor_total_formatado = f"R$ {maior_valor:,.2f}".replace(",", "v").replace(".", ",").replace("v", ".")

        # 2. Nome do Cliente (Destinatário)
        dest = root.find('.//ns:dest', ns)
        cliente = "CLIENTE NÃO ENCONTRADO"
        if dest is not None:
            el_nome = dest.find('ns:xNome', ns)
            if el_nome is not None and el_nome.text:
                cliente = el_nome.text.upper()

        # 3. Puxa as informações de Observação (infCpl)
        texto_obs = ""
        infAdic = root.find('.//ns:infAdic', ns)
        if infAdic is not None:
            el_cpl = infAdic.find('ns:infCpl', ns)
            if el_cpl is not None and el_cpl.text:
                texto_obs = el_cpl.text

        # 4. Extração otimizada do endereço padrão do XML
        enderDest = root.find('.//ns:enderDest', ns)
        
        def obter_tag(parent, tag_name):
            if parent is None:
                return ""
            elemento = parent.find(f'ns:{tag_name}', ns)
            if elemento is not None and elemento.text:
                return elemento.text.strip().upper()
            return ""

        cep_final    = obter_tag(enderDest, "CEP").replace("-", "")
        rua_final    = obter_tag(enderDest, "xLgr")
        num_final    = obter_tag(enderDest, "nro")
        bairro_final = obter_tag(enderDest, "xBairro")
        cidade_final = obter_tag(enderDest, "xMun")
        uf_final     = obter_tag(enderDest, "UF")
        complemento_final = obter_tag(enderDest, "xCpl")

        xml_rua = rua_final
        xml_bairro = bairro_final
        xml_complemento = complemento_final
        
        api_usada = False
        validacao_similaridade = 0.0
        status = "VALIDANDO"
        obs_usada = False

        cep_obs = _extrair_cep_da_observacao(texto_obs)
        if cep_obs:
            cep_final = cep_obs
        cep_busca = cep_obs if cep_obs else cep_final

        if cep_busca and len(cep_busca) == 8:
            endereco_api = _buscar_endereco_por_cep(cep_busca)
            if endereco_api:
                api_usada = True
                rua_final = endereco_api.get("rua", rua_final)
                bairro_final = endereco_api.get("bairro", bairro_final)
                cidade_final = endereco_api.get("cidade", cidade_final)
                uf_final = endereco_api.get("uf", uf_final)

        rua_obs = ""
        if texto_obs:
            trecho_entrega = _extrair_trecho_entrega(texto_obs)
            rua_obs = _extrair_rua_do_trecho_observacao(trecho_entrega)
            if api_usada and xml_rua and endereco_api.get("rua"):
                rua_api_limpa = _extrair_apenas_nome_rua(endereco_api.get("rua", ""))
                rua_xml_limpa = _extrair_apenas_nome_rua(xml_rua)
                similaridade = _calcular_similaridade(rua_api_limpa, rua_xml_limpa)
                validacao_similaridade = similaridade
                if similaridade >= 0.70:
                    status = "CORRETO"
                else:
                    status = "DIVERGENTE"

            # Extrai número/complemento usando o texto de observação, sem substituir a base confiável da API
            numeros = _extrair_numero_complemento(texto_obs, rua_obs or rua_final)
            if numeros.get("numero"):
                num_final = numeros["numero"]
                complemento_final = numeros.get("complemento", complemento_final) or complemento_final
                obs_usada = True

        if api_usada and status == "VALIDANDO":
            status = "CORRETO"

        if api_usada is False and texto_obs and "ENTREGA" in texto_obs.upper():
            dados_entrega = _extrair_entrega_com_regex(texto_obs)
            if dados_entrega:
                rua_final = dados_entrega.get("rua", rua_final)
                num_final = dados_entrega.get("numero", num_final)
                complemento_final = dados_entrega.get("complemento", complemento_final) or complemento_final
                bairro_final = dados_entrega.get("bairro", bairro_final)
                cidade_final = dados_entrega.get("cidade", cidade_final)
                uf_final = dados_entrega.get("uf", uf_final)
                cep_final = dados_entrega.get("cep", cep_final)
                obs_usada = True
                status = status if status != "DIVERGENTE" else status

        return {
            "id_linha": f"{chave_nota}_orig", 
            "chave": chave_nota,
            "numero_nf": numero_nf, 
            "valor_total": valor_total_formatado, 
            "cliente": cliente,
            "cep": cep_final,
            "rua": rua_final,
            "numero": num_final,
            "bairro": bairro_final,
            "complemento": complemento_final,
            "cidade": cidade_final,
            "uf": uf_final,
            "xml_rua": xml_rua,
            "xml_bairro": xml_bairro,
            "xml_complemento": xml_complemento,
            "api_rua": endereco_api.get("rua", "") if api_usada else "",
            "api_bairro": endereco_api.get("bairro", "") if api_usada else "",
            "api_cidade": endereco_api.get("cidade", "") if api_usada else "",
            "api_uf": endereco_api.get("uf", "") if api_usada else "",
            "observacao_rua": rua_obs,
            "obs_usada": obs_usada,
            "status": status,
            "validacao_similaridade": round(validacao_similaridade, 3),
            "api_usada": api_usada,
            "rua_comparacao": _extrair_apenas_nome_rua(rua_final),
            "rua_xml_comparacao": _extrair_apenas_nome_rua(xml_rua),
            "rua_api_limpa": _extrair_apenas_nome_rua(endereco_api.get("rua", "") if api_usada else ""),
            "rua_xml_limpa": _extrair_apenas_nome_rua(xml_rua),
            "bairro_comparacao": simplificar_para_comparacao(bairro_final)
        }
    except Exception as e:
        print(f"[SERVICES] ❌ Erro ao ler dados do XML: {e}")
        return None