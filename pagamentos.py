# pagamentos.py
# Controle de pagamentos, liquidações e ordens bancárias
# COADI / SPI / GAEB

import re
from typing import Dict, List, Optional

from utils import (
    extrair_empenhos,
    extrair_notas_fiscais,
    extrair_ordens_bancarias,
    extrair_valores,
    parse_valor_monetario,
)


# =====================================================
# REGEX (mantidos para compatibilidade; usados quando não há delegação)
# =====================================================

REGEX_EMPENHO = re.compile(r"\b\d{4}\s?NE\s?\d+\b", re.IGNORECASE)
REGEX_NOTA_FISCAL = re.compile(
    r"(?:nota\s*fiscal(?:\s*eletr[ôo]nica)?|danfe|nf-?e?|nf)[\sº°n:.-]*(\d{1,9})",
    re.IGNORECASE,
)
REGEX_OB = re.compile(
    r"(?:OB|Ordem Bancária|Ordem Bancaria)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)
REGEX_VALOR = re.compile(r"R\$\s*[\d\.]+(?:,\d{2})?", re.IGNORECASE)
REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
REGEX_LIQUIDACAO = re.compile(r"liquida[cç][aã]o", re.IGNORECASE)

# Sinais REAIS de pagamento (evita falso positivo de "pagamento pendente")
_SINAIS_PAGAMENTO = [
    "pagamento efetuado",
    "pagamento realizado",
    "valor pago",
    "crédito efetuado",
    "credito efetuado",
    "comprovante de pagamento",
    "ordem bancária paga",
    "ordem bancaria paga",
]

# CORREÇÃO: negações de liquidação (evita falso positivo em "aguardando liquidação")
_NEGACOES_LIQUIDACAO = (
    "aguardando liquidação",
    "aguardando liquidacao",
    "pendente de liquidação",
    "pendente de liquidacao",
    "não houve liquidação",
    "nao houve liquidacao",
    "sem liquidação",
    "sem liquidacao",
)

# Sinais POSITIVOS de liquidação (usados quando há negação no texto)
_SINAIS_LIQUIDACAO_POSITIVA = (
    "liquidado",
    "liquidação efetuada",
    "liquidacao efetuada",
    "liquidação realizada",
    "liquidacao realizada",
    "liquidação concluída",
    "liquidacao concluida",
)


# =====================================================
# EXTRAÇÃO (delegada a utils)
# =====================================================

def localizar_empenhos(texto: str) -> List[str]:
    """CORREÇÃO: delega a utils.extrair_empenhos (aceita espaços: '2024 NE 000123')."""
    if not texto:
        return []
    return extrair_empenhos(texto)


def localizar_notas_fiscais(texto: str) -> List[str]:
    """CORREÇÃO: delega a utils.extrair_notas_fiscais (reconhece 'NF-e')."""
    if not texto:
        return []
    return extrair_notas_fiscais(texto)


def localizar_ordens_bancarias(texto: str) -> List[str]:
    """CORREÇÃO: delega a utils.extrair_ordens_bancarias (strip de pontuação)."""
    if not texto:
        return []
    return extrair_ordens_bancarias(texto)


def localizar_valores(texto: str) -> List[str]:
    """CORREÇÃO: ordena numericamente (não lexicograficamente)."""
    if not texto:
        return []
    valores = extrair_valores(texto)
    return sorted(valores, key=lambda v: parse_valor_monetario(v))


def localizar_datas(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_DATA.findall(texto)))


# =====================================================
# LIQUIDAÇÃO E PAGAMENTO
# =====================================================

def liquidacao_identificada(texto: str) -> bool:
    """
    CORREÇÃO: evita falso positivo em 'aguardando liquidação', 'pendente
    de liquidação', 'sem liquidação', etc.

    Estratégia:
      1. Se não há a palavra 'liquidação' → False.
      2. Se há negação ('aguardando liquidação', etc.), só retorna True se
         houver sinal POSITIVO ('liquidado', 'liquidação efetuada', etc.).
      3. Caso contrário → True.
    """
    if not texto:
        return False
    t = texto.lower()
    if not REGEX_LIQUIDACAO.search(t):
        return False
    if any(neg in t for neg in _NEGACOES_LIQUIDACAO):
        return any(pos in t for pos in _SINAIS_LIQUIDACAO_POSITIVA)
    return True


def pagamento_identificado(texto: str) -> bool:
    if not texto:
        return False
    t = texto.lower()
    return any(s in t for s in _SINAIS_PAGAMENTO)


def status_pagamento(texto: str) -> str:
    possui_empenho = bool(localizar_empenhos(texto))
    possui_nf = bool(localizar_notas_fiscais(texto))
    liquidado = liquidacao_identificada(texto)
    pago = pagamento_identificado(texto)

    if pago:
        return "PAGO"
    if liquidado:
        return "LIQUIDADO"
    if possui_nf:
        return "NF LOCALIZADA"
    if possui_empenho:
        return "EMPENHADO"
    return "SEM INFORMAÇÃO"


# =====================================================
# ALERTAS
# =====================================================

def gerar_alertas(dados: Dict) -> List[str]:
    """
    CORREÇÃO: usa .get() (antes usava dados["empenhos"] direto, quebrava
    com KeyError se o dict não tivesse todas as chaves).
    """
    alertas = []
    if not dados.get("empenhos"):
        alertas.append("Empenho não localizado.")
    if not dados.get("notas_fiscais"):
        alertas.append("Nota fiscal não localizada.")
    if dados.get("notas_fiscais") and not dados.get("liquidado"):
        alertas.append("NF localizada sem liquidação.")
    if dados.get("liquidado") and not dados.get("pago"):
        alertas.append("Liquidação sem pagamento.")
    return alertas


# =====================================================
# CONSOLIDAÇÃO
# =====================================================

def consolidar_pagamentos(texto: str) -> List[Dict]:
    """
    CORREÇÃO: usa listas extraídas uma vez só (antes chamava localizar_*
    para cada empenho, gerando trabalho repetido).
    """
    empenhos = localizar_empenhos(texto)
    notas = localizar_notas_fiscais(texto)
    obs = localizar_ordens_bancarias(texto)
    valores = localizar_valores(texto)
    datas = localizar_datas(texto)
    liquidado = liquidacao_identificada(texto)
    pago = pagamento_identificado(texto)
    status = status_pagamento(texto)

    resultado = []
    for empenho in empenhos:
        resultado.append({
            "empenho": empenho,
            "notas_fiscais": notas,
            "ordens_bancarias": obs,
            "valores": valores,
            "datas": datas,
            "liquidado": liquidado,
            "pago": pago,
            "status": status,
        })
    return resultado


def analisar_pagamento(texto: str, numero_processo: str = "") -> Dict:
    dados = {
        "numero_processo": numero_processo,
        "empenhos": localizar_empenhos(texto),
        "notas_fiscais": localizar_notas_fiscais(texto),
        "ordens_bancarias": localizar_ordens_bancarias(texto),
        "valores": localizar_valores(texto),
        "datas": localizar_datas(texto),
        "liquidado": liquidacao_identificada(texto),
        "pago": pagamento_identificado(texto),
        "status": status_pagamento(texto),
    }
    dados["alertas"] = gerar_alertas(dados)
    return dados


# =====================================================
# DASHBOARD
# =====================================================

def resumo_dashboard(pagamentos: List[Dict]) -> Dict:
    pagos = liquidados = empenhados = sem_info = 0
    for item in pagamentos:
        status = item.get("status", "")
        if status == "PAGO":
            pagos += 1
        elif status == "LIQUIDADO":
            liquidados += 1
        elif status == "EMPENHADO":
            empenhados += 1
        else:
            sem_info += 1
    return {
        "total": len(pagamentos),
        "pagos": pagos,
        "liquidados": liquidados,
        "empenhados": empenhados,
        "sem_informacao": sem_info,
    }