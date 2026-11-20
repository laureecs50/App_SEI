# ia_local.py — IA Híbrida (Ollama Local + Gemini Nuvem)
import json
import os
import requests
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "120"))

GEMINI_MODELS = [
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]

SYSTEM_ANALISTA = (
    "Você é analista sênior da COADI-SPI-GAEB da SESAP/RN. "
    "Conhece a Lei 14.133/2021, o SEI-RN e as competências de engenharia, "
    "manutenção hospitalar, gases medicinais, obras e especificação de equipamentos. "
    "Responda em português formal, objetivo e técnico. Nunca invente dados."
)


# ------------------------------------------------------------------
# OLLAMA
# ------------------------------------------------------------------
def _chamar_ollama(prompt: str, system: str, temperature: float) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {"temperature": temperature, "num_ctx": 8192},
    }
    r = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT)
    r.raise_for_status()
    return r.json().get("response", "").strip()


def _ollama_disponivel() -> bool:
    try:
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


# ------------------------------------------------------------------
# GEMINI
# ------------------------------------------------------------------
def _get_gemini_key():
    # 1) st.secrets (se streamlit estiver rodando)
    try:
        import streamlit as st
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    # 2) variável de ambiente
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key
    # 3) banco
    try:
        from banco import get_config
        return get_config("gemini_api_key")
    except Exception:
        return None


def _chamar_gemini(prompt: str, system: str, temperature: float) -> str:
    api_key = _get_gemini_key()
    if not api_key:
        raise ValueError(
            "Chave Gemini não configurada. Defina em .streamlit/secrets.toml "
            "(GEMINI_API_KEY = '...') ou no menu Configurações do app."
        )

    last_error = None
    for model in GEMINI_MODELS:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature},
        }
        try:
            r = requests.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                timeout=60,
            )
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            last_error = e
            continue
    raise RuntimeError(f"Todas as tentativas Gemini falharam: {last_error}")


# ------------------------------------------------------------------
# FACHADA
# ------------------------------------------------------------------
def _chamar(prompt: str, system: str = "", temperature: float = 0.2) -> str:
    """
    Tenta Ollama primeiro (se disponível); caso contrário, usa Gemini.
    Se Ollama estiver disponível mas falhar, cai para Gemini.
    """
    if _ollama_disponivel():
        try:
            return _chamar_ollama(prompt, system, temperature)
        except Exception as e:
            print(f"⚠️ Ollama falhou ({e}). Tentando Gemini...")
    else:
        print("ℹ️ Ollama não está rodando. Usando Gemini...")
    return _chamar_gemini(prompt, system, temperature)


def _extrair_json(raw: str) -> dict:
    if not raw:
        return {}
    ini = raw.find("{")
    fim = raw.rfind("}")
    if ini == -1 or fim == -1:
        return {}
    try:
        return json.loads(raw[ini:fim + 1])
    except Exception:
        return {}


# ------------------------------------------------------------------
# FUNÇÕES DE ALTO NÍVEL
# ------------------------------------------------------------------
def resumir_processo(texto: str) -> dict:
    prompt = f"""Analise o processo do SEI abaixo e responda APENAS em JSON:
{{ "resumo": "3 a 5 frases", "tema": "manutencao | obra | equipamento | contrato | compra | outro", "urgencia": "baixa | media | alta", "proximos_passos": "lista", "erros_encontrados": "falhas", "resolvivel_no_setor": "o que resolvemos", "fora_do_setor": "o que depende de outros" }}
TEXTO: {texto[:14000]}"""
    try:
        raw = _chamar(prompt, SYSTEM_ANALISTA)
        d = _extrair_json(raw)
        for k in ["resumo", "tema", "urgencia", "proximos_passos",
                  "erros_encontrados", "resolvivel_no_setor", "fora_do_setor"]:
            if k not in d:
                d[k] = ""
        return d
    except Exception as e:
        return {
            "resumo": f"[Erro IA] {e}",
            "tema": "outro",
            "urgencia": "media",
            "proximos_passos": "",
            "erros_encontrados": "",
            "resolvivel_no_setor": "",
            "fora_do_setor": "",
        }


def gerar_minuta(tipo: str, dados: dict, contexto: str, modelo_base: str = "") -> str:
    prompt = f"""Gere uma {tipo.upper()} oficial do SEI-RN, formal, sem emojis.
DADOS: {json.dumps(dados, ensure_ascii=False)}
CONTEXTO: {contexto}
MODELO: {modelo_base[:4000]}"""
    try:
        return _chamar(prompt, SYSTEM_ANALISTA, temperature=0.15)
    except Exception as e:
        return f"[Erro ao gerar {tipo}: {e}]"


def sugerir_destino(texto: str, tramitacoes: list) -> dict:
    prompt = f"""Identifique próxima unidade e assinatura.
HISTÓRICO: {json.dumps(tramitacoes, ensure_ascii=False)}
TRECHO: {texto[:4000]}
Responda APENAS JSON com chaves: proxima_unidade, precisa_bloco (bool), assinatura_necessaria."""
    try:
        raw = _chamar(prompt, SYSTEM_ANALISTA, temperature=0.1)
        d = _extrair_json(raw)
        return {
            "proxima_unidade": d.get("proxima_unidade", "?"),
            "precisa_bloco": bool(d.get("precisa_bloco", False)),
            "assinatura_necessaria": d.get("assinatura_necessaria", "?"),
        }
    except Exception:
        return {"proxima_unidade": "?", "precisa_bloco": False, "assinatura_necessaria": "?"}