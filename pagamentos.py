# pagamentos.py
# Controle de pagamentos, liquidações e ordens bancárias
# COADI / SPI / GAEB

import re
from typing import Dict, List


REGEX_EMPENHO = re.compile(r"\b\d{4}NE\d+\b", re.IGNORECASE)
REGEX_NOTA_FISCAL = re.compile(
    r"(?:nota\s*fiscal|nf)[\sº°n:.-]*(\d+)", re.IGNORECASE
)
REGEX_OB = re.compile(
    r"(?:OB|Ordem Bancária|Ordem Bancaria)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)
REGEX_VALOR = re.compile(r"R\$\s*[\d\.\,]+", re.IGNORECASE)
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


def localizar_empenhos(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_EMPENHO.findall(texto)))


def localizar_notas_fiscais(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_NOTA_FISCAL.findall(texto)))


def localizar_ordens_bancarias(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_OB.findall(texto)))


def localizar_valores(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_VALOR.findall(texto)))


def localizar_datas(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_DATA.findall(texto)))


def liquidacao_identificada(texto: str) -> bool:
    if not texto:
        return False
    return bool(REGEX_LIQUIDACAO.search(texto))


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


def gerar_alertas(dados: Dict) -> List[str]:
    alertas = []
    if not dados["empenhos"]:
        alertas.append("Empenho não localizado.")
    if not dados["notas_fiscais"]:
        alertas.append("Nota fiscal não localizada.")
    if dados["notas_fiscais"] and not dados["liquidado"]:
        alertas.append("NF localizada sem liquidação.")
    if dados["liquidado"] and not dados["pago"]:
        alertas.append("Liquidação sem pagamento.")
    return alertas


def consolidar_pagamentos(texto: str) -> List[Dict]:
    resultado = []
    for empenho in localizar_empenhos(texto):
        resultado.append({
            "empenho": empenho,
            "notas_fiscais": localizar_notas_fiscais(texto),
            "ordens_bancarias": localizar_ordens_bancarias(texto),
            "valores": localizar_valores(texto),   # BUG CORRIGIDO
            "datas": localizar_datas(texto),       # BUG CORRIGIDO
            "liquidado": liquidacao_identificada(texto),
            "pago": pagamento_identificado(texto),
            "status": status_pagamento(texto),
        })
    return resultado


def analisar_pagamento(texto: str, numero_processo: str = ""):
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