# utils.py
# Funções utilitárias centrais do Projeto SEI

import re
from datetime import datetime
from typing import List, Optional


# =====================================================
# REGEX
# =====================================================

# SEI-RN usa NNNNN.NNNNNN/AAAA-DD (17 dígitos)
REGEX_PROCESSO = re.compile(
    r"\b\d{5}\.?\d{6}/?\d{4}-?\d{2}\b"
)

REGEX_CNPJ = re.compile(
    r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"
)

REGEX_EMAIL = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)

REGEX_TELEFONE = re.compile(
    r"(?:\+55\s?)?(?:\(?\d{2}\)?\s?)?(?:9?\d{4})[-\s]?\d{4}"
)

REGEX_VALOR = re.compile(r"R\$\s*[\d\.,]+")

REGEX_EMPENHO = re.compile(r"\b\d{4}NE\d+\b", re.IGNORECASE)

REGEX_NOTA_FISCAL = re.compile(
    r"(?:nota\s*fiscal|nf)[\sº°n:.-]*(\d+)",
    re.IGNORECASE,
)

REGEX_ORDEM_BANCARIA = re.compile(
    r"(?:OB|Ordem Bancária|Ordem Bancaria)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)

REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")

REGEX_ID_DOCUMENTO = re.compile(
    r"id_documento\s*[=:]?\s*(\d+)",
    re.IGNORECASE,
)


# =====================================================
# DATAS
# =====================================================

def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def formatar_data_br(data_iso: str) -> str:
    if not data_iso:
        return "-"
    try:
        return datetime.fromisoformat(data_iso).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return data_iso


# =====================================================
# PROCESSOS
# =====================================================

def normalizar_processo(numero: str) -> str:
    if not numero:
        return ""
    numeros = re.sub(r"\D", "", numero)
    if len(numeros) == 17:
        return f"{numeros[:5]}.{numeros[5:11]}/{numeros[11:15]}-{numeros[15:]}"
    return numero


def extrair_numero_processo(texto: str) -> Optional[str]:
    if not texto:
        return None
    m = REGEX_PROCESSO.search(texto)
    if not m:
        return None
    return normalizar_processo(m.group(0))


def extrair_todos_processos(texto: str) -> List[str]:
    if not texto:
        return []
    encontrados = []
    for item in REGEX_PROCESSO.findall(texto):
        proc = normalizar_processo(item)
        if proc not in encontrados:
            encontrados.append(proc)
    return encontrados


# =====================================================
# EXTRAÇÕES
# =====================================================

def extrair_cnpjs(texto: str) -> List[str]:
    return sorted(set(REGEX_CNPJ.findall(texto or "")))


def extrair_emails(texto: str) -> List[str]:
    return sorted(set(REGEX_EMAIL.findall(texto or "")))


def extrair_telefones(texto: str) -> List[str]:
    return sorted(set(REGEX_TELEFONE.findall(texto or "")))


def extrair_valores(texto: str) -> List[str]:
    return sorted(set(REGEX_VALOR.findall(texto or "")))


def extrair_empenhos(texto: str) -> List[str]:
    return sorted(set(REGEX_EMPENHO.findall(texto or "")))


def extrair_notas_fiscais(texto: str) -> List[str]:
    return sorted(set(REGEX_NOTA_FISCAL.findall(texto or "")))


def extrair_ordens_bancarias(texto: str) -> List[str]:
    return sorted(set(REGEX_ORDEM_BANCARIA.findall(texto or "")))


def extrair_datas(texto: str) -> List[str]:
    return sorted(set(REGEX_DATA.findall(texto or "")))


def extrair_ids_documento(texto: str) -> List[str]:
    return sorted(set(REGEX_ID_DOCUMENTO.findall(texto or "")))


# =====================================================
# CONTATO
# =====================================================

def extrair_dados_contato(texto: str):
    return {
        "emails": extrair_emails(texto),
        "telefones": extrair_telefones(texto),
        "cnpjs": extrair_cnpjs(texto),
    }


# =====================================================
# TIPO PROCESSO
# =====================================================

def identificar_tipo_processo(texto: str) -> str:
    t = (texto or "").lower()
    if "documento de formalização da demanda" in t:
        return "DFD"
    if "estudo técnico preliminar" in t:
        return "ETP"
    if "termo de referência" in t or "termo de referencia" in t:
        return "TR"
    if "ata de registro de preços" in t or "ata de registro de precos" in t:
        return "ARP"
    if "contrato" in t:
        return "CONTRATO"
    if "dispensa" in t:
        return "DISPENSA"
    if "inexigibilidade" in t:
        return "INEXIGIBILIDADE"
    if "obra" in t or "reforma" in t or "engenharia" in t:
        return "OBRA"
    if "medição" in t or "medicao" in t:
        return "MEDICAO"
    if "nota de empenho" in t:
        return "EMPENHO"
    return "GERAL"


# =====================================================
# CHECKLIST
# =====================================================

def gerar_checklist(tipo: str):
    mapas = {
        "DFD": ["Necessidade identificada", "Área demandante", "Justificativa"],
        "ETP": ["Problema definido", "Alternativas avaliadas", "Viabilidade"],
        "TR": ["Objeto", "Justificativa", "Critérios", "Fiscalização"],
        "ARP": ["Pesquisa de preços", "TR", "Licitação", "Ata"],
        "CONTRATO": ["Empenho", "Assinaturas", "Fiscal"],
        "OBRA": ["Projeto", "Memorial", "Cronograma", "Fiscal", "Medições"],
    }
    return mapas.get(tipo.upper(), [])