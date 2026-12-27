# processos_relacionados.py
# Descoberta, rastreamento e consolidação de processos relacionados no SEI-RN
# Evita redundâncias, pedidos duplicados e dados incompletos entre processos vinculados/apensos

import re
from typing import Dict, List, Set, Any, Optional
from utils import normalizar_processo, REGEX_PROCESSO


# ---------------------------------------------------------
# EXTRAÇÃO DE PROCESSOS RELACIONADOS
# ---------------------------------------------------------

def localizar_processos(texto: str) -> List[str]:
    """Localiza e normaliza todos os números de processo SEI no texto."""
    if not texto:
        return []
    encontrados = REGEX_PROCESSO.findall(texto)
    resultado = []
    for item in encontrados:
        proc = normalizar_processo(item)
        if proc and proc not in resultado:
            resultado.append(proc)
    return resultado


def localizar_relacionados(texto: str, processo_principal: str = "") -> List[str]:
    """Retorna lista de processos relacionados excluindo o processo principal."""
    todos = localizar_processos(texto)
    principal_norm = normalizar_processo(processo_principal)
    return [p for p in todos if p != principal_norm]


# ---------------------------------------------------------
# IDENTIFICAÇÃO DO TIPO DE RELAÇÃO ENTRE PROCESSOS
# ---------------------------------------------------------

def identificar_tipo_relacao(texto: str) -> str:
    """Identifica o vínculo material entre os processos."""
    t = (texto or "").lower()
    if any(k in t for k in ["apenso", "apensamento"]):
        return "APENSAMENTO"
    if any(k in t for k in ["medição", "medicao"]):
        return "MEDICAO"
    if "empenho" in t or "nota de empenho" in t:
        return "EMPENHO"
    if "nota fiscal" in t or "fatura" in t:
        return "PAGAMENTO"
    if "aditivo" in t or "prorrogação" in t:
        return "TERMO_ADITIVO"
    if "apostilamento" in t or "reajuste" in t:
        return "APOSTILAMENTO"
    if "contrato" in t or "licitação" in t or "edital" in t:
        return "PROCESSO_MAE_CONTRATO"
    return "RELACIONADO_GERAL"


# ---------------------------------------------------------
# PARSING DE CAMPOS CSV DO BANCO (respeitando vírgula decimal)
# ---------------------------------------------------------

def _split_csv_inteligente(valor: str) -> List[str]:
    """
    Quebra uma string CSV em itens, respeitando vírgulas decimais de valores
    monetários (ex.: "R$ 1.234,56" NÃO deve ser quebrado na vírgula).

    Regra: uma vírgula é separadora SOMENTE se o caractere seguinte NÃO for dígito,
    ou se o caractere anterior NÃO for dígito.
    Em outras palavras: "123,45" (dígito-vírgula-dígito) é mantido junto.

    Exemplos:
      "R$ 1.234,56, R$ 9,00"       → ["R$ 1.234,56", "R$ 9,00"]
      "R$ 1.234,56,R$ 9,00"        → ["R$ 1.234,56", "R$ 9,00"]
      "123/2024, 456/2024"         → ["123/2024", "456/2024"]
      "R$ 1.234,56"                → ["R$ 1.234,56"]
      "1.234,56, 9,00"             → ["1.234,56", "9,00"]
    """
    if not valor:
        return []
    partes: List[str] = []
    atual: List[str] = []
    i = 0
    n = len(valor)
    while i < n:
        ch = valor[i]
        if ch == ",":
            # Verifica se é vírgula decimal: dígito antes E dígito depois
            antes_digito = i > 0 and valor[i - 1].isdigit()
            depois_digito = i + 1 < n and valor[i + 1].isdigit()
            if antes_digito and depois_digito:
                atual.append(ch)  # vírgula decimal — mantém no item
            else:
                # vírgula separadora
                item = "".join(atual).strip()
                if item:
                    partes.append(item)
                atual = []
        else:
            atual.append(ch)
        i += 1
    item = "".join(atual).strip()
    if item:
        partes.append(item)
    return partes


def _como_lista(valor) -> List[str]:
    """
    Normaliza campo do banco (string CSV ou lista) para lista de strings.
    CORREÇÃO: usa _split_csv_inteligente para não quebrar valores monetários
    com vírgula decimal (ex.: "R$ 1.234,56").
    """
    if valor is None:
        return []
    if isinstance(valor, list):
        return [str(x).strip() for x in valor if str(x).strip()]
    if isinstance(valor, str):
        return _split_csv_inteligente(valor)
    return []


# ---------------------------------------------------------
# CONSOLIDAÇÃO INTELIGENTE DE DADOS ENTRE PROCESSOS
# ---------------------------------------------------------

def _extrair_campos_processo(processo: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Extrai campos relevantes do processo do banco.
    Prefere as colunas pré-extraídas (contratos, empenhos, notas_fiscais,
    valores, ids_documentos) e só cai no texto se estiverem vazias.
    """
    from utils import (
        extrair_contratos, extrair_empenhos, extrair_notas_fiscais,
        extrair_valores, extrair_ids_documento,
    )

    contratos = _como_lista(processo.get("contratos"))
    empenhos = _como_lista(processo.get("empenhos"))
    notas_fiscais = _como_lista(processo.get("notas_fiscais"))
    valores = _como_lista(processo.get("valores"))
    ids_documentos = _como_lista(processo.get("ids_documentos"))

    # Fallback: se todas as colunas estiverem vazias, extrai do texto
    if not (contratos or empenhos or notas_fiscais or valores or ids_documentos):
        t_rel = processo.get("texto") or ""
        if t_rel:
            contratos = extrair_contratos(t_rel)
            empenhos = extrair_empenhos(t_rel)
            notas_fiscais = extrair_notas_fiscais(t_rel)
            valores = extrair_valores(t_rel)
            ids_documentos = extrair_ids_documento(t_rel)

    return {
        "contratos": contratos,
        "empenhos": empenhos,
        "notas_fiscais": notas_fiscais,
        "valores": valores,
        "ids_documentos": ids_documentos,
    }


def consolidar_dados_com_relacionados(
    dados_processo: Dict[str, Any],
    texto_completo: str,
    processos_relacionados: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Consolida dados somente de processos relacionados explicitamente confirmados.
    Garante que contratos, empenhos, notas fiscais, valores e IDs já existentes
    no processo-mãe ou apenso NÃO sejam solicitados novamente por engano.
    """
    from banco import obter_processo

    num_principal = dados_processo.get("numero", "")
    relacionados = processos_relacionados if processos_relacionados is not None else []

    # Listas consolidadas (a partir do processo principal)
    contratos_consolidados = list(dados_processo.get("contratos") or [])
    empenhos_consolidados = list(dados_processo.get("empenhos") or [])
    nfs_consolidadas = list(dados_processo.get("notas_fiscais") or [])
    valores_consolidados = list(dados_processo.get("valores") or [])
    ids_consolidados = list(dados_processo.get("ids_documentos") or [])
    documentos_encontrados_nos_pais: List[str] = []

    for rel_num in relacionados:
        rel_norm = normalizar_processo(rel_num) if rel_num else ""
        if not rel_norm:
            continue

        # Tenta primeiro pelo número normalizado; se não achar, tenta o original
        p_banco = None
        try:
            p_banco = obter_processo(rel_norm)
            if not p_banco and rel_num != rel_norm:
                p_banco = obter_processo(rel_num)
        except Exception:
            p_banco = None

        if not p_banco:
            continue

        campos = _extrair_campos_processo(p_banco)

        for c in campos["contratos"]:
            if c not in contratos_consolidados:
                contratos_consolidados.append(c)
                documentos_encontrados_nos_pais.append(
                    f"Contrato {c} (no Processo Relacionado {rel_norm})"
                )

        for e in campos["empenhos"]:
            if e not in empenhos_consolidados:
                empenhos_consolidados.append(e)
                documentos_encontrados_nos_pais.append(
                    f"Empenho {e} (no Processo Relacionado {rel_norm})"
                )

        for n in campos["notas_fiscais"]:
            if n not in nfs_consolidadas:
                nfs_consolidadas.append(n)
                documentos_encontrados_nos_pais.append(
                    f"Nota Fiscal {n} (no Processo Relacionado {rel_norm})"
                )

        for v in campos["valores"]:
            if v not in valores_consolidados:
                valores_consolidados.append(v)
                documentos_encontrados_nos_pais.append(
                    f"Valor {v} (no Processo Relacionado {rel_norm})"
                )

        for i in campos["ids_documentos"]:
            if i not in ids_consolidados:
                ids_consolidados.append(i)

    dados_atualizados = dict(dados_processo)
    dados_atualizados["contratos"] = contratos_consolidados
    dados_atualizados["empenhos"] = empenhos_consolidados
    dados_atualizados["notas_fiscais"] = nfs_consolidadas
    dados_atualizados["valores"] = valores_consolidados
    dados_atualizados["ids_documentos"] = ids_consolidados
    dados_atualizados["processos_relacionados"] = relacionados
    dados_atualizados["documentos_em_processos_relacionados"] = documentos_encontrados_nos_pais

    return dados_atualizados