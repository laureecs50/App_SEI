# obras.py
# Consolidação de Obras Públicas — COADI / SPI / GAEB
# Integrado a:
#   - SEI-RN (cache incremental via banco)
#   - Transferegov (Transferências Especiais via API + Discricionárias via CSV fallback)
#   - Compras.gov.br (preços praticados CATMAT/CATSER)
#   - IA obrigatória (ia_local: Gemini -> Groq -> Ollama -> fallback)
#   - Robô Selenium (robo_sei: documentos_modelo, leitura incremental)
# Nunca quebra: toda função pública retorna dict estruturado.

import csv
import io
import json
import re
import time
import unicodedata
from functools import lru_cache
from typing import Dict, List, Optional, Any, Tuple

import requests

from medicoes import analisar_medicao
from contratos import analisar_contrato
from empenhos import analisar_empenho
from pagamentos import analisar_pagamento

# IA obrigatória
from ia_local import (
    enriquecer_analise_com_ia,
    perguntar_ia,
    analisar_com_ia,
    SYSTEM_ANALISTA_SEI,
)

# Banco (cache incremental)
try:
    from banco import (
        obter_documentos_sei_cache,
        obter_processo,
        documento_ja_lido,
        processo_precisa_reler,
    )
except Exception:
    def obter_documentos_sei_cache(*a, **k): return []
    def obter_processo(*a, **k): return None
    def documento_ja_lido(*a, **k): return False
    def processo_precisa_reler(*a, **k): return True

# Robô (exemplos de referência Transferegov/SEI)
try:
    from robo_sei import _obter_referencias_pdf, _selecionar_documentos_modelo
except Exception:
    def _obter_referencias_pdf(): return []
    def _selecionar_documentos_modelo(*a, **k): return []


# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================

LIMITE_TEXTO_IA = 6000
LIMITE_EXEMPLOS = 3
LIMITE_PRECOS = 10

# Compras.gov.br — API de Dados Abertos
COMPRAS_API_BASE = "https://dadosabertos.compras.gov.br"
COMPRAS_PRECO_MATERIAL = f"{COMPRAS_API_BASE}/modulo-pesquisa-preco/1_consultarMaterial"
COMPRAS_PRECO_SERVICO = f"{COMPRAS_API_BASE}/modulo-pesquisa-preco/3_consultarServico"
COMPRAS_TIMEOUT = 20

# Transferegov — novo ambiente de API pública (módulos disponíveis)
TRANSFEREGOV_API_BASE = "https://api-publica.transferegov.gestao.gov.br"
TRANSFEREGOV_TIMEOUT = 20

# Módulos do Transferegov
# - "especiais": Transferências Especiais (API disponível)
# - "discricionarias": Discricionárias e Legais (API em desenvolvimento; CSV fallback)
TRANSFEREGOV_MODULO_ESPECIAIS = "especiais"
TRANSFEREGOV_MODULO_DISCRICIONARIAS = "discricionarias"

# Endpoints do módulo Transferências Especiais (API disponível)
# Referência: documentação oficial em docs.api.transferegov.gestao.gov.br/transferenciasespeciais/
TRANSFEREGOV_ESPECIAIS_PROGRAMAS = f"{TRANSFEREGOV_API_BASE}/especiais/programas-especiais"
TRANSFEREGOV_ESPECIAIS_PLANOS_ACAO = f"{TRANSFEREGOV_API_BASE}/especiais/planos-acao-especiais"
TRANSFEREGOV_ESPECIAIS_PLANOS_TRABALHO = f"{TRANSFEREGOV_API_BASE}/especiais/planos-trabalho-especiais"
TRANSFEREGOV_ESPECIAIS_EMPENHOS = f"{TRANSFEREGOV_API_BASE}/especiais/empenhos-especiais"

# URL de download de CSV do módulo Discricionárias e Legais (fallback)
TRANSFEREGOV_DOWNLOAD_CSV = "https://api-publica.transferegov.gestao.gov.br/downloads"

_PALAVRAS_OBRA = (
    "obra", "reforma", "ampliação", "ampliacao", "construção", "construcao",
    "engenharia", "hospital", "upa", "unidade de saúde", "unidade de saude",
    "infraestrutura", "policlínica", "policlinica", "unidade básica",
    "unidade basica", "ubs", "crea", "art", "rrt", "medição", "medicao",
)

_PALAVRAS_CONTRATO = (
    "contrato", "termo aditivo", "aditivo", "apostilamento", "vigência",
    "vigencia", "prorrogação", "prorrogacao", "reajuste", "reequilíbrio",
    "reequilibrio", "fornecedor", "contratada", "contratado", "cnpj",
)

_PALAVRAS_TRANSFEREGOV = (
    "transferegov", "siconv", "convênio", "convenio", "contrato de repasse",
    "termo de execução descentralizada", "ted", "transferência especial",
    "transferencia especial", "concedente", "convenente", "plano de trabalho",
    "prestação de contas", "prestacao de contas", "contrapartida",
)


# ==============================================================================
# UTILITÁRIOS
# ==============================================================================

def _normalizar(texto: Any) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).lower().strip()


def _contem_algum(texto_norm: str, palavras: Tuple[str, ...]) -> bool:
    return any(p in texto_norm for p in palavras)


def _limitar(texto: Any, max_chars: int = LIMITE_TEXTO_IA) -> str:
    s = str(texto or "")
    return s if len(s) <= max_chars else s[:max_chars] + "\n[...truncado...]"


def _hash(texto: Any) -> str:
    import hashlib
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


def _valor_para_float(valor: Any) -> Optional[float]:
    """Converte 'R$ 1.234,56' ou '1234.56' ou '1,234.56' para float. None se inválido."""
    if valor is None:
        return None
    s = str(valor or "").strip()
    if not s:
        return None
    s = re.sub(r"[^\d,.]", "", s)
    if not s:
        return None
    if "," in s and "." in s:
        # Decide pelo último separador
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _extrair_contratos_texto(texto: str) -> List[str]:
    padrao = re.compile(
        r"\b(?:contrato|ctr|termo)\s*(?:n[ºo.]?\s*)?(\d{1,4}/\d{2,4}(?:-[A-Z0-9]+)?)",
        re.IGNORECASE,
    )
    vistos = []
    for m in padrao.finditer(texto or ""):
        num = m.group(1).strip(" .,;:-")
        if num and num not in vistos:
            vistos.append(num)
    return vistos


def _extrair_cnpjs(texto: str) -> List[str]:
    padrao = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b|\b\d{14}\b")
    vistos = []
    for m in padrao.finditer(texto or ""):
        c = m.group(0)
        if c not in vistos:
            vistos.append(c)
    return vistos


def _extrair_catmat_catser(texto: str) -> List[Dict[str, str]]:
    resultados = []
    padrao = re.compile(
        r"(?:catmat|catser|catálogo|catalogo)\s*(?:n[ºo.]?\s*)?(\d{4,7})",
        re.IGNORECASE,
    )
    for m in padrao.finditer(texto or ""):
        codigo = m.group(1)
        contexto = (m.group(0) or "").lower()
        tipo = "SERVICO" if "catser" in contexto or "servi" in contexto else "MATERIAL"
        if not any(r["codigo"] == codigo for r in resultados):
            resultados.append({"codigo": codigo, "tipo": tipo})
    return resultados


# ==============================================================================
# IDENTIFICAÇÃO
# ==============================================================================

def identificar_obra(texto: str) -> str:
    try:
        for linha in str(texto or "").splitlines():
            l = _normalizar(linha)
            if _contem_algum(l, _PALAVRAS_OBRA):
                return linha.strip()
    except Exception:
        pass
    return "OBRA NÃO IDENTIFICADA"


def identificar_instrumento_transferencia(texto: str) -> Dict[str, Any]:
    norm = _normalizar(texto)
    menciona = _contem_algum(norm, _PALAVRAS_TRANSFEREGOV)
    modalidade = ""
    if "termo de execução descentralizada" in norm or re.search(r"\bted\b", norm):
        modalidade = "TED"
    elif "contrato de repasse" in norm:
        modalidade = "CONTRATO_DE_REPASSE"
    elif "convênio" in norm or "convenio" in norm:
        modalidade = "CONVENIO"
    elif "transferência especial" in norm or "transferencia especial" in norm:
        modalidade = "TRANSFERENCIA_ESPECIAL"
    elif "siconv" in norm:
        modalidade = "SICONV_HISTORICO"
    return {
        "menciona_transferegov": menciona,
        "modalidade": modalidade or ("NAO_IDENTIFICADA" if menciona else ""),
    }


# ==============================================================================
# STATUS
# ==============================================================================

def status_obra(medicao: Dict, empenho: Dict, pagamento: Dict) -> str:
    try:
        # CORREÇÃO: usa o status detalhado de pagamentos quando disponível
        status_pag = (pagamento or {}).get("status", "")
        if status_pag == "PAGO" or (pagamento or {}).get("pago"):
            return "PAGO"
        if status_pag == "LIQUIDADO" or (pagamento or {}).get("liquidado"):
            return "LIQUIDADO"
        if status_pag == "NF LOCALIZADA":
            return "NF LOCALIZADA"
        if status_pag == "EMPENHADO" or (empenho or {}).get("possui_empenho"):
            return "EMPENHADO"
        if (medicao or {}).get("medicoes"):
            return "EM EXECUÇÃO"
    except Exception:
        pass
    return "SEM INFORMAÇÃO"


# ==============================================================================
# ALERTAS DETERMINÍSTICOS
# ==============================================================================

def gerar_alertas(dados: Dict) -> List[str]:
    alertas: List[str] = []
    try:
        if not dados.get("contrato"):
            alertas.append("Contrato não identificado.")
        if not dados.get("empresa"):
            alertas.append("Empresa não identificada.")
        if not dados.get("engenheiro"):
            alertas.append("Engenheiro não identificado.")
        if not dados.get("fiscal"):
            alertas.append("Fiscal não identificado.")
        if not dados.get("possui_empenho"):
            alertas.append("Nenhum empenho localizado.")
        if dados.get("possui_empenho") and not dados.get("pago"):
            alertas.append("Empenho sem pagamento identificado.")
        if dados.get("liquidado") and not dados.get("pago"):
            alertas.append("Valor liquidado sem pagamento identificado.")
        if not dados.get("medicoes"):
            alertas.append("Nenhuma medição localizada.")
        if not dados.get("cnpjs"):
            alertas.append("CNPJ da contratada não identificado.")
        if dados.get("empenho_cancelado"):
            alertas.append("Empenho cancelado/anulado/estornado identificado.")
    except Exception:
        pass
    return alertas


# ==============================================================================
# MEDIÇÕES
# ==============================================================================

def consolidar_medicoes(medicao: Dict) -> List[Dict]:
    """
    Consolida medições a partir do resultado de analisar_medicao.
    CORREÇÃO: preserva os dicionários completos (data, valor, status, etc.)
    em vez de tratá-los como números inteiros.
    """
    resultado: List[Dict] = []
    try:
        itens = (medicao or {}).get("medicoes", []) or []
        for item in itens:
            if isinstance(item, dict):
                # Já é um dicionário completo — preservar todos os campos
                resultado.append(item)
            elif isinstance(item, (int, str)):
                # Compatibilidade com formato antigo (apenas número)
                resultado.append({
                    "numero": item,
                    "empresa": (medicao or {}).get("empresa"),
                    "engenheiro": (medicao or {}).get("engenheiro"),
                    "fiscal": (medicao or {}).get("fiscal"),
                    "empenhos": (medicao or {}).get("empenhos"),
                    "notas_fiscais": (medicao or {}).get("notas_fiscais"),
                    "valores": (medicao or {}).get("valores"),
                    "status": (medicao or {}).get("status"),
                })
    except Exception:
        pass
    return resultado


# ==============================================================================
# TRANSFEREGOV — MÓDULO TRANSFERÊNCIAS ESPECIAIS (API DISPONÍVEL)
# ==============================================================================

def _consultar_transferegov_especiais(
    texto_atual: str,
    limite: int = LIMITE_EXEMPLOS,
) -> List[Dict[str, Any]]:
    """
    Consulta a API pública do módulo Transferências Especiais do Transferegov.
    Endpoints disponíveis: /especiais/programas-especiais, /especiais/planos-acao-especiais, etc.
    Retorna instrumentos como referência de forma. Nunca copia dados do caso.
    Nunca lança exceção.
    """
    exemplos = []
    try:
        norm = _normalizar(texto_atual)
        palavras = set(re.findall(r"[a-z]{5,}", norm))
        termos_obra = {"obra", "reforma", "ampliacao", "construcao", "engenharia",
                       "hospital", "upa", "unidade", "saude", "infraestrutura"}
        consulta = " ".join(list(palavras.intersection(termos_obra))[:3]) or "obra"

        url = TRANSFEREGOV_ESPECIAIS_PROGRAMAS
        params = {
            "limit": limite,
            "nome_programa": f"ilike.*{consulta}*",
        }
        resp = requests.get(url, params=params, timeout=TRANSFEREGOV_TIMEOUT,
                            headers={"Accept": "application/json"})
        if resp.status_code == 200:
            dados = resp.json()
            registros = dados if isinstance(dados, list) else dados.get("data", [])
            for reg in registros[:limite]:
                if not isinstance(reg, dict):
                    continue
                exemplos.append({
                    "processo": str(reg.get("id_programa") or reg.get("codigo_programa") or ""),
                    "nome": str(reg.get("nome_programa") or reg.get("descricao_programa") or "Programa Especial"),
                    "tipo_documental": str(reg.get("modalidade_programa") or "TRANSFERENCIA_ESPECIAL"),
                    "origem": "transferegov_especiais_api",
                    "texto_trecho": _limitar(json.dumps(reg, ensure_ascii=False, default=str), 1500),
                })
    except Exception:
        pass
    return exemplos


# ==============================================================================
# TRANSFEREGOV — MÓDULO DISCRICIONÁRIAS E LEGAIS (CSV FALLBACK)
# ==============================================================================

def _detectar_delimitador_csv(linha: str) -> str:
    """Detecta delimitador mais provável (';', ',', '\t')."""
    if not linha:
        return ","
    contagem = {d: linha.count(d) for d in (";", ",", "\t")}
    return max(contagem, key=contagem.get)


def _consultar_transferegov_discricionarias_csv(
    texto_atual: str,
    limite: int = LIMITE_EXEMPLOS,
) -> List[Dict[str, Any]]:
    """
    Fallback: consulta dados do módulo Discricionárias e Legais via download CSV.
    A API deste módulo só estará disponível entre 07/2027 e 10/2027 (Módulo de Obras).
    Enquanto isso, usa CSV como fonte de referência de forma.
    Nunca lança exceção.
    CORREÇÃO: detecta delimitador (CSV do governo geralmente usa ';') e codificação.
    """
    exemplos = []
    try:
        resp = requests.get(TRANSFEREGOV_DOWNLOAD_CSV, timeout=TRANSFEREGOV_TIMEOUT,
                            headers={"Accept": "application/json"})
        if resp.status_code != 200:
            return exemplos

        try:
            arquivos = resp.json()
        except Exception:
            return exemplos

        if not isinstance(arquivos, list):
            return exemplos

        norm = _normalizar(texto_atual)
        palavras = set(re.findall(r"[a-z]{5,}", norm))
        termos_obra = {"obra", "reforma", "ampliacao", "construcao", "engenharia",
                       "hospital", "upa", "unidade", "saude", "infraestrutura"}

        for arq in arquivos[:20]:
            if not isinstance(arq, dict):
                continue
            nome_arq = str(arq.get("nome") or arq.get("name") or "").lower()
            url_arq = str(arq.get("url") or arq.get("download_url") or "")
            if not url_arq:
                continue
            if not any(t in nome_arq for t in ("obra", "proposta", "instrumento", "convenio")):
                continue
            try:
                resp_csv = requests.get(url_arq, timeout=TRANSFEREGOV_TIMEOUT, stream=True)
                if resp_csv.status_code != 200:
                    continue
                # CORREÇÃO: detecta codificação (gov brasileiro usa latin-1 ou utf-8)
                encoding = resp_csv.encoding or "utf-8"
                try:
                    if "iso-8859" in encoding.lower() or "latin" in encoding.lower():
                        encoding = "latin-1"
                    resp_csv.encoding = encoding
                except Exception:
                    resp_csv.encoding = "utf-8"

                linhas = []
                for i, linha in enumerate(resp_csv.iter_lines(decode_unicode=True)):
                    if i > 200:
                        break
                    if linha:
                        linhas.append(linha)
                if len(linhas) < 2:
                    continue

                # CORREÇÃO: detecta delimitador da primeira linha
                delimitador = _detectar_delimitador_csv(linhas[0])
                leitor = csv.DictReader(io.StringIO("\n".join(linhas)), delimiter=delimitador)
                for reg in list(leitor)[:limite]:
                    if not isinstance(reg, dict):
                        continue
                    blob = _normalizar(json.dumps(reg, ensure_ascii=False, default=str))
                    if not _contem_algum(blob, _PALAVRAS_OBRA + _PALAVRAS_CONTRATO):
                        continue
                    exemplos.append({
                        "processo": str(reg.get("numero_processo") or reg.get("id") or ""),
                        "nome": str(reg.get("objeto") or reg.get("nome") or "Instrumento Discricionárias"),
                        "tipo_documental": str(reg.get("tipo_instrumento") or "CONVENIO"),
                        "origem": "transferegov_discricionarias_csv",
                        "texto_trecho": _limitar(json.dumps(reg, ensure_ascii=False, default=str), 1500),
                    })
                    if len(exemplos) >= limite:
                        break
            except Exception:
                continue
            if len(exemplos) >= limite:
                break
    except Exception:
        pass
    return exemplos


# ==============================================================================
# TRANSFEREGOV — CONSULTA UNIFICADA (API + CSV FALLBACK)
# ==============================================================================

def _consultar_transferegov_exemplos(
    texto_atual: str,
    limite: int = LIMITE_EXEMPLOS,
) -> List[Dict[str, Any]]:
    """
    Consulta unificada ao Transferegov:
    1. Tenta módulo Transferências Especiais (API disponível)
    2. Tenta módulo Discricionárias e Legais (CSV fallback)
    Combina os resultados, priorizando os que têm mais afinidade com obras.
    Nunca lança exceção.
    """
    exemplos = []
    try:
        exemplos_esp = _consultar_transferegov_especiais(texto_atual, limite)
        exemplos.extend(exemplos_esp)
    except Exception:
        pass
    if len(exemplos) < limite:
        try:
            exemplos_disc = _consultar_transferegov_discricionarias_csv(
                texto_atual, limite - len(exemplos)
            )
            exemplos.extend(exemplos_disc)
        except Exception:
            pass
    return exemplos[:limite]


# ==============================================================================
# COMPRAS.GOV.BR — PREÇOS PRATICADOS (CATMAT/CATSER)
# ==============================================================================

def _consultar_precos_compras(
    codigo: str,
    tipo: str = "MATERIAL",
    limite: int = LIMITE_PRECOS,
) -> Dict[str, Any]:
    """
    Consulta preços praticados no Compras.gov.br para um código CATMAT/CATSER.
    Retorna estatísticas (mínimo, mediana, máximo, quantidade) e amostras.
    Nunca lança exceção.
    CORREÇÃO: usa codigoItemCatalogo (obrigatório) e _valor_para_float para parsing.
    """
    resultado = {
        "codigo": codigo,
        "tipo": tipo,
        "consulta_ok": False,
        "quantidade": 0,
        "minimo": None,
        "mediana": None,
        "maximo": None,
        "amostras": [],
        "erro": "",
    }
    try:
        # CORREÇÃO: parâmetro obrigatório é codigoItemCatalogo (int) para ambos
        try:
            codigo_int = int(str(codigo).strip())
        except (ValueError, TypeError):
            resultado["erro"] = "Código CATMAT/CATSER inválido."
            return resultado

        if tipo == "SERVICO":
            url = COMPRAS_PRECO_SERVICO
        else:
            url = COMPRAS_PRECO_MATERIAL
        params = {
            "codigoItemCatalogo": codigo_int,
            "pagina": 1,
        }
        resp = requests.get(url, params=params, timeout=COMPRAS_TIMEOUT,
                            headers={"Accept": "application/json",
                                     "User-Agent": "COADI-SPI-GAEB/1.0"})
        if resp.status_code != 200:
            resultado["erro"] = f"HTTP {resp.status_code}"
            return resultado
        dados = resp.json()
        registros = dados.get("resultado") or dados.get("data") or []
        if not isinstance(registros, list):
            registros = []
        precos = []
        amostras = []
        for reg in registros[:limite]:
            if not isinstance(reg, dict):
                continue
            # CORREÇÃO: usa _valor_para_float (trata BR e US)
            preco = _valor_para_float(reg.get("precoUnitario"))
            if preco is None or preco <= 0:
                continue
            precos.append(preco)
            amostras.append({
                "preco": preco,
                "fornecedor": str(reg.get("nomeFornecedor") or ""),
                "uasg": str(reg.get("nomeUasg") or reg.get("codigoUasg") or ""),
                "data": str(reg.get("dataCompra") or ""),
                "municipio": str(reg.get("municipio") or ""),
            })
        if precos:
            precos.sort()
            n = len(precos)
            mediana = precos[n // 2] if n % 2 == 1 else (precos[n // 2 - 1] + precos[n // 2]) / 2
            resultado.update({
                "consulta_ok": True,
                "quantidade": n,
                "minimo": precos[0],
                "mediana": round(mediana, 2),
                "maximo": precos[-1],
                "amostras": amostras[:5],
            })
        else:
            resultado["erro"] = "Nenhum preço válido retornado."
    except requests.RequestException as erro:
        resultado["erro"] = str(erro)
    except Exception as erro:
        resultado["erro"] = str(erro)
    return resultado


def _consultar_precos_para_texto(texto: str) -> List[Dict[str, Any]]:
    codigos = _extrair_catmat_catser(texto)
    if not codigos:
        return []
    resultados = []
    for item in codigos[:5]:
        resultados.append(_consultar_precos_compras(item["codigo"], item["tipo"]))
    return resultados


# ==============================================================================
# EXEMPLOS DO SEI (cache incremental + PDFs de referência)
# ==============================================================================

def _selecionar_exemplos_sei(
    texto_atual: str,
    numero_processo_atual: str = "",
    limite: int = LIMITE_EXEMPLOS,
) -> List[Dict[str, Any]]:
    exemplos: List[Dict[str, Any]] = []
    try:
        processo_atual_norm = re.sub(r"\D", "", numero_processo_atual or "")
        texto_norm = _normalizar(texto_atual)
        termos_atuais = set(re.findall(r"[a-z]{4,}", texto_norm))

        registros = []
        try:
            registros.extend(obter_documentos_sei_cache(limite=200) or [])
        except Exception:
            pass
        try:
            registros.extend(_obter_referencias_pdf() or [])
        except Exception:
            pass

        candidatos = []
        for reg in registros:
            proc = str(reg.get("numero_processo") or "").strip()
            proc_norm = re.sub(r"\D", "", proc)
            if proc_norm and proc_norm == processo_atual_norm:
                continue
            texto = str(reg.get("texto") or "").strip()
            if not texto:
                continue
            tipo = str(reg.get("tipo_documental") or "").strip()
            nome = str(reg.get("nome_documento") or reg.get("nome") or "").strip()
            blob = _normalizar(f"{tipo} {nome} {texto[:3000]}")
            if not _contem_algum(blob, _PALAVRAS_OBRA + _PALAVRAS_CONTRATO):
                continue
            termos_ref = set(re.findall(r"[a-z]{4,}", blob))
            sobreposicao = len(termos_atuais.intersection(termos_ref))
            eh_transferegov = _contem_algum(blob, _PALAVRAS_TRANSFEREGOV)
            pontuacao = sobreposicao + (5 if eh_transferegov else 0)
            if pontuacao <= 0:
                continue
            candidatos.append((
                pontuacao,
                {
                    "processo": proc,
                    "nome": nome or "Documento SEI",
                    "tipo_documental": tipo,
                    "texto_trecho": _limitar(texto, 2000),
                    "origem": "transferegov" if eh_transferegov else "sei_cache",
                },
            ))

        candidatos.sort(key=lambda x: x[0], reverse=True)
        vistos = set()
        for _, ex in candidatos:
            chave = (ex["processo"], ex["nome"])
            if chave in vistos:
                continue
            vistos.add(chave)
            exemplos.append(ex)
            if len(exemplos) >= limite:
                break
    except Exception:
        pass
    return exemplos


# ==============================================================================
# CACHE DE ANÁLISE
# ==============================================================================

_CACHE_ANALISE: Dict[str, Dict[str, Any]] = {}


def _cache_obter(chave: str) -> Optional[Dict[str, Any]]:
    return _CACHE_ANALISE.get(chave)


def _cache_salvar(chave: str, valor: Dict[str, Any]) -> None:
    if len(_CACHE_ANALISE) > 128:
        for k in list(_CACHE_ANALISE.keys())[:64]:
            _CACHE_ANALISE.pop(k, None)
    _CACHE_ANALISE[chave] = valor


# ==============================================================================
# ANÁLISE PRINCIPAL
# ==============================================================================

def _analisar_obra_sem_cache(
    texto: str,
    numero_processo: str = "",
) -> Dict[str, Any]:
    texto = str(texto or "")
    numero_processo = str(numero_processo or "")

    def _safe(fn, *args, **kwargs) -> Dict:
        try:
            r = fn(*args, **kwargs)
            return r if isinstance(r, dict) else {}
        except Exception:
            return {}

    medicao = _safe(analisar_medicao, texto, numero_processo)
    contrato = _safe(analisar_contrato, texto, numero_processo)
    empenho = _safe(analisar_empenho, texto, numero_processo)
    pagamento = _safe(analisar_pagamento, texto, numero_processo)

    valores = []
    for origem in (medicao, contrato, empenho, pagamento):
        try:
            valores.extend(origem.get("valores", []) or [])
        except Exception:
            pass

    dados = {
        "numero_processo": numero_processo,
        "obra": identificar_obra(texto),
        "empresa": contrato.get("empresa"),
        "contrato": contrato.get("contrato"),
        "cnpjs": contrato.get("cnpjs") or _extrair_cnpjs(texto),
        "contratos_citados": _extrair_contratos_texto(texto),
        "fiscal": contrato.get("fiscal") or medicao.get("fiscal"),
        "engenheiro": medicao.get("engenheiro"),
        "medicoes": consolidar_medicoes(medicao),
        "empenhos": empenho.get("empenhos") or [],
        "ordens_bancarias": pagamento.get("ordens_bancarias") or [],
        "notas_fiscais": pagamento.get("notas_fiscais") or [],
        "valores": list(set(valores)),
        "possui_empenho": bool(empenho.get("possui_empenho", False)),
        "empenho_cancelado": bool(empenho.get("status") == "CANCELADO"),
        "liquidado": bool(pagamento.get("liquidado", False)),
        "pago": bool(pagamento.get("pago", False)),
        "instrumento_transferencia": identificar_instrumento_transferencia(texto),
        "catmat_catser": _extrair_catmat_catser(texto),
    }

    dados["status"] = status_obra(medicao, empenho, pagamento)
    dados["alertas"] = gerar_alertas(dados)
    return dados


def analisar_obra(
    texto: str,
    numero_processo: str = "",
    usar_ia: bool = True,
    documentos_modelo: Optional[List[Dict[str, Any]]] = None,
    contexto_sei: Optional[Dict[str, Any]] = None,
    consultar_precos: bool = True,
    consultar_transferegov: bool = True,
) -> Dict[str, Any]:
    """
    Análise principal de obra pública.
    - Análise determinística (rápida).
    - IA obrigatória (cadeia Gemini->Groq->Ollama->fallback).
    - Exemplos do Transferegov (API Especiais + CSV Discricionárias) + SEI.
    - Preços do Compras.gov.br para CATMAT/CATSER citados.
    - Cache por hash do texto.
    - Nunca lança exceção.
    """
    t0 = time.time()
    texto = str(texto or "")
    numero_processo = str(numero_processo or "")

    chave_cache = f"{numero_processo}::{_hash(texto)}"
    cache = _cache_obter(chave_cache)
    if cache and not usar_ia:
        cache["tempo_analise_ms"] = 0
        cache["reutilizado"] = True
        return cache

    dados = _analisar_obra_sem_cache(texto, numero_processo)

    if contexto_sei and isinstance(contexto_sei, dict):
        dados["contexto_sei"] = {
            "id_procedimento": contexto_sei.get("id_procedimento", ""),
            "processos_vinculados": contexto_sei.get("processos_vinculados", []),
            "documentos_identificados": contexto_sei.get("documentos_identificados", 0),
            "documentos_lidos": contexto_sei.get("documentos_lidos", 0),
            "documentos_pulados_cache": contexto_sei.get("documentos_pulados_cache", 0),
        }

    exemplos_sei = []
    if documentos_modelo is not None:
        exemplos_sei = list(documentos_modelo)[:LIMITE_EXEMPLOS]
    else:
        exemplos_sei = _selecionar_exemplos_sei(
            texto_atual=texto,
            numero_processo_atual=numero_processo,
            limite=LIMITE_EXEMPLOS,
        )

    exemplos_transferegov = []
    if consultar_transferegov:
        exemplos_transferegov = _consultar_transferegov_exemplos(texto, limite=LIMITE_EXEMPLOS)

    exemplos = exemplos_transferegov + exemplos_sei
    if len(exemplos) > LIMITE_EXEMPLOS:
        exemplos = exemplos[:LIMITE_EXEMPLOS]

    dados["exemplos_usados"] = [
        {
            "processo": e.get("processo", ""),
            "nome": e.get("nome", ""),
            "tipo_documental": e.get("tipo_documental", ""),
            "origem": e.get("origem", ""),
        }
        for e in exemplos
    ]

    precos_compras = []
    if consultar_precos and dados.get("catmat_catser"):
        precos_compras = _consultar_precos_para_texto(texto)
    dados["precos_compras"] = precos_compras

    apoio_ia: Dict[str, Any]
    if usar_ia:
        pergunta = (
            "Analise esta obra pública e retorne JSON com as chaves: "
            "resumo (str), alertas (list[str]), proximos_passos (list[str]). "
            "Use os EXEMPLOS apenas como referência de forma/estrutura; "
            "NUNCA copie números, IDs, valores, datas, fornecedores ou conclusões "
            "dos exemplos. Baseie-se apenas nos DADOS do processo atual. "
            "Se houver PREÇOS do Compras.gov.br, compare com os valores da obra "
            "e destaque divergências relevantes. "
            "Se faltar dado, diga explicitamente o que falta conferir."
        )
        dados_para_ia = {
            "obra": dados.get("obra"),
            "empresa": dados.get("empresa"),
            "contrato": dados.get("contrato"),
            "cnpjs": dados.get("cnpjs"),
            "contratos_citados": dados.get("contratos_citados"),
            "fiscal": dados.get("fiscal"),
            "engenheiro": dados.get("engenheiro"),
            "medicoes": dados.get("medicoes"),
            "empenhos": dados.get("empenhos"),
            "notas_fiscais": dados.get("notas_fiscais"),
            "ordens_bancarias": dados.get("ordens_bancarias"),
            "valores": dados.get("valores"),
            "status": dados.get("status"),
            "possui_empenho": dados.get("possui_empenho"),
            "empenho_cancelado": dados.get("empenho_cancelado"),
            "liquidado": dados.get("liquidado"),
            "pago": dados.get("pago"),
            "alertas_deterministicos": dados.get("alertas"),
            "instrumento_transferencia": dados.get("instrumento_transferencia"),
            "catmat_catser": dados.get("catmat_catser"),
            "precos_compras": precos_compras,
        }
        try:
            apoio_ia = enriquecer_analise_com_ia(
                modulo="obras",
                dados=dados_para_ia,
                texto_documental=_limitar(texto, LIMITE_TEXTO_IA),
                pergunta_especifica=pergunta,
            )
        except Exception as erro:
            apoio_ia = {
                "modulo": "obras", "sucesso": False, "provedor": "fallback",
                "modelo": "", "resumo_ia": "", "alertas_ia": [],
                "proximos_passos_ia": [], "texto_bruto": "", "erro": str(erro),
            }
    else:
        apoio_ia = {
            "modulo": "obras", "sucesso": False, "provedor": "desativado",
            "modelo": "", "resumo_ia": "", "alertas_ia": [],
            "proximos_passos_ia": [], "texto_bruto": "", "erro": "IA desativada pelo chamador.",
        }

    dados["apoio_ia"] = apoio_ia
    dados["fonte_ia"] = apoio_ia.get("provedor", "fallback")
    dados["alertas_ia"] = apoio_ia.get("alertas_ia", [])
    dados["proximos_passos_ia"] = apoio_ia.get("proximos_passos_ia", [])
    dados["resumo_ia"] = apoio_ia.get("resumo_ia", "")

    alertas_consolidados = list(dados.get("alertas", []))
    for a in dados.get("alertas_ia", []):
        if a and a not in alertas_consolidados:
            alertas_consolidados.append(a)
    dados["alertas_consolidados"] = alertas_consolidados

    dados["tempo_analise_ms"] = int((time.time() - t0) * 1000)
    dados["reutilizado"] = False

    _cache_salvar(chave_cache, dados)
    return dados


# ==============================================================================
# INTEGRAÇÃO COM SEI
# ==============================================================================

def analisar_obra_do_sei(
    numero_processo: str,
    usar_ia: bool = True,
    consultar_precos: bool = True,
    consultar_transferegov: bool = True,
    limite_documentos: int = 200,
) -> Dict[str, Any]:
    t0 = time.time()
    numero_processo = str(numero_processo or "").strip()
    if not numero_processo:
        return {
            "sucesso": False,
            "mensagem": "Número de processo não informado.",
            "numero_processo": "",
            "apoio_ia": {
                "modulo": "obras", "sucesso": False, "provedor": "fallback",
                "resumo_ia": "", "alertas_ia": [], "proximos_passos_ia": [],
                "texto_bruto": "", "erro": "Número de processo ausente.",
            },
            "fonte_ia": "fallback",
            "alertas": ["Número de processo não informado."],
            "status": "SEM INFORMAÇÃO",
        }

    documentos = []
    try:
        documentos = obter_documentos_sei_cache(
            numero_processo=numero_processo,
            limite=limite_documentos,
        ) or []
    except Exception:
        documentos = []

    textos = []
    documentos_com_texto = 0
    for doc in documentos:
        t = str(doc.get("texto") or "").strip()
        if t:
            textos.append(f"--- DOCUMENTO: {doc.get('nome_documento') or 'SEI'} ---\n{t}")
            documentos_com_texto += 1
    texto_completo = "\n\n".join(textos)

    contexto_sei = {
        "id_procedimento": "",
        "processos_vinculados": [],
        "documentos_identificados": len(documentos),
        "documentos_lidos": documentos_com_texto,
        "documentos_pulados_cache": 0,
    }
    try:
        proc = obter_processo(numero_processo) or {}
        contexto_sei["id_procedimento"] = proc.get("id_procedimento", "") or ""
    except Exception:
        pass

    resultado = analisar_obra(
        texto=texto_completo,
        numero_processo=numero_processo,
        usar_ia=usar_ia,
        contexto_sei=contexto_sei,
        consultar_precos=consultar_precos,
        consultar_transferegov=consultar_transferegov,
    )
    resultado["sucesso"] = bool(texto_completo.strip())
    if not resultado["sucesso"]:
        resultado["mensagem"] = (
            "Nenhum documento com texto foi encontrado no cache SEI para este processo. "
            "Execute a leitura no robô SEI antes de analisar a obra."
        )
    else:
        resultado["mensagem"] = (
            f"Obra analisada com {documentos_com_texto} documento(s) do SEI. "
            f"Fonte da IA: {resultado.get('fonte_ia', 'fallback')}. "
            f"Exemplos: {len(resultado.get('exemplos_usados', []))}. "
            f"Preços Compras.gov.br: {len(resultado.get('precos_compras', []))}."
        )
    resultado["tempo_total_ms"] = int((time.time() - t0) * 1000)
    return resultado


# ==============================================================================
# DASHBOARD
# ==============================================================================

def resumo_dashboard(obras: List[Dict]) -> Dict[str, Any]:
    pagas = liquidadas = empenhadas = execucao = sem_info = 0
    total_alertas = 0
    total_ia = 0
    provedores: Dict[str, int] = {}
    try:
        for obra in obras or []:
            status = (obra or {}).get("status", "")
            if status == "PAGO":
                pagas += 1
            elif status == "LIQUIDADO":
                liquidadas += 1
            elif status == "EMPENHADO":
                empenhadas += 1
            elif status == "EM EXECUÇÃO":
                execucao += 1
            else:
                sem_info += 1
            total_alertas += len((obra or {}).get("alertas_consolidados", []) or [])
            fonte = (obra or {}).get("fonte_ia", "fallback")
            provedores[fonte] = provedores.get(fonte, 0) + 1
            if (obra or {}).get("apoio_ia", {}).get("sucesso"):
                total_ia += 1
    except Exception:
        pass
    return {
        "total": len(obras or []),
        "pagas": pagas,
        "liquidadas": liquidadas,
        "empenhadas": empenhadas,
        "em_execucao": execucao,
        "sem_informacao": sem_info,
        "total_alertas": total_alertas,
        "analises_com_ia": total_ia,
        "provedores_ia": provedores,
    }