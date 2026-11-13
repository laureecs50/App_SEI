# utils.py — helpers do projeto
import re
from datetime import datetime

# Aceita os dois formatos de processo:
#   12345.678901/2024-01      (5 dígitos, processo federal)
#   00610027.002850/2026-12   (8 dígitos, SEI-RN)
#   e também sem máscara (só dígitos)
REGEX_PROCESSO = re.compile(
    r"\b\d{5,8}\.?\d{6}/?\d{4}-?\d{2}\b"
)
REGEX_ID_DOC = re.compile(r"id_documento[=:](\d+)", re.IGNORECASE)
REGEX_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
REGEX_VALOR = re.compile(r"R\$\s?[\d\.]+,\d{2}")


def _normalizar_processo(txt: str) -> str:
    """
    Normaliza o número do processo.
    Formatos aceitos:
      - 5 + 6 + 4 + 2  (federal)      -> NNNNN.NNNNNN/AAAA-DD
      - 8 + 6 + 4 + 2  (SEI-RN)       -> NNNNNNNN.NNNNNN/AAAA-DD
    """
    so = re.sub(r"\D", "", txt)
    if len(so) == 17:  # 5+6+4+2
        return f"{so[:5]}.{so[5:11]}/{so[11:15]}-{so[15:]}"
    if len(so) == 20:  # 8+6+4+2 (SEI-RN)
        return f"{so[:8]}.{so[8:14]}/{so[14:18]}-{so[18:]}"
    return txt


def extrair_numero_processo(texto: str) -> str | None:
    if not texto:
        return None
    m = REGEX_PROCESSO.search(texto)
    if not m:
        return None
    return _normalizar_processo(m.group(0))


def extrair_ids_documento(texto: str) -> list[str]:
    return sorted(set(REGEX_ID_DOC.findall(texto or "")))


def extrair_cnpjs(texto: str) -> list[str]:
    return sorted(set(REGEX_CNPJ.findall(texto or "")))


def extrair_valores(texto: str) -> list[str]:
    return sorted(set(REGEX_VALOR.findall(texto or "")))


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def formatar_data_br(iso: str) -> str:
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return iso