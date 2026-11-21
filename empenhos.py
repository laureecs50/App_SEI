# empenhos.py
# Gestão de Empenhos
# COADI / SPI / GAEB

import re
from typing import Dict, List


REGEX_EMPENHO = re.compile(r"\b\d{4}NE\d+\b", re.IGNORECASE)
REGEX_SUBEMPENHO = re.compile(r"\b\d{4}SE\d+\b", re.IGNORECASE)
REGEX_OB = re.compile(
    r"(?:OB|Ordem Bancária|Ordem Bancaria)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)
REGEX_VALOR = re.compile(r"R\$\s*[\d\.\,]+", re.IGNORECASE)
REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
REGEX_LIQUIDACAO = re.compile(r"liquida[cç][aã]o", re.IGNORECASE)

_SINAIS_PAGAMENTO = [
    "pagamento efetuado", "pagamento realizado", "valor pago",
    "crédito efetuado", "credito efetuado", "comprovante de pagamento",
]


def localizar_empenhos(texto: str) -> List[str]:
    return sorted(set(REGEX_EMPENHO.findall(texto or "")))


def localizar_subempenhos(texto: str) -> List[str]:
    return sorted(set(REGEX_SUBEMPENHO.findall(texto or "")))


def localizar_valores(texto: str) -> List[str]:
    return sorted(set(REGEX_VALOR.findall(texto or "")))


def localizar_datas(texto: str) -> List[str]:
    return sorted(set(REGEX_DATA.findall(texto or "")))


def localizar_ordens_bancarias(texto: str) -> List[str]:
    return sorted(set(REGEX_OB.findall(texto or "")))


def possui_liquidacao(texto: str) -> bool:
    return bool(REGEX_LIQUIDACAO.search(texto or ""))


def possui_pagamento(texto: str) -> bool:
    t = (texto or "").lower()
    return any(s in t for s in _SINAIS_PAGAMENTO)


def status_empenho(texto: str) -> str:
    if possui_pagamento(texto):
        return "PAGO"
    if possui_liquidacao(texto):
        return "LIQUIDADO"
    if localizar_empenhos(texto):
        return "EMPENHADO"
    return "SEM EMPENHO"


def gerar_alertas(dados: Dict) -> List[str]:
    alertas = []
    if not dados["empenhos"]:
        alertas.append("Nenhum empenho identificado.")
    if dados["empenhos"] and not dados["liquidado"]:
        alertas.append("Empenho sem liquidação.")
    if dados["liquidado"] and not dados["pago"]:
        alertas.append("Liquidação sem pagamento.")
    return alertas


def consolidar_empenhos(texto: str) -> List[Dict]:
    resultado = []
    for numero in localizar_empenhos(texto):
        resultado.append({
            "numero": numero,
            "valor": localizar_valores(texto),
            "datas": localizar_datas(texto),
            "liquidado": possui_liquidacao(texto),
            "pago": possui_pagamento(texto),
            "ordens_bancarias": localizar_ordens_bancarias(texto),
            "status": status_empenho(texto),
        })
    return resultado


def analisar_empenho(texto: str, numero_processo: str = ""):
    dados = {
        "numero_processo": numero_processo,
        "empenhos": localizar_empenhos(texto),
        "subempenhos": localizar_subempenhos(texto),
        "ordens_bancarias": localizar_ordens_bancarias(texto),
        "valores": localizar_valores(texto),
        "datas": localizar_datas(texto),
        "liquidado": possui_liquidacao(texto),
        "pago": possui_pagamento(texto),
        "status": status_empenho(texto),
    }
    dados["possui_empenho"] = bool(dados["empenhos"])
    dados["alertas"] = gerar_alertas(dados)
    return dados


def resumo_dashboard(elementos: List[Dict]) -> Dict:
    pagos = liquidados = empenhados = sem_empenho = 0
    for item in elementos:
        status = item.get("status", "")
        if status == "PAGO":
            pagos += 1
        elif status == "LIQUIDADO":
            liquidados += 1
        elif status == "EMPENHADO":
            empenhados += 1
        elif status == "SEM EMPENHO":
            sem_empenho += 1
    return {
        "total": len(elementos),
        "pagos": pagos,
        "liquidados": liquidados,
        "empenhados": empenhados,
        "sem_empenho": sem_empenho,
    }