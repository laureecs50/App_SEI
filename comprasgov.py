"""Consultas de preços praticados na API oficial Compras.gov.br."""

import time
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import requests


API_BASE_URL = "https://dadosabertos.compras.gov.br"
API_DOCUMENTATION_URL = f"{API_BASE_URL}/v3/api-docs"
TAMANHO_PAGINA = 500
LIMITE_PAGINAS = 5
USER_AGENT = "COADI-SPI-GAEB/1.0 (+https://github.com/COADI-SPI-GAEB)"
TIMEOUT = 30
TENTATIVAS_HTTP = 3
BACKOFF_BASE = 0.5  # segundos


# Rotas por tipo de item.
# Referência: documentação oficial em {API_BASE_URL}/v3/api-docs
#
# O endpoint 1_consultarMaterial exige o parâmetro `codigoItemCatalogo` (int)
# (não `codigo` como string). O endpoint 3_consultarServico também usa
# `codigoItemCatalogo`.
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


def _valor_para_decimal(valor: Any) -> Optional[Decimal]:
    """
    Converte 'R$ 1.234,56' ou '1,234.56' para Decimal. Retorna None se inválido.

    Trata:
      - formato BR: "R$ 1.234,56" / "1.234,56" / "1234,56"
      - formato US: "1,234.56" / "1234.56" / "1234"
    """
    if valor is None:
        return None
    s = str(valor or "").strip()
    if not s:
        return None
    s = s.replace("R$", "").strip()
    if not s:
        return None
    # Detecta separadores: BR (1.234,56) vs US (1,234.56)
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # BR: ponto é milhar, vírgula é decimal
            s = s.replace(".", "").replace(",", ".")
        else:
            # US: vírgula é milhar, ponto é decimal
            s = s.replace(",", "")
    elif "," in s:
        # Só vírgula: assume decimal BR
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _moeda_br(valor: Decimal) -> str:
    """Formata Decimal como 'R$ 1.234,56'."""
    formatado = f"{valor:,.2f}"
    return "R$ " + formatado.replace(",", "X").replace(".", ",").replace("X", ".")


def _requisitar_pagina(
    rota: str,
    parametros: Dict[str, Any],
    pagina: int,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Faz a requisição de uma página com retry e backoff exponencial.

    Retorna tupla (dados, erro):
      - Em sucesso: (dict_resposta, "")
      - Em falha:   (None, "mensagem do último erro")

    Trata:
      - 429, 500, 502, 503, 504 (rate limit / manutenção temporária) → retry
      - requests.Timeout → retry
      - requests.RequestException (rede) → retry
      - JSON inválido → retorna None sem retry (erro de contrato)
    """
    params = {**parametros, "pagina": pagina}
    ultimo_erro = ""
    for tentativa in range(TENTATIVAS_HTTP):
        try:
            resp = requests.get(
                f"{API_BASE_URL}{rota}",
                params=params,
                timeout=TIMEOUT,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
            )
            if resp.status_code in (429, 500, 502, 503, 504):
                ultimo_erro = f"HTTP {resp.status_code}"
                if tentativa < TENTATIVAS_HTTP - 1:
                    time.sleep(BACKOFF_BASE * (2 ** tentativa))
                    continue
                return None, ultimo_erro
            resp.raise_for_status()
            try:
                return resp.json(), ""
            except ValueError as erro:
                return None, f"JSON inválido: {erro}"
        except requests.Timeout:
            ultimo_erro = "timeout"
            if tentativa < TENTATIVAS_HTTP - 1:
                time.sleep(BACKOFF_BASE * (2 ** tentativa))
                continue
            return None, ultimo_erro
        except requests.RequestException as erro:
            ultimo_erro = str(erro)
            if tentativa < TENTATIVAS_HTTP - 1:
                time.sleep(BACKOFF_BASE * (2 ** tentativa))
                continue
            return None, ultimo_erro
    return None, ultimo_erro or "erro não informado"


def consultar_precos_comprasgov(
    tipo_item: str,
    codigo: str,
    data_inicio: str,
    data_fim: str,
    estado: Optional[str] = "RN",
) -> Dict[str, Any]:
    """
    Consulta preços por código CATMAT/CATSER e retorna registros e cobertura.

    Args:
        tipo_item: "material_codigo_item", "material_pdm" ou "servico"
        codigo: código numérico CATMAT/CATSER/PDM
        data_inicio: data inicial no formato AAAA-MM-DD
        data_fim: data final no formato AAAA-MM-DD
        estado: UF (default "RN"); string vazia para todas as UFs

    Returns:
        Dict com registros, metadados de paginação, URL de consulta e timestamp.
    """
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
        # Parâmetro obrigatório: codigoItemCatalogo (int)
        "codigoItemCatalogo": int(codigo_normalizado),
    }
    if estado_normalizado:
        parametros["estado"] = estado_normalizado

    registros: List[Dict[str, Any]] = []
    total_registros = 0
    total_paginas = 0
    pagina = 1

    while pagina <= LIMITE_PAGINAS:
        dados, erro = _requisitar_pagina(rota, parametros, pagina)
        if dados is None:
            raise RuntimeError(
                f"A API Compras.gov.br falhou na página {pagina}: {erro}"
            )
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
        except (TypeError, ValueError) as erro_conv:
            raise RuntimeError(
                "A API Compras.gov.br retornou metadados de paginação inválidos."
            ) from erro_conv
        if total_registros < 0 or total_paginas < 0:
            raise RuntimeError(
                "A API Compras.gov.br retornou metadados de paginação negativos."
            )
        if total_registros and not total_paginas:
            raise RuntimeError(
                "A API Compras.gov.br indicou registros, mas não informou páginas."
            )
        # Se já coletamos todas as páginas existentes, encerra
        if pagina >= total_paginas:
            break
        pagina += 1

    paginas_consultadas = min(pagina, total_paginas or pagina, LIMITE_PAGINAS)
    parametros_url = {**parametros, "pagina": 1}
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
        valor = _valor_para_decimal(registro.get("precoUnitario"))
        if valor is not None and valor > 0:
            unidade = (
                registro.get("siglaUnidadeFornecimento")
                or registro.get("siglaUnidadeMedida")
                or "unidade não informada"
            )
            valores_por_unidade.setdefault(str(unidade), []).append(valor)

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
            linhas.extend([
                f"Unidade de medida: {unidade}",
                f"Registros com preço unitário válido: {len(valores)}",
                f"Menor preço unitário observado: {_moeda_br(ordenados[0])}",
                f"Mediana dos preços unitários observados: {_moeda_br(mediana)}",
                f"Média aritmética dos preços unitários observados: {_moeda_br(media)}",
                f"Maior preço unitário observado: {_moeda_br(ordenados[-1])}",
            ])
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
        preco = _valor_para_decimal(registro.get("precoUnitario"))
        preco_texto = _moeda_br(preco) if preco is not None else "não informado"
        linhas.append(
            f"- {data_compra} | {orgao} | {local} | Compra {compra}, item {numero_item} "
            f"| {descricao} | {unidade} | preço unitário {preco_texto}"
        )

    linhas.extend([
        "",
        "NOTA METODOLÓGICA",
        "Os valores são registros de compras públicas retornados pela API para o código "
        "e filtros informados. Média e mediana são estatísticas descritivas, não preço "
        "estimado aprovado. Conferir especificação, unidade, quantidade, local de entrega, "
        "condições comerciais, atualidade e comparabilidade de cada registro; justificar "
        "eventual exclusão e completar a instrução conforme a norma aplicável. Este relatório "
        "não substitui a análise nem a aprovação da unidade competente.",
    ])
    return "\n".join(linhas)