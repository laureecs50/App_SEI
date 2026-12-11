# contratos.py
# Gestão de contratos administrativos
# COADI / SPI / GAEB

import re
from datetime import date, datetime
from typing import Dict, List, Optional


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

def localizar_contrato(
    texto: str
):

    if not texto:
        return None

    m = REGEX_CONTRATO.search(
        texto
    )

    if not m:
        return None

    return m.group(1).strip()


# =====================================================
# ADITIVOS
# =====================================================

def localizar_aditivos(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_ADITIVO.findall(texto)
        )
    )


# =====================================================
# EMPRESA
# =====================================================

def localizar_empresa(
    texto: str
):

    linhas = texto.splitlines()

    palavras = [

        "ltda",

        "s/a",

        "eireli",

        "engenharia",

        "construtora",

        "consórcio",

        "consorcio",

        "serviços",

        "servicos",
    ]

    for linha in linhas:

        l = linha.lower()

        if any(
            p in l
            for p in palavras
        ):
            return linha.strip()

    return None


# =====================================================
# CNPJ
# =====================================================

def localizar_cnpjs(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_CNPJ.findall(texto)
        )
    )


# =====================================================
# VALORES
# =====================================================

def localizar_valores(
    texto: str
):

    if not texto:
        return []

    return sorted(
        set(
            REGEX_VALOR.findall(texto)
        )
    )


# =====================================================
# FISCAL
# =====================================================

def localizar_fiscal(
    texto: str
):

    linhas = texto.splitlines()

    palavras = [

        "fiscal do contrato",

        "fiscalização",

        "fiscalizacao",

        "gestor do contrato",
    ]

    for linha in linhas:

        l = linha.lower()

        if any(
            p in l
            for p in palavras
        ):

            return linha.strip()

    return None


# =====================================================
# VIGÊNCIA
# =====================================================

def possui_vigencia(
    texto: str
):

    if not texto:
        return False

    return bool(
        REGEX_VIGENCIA.search(texto)
    )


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

def status_contrato(
    texto: str
):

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

def tipo_contrato(
    texto: str
):

    t = (texto or "").lower()

    if "obra" in t:
        return "OBRA"

    if "engenharia" in t:
        return "ENGENHARIA"

    if "gases medicinais" in t:
        return "GASES MEDICINAIS"

    if "equipamento" in t:
        return "EQUIPAMENTO"

    if "manutenção" in t:
        return "MANUTENCAO"

    if "manutencao" in t:
        return "MANUTENCAO"

    return "GERAL"


# =====================================================
# ALERTAS
# =====================================================

def gerar_alertas(
    dados: Dict
):

    alertas = []

    if not dados["contrato"]:

        alertas.append(
            "Contrato não identificado."
        )

    if not dados["empresa"]:

        alertas.append(
            "Empresa não identificada."
        )

    if not dados["cnpjs"]:

        alertas.append(
            "CNPJ não identificado."
        )

    if not dados["fiscal"]:

        alertas.append(
            "Fiscal não identificado."
        )

    if not dados["vigencia"]:

        alertas.append(
            "Vigência não localizada."
        )

    return alertas


# =====================================================
# RESUMO
# =====================================================

def analisar_contrato(
    texto: str,
    numero_processo: str = ""
):

    dados = {

        "numero_processo":
            numero_processo,

        "contrato":
            localizar_contrato(texto),

        "empresa":
            localizar_empresa(texto),

        "cnpjs":
            localizar_cnpjs(texto),

        "aditivos":
            localizar_aditivos(texto),

        "fiscal":
            localizar_fiscal(texto),

        "valores":
            localizar_valores(texto),

        "vigencia":
            possui_vigencia(texto),

        "situacao":
            status_contrato(texto),

        "tipo":
            tipo_contrato(texto),
    }

    dados["alertas"] = gerar_alertas(
        dados
    )

    return dados


# =====================================================
# DASHBOARD
# =====================================================

def resumo_dashboard(
    contratos: List[Dict]
):

    ativos = 0
    aditivados = 0
    encerrados = 0

    for contrato in contratos:

        status = contrato.get(
            "situacao",
            ""
        )

        if status == "ATIVO":
            ativos += 1

        elif status == "ADITIVADO":
            aditivados += 1

        elif status == "ENCERRADO":
            encerrados += 1

    return {

        "total":
            len(contratos),

        "ativos":
            ativos,

        "aditivados":
            aditivados,

        "encerrados":
            encerrados,
    }