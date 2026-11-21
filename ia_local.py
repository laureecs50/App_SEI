# ia_local.py
# IA Híbrida (Ollama + Gemini)
# COADI / SPI / GAEB

import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv


# =====================================================
# AMBIENTE
# =====================================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


# =====================================================
# CONFIGURAÇÕES
# =====================================================

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434",
).rstrip("/")

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "llama3.2",
)

OLLAMA_TIMEOUT = int(
    os.getenv("OLLAMA_TIMEOUT", "300")
)

GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]


# =====================================================
# PROMPT PRINCIPAL
# =====================================================

SYSTEM_ANALISTA = """
Você é Analista Sênior da COADI/SPI/GAEB.

Especialista em:

- Lei 14.133/2021
- Compras públicas
- Contratos
- Obras públicas
- Engenharia
- ARP
- DFD
- ETP
- TR
- Empenhos
- Pagamentos
- Medições
- Fiscalização
- Almoxarifado
- Patrimônio
- SEI-RN

Regras obrigatórias:

1. Nunca invente dados.
2. Nunca invente números.
3. Nunca invente empenhos.
4. Nunca invente pagamentos.
5. Nunca invente pareceres existentes.
6. Caso não encontre a informação, responda:
   "NÃO IDENTIFICADO NO PROCESSO"

Sempre responder em português formal.

Sempre identificar:
- resumo
- tema
- pendências
- riscos
- próximos passos
- unidade provável
- necessidade de assinatura

Sempre que possível citar a Lei 14.133/2021.
"""


# =====================================================
# OLLAMA
# =====================================================

def ollama_disponivel() -> bool:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        return r.status_code == 200
    except Exception:
        return False


def chamar_ollama(prompt: str, system: str, temperatura: float) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {
            "temperature": temperatura,
            "num_ctx": 8192,
        },
    }
    r = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json=payload,
        timeout=OLLAMA_TIMEOUT,
    )
    r.raise_for_status()
    return r.json().get("response", "").strip()


# =====================================================
# GEMINI
# =====================================================

def get_gemini_key():
    try:
        import streamlit as st
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass

    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key

    try:
        from banco import get_config
        return get_config("gemini_api_key")
    except Exception:
        return None


def chamar_gemini(prompt: str, system: str, temperatura: float) -> str:
    api_key = get_gemini_key()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não configurada.")

    ultimo_erro = None

    for model in GEMINI_MODELS:
        url = (
            "https://generativelanguage.googleapis.com"
            f"/v1beta/models/{model}:generateContent"
        )
        payload = {
            "systemInstruction": {
                "parts": [{"text": system}],
            },
            "contents": [
                {"parts": [{"text": prompt}]},
            ],
            "generationConfig": {
                "temperature": temperatura,
            },
        }
        try:
            r = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json=payload,
                timeout=60,
            )
            r.raise_for_status()
            dados = r.json()
            return (
                dados["candidates"][0]["content"]["parts"][0]["text"]
            )
        except Exception as e:
            ultimo_erro = e

    raise RuntimeError(f"Erro Gemini: {ultimo_erro}")


# =====================================================
# FACHADA
# =====================================================

def _chamar(
    prompt: str,
    system: str = SYSTEM_ANALISTA,
    temperature: float = 0.2,
):
    erro_ollama = None

    if ollama_disponivel():
        try:
            return chamar_ollama(prompt, system, temperature)
        except Exception as e:
            erro_ollama = e
            print(f"[OLLAMA] erro: {e}")

    try:
        return chamar_gemini(prompt, system, temperature)
    except Exception as e_gemini:
        if erro_ollama:
            raise RuntimeError(
                f"Ollama falhou ({erro_ollama}); "
                f"Gemini falhou ({e_gemini})"
            )
        raise


# =====================================================
# JSON
# =====================================================

def extrair_json(texto: str):
    if not texto:
        return {}
    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio == -1 or fim == -1:
        return {}
    try:
        return json.loads(texto[inicio:fim + 1])
    except Exception:
        return {}


# =====================================================
# RESUMO
# =====================================================

def resumir_processo(texto: str):
    prompt = f"""
Analise o processo abaixo.

Retorne APENAS JSON:

{{
 "resumo":"",
 "tema":"",
 "tipo_processo":"",
 "urgencia":"",
 "pendencias":"",
 "proximos_passos":"",
 "erros_encontrados":"",
 "resolvivel_no_setor":"",
 "fora_do_setor":"",
 "base_legal":"",
 "riscos":""
}}

TEXTO:

{texto[:14000]}
"""
    try:
        resposta = _chamar(prompt)
        dados = extrair_json(resposta)
        campos = [
            "resumo", "tema", "tipo_processo", "urgencia",
            "pendencias", "proximos_passos", "erros_encontrados",
            "resolvivel_no_setor", "fora_do_setor", "base_legal", "riscos",
        ]
        for campo in campos:
            dados.setdefault(campo, "")
        return dados
    except Exception as e:
        return {
            "resumo": f"Erro IA: {e}",
            "tema": "",
            "tipo_processo": "",
            "urgencia": "",
            "pendencias": "",
            "proximos_passos": "",
            "erros_encontrados": "",
            "resolvivel_no_setor": "",
            "fora_do_setor": "",
            "base_legal": "",
            "riscos": "",
        }


# =====================================================
# MINUTAS
# =====================================================

def gerar_minuta(
    tipo: str,
    dados: dict,
    contexto: str,
    modelo_base: str = "",
):
    prompt = f"""

Gerar minuta oficial.

TIPO:
{tipo}

DADOS:
{json.dumps(dados, ensure_ascii=False)}

CONTEXTO:
{contexto}

MODELO:
{modelo_base[:4000]}
"""
    return _chamar(prompt, temperature=0.15)


# =====================================================
# DESTINO
# =====================================================

def sugerir_destino(texto: str, tramitacoes: list):
    prompt = f"""
Analise o texto.

HISTÓRICO:

{json.dumps(tramitacoes, ensure_ascii=False)}

TEXTO:

{texto[:5000]}

Retorne JSON:

{{
 "proxima_unidade":"",
 "precisa_bloco":false,
 "assinatura_necessaria":""
}}
"""
    try:
        resposta = _chamar(prompt, temperature=0.1)
        dados = extrair_json(resposta)
        return {
            "proxima_unidade": dados.get("proxima_unidade", "NÃO IDENTIFICADO"),
            "precisa_bloco": bool(dados.get("precisa_bloco", False)),
            "assinatura_necessaria": dados.get("assinatura_necessaria", "NÃO IDENTIFICADO"),
        }
    except Exception:
        return {
            "proxima_unidade": "NÃO IDENTIFICADO",
            "precisa_bloco": False,
            "assinatura_necessaria": "NÃO IDENTIFICADO",
        }