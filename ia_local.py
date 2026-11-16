# ia_local.py — Comunicação com o Ollama (e fallback Gemini)
import json
import os
import re
import requests
from banco import get_config

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")

def _extrair_json(texto: str) -> dict:
    """Extrai o primeiro objeto JSON válido de uma resposta de IA."""
    if not texto:
        return {}
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", texto, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    inicio = texto.find("{")
    fim = texto.rfind("}")
    if inicio >= 0 and fim > inicio:
        try:
            return json.loads(texto[inicio:fim+1])
        except json.JSONDecodeError:
            pass
    return {}

def _chamar_ollama(prompt: str, system_prompt: str) -> dict:
    payload = {
        "model": OLLAMA_MODEL,
        "system": system_prompt,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2},
    }
    try:
        r = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=300)
        r.raise_for_status()
        return _extrair_json(r.json().get("response", ""))
    except Exception as e:
        print(f"⚠️ Ollama falhou: {e}")
        return {}

def _chamar_gemini(prompt: str, system_prompt: str) -> dict:
    chave = get_config("gemini_api_key")
    if not chave:
        return {}
    modelo = get_config("gemini_model", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={chave}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    try:
        r = requests.post(url, json=payload, timeout=120)
        r.raise_for_status()
        texto = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return _extrair_json(texto)
    except Exception as e:
        print(f"⚠️ Gemini falhou: {e}")
        return {}

def _chamar_ia(prompt: str, system_prompt: str) -> dict:
    """Tenta Ollama, se falhar tenta Gemini."""
    res = _chamar_ollama(prompt, system_prompt)
    if not res:
        print("🔁 Tentando Gemini como fallback...")
        res = _chamar_gemini(prompt, system_prompt)
    return res

# ------------------------------------------------------------------
# FUNÇÕES EXPORTADAS PARA O ANALISADOR
# ------------------------------------------------------------------
def resumir_processo(texto: str) -> dict:
    system = (
        "Você é um analista do setor COADI-SPI-GAEB. Analise o texto do processo e responda em JSON "
        "com as chaves: resumo (string), tema (string), urgencia (string), proximos_passos (string), "
        "erros_encontrados (string), resolvivel_no_setor (string), fora_do_setor (string)."
    )
    prompt = f"Analise o seguinte texto de um processo SEI:\n\n{texto[:12000]}"
    res = _chamar_ia(prompt, system)
    
    # Fallback de segurança para não quebrar o app.py
    return {
        "resumo": res.get("resumo", "Análise indisponível."),
        "tema": res.get("tema", "Não identificado"),
        "urgencia": res.get("urgencia", "Normal"),
        "proximos_passos": res.get("proximos_passos", "Verificar manualmente."),
        "erros_encontrados": res.get("erros_encontrados", "Nenhum"),
        "resolvivel_no_setor": res.get("resolvivel_no_setor", "—"),
        "fora_do_setor": res.get("fora_do_setor", "—"),
    }

def sugerir_destino(texto: str, tramitacoes: list) -> dict:
    system = (
        "Você é um analista do setor COADI-SPI-GAEB. Com base no texto, sugira o destino do processo. "
        "Responda em JSON com as chaves: proxima_unidade (string), assinatura_necessaria (string), precisa_bloco (boolean)."
    )
    hist = "\n".join([f"- {t['unidade']} ({t['tipo']})" for t in tramitacoes])
    prompt = f"Texto do processo:\n{texto[:8000]}\n\nHistórico de tramitações:\n{hist}\n\nPara onde deve ir?"
    res = _chamar_ia(prompt, system)
    
    return {
        "proxima_unidade": res.get("proxima_unidade", "Verificar manualmente"),
        "assinatura_necessaria": res.get("assinatura_necessaria", "Verificar manualmente"),
        "precisa_bloco": bool(res.get("precisa_bloco", False)),
    }

def gerar_minuta(tipo: str, dados: dict, contexto: str, modelo_base: str) -> str:
    """Gera a minuta do despacho."""
    if modelo_base:
        # Se temos um modelo oficial importado, pede para a IA preencher
        system = f"Você é um assistente do SEI. Preencha o modelo abaixo com os dados fornecidos, mantendo o formato oficial. Modelo:\n\n{modelo_base}"
    else:
        system = "Você é um assistente do SEI. Gere uma minuta de despacho formal, citando o número do processo e os dados fornecidos."

    prompt = f"Dados do Processo:\n{json.dumps(dados, ensure_ascii=False, indent=2)}\n\nContexto/Próximos passos:\n{contexto}\n\nGere o texto da minuta:"
    
    # Para minutas, chamamos sem 'format=json' porque queremos texto puro
    payload = {
        "model": OLLAMA_MODEL,
        "system": system,
        "prompt": prompt,
        "stream": False,
    }
    try:
        r = requests.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=300)
        r.raise_for_status()
        return r.json().get("response", "").strip()
    except Exception:
        return f"[MINUTA GERADA AUTOMATICAMENTE]\nProcesso: {dados.get('numero_processo', '')}\nDestino: {dados.get('destino', '')}\nAssinatura: {dados.get('assinatura', '')}"