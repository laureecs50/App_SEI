# contratos.py
# Gestão de contratos administrativos
# COADI / SPI / GAEB

import re
from datetime import date, datetime
from typing import Dict, List, Optional

from utils import (
    extrair_empresa,
    extrair_fiscais,
    extrair_valores,
    parse_valor_monetario,
)


# =====================================================
# REGEX
# =====================================================

REGEX_CONTRATO = re.compile(
    r"(?:contrato)\s*(?:n[º°o.]*)?\s*([\w\-\/\.]+)",
    re.IGNORECASE
)

REGEX_ADITIVO = re.compile(
    r"(?:aditivo)\s*(?:n[º°o.]*)?\s*([\w\-\/\.]+)",
    re.IGNORECASE
)

REGEX_CNPJ = re.compile(
    r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"
)

REGEX_VALOR = re.compile(
    r"R\$\s*[\d\.\,]+",
    re.IGNORECASE
)

REGEX_VIGENCIA = re.compile(
    r"vig[êe]ncia",
    re.IGNORECASE
)

REGEX_INTERVALO_VIGENCIA = re.compile(
    r"(?:vig[êe]ncia|validade\s+contratual)"
    r"[\s\S]{0,120}?"
    r"(\d{2}/\d{2}/\d{4})\s*(?:a|até|ate)\s*(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)


# =====================================================
# CONTRATO
# =====================================================

def localizar_contrato(texto: str) -> Optional[str]:
    """
    Extrai o número do contrato.
    CORREÇÃO: remove pontuação final do match (ex.: '123/2024.' → '123/2024')
    e exige ao menos um dígito no capture (evita capturar 'de', 'para' etc.).
    """
    if not texto:
        return None
    # Exige dígito no número do contrato
    padrao = re.compile(
        r"(?:contrato)\s*(?:n[º°o.]*)?\s*([\w\-/\.]*\d[\w\-/\.]*)",
        re.IGNORECASE,
    )
    m = padrao.search(texto)
    if not m:
        return None
    return m.group(1).strip(" .,;:-/")


# =====================================================
# ADITIVOS
# =====================================================

def localizar_aditivos(texto: str) -> List[str]:
    """
    Extrai números de aditivos.
    CORREÇÃO: remove pontuação final e exige dígito.
    """
    if not texto:
        return []
    padrao = re.compile(
        r"(?:aditivo)\s*(?:n[º°o.]*)?\s*([\w\-/\.]*\d[\w\-/\.]*)",
        re.IGNORECASE,
    )
    return sorted({
        m.group(1).strip(" .,;:-/")
        for m in padrao.finditer(texto)
        if m.group(1).strip(" .,;:-/")
    })


# =====================================================
# EMPRESA
# =====================================================

def localizar_empresa(texto: str) -> Optional[str]:
    """
    CORREÇÃO: delega para utils.extrair_empresa, que usa regex rotulada
    (Contratada:, Empresa:, etc.) e só cai no fallback de linha se o rótulo
    não estiver presente. Antes retornava a linha inteira como nome.
    """
    if not texto:
        return None
    return extrair_empresa(texto)


# =====================================================
# CNPJ
# =====================================================

def localizar_cnpjs(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_CNPJ.findall(texto)))


# =====================================================
# VALORES
# =====================================================

def localizar_valores(texto: str) -> List[str]:
    """
    CORREÇÃO: ordena numericamente (não lexicograficamente).
    Antes 'R$ 1.234,56' vinha antes de 'R$ 9,00'.
    """
    if not texto:
        return []
    valores = extrair_valores(texto)
    return sorted(valores, key=lambda v: parse_valor_monetario(v))


# =====================================================
# FISCAL
# =====================================================

def localizar_fiscal(texto: str) -> Optional[str]:
    """
    CORREÇÃO: delega para utils.extrair_fiscais, que usa regex rotulada
    (Fiscal:, Gestor do contrato:, Fiscalização:) e extrai apenas o nome.
    Antes retornava a linha inteira (ex.: 'A fiscalização do contrato será
    exercida por...').
    """
    if not texto:
        return None
    fiscais = extrair_fiscais(texto)
    if not fiscais:
        return None
    return fiscais[0].get("nome")


# =====================================================
# VIGÊNCIA
# =====================================================

def possui_vigencia(texto: str) -> bool:
    if not texto:
        return False
    return bool(REGEX_VIGENCIA.search(texto))


def avaliar_vigencia(
    texto: str,
    hoje: Optional[date] = None,
) -> Dict[str, str]:
    """Classifica apenas intervalos explícitos, sem tratar a indicação como prova."""
    atual = hoje or date.today()
    intervalos = []
    for correspondencia in REGEX_INTERVALO_VIGENCIA.finditer(texto or ""):
        try:
            inicio = datetime.strptime(
                correspondencia.group(1),
                "%d/%m/%Y",
            ).date()
            fim = datetime.strptime(
                correspondencia.group(2),
                "%d/%m/%Y",
            ).date()
        except ValueError:
            continue
        intervalos.append((inicio, fim, correspondencia))

    mencao_encerramento = bool(
        re.search(r"rescis|encerramento", texto or "", re.IGNORECASE)
    )
    if mencao_encerramento:
        return {
            "status": "REVISAR_HISTORICO",
            "fim_vigencia": "",
            "evidencia": "Há menção a encerramento ou rescisão nos documentos.",
        }
    if not intervalos:
        return {
            "status": "NAO_CONFIRMADA",
            "fim_vigencia": "",
            "evidencia": "Não foi identificado intervalo explícito de vigência.",
        }

    _, fim, correspondencia = max(intervalos, key=lambda item: item[1])
    trecho = (texto or "")[
        max(0, correspondencia.start() - 80):correspondencia.end() + 80
    ].replace("\n", " ").strip()
    return {
        "status": (
            "POSSIVELMENTE_VIGENTE"
            if fim >= atual
            else "POSSIVELMENTE_EXPIRADO"
        ),
        "fim_vigencia": fim.strftime("%d/%m/%Y"),
        "evidencia": trecho,
    }


# =====================================================
# SITUAÇÃO
# =====================================================

def status_contrato(texto: str) -> str:
    t = (texto or "").lower()
    if "rescis" in t:
        return "RESCINDIDO"
    if "encerramento" in t:
        return "ENCERRADO"
    if "aditivo" in t:
        return "ADITIVADO"
    return "ATIVO"


# =====================================================
# TIPO
# =====================================================

def tipo_contrato(texto: str) -> str:
    t = (texto or "").lower()
    if "obra" in t:
        return "OBRA"
    if "engenharia" in t:
        return "ENGENHARIA"
    if "gases medicinais" in t:
        return "GASES MEDICINAIS"
    if "equipamento" in t:
        return "EQUIPAMENTO"
    if "manutenção" in t or "manutencao" in t:
        return "MANUTENCAO"
    return "GERAL"


# =====================================================
# ALERTAS
# =====================================================

def gerar_alertas(dados: Dict) -> List[str]:
    """
    CORREÇÃO: o alerta de vigência agora usa `avaliar_vigencia` (verifica
    intervalo explícito) em vez de `possui_vigencia` (que só checa a palavra
    'vigência', gerando falso negativo em 'vigência: a definir').
    """
    alertas = []
    if not dados.get("contrato"):
        alertas.append("Contrato não identificado.")
    if not dados.get("empresa"):
        alertas.append("Empresa não identificada.")
    if not dados.get("cnpjs"):
        alertas.append("CNPJ não identificado.")
    if not dados.get("fiscal"):
        alertas.append("Fiscal não identificado.")

    # CORREÇÃO: verifica o intervalo real, não apenas a palavra
    vig = dados.get("vigencia_status") or {}
    if vig.get("status") == "NAO_CONFIRMADA":
        alertas.append("Intervalo de vigência não confirmado nos autos.")
    elif vig.get("status") == "REVISAR_HISTORICO":
        alertas.append("Há menção a rescisão/encerramento; revisar histórico de vigência.")
    elif vig.get("status") == "POSSIVELMENTE_EXPIRADO":
        alertas.append(
            f"Vigência possivelmente expirada (fim em {vig.get('fim_vigencia', '?')})."
        )

    return alertas


# =====================================================
# RESUMO
# =====================================================

def analisar_contrato(
    texto: str,
    numero_processo: str = "",
) -> Dict:
    """
    Analisa o contrato no texto.
    CORREÇÃO: inclui `vigencia_status` (resultado de avaliar_vigencia) para
    que gerar_alertas possa decidir com base no intervalo real.
    """
    vigencia_info = avaliar_vigencia(texto)

    dados = {
        "numero_processo": numero_processo,
        "contrato": localizar_contrato(texto),
        "empresa": localizar_empresa(texto),
        "cnpjs": localizar_cnpjs(texto),
        "aditivos": localizar_aditivos(texto),
        "fiscal": localizar_fiscal(texto),
        "valores": localizar_valores(texto),
        "vigencia": possui_vigencia(texto),
        "vigencia_status": vigencia_info,
        "situacao": status_contrato(texto),
        "tipo": tipo_contrato(texto),
    }

    dados["alertas"] = gerar_alertas(dados)
    return dados


# =====================================================
# DASHBOARD
# =====================================================

def resumo_dashboard(contratos: List[Dict]) -> Dict:
    """
    CORREÇÃO: inclui bucket `rescisos` (antes RESCINDIDO não era contado,
    fazendo `total != soma dos buckets`).
    """
    ativos = 0
    aditivados = 0
    encerrados = 0
    rescisos = 0
    for contrato in contratos:
        status = contrato.get("situacao", "")
        if status == "ATIVO":
            ativos += 1
        elif status == "ADITIVADO":
            aditivados += 1
        elif status == "ENCERRADO":
            encerrados += 1
        elif status == "RESCINDIDO":
            rescisos += 1
    return {
        "total": len(contratos),
        "ativos": ativos,
        "aditivados": aditivados,
        "encerrados": encerrados,
        "rescisos": rescisos,
    }