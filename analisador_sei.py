# analisador_sei.py
# Orquestrador central: recebe texto + PDF de um processo
# e roda TODAS as análises + IA, salvando no banco.
# COADI / SPI / GAEB

from pathlib import Path
from typing import Optional

from banco import (
    salvar_processo,
    salvar_analise,
    salvar_tramitacao,
    marcar_analisado,
    obter_processo,
    ultima_analise,
)
from utils import (
    extrair_numero_processo,
    extrair_empenhos,
    extrair_notas_fiscais,
    extrair_valores,
    extrair_datas,
    extrair_cnpjs,
    extrair_emails,
    extrair_telefones,
    identificar_tipo_processo,
    gerar_checklist,
    agora,
)
from ia_local import resumir_processo, sugerir_destino, gerar_minuta


# =====================================================
# HEURÍSTICA LOCAL (sem IA) — roda sempre
# =====================================================

def _analise_local(texto: str, numero: str) -> dict:
    """Extração determinística via regex. Nunca falha."""
    return {
        "numero": numero,
        "tipo_processo": identificar_tipo_processo(texto),
        "empenhos": extrair_empenhos(texto),
        "notas_fiscais": extrair_notas_fiscais(texto),
        "valores": extrair_valores(texto),
        "datas": extrair_datas(texto),
        "cnpjs": extrair_cnpjs(texto),
        "emails": extrair_emails(texto),
        "telefones": extrair_telefones(texto),
        "checklist": gerar_checklist(identificar_tipo_processo(texto)),
    }


# =====================================================
# ANÁLISE PRINCIPAL
# =====================================================

def analisar(
    numero: str,
    texto: str,
    caminho_pdf: Optional[Path] = None,
    usar_ia: bool = True,
) -> dict:
    """
    Analisa um processo completo e salva no banco.

    Retorna dict com tudo que foi extraído/gerado:
      - local: {empenhos, notas_fiscais, valores, ...}
      - ia: {resumo, tema, urgencia, ...}
      - destino: {proxima_unidade, assinatura_necessaria}
      - minuta: texto da minuta sugerida (se tipo exigir)
    """
    if not numero:
        numero = extrair_numero_processo(texto) or "SEM_NUMERO"

    # ---------- 1. Análise local (rápida, offline) ----------
    local = _analise_local(texto, numero)

    # ---------- 2. Análise IA (se habilitada) ----------
    ia = {}
    destino = {}
    if usar_ia and len(texto) > 200:
        try:
            ia = resumir_processo(texto)
        except Exception as e:
            ia = {"resumo": f"[IA indisponível: {e}]"}

        try:
            tramitacoes = []  # populado abaixo, se houver
            destino = sugerir_destino(texto, tramitacoes)
        except Exception:
            destino = {
                "proxima_unidade": "NÃO IDENTIFICADO",
                "precisa_bloco": False,
                "assinatura_necessaria": "NÃO IDENTIFICADO",
            }
    else:
        ia = {
            "resumo": "Processo curto ou IA desabilitada.",
            "tema": local["tipo_processo"],
            "tipo_processo": local["tipo_processo"],
            "urgencia": "",
            "pendencias": "",
            "proximos_passos": "",
            "erros_encontrados": "",
            "resolvivel_no_setor": "",
            "fora_do_setor": "",
            "base_legal": "",
            "riscos": "",
        }

    # ---------- 3. Minuta (só se IA gerou algo útil) ----------
    minuta = ""
    if usar_ia and ia.get("resumo") and not ia["resumo"].startswith("[IA indisponível"):
        tipo_minuta = _detectar_tipo_minuta(texto, local["tipo_processo"])
        if tipo_minuta:
            try:
                minuta = gerar_minuta(
                    tipo=tipo_minuta,
                    dados=local,
                    contexto=texto[:3000],
                )
            except Exception:
                minuta = ""

    # ---------- 4. Persistência ----------
    salvar_processo(
        numero=numero,
        texto=texto[:50000],  # limita armazenamento
        resumo=ia.get("resumo", ""),
        tema=ia.get("tema") or local["tipo_processo"],
    )

    # Atualiza campos extras (urgencia, caminho_pdf, tipo_processo)
    _atualizar_campos_processo(
        numero=numero,
        urgencia=ia.get("urgencia", ""),
        tipo_processo=local["tipo_processo"],
        caminho_pdf=str(caminho_pdf) if caminho_pdf else "",
    )

    salvar_analise(
        numero_processo=numero,
        resumo=ia.get("resumo", ""),
        proximos_passos=ia.get("proximos_passos", ""),
        erros_encontrados=ia.get("erros_encontrados", ""),
        resolvivel_no_setor=ia.get("resolvivel_no_setor", ""),
        fora_do_setor=ia.get("fora_do_setor", ""),
        destino_sugerido=destino.get("proxima_unidade", ""),
        assinatura_necessaria=destino.get("assinatura_necessaria", ""),
        minuta_gerada=minuta,
        modelo_ia=_modelo_usado(),
    )

    marcar_analisado(numero)

    return {
        "numero": numero,
        "local": local,
        "ia": ia,
        "destino": destino,
        "minuta": minuta,
    }


# =====================================================
# AUXILIARES INTERNOS
# =====================================================

def _detectar_tipo_minuta(texto: str, tipo_processo: str) -> str:
    t = (texto or "").lower()
    if "parecer" in t:
        return "parecer"
    if "despacho" in t:
        return "despacho"
    if "termo de referência" in t or "termo de referencia" in t:
        return "tr"
    if "ofício" in t or "oficio" in t:
        return "oficio"
    return ""


def _modelo_usado() -> str:
    try:
        from ia_local import ollama_disponivel, OLLAMA_MODEL
        if ollama_disponivel():
            return f"ollama:{OLLAMA_MODEL}"
        return "gemini"
    except Exception:
        return "desconhecido"


def _atualizar_campos_processo(
    numero: str,
    urgencia: str,
    tipo_processo: str,
    caminho_pdf: str,
):
    """Upsert parcial — não sobrescreve campos já preenchidos."""
    from banco import conectar
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE processos
        SET urgencia     = COALESCE(NULLIF(?, ''), urgencia),
            tipo_processo = COALESCE(NULLIF(?, ''), tipo_processo),
            caminho_pdf   = COALESCE(NULLIF(?, ''), caminho_pdf)
        WHERE numero = ?
        """,
        (urgencia, tipo_processo, caminho_pdf, numero),
    )
    conn.commit()
    conn.close()