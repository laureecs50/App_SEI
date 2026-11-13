# ia_local.py — LLM local via Ollama
# Configurável por .env (OLLAMA_URL / OLLAMA_MODEL / OLLAMA_TIMEOUT)
import json
import os

import requests
from dotenv import load_dotenv

# Carrega .env da raiz do projeto
BASE_DIR = r"C:\App_SEI"
load_dotenv(os.path.join(BASE_DIR, ".env"))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "300"))

SYSTEM_ANALISTA = (
    "Você é analista sênior da COADI-SPI-GAEB da SESAP/RN. "
    "Conhece a Lei 14.133/2021, o SEI-RN e as competências de engenharia, "
    "manutenção hospitalar, gases medicinais, obras e especificação de equipamentos. "
    "Responda em português formal, objetivo e técnico. Nunca invente números de "
    "processo, IDs ou valores que não estejam no texto."
)


# ------------------------------------------------------------------
# Chamada bruta ao Ollama
# ------------------------------------------------------------------
def _chamar(prompt: str, system: str = "", temperature: float = 0.2) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {"temperature": temperature, "num_ctx": 8192},
    }
    r = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json=payload,
        timeout=OLLAMA_TIMEOUT,
    )
    r.raise_for_status()
    return r.json().get("response", "").strip()


def _extrair_json(raw: str) -> dict:
    """Tenta extrair o JSON da resposta, tolerando texto antes/depois."""
    if not raw:
        return {}
    ini = raw.find("{")
    fim = raw.rfind("}")
    if ini == -1 or fim == -1 or fim <= ini:
        return {}
    try:
        return json.loads(raw[ini:fim + 1])
    except json.JSONDecodeError:
        return {}


# ------------------------------------------------------------------
# Resumo + classificação
# ------------------------------------------------------------------
def resumir_processo(texto: str) -> dict:
    prompt = f"""Analise o processo do SEI abaixo e responda APENAS em JSON:

{{
  "resumo": "3 a 5 frases sobre o que se trata o processo",
  "tema": "manutencao | obra | equipamento | contrato | compra | outro",
  "urgencia": "baixa | media | alta",
  "proximos_passos": "lista numerada dos próximos passos técnicos",
  "erros_encontrados": "falhas, inconsistências ou documentos faltantes",
  "resolvivel_no_setor": "o que o COADI-SPI-GAEB resolve internamente",
  "fora_do_setor": "o que depende de outros setores (SCS, SAS, jurídico, etc)"
}}

TEXTO DO PROCESSO:
{texto[:14000]}
"""
    try:
        raw = _chamar(prompt, SYSTEM_ANALISTA)
        d = _extrair_json(raw)
        if not d:
            raise ValueError("JSON inválido na resposta da IA")
        # Normalizações defensivas
        d.setdefault("resumo", "")
        d.setdefault("tema", "outro")
        d.setdefault("urgencia", "media")
        d.setdefault("proximos_passos", "")
        d.setdefault("erros_encontrados", "")
        d.setdefault("resolvivel_no_setor", "")
        d.setdefault("fora_do_setor", "")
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


# ------------------------------------------------------------------
# Geração de minuta oficial
# ------------------------------------------------------------------
def gerar_minuta(tipo: str, dados: dict, contexto: str, modelo_base: str = "") -> str:
    prompt = f"""Gere uma {tipo.upper()} oficial do SEI-RN, formal, sem emojis,
pronta para copiar/colar no SEI. Mantenha o padrão oficial e formal.
Use apenas dados fornecidos. Se um modelo oficial for fornecido, preserve
a estrutura dele (cabeçalho, corpo, fecho).

DADOS DO PROCESSO:
{json.dumps(dados, ensure_ascii=False, indent=2)}

CONTEXTO/ANÁLISE:
{contexto}

MODELO OFICIAL DE REFERÊNCIA (se houver):
{modelo_base[:4000]}

SAÍDA: apenas o texto final da {tipo}, com cabeçalho de unidade, corpo e fecho.
"""
    try:
        return _chamar(prompt, SYSTEM_ANALISTA, temperature=0.15)
    except Exception as e:
        return f"[Erro ao gerar {tipo}: {e}]"


# ------------------------------------------------------------------
# Destino + assinatura + bloco
# ------------------------------------------------------------------
def sugerir_destino(texto: str, tramitacoes: list) -> dict:
    prompt = f"""Com base no histórico de tramitação e no texto do processo,
identifique:

- "proxima_unidade": sigla (COADI, SPI, GAEB, SCS, SAS, CPL, Jurídico, Outro)
- "precisa_bloco": true ou false (se o processo deve seguir em bloco)
- "assinatura_necessaria": cargo que precisa assinar (ex.: Coordenador COADI)

HISTÓRICO: {json.dumps(tramitacoes, ensure_ascii=False)}
TRECHO: {texto[:4000]}

Responda APENAS JSON.
"""
    fallback = {
        "proxima_unidade": "?",
        "precisa_bloco": False,
        "assinatura_necessaria": "?",
    }
    try:
        raw = _chamar(prompt, SYSTEM_ANALISTA, temperature=0.1)
        d = _extrair_json(raw)
        if not d:
            return fallback
        return {
            "proxima_unidade": d.get("proxima_unidade") or "?",
            "precisa_bloco": bool(d.get("precisa_bloco", False)),
            "assinatura_necessaria": d.get("assinatura_necessaria") or "?",
        }
    except Exception:
        return fallback