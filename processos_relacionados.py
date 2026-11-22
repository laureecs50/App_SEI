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
    if any(k in t for k in ["apenso", "apensamento", "anexo"]):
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
# CONSOLIDAÇÃO INTELIGENTE DE DADOS ENTRE PROCESSOS
# ---------------------------------------------------------

def consolidar_dados_com_relacionados(
    dados_processo: Dict[str, Any],
    texto_completo: str,
    processos_relacionados: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Consolida dados somente de processos relacionados explicitamente confirmados.
    Garante que contratos, empenhos, portarias e certidões já existentes no processo-mãe
    ou apenso NÃO sejam solicitados novamente por engano.
    """
    from banco import obter_processo, obter_detalhe_processo
    from utils import (
        extrair_contratos, extrair_empenhos, extrair_notas_fiscais,
        extrair_valores, extrair_cnpjs, extrair_ids_documento
    )

    num_principal = dados_processo.get("numero", "")
    relacionados = processos_relacionados if processos_relacionados is not None else []

    # Listas consolidadas
    contratos_consolidados = list(dados_processo.get("contratos") or [])
    empenhos_consolidados = list(dados_processo.get("empenhos") or [])
    nfs_consolidadas = list(dados_processo.get("notas_fiscais") or [])
    valores_consolidados = list(dados_processo.get("valores") or [])
    ids_consolidados = list(dados_processo.get("ids_documentos") or [])
    documentos_encontrados_nos_pais = []

    for rel_num in relacionados:
        # Busca se o processo relacionado já foi analisado ou gravado no banco
        p_banco = obter_processo(rel_num)
        if p_banco:
            # Recupera dados do processo relacionado
            t_rel = p_banco.get("texto") or ""
            c_rel = extrair_contratos(t_rel)
            e_rel = extrair_empenhos(t_rel)
            ids_rel = extrair_ids_documento(t_rel)

            for c in c_rel:
                if c not in contratos_consolidados:
                    contratos_consolidados.append(c)
                    documentos_encontrados_nos_pais.append(f"Contrato {c} (no Processo Relacionado {rel_num})")

            for e in e_rel:
                if e not in empenhos_consolidados:
                    empenhos_consolidados.append(e)
                    documentos_encontrados_nos_pais.append(f"Empenho {e} (no Processo Relacionado {rel_num})")

            for i in ids_rel:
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
