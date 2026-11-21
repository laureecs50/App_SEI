import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))

from medicoes import (
    identificar_medicao,
    identificar_todas_medicoes,
    localizar_empenhos,
    localizar_notas_fiscais,
    localizar_valores,
    pagamento_identificado,
    localizar_engenheiro,
    localizar_fiscal,
    analisar_medicao,
)


TEXTO_BASE = """
3ª Medição referente à reforma do Hospital Regional.

Empresa:
ABC Engenharia LTDA

Engenheiro Responsável:
João Silva CREA 12345

Fiscal da Obra:
Maria Oliveira

Empenho:
2026NE000123

Nota Fiscal:
44521

Valor:
R$ 125.000,00

Pagamento efetuado.
"""


# =====================================================
# MEDIÇÕES
# =====================================================

def test_identificar_medicao():

    assert identificar_medicao(
        TEXTO_BASE
    ) == 3


def test_identificar_todas_medicoes():

    texto = """
    1ª Medição
    2ª Medição
    5ª Medição
    """

    assert identificar_todas_medicoes(
        texto
    ) == [1, 2, 5]


# =====================================================
# EMPENHOS
# =====================================================

def test_localizar_empenhos():

    resultado = localizar_empenhos(
        TEXTO_BASE
    )

    assert resultado == [
        "2026NE000123"
    ]


# =====================================================
# NF
# =====================================================

def test_localizar_nf():

    resultado = localizar_notas_fiscais(
        TEXTO_BASE
    )

    assert resultado == [
        "44521"
    ]


# =====================================================
# VALOR
# =====================================================

def test_localizar_valores():

    valores = localizar_valores(
        TEXTO_BASE
    )

    assert "R$ 125.000,00" in valores


# =====================================================
# PAGAMENTO
# =====================================================

def test_pagamento_identificado():

    assert pagamento_identificado(
        TEXTO_BASE
    ) is True


def test_sem_pagamento():

    texto = """
    1ª Medição
    NF 123
    """

    assert pagamento_identificado(
        texto
    ) is False


# =====================================================
# ENGENHEIRO
# =====================================================

def localizar_engenheiro(
    texto: str
):

    linhas = texto.splitlines()

    for i, linha in enumerate(linhas):

        l = linha.lower()

        if (
            "engenheiro" in l
            or "eng." in l
        ):

            # tenta próxima linha
            if i + 1 < len(linhas):

                proxima = linhas[i + 1].strip()

                if proxima:
                    return proxima

            return linha.strip()

        if "crea" in l:
            return linha.strip()

    return None

# =====================================================
# FISCAL
# =====================================================

def test_localizar_fiscal():

    resultado = localizar_fiscal(
        TEXTO_BASE
    )

    assert resultado is not None

    assert "Fiscal" in resultado


# =====================================================
# RESUMO
# =====================================================

def test_analisar_medicao():

    dados = analisar_medicao(
        TEXTO_BASE,
        "12345.000001/2026-01"
    )

    assert dados["numero_medicao"] == 3

    assert dados["possui_empenho"] is True

    assert dados["possui_nf"] is True

    assert dados["pagamento_identificado"] is True


def test_status_pago():

    dados = analisar_medicao(
        TEXTO_BASE
    )

    assert dados["status"] == "PAGA"


# =====================================================
# ALERTAS
# =====================================================

def test_alertas_sem_documentos():

    texto = """
    1ª Medição
    """

    dados = analisar_medicao(
        texto
    )

    assert len(
        dados["alertas"]
    ) > 0