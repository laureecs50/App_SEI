# medicoes.py
# Gestão de medições de obras
# COADI / SPI / GAEB

import re
from typing import Dict
from typing import List


# =====================================================
# REGEX
# =====================================================

REGEX_MEDICAO = re.compile(
    r"(\d+)\s*(?:ª|a)?\s*mediç[aã]o",
    re.IGNORECASE
)

REGEX_EMPENHO = re.compile(
    r"\b\d{4}NE\d+\b",
    re.IGNORECASE
)

REGEX_NOTA_FISCAL = re.compile(
    r"(?:nota\s*fiscal|nf)"
    r"[\sº°n:.-]*(\d+)",
    re.IGNORECASE
)

REGEX_VALOR = re.compile(
    r"R\$\s*[\d\.\,]+",
    re.IGNORECASE
)

REGEX_DATA = re.compile(
    r"\b\d{2}/\d{2}/\d{4}\b"
)


# =====================================================
# MEDIÇÕES
# =====================================================

def identificar_medicao(
    texto: str
):

    if not texto:
        return None

    m = REGEX_MEDICAO.search(texto)

    if not m:
        return None

    return int(
        m.group(1)
    )


def identificar_todas_medicoes(
    texto: str
):

    if not texto:
        return []

    resultado = []

    for m in REGEX_MEDICAO.finditer(texto):

        numero = int(
            m.group(1)
        )

        if numero not in resultado:
            resultado.append(numero)

    return sorted(resultado)


# =====================================================
# EMPENHOS
# =====================================================

def localizar_empenhos(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_EMPENHO.findall(texto)
        )
    )


# =====================================================
# NOTAS FISCAIS
# =====================================================

def localizar_notas_fiscais(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_NOTA_FISCAL.findall(texto)
        )
    )


# =====================================================
# VALORES
# =====================================================

def localizar_valores(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_VALOR.findall(texto)
        )
    )


# =====================================================
# DATAS
# =====================================================

def localizar_datas(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_DATA.findall(texto)
        )
    )


# =====================================================
# PAGAMENTO
# =====================================================

def pagamento_identificado(
    texto: str
):

    texto = (
        texto or ""
    ).lower()

    palavras = [

        "pagamento efetuado",

        "pagamento realizado",

        "ordem bancária",

        "ordem bancaria",

        "liquidação",

        "liquidacao",

        "comprovante de pagamento",

        "valor pago",
    ]

    return any(
        p in texto
        for p in palavras
    )


def pagamento_concluido(texto: str) -> bool:
    """True somente quando o texto registra quitação ou crédito efetivamente realizado."""
    t = (texto or "").lower()
    termos = (
        "pagamento efetuado",
        "pagamento realizado",
        "pagamento concluído",
        "pagamento concluido",
        "crédito efetivado",
        "credito efetivado",
        "comprovante de pagamento",
        "ordem bancária paga",
        "ordem bancaria paga",
    )
    return any(termo in t for termo in termos)


# =====================================================
# EMPENHO
# =====================================================

def empenho_identificado(
    texto: str
):

    return (
        len(
            localizar_empenhos(texto)
        ) > 0
    )


# =====================================================
# NF
# =====================================================

def nota_fiscal_identificada(
    texto: str
):

    return (
        len(
            localizar_notas_fiscais(texto)
        ) > 0
    )


# =====================================================
# FISCAL
# =====================================================

def localizar_fiscal(
    texto: str
):

    linhas = texto.splitlines()

    palavras = [

        "fiscal",

        "fiscal da obra",

        "fiscal do contrato",

        "fiscalização",

        "fiscalizacao",
    ]

    for linha in linhas:

        l = linha.lower()

        if any(
            p in l
            for p in palavras
        ):
            return linha.strip()

    return None


# =====================================================
# ENGENHEIRO
# =====================================================

def localizar_engenheiro(
    texto: str
):

    linhas = texto.splitlines()

    for linha in linhas:

        l = linha.lower()

        if (
            "engenheiro" in l
            or "eng." in l
            or "crea" in l
        ):
            return linha.strip()

    return None


# =====================================================
# EMPRESA
# =====================================================

def localizar_empresa(
    texto: str
):

    linhas = texto.splitlines()

    palavras = [

        "ltda",

        "s/a",

        "eireli",

        "engenharia",

        "construtora",

        "serviços",

        "servicos",
    ]

    for linha in linhas:

        l = linha.lower()

        if any(
            p in l
            for p in palavras
        ):
            return linha.strip()

    return None


# =====================================================
# STATUS
# =====================================================

def status_medicao(
    texto: str
):

    possui_empenho = (
        len(
            localizar_empenhos(texto)
        ) > 0
    )

    possui_nf = (
        len(
            localizar_notas_fiscais(texto)
        ) > 0
    )

    pago = pagamento_concluido(
        texto
    )

    if pago:
        return "PAGA"

    if (
        possui_empenho
        and possui_nf
    ):
        return "AGUARDANDO PAGAMENTO"

    if possui_empenho:
        return "AGUARDANDO NF"

    return "SEM EMPENHO"


# =====================================================
# MEDIÇÕES CONSOLIDADAS
# =====================================================

def consolidar_medicoes(
    texto: str
):

    medicoes = identificar_todas_medicoes(
        texto
    )

    resultado = []

    for numero in medicoes:

        resultado.append({

            "numero":
                numero,

            "empresa":
                localizar_empresa(texto),

            "fiscal":
                localizar_fiscal(texto),

            "engenheiro":
                localizar_engenheiro(texto),

            "empenhos":
                localizar_empenhos(texto),

            "notas_fiscais":
                localizar_notas_fiscais(texto),

            "valores":
                localizar_valores(texto),

            "datas":
                localizar_datas(texto),

            "status":
                status_medicao(texto),
        })

    return resultado


# =====================================================
# ALERTAS
# =====================================================

def gerar_alertas(
    dados: Dict
):

    alertas = []

    if not dados["possui_empenho"]:

        alertas.append(
            "Empenho não localizado."
        )

    if not dados["possui_nf"]:

        alertas.append(
            "Nota fiscal não localizada."
        )

    if not dados["pagamento_identificado"]:

        alertas.append(
            "Pagamento não identificado."
        )

    if not dados["engenheiro"]:

        alertas.append(
            "Engenheiro não identificado."
        )

    if not dados["fiscal"]:

        alertas.append(
            "Fiscal não identificado."
        )

    return alertas


# =====================================================
# RESUMO
# =====================================================

def analisar_medicao(
    texto: str,
    numero_processo: str = ""
):

    dados = {

        "numero_processo":
            numero_processo,

        "numero_medicao":
            identificar_medicao(texto),

        "medicoes":
            identificar_todas_medicoes(texto),

        "empresa":
            localizar_empresa(texto),

        "engenheiro":
            localizar_engenheiro(texto),

        "fiscal":
            localizar_fiscal(texto),

        "empenhos":
            localizar_empenhos(texto),

        "notas_fiscais":
            localizar_notas_fiscais(texto),

        "valores":
            localizar_valores(texto),

        "datas":
            localizar_datas(texto),

        "possui_empenho":
            empenho_identificado(texto),

        "possui_nf":
            nota_fiscal_identificada(texto),

        "pagamento_identificado":
            pagamento_identificado(texto),

        "pagamento_concluido":
            pagamento_concluido(texto),

        "status":
            status_medicao(texto)
    }

    dados["alertas"] = gerar_alertas(
        dados
    )

    return dados


# =====================================================
# DASHBOARD
# =====================================================

def resumo_dashboard(
    medicoes: List[Dict]
):

    pagas = 0
    aguardando_pagamento = 0
    aguardando_nf = 0
    sem_empenho = 0

    for m in medicoes:

        status = m.get(
            "status",
            ""
        )

        if status == "PAGA":
            pagas += 1

        elif status == "AGUARDANDO PAGAMENTO":
            aguardando_pagamento += 1

        elif status == "AGUARDANDO NF":
            aguardando_nf += 1

        elif status == "SEM EMPENHO":
            sem_empenho += 1

    return {

        "total":
            len(medicoes),

        "pagas":
            pagas,

        "aguardando_pagamento":
            aguardando_pagamento,

        "aguardando_nf":
            aguardando_nf,

        "sem_empenho":
            sem_empenho,
    }