# workflow_engine.py
# Motor de fluxo processual COADI-SPI-GAEB

from typing import Dict


TIPOS_FLUXO = {

    "COMPRA": [
        "UNIDADE DEMANDANTE",
        "GAEB",
        "SPI",
        "COADI",
        "ASSEJUR",
        "SEAD",
        "CPL",
        "CONTRATO",
        "EMPENHO",
    ],

    "ARP": [
        "UNIDADE DEMANDANTE",
        "GAEB",
        "SPI",
        "COADI",
        "PESQUISA DE PREÇOS",
        "ASSEJUR",
        "CPL",
        "HOMOLOGAÇÃO",
        "ARP",
    ],

    "OBRA": [
        "GAEB",
        "SPI",
        "COADI",
        "ENGENHARIA",
        "ORÇAMENTO",
        "ASSEJUR",
        "CPL",
        "SEAD",
        "CONTRATO",
        "EXECUÇÃO",
        "MEDIÇÕES",
        "PAGAMENTO",
    ],

    "CONTRATO": [
        "ASSEJUR",
        "CONTRATO",
        "EMPENHO",
        "EXECUÇÃO",
        "FISCALIZAÇÃO",
    ],

    "DISPENSA": [
        "UNIDADE DEMANDANTE",
        "GAEB",
        "SPI",
        "COADI",
        "ASSEJUR",
        "AUTORIZAÇÃO",
        "CONTRATAÇÃO",
    ],

    "INEXIGIBILIDADE": [
        "UNIDADE DEMANDANTE",
        "GAEB",
        "SPI",
        "COADI",
        "ASSEJUR",
        "AUTORIZAÇÃO",
        "CONTRATAÇÃO",
    ],
}


def determinar_fluxo(
    tipo_processo: str,
    texto: str = ""
) -> Dict:

    fluxo = TIPOS_FLUXO.get(
        tipo_processo.upper(),
        []
    )

    return {
        "tipo_processo": tipo_processo,
        "fluxo": fluxo,
        "quantidade_etapas": len(fluxo),
    }


def proxima_unidade(
    tipo_processo: str,
    unidade_atual: str
):

    fluxo = TIPOS_FLUXO.get(
        tipo_processo.upper(),
        []
    )

    if not fluxo:
        return None

    try:

        posicao = fluxo.index(
            unidade_atual.upper()
        )

        if posicao + 1 < len(fluxo):
            return fluxo[posicao + 1]

    except ValueError:
        pass

    return None


def retorna_coadi(
    tipo_processo: str
):

    tipo = tipo_processo.upper()

    return tipo in {
        "COMPRA",
        "ARP",
        "OBRA",
        "CONTRATO",
    }


def explicar_fluxo(
    tipo_processo: str
):

    fluxo = TIPOS_FLUXO.get(
        tipo_processo.upper(),
        []
    )

    etapas = []

    for idx, etapa in enumerate(fluxo, start=1):
        etapas.append(
            f"{idx}. {etapa}"
        )

    return "\n".join(etapas)