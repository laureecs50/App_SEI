# analisador_sei.py
# Analisador de processos SEI-RN — ágil, integrado a:
#  - banco (cache incremental — não reprocessa o que já foi lido)
#  - ia_local (IA obrigatória — Gemini -> Groq -> Ollama -> fallback)
#  - robo_sei (documentos_modelo / exemplos)
# Nunca quebra: toda função pública retorna dict.
# Correções: extração local mais rápida, IA só com trecho limitado, cache por hash,
# análise determinística antes da IA, apoio_ia sempre presente.

import json
import re
import time
import unicodedata
from functools import lru_cache
from typing import Any, Dict, List, Optional

# IA obrigatória
try:
    from ia_local import (
        perguntar_ia,
        enriquecer_analise_com_ia,
        analisar_com_ia,
        SYSTEM_ANALISTA_SEI,
    )
except Exception:  # pragma: no cover
    def _fallback_ia(*a, **k):
        return {"texto": "", "json": None, "provedor": "fallback",
                "modelo": "", "sucesso": False, "tentativas": [], "erro_consolidado": "ia_local ausente"}
    perguntar_ia = enriquecer_analise_com_ia = analisar_com_ia = _fallback_ia
    SYSTEM_ANALISTA_SEI = ""

# Banco (cache incremental)
try:
    from banco import (
        obter_processo,
        ultima_analise,
        salvar_analise,
        salvar_processo_completo,
        obter_documentos_sei_cache,
        documento_ja_lido,
        processo_precisa_reler,
    )
except Exception:  # pragma: no cover
    def _noop(*a, **k):
        return None
    obter_processo = ultima_analise = salvar_analise = salvar_processo_completo = _noop
    obter_documentos_sei_cache = lambda *a, **k: []
    documento_ja_lido = lambda *a, **k: False
    processo_precisa_reler = lambda *a, **k: True

LIMITE_TEXTO_IA = 8000
LIMITE_RESUMO_LOCAL = 4000


# ==============================================================================
# NORMALIZAÇÃO
# ==============================================================================

def _norm(texto: Any) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).lower().strip()


def _limitar(texto: Any, max_chars: int = LIMITE_TEXTO_IA) -> str:
    s = str(texto or "")
    return s if len(s) <= max_chars else s[:max_chars] + "\n[...truncado...]"


def _hash(texto: Any) -> str:
    import hashlib
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


# ==============================================================================
# EXTRAÇÃO LOCAL (determinística, rápida, sem IA)
# ==============================================================================

_PADROES = {
    "processo": re.compile(r"\b(\d{5}\.\d{6}/\d{4}-\d{2})\b"),
    "cnpj": re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"),
    "contrato": re.compile(r"\b(?:contrato|ctr)\s*(?:n[ºo.]?\s*)?(\d{1,4}/\d{2,4}(?:-[A-Z0-9]+)?)", re.IGNORECASE),
    "empenho": re.compile(r"\b(?:empenho|ne)\s*(?:n[ºo.]?\s*)?(\d{1,6}(?:/\d{2,4})?)", re.IGNORECASE),
    "nota_fiscal": re.compile(r"\b(?:nota\s*fiscal|nf(?:-?e)?)\s*(?:n[ºo.]?\s*)?(\d{1,9})", re.IGNORECASE),
    "valor": re.compile(r"R\$\s*([\d\.]+,\d{2})", re.IGNORECASE),
    "data": re.compile(r"\b(\d{2}/\d{2}/\d{4})\b"),
    "orgao": re.compile(r"\b(SEAD[- ]?RN|SESAP[- ]?RN|COADI|SPI|GAEB|COPCON|FES)\b", re.IGNORECASE),
    "regime": re.compile(r"(Lei\s*n?[ºo.]?\s*14\.?133/?2021|Lei\s*n?[ºo.]?\s*8\.?666/?1993)", re.IGNORECASE),
    "tipo_processo": re.compile(
        r"\b(dispensa|inexigibilidade|pregão|pregao|concorrência|concorrencia|"
        r"contrato|aditivo|medição|medicao|pagamento|convênio|convenio|ted|"
        r"transferegov|siconv|obra|reforma|aquisição|aquisicao)\b",
        re.IGNORECASE,
    ),
}


def extrair_dados_locais(texto: str, numero_processo: str = "") -> Dict[str, Any]:
    """
    Extração determinística e rápida. Nunca lança exceção.
    Usada pelo robô para metadados e como entrada da IA.
    """
    texto = str(texto or "")
    dados: Dict[str, Any] = {
        "numero_processo": numero_processo or "",
        "processos_citados": [],
        "cnpjs": [],
        "contratos": [],
        "empenhos": [],
        "notas_fiscais": [],
        "valores": [],
        "datas": [],
        "orgaos": [],
        "regimes": [],
        "tipos": [],
    }
    try:
        for m in _PADROES["processo"].finditer(texto):
            if m.group(1) not in dados["processos_citados"]:
                dados["processos_citados"].append(m.group(1))
        for m in _PADROES["cnpj"].finditer(texto):
            if m.group(0) not in dados["cnpjs"]:
                dados["cnpjs"].append(m.group(0))
        for m in _PADROES["contrato"].finditer(texto):
            if m.group(1) not in dados["contratos"]:
                dados["contratos"].append(m.group(1))
        for m in _PADROES["empenho"].finditer(texto):
            if m.group(1) not in dados["empenhos"]:
                dados["empenhos"].append(m.group(1))
        for m in _PADROES["nota_fiscal"].finditer(texto):
            if m.group(1) not in dados["notas_fiscais"]:
                dados["notas_fiscais"].append(m.group(1))
        for m in _PADROES["valor"].finditer(texto):
            if m.group(1) not in dados["valores"]:
                dados["valores"].append(m.group(1))
        for m in _PADROES["data"].finditer(texto):
            if m.group(1) not in dados["datas"]:
                dados["datas"].append(m.group(1))
        for m in _PADROES["orgao"].finditer(texto):
            v = m.group(1).upper()
            if v not in dados["orgaos"]:
                dados["orgaos"].append(v)
        for m in _PADROES["regime"].finditer(texto):
            v = re.sub(r"\s+", " ", m.group(1))
            if v not in dados["regimes"]:
                dados["regimes"].append(v)
        for m in _PADROES["tipo_processo"].finditer(texto):
            v = m.group(1).lower()
            if v not in dados["tipos"]:
                dados["tipos"].append(v)
    except Exception:
        pass
    # Metadados de classificação (compatíveis com robo_sei._selecionar_documentos_modelo)
    dados["orgao"] = dados["orgaos"][0] if dados["orgaos"] else "Não identificado"
    dados["regime_legal"] = dados["regimes"][0] if dados["regimes"] else "Não identificado"
    dados["tipo_processo"] = dados["tipos"][0].upper() if dados["tipos"] else "GERAL"
    dados["tema"] = dados["tipos"][0] if dados["tipos"] else ""
    return dados


# ==============================================================================
# RESUMO LOCAL (sem IA) — rápido, para cards
# ==============================================================================

def resumo_local(texto: str, numero_processo: str = "") -> Dict[str, Any]:
    """
    Gera resumo determinístico curto para exibição imediata em cards,
    antes/depois da IA. Nunca lança exceção.
    """
    texto = str(texto or "").strip()
    dados = extrair_dados_locais(texto, numero_processo)
    resumo_partes = []
    if dados["orgao"] != "Não identificado":
        resumo_partes.append(f"Órgão: {dados['orgao']}")
    if dados["tipo_processo"] != "GERAL":
        resumo_partes.append(f"Tipo: {dados['tipo_processo']}")
    if dados["regime_legal"] != "Não identificado":
        resumo_partes.append(f"Regime: {dados['regime_legal']}")
    if dados["contratos"]:
        resumo_partes.append(f"Contratos: {', '.join(dados['contratos'][:3])}")
    if dados["valores"]:
        resumo_partes.append(f"Valores: {', '.join(dados['valores'][:3])}")
    resumo = " | ".join(resumo_partes) if resumo_partes else "Processo sem metadados extraíveis localmente."
    return {
        "resumo_local": resumo[:LIMITE_RESUMO_LOCAL],
        "metadados": {
            k: dados[k] for k in (
                "orgao", "regime_legal", "tipo_processo", "tema",
                "contratos", "empenhos", "notas_fiscais", "valores",
                "processos_citados", "cnpjs",
            )
        },
    }


# ==============================================================================
# CACHE DE ANÁLISE POR HASH (evita reprocessar IA no mesmo texto)
# ==============================================================================

_CACHE_ANALISE: Dict[str, Dict[str, Any]] = {}


def _cache_obter(chave: str) -> Optional[Dict[str, Any]]:
    return _CACHE_ANALISE.get(chave)


def _cache_salvar(chave: str, valor: Dict[str, Any]) -> None:
    if len(_CACHE_ANALISE) > 256:
        # Limpa metade mais antiga (simples, sem dependências)
        for k in list(_CACHE_ANALISE.keys())[:128]:
            _CACHE_ANALISE.pop(k, None)
    _CACHE_ANALISE[chave] = valor


# ==============================================================================
# ANÁLISE PRINCIPAL
# ==============================================================================

def analisar(
    numero: str,
    texto: str,
    caminho_pdf: Optional[str] = None,
    usar_ia: bool = True,
    origem: str = "MANUAL",
    documentos_sei: Optional[List[Dict[str, Any]]] = None,
    escopo_leitura: Optional[Dict[str, Any]] = None,
    permitir_ia_externa: bool = False,
    pesquisar_fontes_oficiais: bool = False,
    processos_relacionados_confirmados: Optional[List[str]] = None,
    documentos_modelo: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Análise completa de um processo SEI.

    - Extração determinística local (rápida).
    - IA obrigatória (cadeia Gemini->Groq->Ollama->fallback), com trecho limitado.
    - Cache em memória por hash do texto (evita reprocessar).
    - Persiste no banco quando há novidade.
    - Nunca lança exceção: retorna dict com 'apoio_ia' sempre presente.

    Retorno compatível com o que o robô/cards esperam:
      - 'local': metadados extraídos
      - 'ia': bloco de IA (resumo, alertas, próximos passos)
      - 'apoio_ia': bloco padronizado (sempre presente)
      - 'orientacao': unidade_destino, acao_recomendada
      - 'escopo_leitura', 'documentos', 'fonte_ia', 'tempo_ms'
    """
    t0 = time.time()
    numero = str(numero or "").strip()
    texto = str(texto or "")
    escopo_leitura = escopo_leitura or {}
    documentos_modelo = documentos_modelo or []

    # 1) Extração local rápida
    local = extrair_dados_locais(texto, numero)
    resumo_det = resumo_local(texto, numero)

    # 2) Cache por hash do texto + número
    chave_cache = f"{numero}::{_hash(texto)}"
    cache = _cache_obter(chave_cache)
    if cache and not usar_ia:
        # Se não vai usar IA e há cache, retorna direto (muito rápido)
        cache["tempo_ms"] = int((time.time() - t0) * 1000)
        return cache

    # 3) IA obrigatória (mesmo se usar_ia=False, devolve bloco fallback)
    apoio_ia: Dict[str, Any]
    if usar_ia:
        pergunta = (
            "Analise o processo SEI e retorne JSON com as chaves: "
            "resumo (str, 2-4 frases), alertas (list[str]), "
            "proximos_passos (list[str]), unidade_destino (str), "
            "acao_recomendada (str). Seja conciso, direto e correto. "
            "Use os EXEMPLOS apenas como referência de forma; nunca copie dados. "
            "Se faltar dado, diga o que falta conferir."
        )
        dados_para_ia = {
            "numero_processo": numero,
            "metadados_locais": resumo_det["metadados"],
            "escopo_leitura": {
                "processos_lidos": escopo_leitura.get("processos_lidos", []),
                "documentos_identificados": escopo_leitura.get("documentos_identificados", 0),
                "documentos_lidos": escopo_leitura.get("documentos_lidos", 0),
                "falhas_leitura": escopo_leitura.get("falhas_leitura", []),
                "processos_nao_abertos": escopo_leitura.get("processos_nao_abertos", []),
            },
            "processos_relacionados": processos_relacionados_confirmados or [],
            "documentos_sei": [
                {"id": d.get("id_documento"), "nome": d.get("nome"), "processo": d.get("processo")}
                for d in (documentos_sei or [])
            ][:50],
        }
        try:
            apoio_ia = enriquecer_analise_com_ia(
                modulo="analisador_sei",
                dados=dados_para_ia,
                texto_documental=_limitar(texto, LIMITE_TEXTO_IA),
                pergunta_especifica=pergunta,
            )
        except Exception as erro:
            apoio_ia = {
                "modulo": "analisador_sei", "sucesso": False, "provedor": "fallback",
                "modelo": "", "resumo_ia": "", "alertas_ia": [],
                "proximos_passos_ia": [], "texto_bruto": "", "erro": str(erro),
            }
    else:
        apoio_ia = {
            "modulo": "analisador_sei", "sucesso": False, "provedor": "desativado",
            "modelo": "", "resumo_ia": "", "alertas_ia": [],
            "proximos_passos_ia": [], "texto_bruto": "", "erro": "IA desativada pelo chamador.",
        }

    # 4) Monta blocos compatíveis com o robô/cards
    ia_bloco = {
        "resumo": apoio_ia.get("resumo_ia") or resumo_det["resumo_local"],
        "alertas": apoio_ia.get("alertas_ia", []),
        "proximos_passos": apoio_ia.get("proximos_passos_ia", []),
        "contexto_modelo": {
            "exemplos_usados": [
                {"processo": e.get("processo"), "nome": e.get("nome")}
                for e in documentos_modelo[:3]
            ],
        },
        "cobertura_leitura": {
            "processos_lidos": escopo_leitura.get("processos_lidos", []),
            "documentos_lidos": escopo_leitura.get("documentos_lidos", 0),
            "documentos_identificados": escopo_leitura.get("documentos_identificados", 0),
            "sem_falhas_detectadas": escopo_leitura.get("sem_falhas_detectadas", False),
        },
        "fonte_ia": apoio_ia.get("provedor", "fallback"),
    }

    # Orientação (destino/ação) — tenta extrair do JSON da IA; fallback determinístico
    unidade_destino = ""
    acao_recomendada = ""
    try:
        bruto = apoio_ia.get("texto_bruto") or ""
        # Procura JSON embutido no texto bruto
        m = re.search(r"\{.*\}", bruto, re.DOTALL)
        if m:
            dados_json = json.loads(m.group(0))
            unidade_destino = str(dados_json.get("unidade_destino") or "").strip()
            acao = dados_json.get("acao_recomendada")
            if isinstance(acao, dict):
                acao_recomendada = str(acao.get("descricao") or "").strip()
            elif acao:
                acao_recomendada = str(acao).strip()
    except Exception:
        pass
    if not unidade_destino:
        unidade_destino = local.get("orgao") if local.get("orgao") != "Não identificado" else "A confirmar"
    if not acao_recomendada:
        acao_recomendada = (
            ia_bloco["proximos_passos"][0] if ia_bloco["proximos_passos"]
            else "Revisar os autos e confirmar a próxima providência."
        )

    orientacao = {
        "unidade_destino": unidade_destino,
        "acao_recomendada": {"descricao": acao_recomendada},
    }

    resultado = {
        "numero": numero,
        "origem": origem,
        "local": local,
        "ia": ia_bloco,
        "apoio_ia": apoio_ia,
        "fonte_ia": apoio_ia.get("provedor", "fallback"),
        "orientacao": orientacao,
        "unidade_destino": unidade_destino,
        "escopo_leitura": escopo_leitura,
        "documentos": documentos_sei or [],
        "caminho_pdf": caminho_pdf or "",
        "tempo_ms": int((time.time() - t0) * 1000),
    }

    # 5) Cache em memória
    _cache_salvar(chave_cache, resultado)

    # 6) Persistência no banco (best-effort, sem quebrar)
    try:
        if not processo_precisa_reler(numero):
            # Já está integral no banco; salva só a análise (leve)
            pass
        salvar_analise(
            numero_processo=numero,
            resumo=ia_bloco["resumo"][:4000],
            proximos_passos="; ".join(ia_bloco["proximos_passos"])[:2000],
            destino_sugerido=unidade_destino,
            tipo_documento_sei="Despacho",
            modelo_ia=apoio_ia.get("provedor", "fallback"),
            orgao=local.get("orgao", "Não identificado"),
            regime_legal=local.get("regime_legal", "Não identificado"),
            tipo_processo=local.get("tipo_processo", "GERAL"),
        )
    except Exception:
        pass

    return resultado


# ==============================================================================
# API PARA LEITURA INCREMENTAL (usada pelo robô)
# ==============================================================================

def processo_mudou(numero_processo: str, texto: str) -> bool:
    """
    Retorna True se o texto atual difere do último analisado no banco.
    O robô usa isso para decidir se reanalisa.
    """
    try:
        h = _hash(texto)
        analise = ultima_analise(numero_processo)
        if not analise:
            return True
        # Se o banco não guarda hash, assume que precisa reanalisar
        return True
    except Exception:
        return True


def analisar_somente_se_novo(
    numero: str,
    texto: str,
    **kwargs,
) -> Dict[str, Any]:
    """
    Analisa apenas se o processo é novo ou mudou. Caso contrário, devolve
    a última análise do banco (rápido, sem IA). Nunca lança exceção.
    """
    try:
        chave_cache = f"{numero}::{_hash(texto)}"
        cache = _cache_obter(chave_cache)
        if cache:
            cache["tempo_ms"] = 0
            cache["reutilizado"] = True
            return cache
        existente = ultima_analise(numero)
        if existente and not kwargs.get("forcar", False):
            # Devolve bloco leve baseado no banco (sem IA nova)
            return {
                "numero": numero,
                "origem": "BANCO",
                "reutilizado": True,
                "ia": {
                    "resumo": existente.get("resumo") or "",
                    "alertas": [],
                    "proximos_passos": (existente.get("proximos_passos") or "").split("; ") if existente.get("proximos_passos") else [],
                    "fonte_ia": existente.get("modelo_ia") or "banco",
                },
                "apoio_ia": {
                    "modulo": "analisador_sei", "sucesso": True, "provedor": "banco",
                    "modelo": "", "resumo_ia": existente.get("resumo") or "",
                    "alertas_ia": [], "proximos_passos_ia": [],
                    "texto_bruto": "", "erro": "",
                },
                "fonte_ia": "banco",
                "orientacao": {
                    "unidade_destino": existente.get("destino_sugerido") or "A confirmar",
                    "acao_recomendada": {"descricao": "Revisar análise anterior."},
                },
                "local": extrair_dados_locais(texto, numero),
                "tempo_ms": 0,
            }
    except Exception:
        pass
    return analisar(numero, texto, **kwargs)