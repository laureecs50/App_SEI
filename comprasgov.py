"""Consultas de preços praticados na API oficial Compras.gov.br."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests


API_BASE_URL = "https://dadosabertos.compras.gov.br"
API_DOCUMENTATION_URL = f"{API_BASE_URL}/v3/api-docs"
TAMANHO_PAGINA = 500
LIMITE_PAGINAS = 5

_ROTAS_PRECOS = {
    "material_codigo_item": (
        "/modulo-pesquisa-preco/1_consultarMaterial",
        {"tipo": "codigoItemCatalogo"},
    ),
    "material_pdm": (
        "/modulo-pesquisa-preco/1_consultarMaterial",
        {"tipo": "codigoPdm"},
    ),
    "servico": (
        "/modulo-pesquisa-preco/3_consultarServico",
        {},
    ),
}


def consultar_precos_comprasgov(
    tipo_item: str,
    codigo: str,
    data_inicio: str,
    data_fim: str,
    estado: Optional[str] = "RN",
) -> Dict[str, Any]:
    """Consulta preços por código CATMAT/CATSER e retorna registros e cobertura."""
    if tipo_item not in _ROTAS_PRECOS:
        raise ValueError("Tipo de item inválido para consulta ao Compras.gov.br.")

    codigo_normalizado = str(codigo or "").strip()
    if not codigo_normalizado.isdigit():
        raise ValueError("Informe o código numérico CATMAT/CATSER ou PDM.")

    try:
        inicio = date.fromisoformat(str(data_inicio))
        fim = date.fromisoformat(str(data_fim))
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe as datas no formato AAAA-MM-DD.") from erro
    if inicio > fim:
        raise ValueError("A data inicial não pode ser posterior à data final.")

    estado_normalizado = str(estado or "").strip().upper()
    if estado_normalizado and (
        len(estado_normalizado) != 2 or not estado_normalizado.isalpha()
    ):
        raise ValueError("A UF deve conter exatamente duas letras.")

    rota, parametros_tipo = _ROTAS_PRECOS[tipo_item]
    parametros: Dict[str, Any] = {
        **parametros_tipo,
        "dataCompraInicio": inicio.isoformat(),
        "dataCompraFim": fim.isoformat(),
        "tamanhoPagina": TAMANHO_PAGINA,
    }
    if estado_normalizado:
        parametros["estado"] = estado_normalizado
    if tipo_item == "servico":
        parametros["codigoItemCatalogo"] = int(codigo_normalizado)
    else:
        parametros["codigo"] = codigo_normalizado

    registros: List[Dict[str, Any]] = []
    total_registros = 0
    total_paginas = 0
    pagina = 1
    while pagina <= max(1, min(total_paginas or 1, LIMITE_PAGINAS)):
        parametros_pagina = {**parametros, "pagina": pagina}
        resposta = requests.get(
            f"{API_BASE_URL}{rota}",
            params=parametros_pagina,
            timeout=30,
        )
        resposta.raise_for_status()
        dados = resposta.json()
        if not isinstance(dados, dict) or not isinstance(dados.get("resultado"), list):
            raise RuntimeError(
                "A API Compras.gov.br retornou uma resposta sem a lista de resultados esperada."
            )
        registros.extend(
            item for item in dados["resultado"] if isinstance(item, dict)
        )
        if "totalRegistros" not in dados or "totalPaginas" not in dados:
            raise RuntimeError(
                "A API Compras.gov.br não retornou os metadados necessários para "
                "confirmar a cobertura da pesquisa."
            )
        try:
            total_registros = int(dados["totalRegistros"])
            total_paginas = int(dados["totalPaginas"])
        except (TypeError, ValueError) as erro:
            raise RuntimeError(
                "A API Compras.gov.br retornou metadados de paginação inválidos."
            ) from erro
        if total_registros < 0 or total_paginas < 0:
            raise RuntimeError(
                "A API Compras.gov.br retornou metadados de paginação negativos."
            )
        if total_registros and not total_paginas:
            raise RuntimeError(
                "A API Compras.gov.br indicou registros, mas não informou páginas."
            )
        pagina += 1
        if pagina > total_paginas:
            break
        if pagina > LIMITE_PAGINAS:
            break

    parametros_url = {
        **parametros,
        "pagina": 1,
    }
    paginas_consultadas = min(pagina - 1, LIMITE_PAGINAS)
    return {
        "tipo_item": tipo_item,
        "codigo": codigo_normalizado,
        "data_inicio": inicio.isoformat(),
        "data_fim": fim.isoformat(),
        "estado": estado_normalizado or "Todas as UFs",
        "fonte": API_BASE_URL,
        "documentacao": API_DOCUMENTATION_URL,
        "url_consulta": f"{API_BASE_URL}{rota}?{urlencode(parametros_url)}",
        "consultado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "registros": registros,
        "total_registros": total_registros,
        "paginas_consultadas": paginas_consultadas,
        "total_paginas": total_paginas,
        "parcial": total_paginas > paginas_consultadas,
    }


def montar_relatorio_precos_comprasgov(consulta: Dict[str, Any]) -> str:
    """Produz texto de relatório descritivo, rastreável à consulta da API."""
    registros = consulta.get("registros") or []
    valores_por_unidade: Dict[str, List[Decimal]] = {}
    for registro in registros:
        try:
            valor = Decimal(str(registro.get("precoUnitario")))
        except (InvalidOperation, TypeError, ValueError):
            continue
        if valor.is_finite() and valor > 0:
            unidade = (
                registro.get("siglaUnidadeFornecimento")
                or registro.get("siglaUnidadeMedida")
                or "unidade não informada"
            )
            valores_por_unidade.setdefault(str(unidade), []).append(valor)

    def moeda(valor: Decimal) -> str:
        formatado = f"{valor:,.2f}"
        return "R$ " + formatado.replace(",", "X").replace(".", ",").replace("X", ".")

    identificacao_tipo = {
        "material_codigo_item": "Material — CATMAT (código do item)",
        "material_pdm": "Material — CATMAT (PDM)",
        "servico": "Serviço — CATSER",
    }.get(str(consulta.get("tipo_item")), "Item")
    linhas = [
        "RELATÓRIO DE PREÇOS PRATICADOS — COMPRAS.GOV.BR",
        "",
        f"Item consultado: {identificacao_tipo} {consulta.get('codigo', '')}",
        f"Período da consulta: {consulta.get('data_inicio', '')} a {consulta.get('data_fim', '')}",
        f"UF: {consulta.get('estado', 'Todas as UFs')}",
        f"Data/hora da consulta: {consulta.get('consultado_em', 'não registrada')}",
        f"Fonte: API Compras.gov.br — {consulta.get('url_consulta', '')}",
        f"Registros retornados nesta consulta: {len(registros)} de {consulta.get('total_registros', 0)}",
        (
            f"Páginas consultadas: {consulta.get('paginas_consultadas', 0)}"
            f" de {consulta.get('total_paginas', 0)}"
        ),
    ]
    if consulta.get("parcial"):
        linhas.append(
            f"COBERTURA PARCIAL: a consulta foi limitada a {LIMITE_PAGINAS} páginas "
            f"de {consulta.get('total_paginas')} disponíveis."
        )

    linhas.extend(["", "RESUMO DESCRITIVO"])
    if valores_por_unidade:
        for unidade, valores in sorted(valores_por_unidade.items()):
            ordenados = sorted(valores)
            meio = len(ordenados) // 2
            mediana = (
                ordenados[meio]
                if len(ordenados) % 2
                else (ordenados[meio - 1] + ordenados[meio]) / 2
            )
            media = sum(ordenados) / len(ordenados)
            linhas.extend(
                [
                    f"Unidade de medida: {unidade}",
                    f"Registros com preço unitário válido: {len(valores)}",
                    f"Menor preço unitário observado: {moeda(ordenados[0])}",
                    f"Mediana dos preços unitários observados: {moeda(mediana)}",
                    f"Média aritmética dos preços unitários observados: {moeda(media)}",
                    f"Maior preço unitário observado: {moeda(ordenados[-1])}",
                ]
            )
    else:
        linhas.append("Nenhum registro com preço unitário válido foi retornado.")

    linhas.extend(["", "REGISTROS PARA CONFERÊNCIA"])
    for registro in registros:
        data_compra = registro.get("dataCompra") or "data não informada"
        orgao = registro.get("nomeOrgao") or "órgão não informado"
        local = " / ".join(
            str(registro[campo])
            for campo in ("municipio", "estado")
            if registro.get(campo)
        ) or "local não informado"
        compra = registro.get("idCompra") or "identificador não informado"
        numero_item = registro.get("numeroItemCompra") or "não informado"
        descricao = registro.get("descricaoItem") or "descrição não informada"
        unidade = (
            registro.get("siglaUnidadeFornecimento")
            or registro.get("siglaUnidadeMedida")
            or "unidade não informada"
        )
        try:
            preco = Decimal(str(registro.get("precoUnitario")))
            preco_texto = moeda(preco) if preco.is_finite() else "não informado"
        except (InvalidOperation, TypeError, ValueError):
            preco_texto = "não informado"
        linhas.append(
            f"- {data_compra} | {orgao} | {local} | Compra {compra}, item {numero_item} "
            f"| {descricao} | {unidade} | preço unitário {preco_texto}"
        )

    linhas.extend(
        [
            "",
            "NOTA METODOLÓGICA",
            "Os valores são registros de compras públicas retornados pela API para o código "
            "e filtros informados. Média e mediana são estatísticas descritivas, não preço "
            "estimado aprovado. Conferir especificação, unidade, quantidade, local de entrega, "
            "condições comerciais, atualidade e comparabilidade de cada registro; justificar "
            "eventual exclusão e completar a instrução conforme a norma aplicável. Este relatório "
            "não substitui a análise nem a aprovação da unidade competente.",
        ]
    )
    return "\n".join(linhas)
