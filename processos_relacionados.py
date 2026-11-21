# processos_relacionados.py
# Descoberta e organização de processos relacionados

import re
from typing import Dict
from typing import List
from typing import Set


# ---------------------------------------------------------
# REGEX PROCESSO SEI
# ---------------------------------------------------------

REGEX_PROCESSO = re.compile(
    r"\b\d{5,8}\.?\d{6}/?\d{4}-?\d{2}\b"
)


# ---------------------------------------------------------
# NORMALIZAÇÃO
# ---------------------------------------------------------

def normalizar_numero_processo(
    processo: str
):

    if not processo:
        return ""

    numeros = re.sub(
        r"\D",
        "",
        processo
    )

    if len(numeros) == 20:

        return (
            f"{numeros[:8]}"
            f".{numeros[8:14]}"
            f"/{numeros[14:18]}"
            f"-{numeros[18:]}"
        )

    if len(numeros) == 17:

        return (
            f"{numeros[:5]}"
            f".{numeros[5:11]}"
            f"/{numeros[11:15]}"
            f"-{numeros[15:]}"
        )

    return processo


# ---------------------------------------------------------
# EXTRAIR PROCESSOS
# ---------------------------------------------------------

def localizar_processos(
    texto: str
) -> List[str]:

    if not texto:
        return []

    encontrados = REGEX_PROCESSO.findall(texto)

    resultado = []

    for item in encontrados:

        proc = normalizar_numero_processo(item)

        if proc not in resultado:
            resultado.append(proc)

    return resultado


# ---------------------------------------------------------
# PROCESSOS RELACIONADOS
# ---------------------------------------------------------

def localizar_relacionados(
    texto: str,
    processo_principal: str = ""
):

    processos = localizar_processos(texto)

    if processo_principal:

        principal = normalizar_numero_processo(
            processo_principal
        )

        processos = [
            p
            for p in processos
            if p != principal
        ]

    return processos


# ---------------------------------------------------------
# IDENTIFICAÇÃO DE TIPO
# ---------------------------------------------------------

def identificar_tipo_relacao(
    texto: str
):

    t = (texto or "").lower()

    if "medição" in t or "boletim de medição" in t:
        return "MEDICAO"

    if "nota de empenho" in t:
        return "EMPENHO"

    if "nota fiscal" in t:
        return "NOTA_FISCAL"

    if "pagamento" in t:
        return "PAGAMENTO"

    if "contrato" in t:
        return "CONTRATO"

    if "aditivo" in t:
        return "ADITIVO"

    if "apostilamento" in t:
        return "APOSTILAMENTO"

    if "ata de registro de preços" in t:
        return "ARP"

    if "termo de referência" in t:
        return "TR"

    if "etp" in t:
        return "ETP"

    if "documento de formalização da demanda" in t:
        return "DFD"

    return "GERAL"


# ---------------------------------------------------------
# CONSTRÓI GRAFO
# ---------------------------------------------------------

def construir_grafo_processos(
    registros: List[Dict]
):

    grafo = {}

    for item in registros:

        processo = item.get(
            "numero_processo",
            ""
        )

        relacionados = item.get(
            "processos_relacionados",
            []
        )

        if processo not in grafo:
            grafo[processo] = set()

        for r in relacionados:

            grafo[processo].add(r)

            if r not in grafo:
                grafo[r] = set()

            grafo[r].add(processo)

    return grafo


# ---------------------------------------------------------
# OBTÉM REDE COMPLETA
# ---------------------------------------------------------

def rede_relacionada(
    processo_inicial: str,
    grafo: Dict
):

    visitados: Set[str] = set()

    fila = [
        processo_inicial
    ]

    while fila:

        atual = fila.pop(0)

        if atual in visitados:
            continue

        visitados.add(atual)

        for vizinho in grafo.get(atual, []):

            if vizinho not in visitados:
                fila.append(vizinho)

    return sorted(
        list(visitados)
    )


# ---------------------------------------------------------
# RESUMO PROCESSUAL
# ---------------------------------------------------------

def criar_resumo_relacoes(
    processo_principal: str,
    processos_relacionados: List[str]
):

    return {

        "processo_principal":
            processo_principal,

        "quantidade_relacionados":
            len(processos_relacionados),

        "processos_relacionados":
            processos_relacionados

    }


# ---------------------------------------------------------
# CLASSIFICAÇÃO DE OBRA
# ---------------------------------------------------------

def parece_processo_obra(
    texto: str
):

    t = (texto or "").lower()

    palavras = [

        "obra",

        "reforma",

        "ampliação",

        "ampliacao",

        "construção",

        "construcao",

        "projeto básico",

        "projeto basico",

        "engenharia",

        "boletim de medição",

        "memorial descritivo",

        "cronograma físico",

        "cronograma fisico",

    ]

    return any(
        palavra in t
        for palavra in palavras
    )


# ---------------------------------------------------------
# CLASSIFICAÇÃO DE CONTRATO
# ---------------------------------------------------------

def parece_processo_contrato(
    texto: str
):

    t = (texto or "").lower()

    palavras = [

        "contrato",

        "aditivo",

        "apostilamento",

        "vigência",

        "vigencia",

        "execução contratual",

        "execucao contratual",

    ]

    return any(
        palavra in t
        for palavra in palavras
    )


# ---------------------------------------------------------
# PRINCIPAL
# ---------------------------------------------------------

def analisar_relacionamentos(
    texto: str,
    numero_processo: str
):

    relacionados = localizar_relacionados(
        texto,
        numero_processo
    )

    return {

        "processo_principal":
            numero_processo,

        "processos_relacionados":
            relacionados,

        "quantidade":
            len(relacionados),

        "tipo_relacao":
            identificar_tipo_relacao(texto),

        "e_obra":
            parece_processo_obra(texto),

        "e_contrato":
            parece_processo_contrato(texto)

    }