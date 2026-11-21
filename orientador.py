# orientador.py
# Calcula próximo passo e destino de tramitação
# SOMENTE LEITURA — não executa nada no SEI
# COADI / SPI / GAEB

from typing import Dict, List, Optional

from workflow_engine import TIPOS_FLUXO, proxima_unidade as _prox_unidade
from processos_relacionados import identificar_tipo_relacao


# =====================================================
# MAPEAMENTO TIPO -> FLUXO
# =====================================================

# Alguns tipos do nosso analisador precisam ser mapeados
# para os fluxos do workflow_engine
_MAPA_TIPO_FLUXO = {
    "DFD": "COMPRA",
    "ETP": "COMPRA",
    "TR": "COMPRA",
    "ARP": "ARP",
    "CONTRATO": "CONTRATO",
    "DISPENSA": "DISPENSA",
    "INEXIGIBILIDADE": "INEXIGIBILIDADE",
    "OBRA": "OBRA",
    "MEDICAO": "OBRA",
    "EMPENHO": "CONTRATO",
    "GERAL": "COMPRA",
}


def _fluxo_para(tipo_processo: str) -> List[str]:
    tipo = (tipo_processo or "").upper()
    chave = _MAPA_TIPO_FLUXO.get(tipo, "COMPRA")
    return TIPOS_FLUXO.get(chave, [])


# =====================================================
# PRÓXIMO PASSO (texto orientativo)
# =====================================================

def calcular_proximo_passo(detalhe: Dict) -> Dict:
    """
    Retorna:
      {
        "passo": "texto do próximo passo",
        "destino": "UNIDADE DESTINO",
        "tipo_documento": "TR | DFD | OFICIO | DESPACHO | ...",
        "urgencia": "ALTA | MEDIA | BAIXA",
        "acoes": ["acao1", "acao2", ...],
      }
    """
    proc = detalhe.get("processo") or {}
    analise = detalhe.get("analise") or {}
    tramitacoes = detalhe.get("tramitacoes") or []

    tipo = proc.get("tipo_processo") or analise.get("tipo_processo") or "GERAL"
    urgencia = (proc.get("urgencia") or analise.get("urgencia") or "").upper()

    # ---------- destino ----------
    destino = _calcular_destino(tipo, tramitacoes, analise)

    # ---------- documento que precisa produzir ----------
    tipo_doc = _calcular_tipo_documento(tipo, analise)

    # ---------- próximo passo textual ----------
    passo = _texto_passo(tipo, tipo_doc, destino, analise)

    # ---------- ações sugeridas ----------
    acoes = _acoes_sugeridas(tipo, tipo_doc)

    return {
        "passo": passo,
        "destino": destino,
        "tipo_documento": tipo_doc,
        "urgencia": urgencia or "BAIXA",
        "acoes": acoes,
    }


def _calcular_destino(tipo: str, tramitacoes: List[Dict], analise: Dict) -> str:
    # 1) Se a IA já sugeriu destino, usa
    destino_ia = (analise.get("destino_sugerido") or "").strip()
    if destino_ia and destino_ia.upper() != "NÃO IDENTIFICADO":
        return destino_ia.upper()

    # 2) Se há tramitação, usa a última unidade
    if tramitacoes:
        ultima = tramitacoes[0].get("unidade", "")
        prox = _prox_unidade(tipo, ultima)
        if prox:
            return prox

    # 3) Senão, pega a próxima etapa do fluxo
    fluxo = _fluxo_para(tipo)
    if fluxo:
        return fluxo[1] if len(fluxo) > 1 else fluxo[0]

    return "NÃO IDENTIFICADO"


def _calcular_tipo_documento(tipo: str, analise: Dict) -> str:
    # Se análise tem próximos passos mencionando documento
    pp = (analise.get("proximos_passos") or "").lower()
    for doc in ["termo de referência", "tr", "dfd", "etp", "ofício", "despacho", "parecer", "solicitação"]:
        if doc in pp:
            return doc.upper().replace("TERMO DE REFERÊNCIA", "TR")

    # Regra por tipo de processo
    mapa = {
        "DFD": "ETP",
        "ETP": "TR",
        "TR": "OFICIO",
        "DISPENSA": "DESPACHO",
        "INEXIGIBILIDADE": "DESPACHO",
        "OBRA": "MEDICAO",
        "MEDICAO": "DESPACHO",
        "CONTRATO": "DESPACHO",
    }
    return mapa.get(tipo.upper(), "DESPACHO")


def _texto_passo(tipo: str, tipo_doc: str, destino: str, analise: Dict) -> str:
    base = f"Elaborar **{tipo_doc}** e encaminhar para **{destino}**"

    # Complementa com o que a IA já viu
    pp_ia = (analise.get("proximos_passos") or "").strip()
    if pp_ia and len(pp_ia) > 10:
        return f"{base}. Contexto: {pp_ia}"

    return base


def _acoes_sugeridas(tipo: str, tipo_doc: str) -> List[str]:
    acoes = [f"Gerar minuta de {tipo_doc}"]
    if tipo.upper() in ("OBRA", "MEDICAO"):
        acoes.append("Conferir medição e notas fiscais")
        acoes.append("Verificar empenho e pagamento")
    if tipo.upper() in ("COMPRA", "DFD", "ETP", "TR"):
        acoes.append("Verificar base legal (Lei 14.133/21)")
        acoes.append("Checar pesquisa de preços")
    acoes.append("Revisar documento antes de anexar ao SEI")
    return acoes


# =====================================================
# ALERTA DE PRAZO
# =====================================================

def calcular_alerta(urgencia: str) -> Dict:
    u = (urgencia or "").upper()
    if u == "ALTA":
        return {"cor": "vermelho", "texto": "⚠️ ALTA URGÊNCIA — tratar hoje"}
    if u == "MEDIA" or u == "MÉDIA":
        return {"cor": "amarelo", "texto": "🟡 MÉDIA — tratar esta semana"}
    return {"cor": "verde", "texto": "🟢 BAIXA — sem prazo crítico"}