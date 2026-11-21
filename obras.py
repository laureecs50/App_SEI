# obras.py
# Consolidação de Obras Públicas
# COADI / SPI / GAEB

from typing import Dict
from typing import List

from medicoes import analisar_medicao
from contratos import analisar_contrato
from empenhos import analisar_empenho
from pagamentos import analisar_pagamento


# =====================================================
# IDENTIFICAÇÃO
# =====================================================

def identificar_obra(
    texto: str
):

    palavras = [

        "obra",

        "reforma",

        "ampliação",

        "ampliacao",

        "construção",

        "construcao",

        "engenharia",

        "hospital",

        "upa",

        "unidade de saúde",

        "unidade de saude",
    ]

    for linha in texto.splitlines():

        l = linha.lower()

        if any(
            palavra in l
            for palavra in palavras
        ):
            return linha.strip()

    return "OBRA NÃO IDENTIFICADA"


# =====================================================
# STATUS
# =====================================================

def status_obra(
    medicao: Dict,
    empenho: Dict,
    pagamento: Dict
):

    if pagamento.get("pago"):
        return "PAGO"

    if pagamento.get("liquidado"):
        return "LIQUIDADO"

    if empenho.get("possui_empenho"):
        return "EMPENHADO"

    if medicao.get("medicoes"):
        return "EM EXECUÇÃO"

    return "SEM INFORMAÇÃO"


# =====================================================
# ALERTAS
# =====================================================

def gerar_alertas(
    dados: Dict
):

    alertas = []

    if not dados["contrato"]:

        alertas.append(
            "Contrato não identificado."
        )

    if not dados["empresa"]:

        alertas.append(
            "Empresa não identificada."
        )

    if not dados["engenheiro"]:

        alertas.append(
            "Engenheiro não identificado."
        )

    if not dados["fiscal"]:

        alertas.append(
            "Fiscal não identificado."
        )

    if not dados["possui_empenho"]:

        alertas.append(
            "Nenhum empenho localizado."
        )

    if (
        dados["possui_empenho"]
        and not dados["pago"]
    ):
        alertas.append(
            "Empenho sem pagamento identificado."
        )

    return alertas


# =====================================================
# MEDIÇÕES
# =====================================================

def consolidar_medicoes(
    medicao: Dict
):

    resultado = []

    for numero in medicao.get(
        "medicoes",
        []
    ):

        resultado.append({

            "numero":
                numero,

            "empresa":
                medicao.get(
                    "empresa"
                ),

            "engenheiro":
                medicao.get(
                    "engenheiro"
                ),

            "fiscal":
                medicao.get(
                    "fiscal"
                ),

            "empenhos":
                medicao.get(
                    "empenhos"
                ),

            "notas_fiscais":
                medicao.get(
                    "notas_fiscais"
                ),

            "valores":
                medicao.get(
                    "valores"
                ),

            "status":
                medicao.get(
                    "status"
                )
        })

    return resultado


# =====================================================
# ANÁLISE PRINCIPAL
# =====================================================

def analisar_obra(
    texto: str,
    numero_processo: str = ""
):

    medicao = analisar_medicao(
        texto,
        numero_processo
    )

    contrato = analisar_contrato(
        texto,
        numero_processo
    )

    empenho = analisar_empenho(
        texto,
        numero_processo
    )

    pagamento = analisar_pagamento(
        texto,
        numero_processo
    )

    dados = {

        "numero_processo":
            numero_processo,

        "obra":
            identificar_obra(texto),

        "empresa":
            contrato.get(
                "empresa"
            ),

        "contrato":
            contrato.get(
                "contrato"
            ),

        "cnpjs":
            contrato.get(
                "cnpjs"
            ),

        "fiscal":
            contrato.get(
                "fiscal"
            )
            or medicao.get(
                "fiscal"
            ),

        "engenheiro":
            medicao.get(
                "engenheiro"
            ),

        "medicoes":
            consolidar_medicoes(
                medicao
            ),

        "empenhos":
            empenho.get(
                "empenhos"
            ),

        "ordens_bancarias":
            pagamento.get(
                "ordens_bancarias"
            ),

        "notas_fiscais":
            pagamento.get(
                "notas_fiscais"
            ),

        "valores":
            list(
                set(
                    medicao.get("valores", [])
                    + contrato.get("valores", [])
                    + empenho.get("valores", [])
                    + pagamento.get("valores", [])
                )
            ),

        "possui_empenho":
            empenho.get(
                "possui_empenho",
                False
            ),

        "liquidado":
            pagamento.get(
                "liquidado",
                False
            ),

        "pago":
            pagamento.get(
                "pago",
                False
            ),
    }

    dados["status"] = status_obra(
        medicao,
        empenho,
        pagamento
    )

    dados["alertas"] = gerar_alertas(
        dados
    )

    return dados


# =====================================================
# DASHBOARD
# =====================================================

def resumo_dashboard(
    obras: List[Dict]
):

    pagas = 0
    liquidadas = 0
    empenhadas = 0
    execucao = 0

    for obra in obras:

        status = obra.get(
            "status",
            ""
        )

        if status == "PAGO":
            pagas += 1

        elif status == "LIQUIDADO":
            liquidadas += 1

        elif status == "EMPENHADO":
            empenhadas += 1

        elif status == "EM EXECUÇÃO":
            execucao += 1

    return {

        "total":
            len(obras),

        "pagas":
            pagas,

        "liquidadas":
            liquidadas,

        "empenhadas":
            empenhadas,

        "em_execucao":
            execucao,
    }