# analisador_sei.py — orquestra IA + regras de fluxo + geração de minuta
import hashlib
import re
from pathlib import Path

from ia_local import resumir_processo, gerar_minuta, sugerir_destino
from banco import (
    salvar_processo,
    salvar_analise,
    salvar_tramitacao,
    listar_tramitacoes,
    listar_modelos,
    ja_analisado,
    marcar_analisado,
)
from utils import agora

# Fluxo padrão de referência COADI-SPI-GAEB
FLUXO_PADRAO_COADI = [
    ("GAEB",     "Análise técnica / especificação"),
    ("SPI",      "Validação da subcoordenadoria"),
    ("COADI",    "Autorização da coordenadoria"),
    ("SCS",      "Instrução contratual"),
    ("Jurídico", "Parecer jurídico"),
    ("SAS",      "Aquisição / empenho"),
]

UNIDADES_CONHECIDAS = [
    "GAEB", "SPI", "COADI", "SCS", "SAS", "CPL",
    "Jurídico", "GAB", "SESAP", "SEAD", "SEPLAN",
]


def _unidades_no_texto(texto: str) -> list[str]:
    """Detecta siglas de unidades já mencionadas no texto do PDF."""
    achadas = []
    for u in UNIDADES_CONHECIDAS:
        if re.search(rf"\b{re.escape(u)}\b", texto, re.IGNORECASE):
            achadas.append(u)
    return achadas


def _tramitacoes_existentes(numero: str) -> set[str]:
    """Conjunto de unidades já registradas (evita duplicar)."""
    return {t["unidade"] for t in listar_tramitacoes(numero)}


def analisar(numero: str, texto: str, caminho_pdf: Path) -> dict:
    """
    Fluxo completo de análise de um processo:
      1) IA resume e classifica
      2) Persiste processo
      3) Registra tramitações passadas (detectadas no texto)
      4) Registra tramitações previstas (fluxo padrão)
      5) IA sugere destino / assinatura / bloco
      6) Gera minuta de despacho com base no modelo oficial importado
      7) Salva análise completa
      8) Marca o processo como 'analisado'
    """

    # ------------------------------------------------------------------
    # 1) IA: resumo + classificação
    # ------------------------------------------------------------------
    r = resumir_processo(texto)

    # ------------------------------------------------------------------
    # 2) Persistir processo
    # ------------------------------------------------------------------
    hash_pdf = hashlib.md5((texto or "").encode("utf-8")).hexdigest()
    salvar_processo(
        numero=numero,
        texto=texto,
        resumo=r.get("resumo", ""),
        tema=r.get("tema", ""),
        urgencia=r.get("urgencia", ""),
        caminho_pdf=caminho_pdf,
        hash_pdf=hash_pdf,
        atribuido=True,
    )

    # ------------------------------------------------------------------
    # 3) Tramitações passadas (detectadas no texto do PDF)
    # ------------------------------------------------------------------
    existentes = _tramitacoes_existentes(numero)
    for u in _unidades_no_texto(texto):
        if u not in existentes:
            salvar_tramitacao(numero, u, agora(), tipo="passada", concluida=1)
            existentes.add(u)

    # ------------------------------------------------------------------
    # 4) Tramitações previstas (fluxo padrão, se ainda não registradas)
    # ------------------------------------------------------------------
    for unidade, _desc in FLUXO_PADRAO_COADI:
        if unidade not in existentes:
            salvar_tramitacao(numero, unidade, "", tipo="prevista", concluida=0)

    # ------------------------------------------------------------------
    # 5) IA: destino / assinatura / bloco
    # ------------------------------------------------------------------
    destino = sugerir_destino(texto, listar_tramitacoes(numero))

    # ------------------------------------------------------------------
    # 6) Minuta de despacho (usa o primeiro modelo 'despacho' importado)
    # ------------------------------------------------------------------
    modelo_despacho = ""
    for m in listar_modelos("despacho"):
        if m.get("conteudo"):
            modelo_despacho = m["conteudo"]
            break

    dados_minuta = {
        "numero_processo": numero,
        "resumo": r.get("resumo", ""),
        "tema": r.get("tema", ""),
        "urgencia": r.get("urgencia", ""),
        "proximos_passos": r.get("proximos_passos", ""),
        "destino": destino.get("proxima_unidade", ""),
        "assinatura": destino.get("assinatura_necessaria", ""),
        "precisa_bloco": destino.get("precisa_bloco", False),
    }

    minuta = gerar_minuta(
        tipo="despacho",
        dados=dados_minuta,
        contexto=r.get("proximos_passos", ""),
        modelo_base=modelo_despacho,
    )

    # ------------------------------------------------------------------
    # 7) Salvar análise final
    # ------------------------------------------------------------------
    salvar_analise(
        numero=numero,
        proximos_passos=r.get("proximos_passos", ""),
        erros_encontrados=r.get("erros_encontrados", ""),
        resolvivel_no_setor=r.get("resolvivel_no_setor", ""),
        fora_do_setor=r.get("fora_do_setor", ""),
        minuta_gerada=minuta,
        destino_sugerido=destino.get("proxima_unidade", ""),
        assinatura_necessaria=destino.get("assinatura_necessaria", ""),
    )

    # ------------------------------------------------------------------
    # 8) Marcar como analisado (para o robô pular nas próximas execuções)
    # ------------------------------------------------------------------
    marcar_analisado(numero)

    return r


# ------------------------------------------------------------------
# Re-análise sob demanda (usado pelo app, se você adicionar botão)
# ------------------------------------------------------------------
def reanalisar(numero: str, texto: str, caminho_pdf: Path) -> dict:
    """
    Força nova análise de um processo já analisado.
    Basta reexecutar — o banco vai atualizar o processo e inserir
    uma nova linha em `analises` (histórico).
    """
    return analisar(numero, texto, caminho_pdf)