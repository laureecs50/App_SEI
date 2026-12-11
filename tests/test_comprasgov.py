import pytest

import comprasgov


class RespostaAPI:
    def __init__(self, dados):
        self.dados = dados

    def raise_for_status(self):
        return None

    def json(self):
        return self.dados


def test_consulta_material_pagina_por_pagina_com_filtros_oficiais(monkeypatch):
    chamadas = []
    respostas = [
        {
            "resultado": [
                {
                    "dataCompra": "2025-03-10",
                    "precoUnitario": 100.0,
                    "idCompra": "123",
                    "numeroItemCompra": 1,
                    "nomeOrgao": "Órgão público",
                }
            ],
            "totalRegistros": 2,
            "totalPaginas": 2,
        },
        {
            "resultado": [
                {
                    "dataCompra": "2025-04-10",
                    "precoUnitario": 200.0,
                    "idCompra": "456",
                    "numeroItemCompra": 2,
                }
            ],
            "totalRegistros": 2,
            "totalPaginas": 2,
        },
    ]

    def requisicao(url, params, timeout):
        chamadas.append((url, params, timeout))
        return RespostaAPI(respostas[params["pagina"] - 1])

    monkeypatch.setattr(comprasgov.requests, "get", requisicao)

    resultado = comprasgov.consultar_precos_comprasgov(
        "material_codigo_item",
        "12345",
        "2025-01-01",
        "2025-12-31",
        "RN",
    )

    assert len(chamadas) == 2
    assert chamadas[0][1]["tipo"] == "codigoItemCatalogo"
    assert chamadas[0][1]["codigo"] == "12345"
    assert chamadas[0][1]["estado"] == "RN"
    assert chamadas[0][1]["dataCompraInicio"] == "2025-01-01"
    assert chamadas[1][1]["pagina"] == 2
    assert resultado["total_registros"] == 2
    assert resultado["paginas_consultadas"] == 2
    assert resultado["parcial"] is False


@pytest.mark.parametrize(
    ("tipo_item", "codigo", "rota_esperada", "parametro_esperado"),
    [
        (
            "material_pdm",
            "12345",
            "/modulo-pesquisa-preco/1_consultarMaterial",
            ("tipo", "codigoPdm"),
        ),
        (
            "servico",
            "67890",
            "/modulo-pesquisa-preco/3_consultarServico",
            ("codigoItemCatalogo", 67890),
        ),
    ],
)
def test_consulta_mapeia_material_pdm_e_servico(
    monkeypatch,
    tipo_item,
    codigo,
    rota_esperada,
    parametro_esperado,
):
    chamadas = []

    def requisicao(url, params, timeout):
        chamadas.append((url, params))
        return RespostaAPI(
            {
                "resultado": [],
                "totalRegistros": 0,
                "totalPaginas": 0,
            }
        )

    monkeypatch.setattr(comprasgov.requests, "get", requisicao)

    comprasgov.consultar_precos_comprasgov(
        tipo_item,
        codigo,
        "2025-01-01",
        "2025-12-31",
    )

    assert chamadas[0][0].endswith(rota_esperada)
    assert chamadas[0][1][parametro_esperado[0]] == parametro_esperado[1]


def test_relatorio_identifica_fonte_e_calcula_mediana_descritiva():
    relatorio = comprasgov.montar_relatorio_precos_comprasgov(
        {
            "tipo_item": "servico",
            "codigo": "789",
            "data_inicio": "2025-01-01",
            "data_fim": "2025-12-31",
            "estado": "RN",
            "consultado_em": "2025-12-31T12:00:00-03:00",
            "url_consulta": "https://dadosabertos.compras.gov.br/consulta",
            "total_registros": 2,
            "paginas_consultadas": 1,
            "total_paginas": 1,
            "parcial": False,
            "registros": [
                {"precoUnitario": 100, "idCompra": "1", "numeroItemCompra": 1},
                {"precoUnitario": 200, "idCompra": "2", "numeroItemCompra": 2},
            ],
        }
    )

    assert "API Compras.gov.br" in relatorio
    assert "Mediana dos preços unitários observados: R$ 150,00" in relatorio
    assert "não preço estimado aprovado" in relatorio


@pytest.mark.parametrize(
    ("tipo_item", "codigo", "data_inicio", "data_fim"),
    [
        ("desconhecido", "123", "2025-01-01", "2025-12-31"),
        ("servico", "abc", "2025-01-01", "2025-12-31"),
        ("servico", "123", "2025-12-31", "2025-01-01"),
        ("servico", "123", "invalida", "2025-12-31"),
    ],
)
def test_consulta_rejeita_filtros_invalidos(
    tipo_item,
    codigo,
    data_inicio,
    data_fim,
):
    with pytest.raises(ValueError):
        comprasgov.consultar_precos_comprasgov(
            tipo_item,
            codigo,
            data_inicio,
            data_fim,
        )
