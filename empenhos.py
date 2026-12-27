# empenhos.py
# Gestão de Empenhos, Notas Fiscais, Liquidações, Atesto, Despacho, RRE e Pagamentos
# COADI / SPI / GAEB — SESAP-RN
# ------------------------------------------------------------------
# Preserva as funções originais e acrescenta:
#   - extratores para NFS, Liquidação, Ordem Bancária, Atesto,
#     Despacho Decisório, RRE CAIXA e Autorização de Desbloqueio
#   - classificação por fonte: OGU (repasse) vs OGE (contrapartida)
#   - consolidação de pagamentos do contrato (total pago, saldo,
#     percentual pago, totais por fonte e por tipo)
#   - validação cruzada e alertas de divergência
# ------------------------------------------------------------------

import re
import time
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests


# ==============================================================================
# PADRÕES ORIGINAIS (preservados)
# ==============================================================================

REGEX_EMPENHO = re.compile(r"\b\d{4}\s?NE\s?\d+\b", re.IGNORECASE)
REGEX_SUBEMPENHO = re.compile(r"\b\d{4}SE\d+\b", re.IGNORECASE)
REGEX_OB = re.compile(
    r"(?:OB|Ordem Bancária|Ordem Bancaria)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)
REGEX_VALOR = re.compile(r"R\$\s*[\d\.]+(?:,\d{2})?", re.IGNORECASE)
REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")
REGEX_LIQUIDACAO = re.compile(r"liquida[cç][aã]o", re.IGNORECASE)

_SINAIS_PAGAMENTO = [
    "pagamento efetuado", "pagamento realizado", "valor pago",
    "crédito efetuado", "credito efetuado", "comprovante de pagamento",
    "ordem bancária paga", "ordem bancaria paga",
]

# CORREÇÃO: padrão de cancelamento de empenho
REGEX_CANCELAMENTO_EMPENHO = re.compile(
    r"(?:empenho\s+(?:foi\s+)?(?:cancelado|anulado|estornado)|"
    r"cancelamento\s+do\s+empenho|anula[çc][ãa]o\s+do\s+empenho|"
    r"estorno\s+de\s+empenho)",
    re.IGNORECASE,
)


# ==============================================================================
# NOVOS PADRÕES
# ==============================================================================

REGEX_NF = re.compile(
    r"\b(?:nota\s*fiscal|nf(?:-?e)?)\s*(?:n[ºo.]?\s*)?(\d{1,9})",
    re.IGNORECASE,
)
REGEX_NFS = re.compile(
    r"\bNFS\s*(?:n[ºo.]?\s*)?(\d{1,9})",
    re.IGNORECASE,
)
REGEX_NFS_NUM = re.compile(
    r"Tipo\s+Documento\s+Nota\s+Fiscal\s+Servi[çc]o\s+N[úu]mero\s+(\d{1,9})",
    re.IGNORECASE,
)
REGEX_NF_COMPOSTA = re.compile(
    r"\b(\d{4,9})/([A-ZÁÉÍÓÚÂÊÔÃÕÇ]+)/(\d{4})\b",
    re.IGNORECASE,
)
REGEX_CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
# CORREÇÃO: regex de empresa com CNPJ opcional entre o rótulo e o nome da empresa,
# sem atravessar quebra de linha (só espaço/tab entre palavras do nome)
REGEX_EMPRESA = re.compile(
    r"(?:empresa|fornecedor|credor|contratad[ao]|prestador(?:\s+de\s+servi[çc]o)?|favorecido)"
    r"[ \t]*[:\-]?[ \t]*"
    r"(?:\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}[ \t]+)?"
    r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç \t\.\-&]{4,90})",
    re.IGNORECASE,
)

# Regex alternativo: nome da empresa seguido de CNPJ entre parênteses ou hífen
REGEX_EMPRESA_CNPJ = re.compile(
    r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s\.\-&]{4,90}?)"
    r"\s*[-–(]\s*CNPJ\s*[:\-]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})",
    re.IGNORECASE,
)

# Palavras que indicam início de outro campo — cortam o nome da empresa
_PALAVRAS_CORTE_EMPRESA = re.compile(
    r"\b(?:Valor|Data|CNPJ|CPF|Processo|Proc|Observa[çc][ãa]o|Situa[çc][ãa]o|"
    r"Compet[êe]ncia|Atestador|Gest[ãa]o|Unidade|Favorecido|Empenho|Nota|"
    r"Contrato|Medi[çc][ãa]o|Per[íi]odo|Vig[êe]ncia|Total|Endere[çc]o)\b",
    re.IGNORECASE,
)

REGEX_VALOR_SIMPLES = re.compile(r"R\$\s*([\d\.]+,\d{2})", re.IGNORECASE)
REGEX_PROCESSO_ADM = re.compile(
    r"Proc(?:esso)?\s*(?:n[º°]?)?\s*[:\-]?\s*(\d{5}\.\d{6}/\d{4}-\d{2})",
    re.IGNORECASE,
)
REGEX_CONTRATO_REPASSE = re.compile(
    r"Contrato\s+de\s+Repasse\s+(?:OGU\s+)?([A-Z]{2}\s*\d{6}/\d{4})",
    re.IGNORECASE,
)
REGEX_OPERACAO = re.compile(
    r"(?:N[º°]\s*)?Opera[cç][ãa]o\s*[:\-]?\s*(\d{6,8}-\d{2})",
    re.IGNORECASE,
)
REGEX_CONTA_VINCULADA = re.compile(
    r"Conta\s+Vinculada\s*[:\-]?\s*([\d\.\-]+)",
    re.IGNORECASE,
)
REGEX_REPASSE = re.compile(
    r"Repasse\s*[:\-]?\s*R\$\s*([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_CONTRAPARTIDA = re.compile(
    r"Contrapartida\s*[:\-]?\s*R\$\s*([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_RENDIMENTOS = re.compile(
    r"Rendimentos\s*[:\-]?\s*R\$\s*([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_TOTAL_AUTORIZADO = re.compile(
    r"Total\s+autorizado\s*[:\-]?\s*R\$\s*([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_RETENCAO = re.compile(
    r"(INSS|ISS|IRRF|CSLL|PIS|COFINS|Previd[êe]ncia)\s+"
    r"([\d\.]+,\d{2})\s+(\d{1,2},\d{2})\s+([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_FONTE_RECURSO = re.compile(r"\b(\d\.\d\.\d{2}\.\d{6})\b")
REGEX_OB_VALOR = re.compile(
    r"Ordem\s+Banc[áa]ria\s+(\d{4}OB\d+).*?"
    r"Valor\s+Principal\s+([\d\.]+,\d{2})",
    re.IGNORECASE | re.DOTALL,
)
REGEX_NOTA_LANCAMENTO = re.compile(r"\b(2026NL\d+)\s+(\d{2}/\d{2}/\d{4})")
REGEX_DESPESA_CERTIFICADA = re.compile(
    r"Despesa\s+Certificada\s+(\d{4}CE\d+)",
    re.IGNORECASE,
)
REGEX_UNIDADE_GESTORA = re.compile(
    r"Unidade\s+Gestora\s+(\d{6})\s+([^\n]+)",
    re.IGNORECASE,
)
REGEX_GESTAO = re.compile(r"Gest[ãa]o\s+(\d{5})\s+([^\n]+)", re.IGNORECASE)
REGEX_SITUACAO_NFS = re.compile(r"Situa[çc][ãa]o\s+(\w+)", re.IGNORECASE)
REGEX_ATESTADOR = re.compile(
    r"Atestador\s+([\d\.\-]+)\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s]+)",
    re.IGNORECASE,
)
REGEX_COMPETENCIA = re.compile(r"Compet[êe]ncia\s+(\d{2}/\d{4})", re.IGNORECASE)
REGEX_ATESTO_CONTRATO = re.compile(
    r"N[ÚU]MERO\s+DO\s+CONTRATO\s+([\d/]+(?:-[A-Z]+)?)",
    re.IGNORECASE,
)
REGEX_ATESTO_PRESTADOR = re.compile(
    r"PRESTADOR\s+DE\s+SERVI[ÇC]O\s+(.+?)(?=CNPJ|\Z)",
    re.IGNORECASE | re.DOTALL,
)
REGEX_ATESTO_SERVICO = re.compile(
    r"SERVI[ÇC]O\s+PRESTADO\s+(.+?)(?=BOLETIM|\Z)",
    re.IGNORECASE | re.DOTALL,
)
REGEX_ATESTO_MEDICAO = re.compile(
    r"BOLETIM\s+DE\s+MEDI[ÇC][ÃA]O\s+(.+?)(?=VALOR|\Z)",
    re.IGNORECASE | re.DOTALL,
)
REGEX_ATESTO_VALOR = re.compile(
    r"VALOR\s+DA\s+MEDI[ÇC][ÃA]O\s+R\$\s*([\d\.]+,\d{2})",
    re.IGNORECASE,
)
REGEX_ATESTO_NF = re.compile(
    r"N[ÚU]MERO\s+DA\s+NOTA\s+FISCAL\s+([\d/]+(?:/[A-Z]+/\d{4})?)",
    re.IGNORECASE,
)
REGEX_ATESTO_PERIODO = re.compile(
    r"PER[ÍI]ODO\s+DO\s+SERVI[ÇC]O\s+(\d{2}/\d{2}/\d{4})\s+A\s+(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)
REGEX_DOC_SEI = re.compile(r"\((\d{6,9})\)")
REGEX_DESPACHO_NUM = re.compile(
    r"Despacho\s+Decis[óo]rio\s+n[º°]?\s*([\d]+/\d{4}/[A-Z]+)",
    re.IGNORECASE,
)
REGEX_DESPACHO_PROCESSO = re.compile(
    r"Processo\s+n[º°]?\s*(\d{5}\.\d{6}/\d{4}-\d{2})",
    re.IGNORECASE,
)
REGEX_DESPACHO_INTERESSADO = re.compile(
    r"Interessado\s*:\s*(.+?)(?=\n|Trata-se|\Z)",
    re.IGNORECASE | re.DOTALL,
)
REGEX_DESPACHO_CONTRATO = re.compile(
    r"Contrato\s+n[º°]?\s*([\d/]+(?:-[A-Z]+)?)",
    re.IGNORECASE,
)
REGEX_DESPACHO_MEDICAO = re.compile(
    r"(\d{1,2})[ªa]\s*\(?[A-Za-z]+\)?\s*Medi[çc][ãa]o",
    re.IGNORECASE,
)
REGEX_DESPACHO_RELATORIO = re.compile(
    r"Relat[óo]rio\s+de\s+Conformidade\s+(\d+)\s*\(id\s*(\d+)\)",
    re.IGNORECASE,
)
REGEX_DESPACHO_UNIDADE = re.compile(
    r"remessa\s+[àa]\s+([A-Z]+)",
    re.IGNORECASE,
)
REGEX_DESPACHO_DECISAO = re.compile(
    r"\b(ACATO|HOMOLOGO|APROVO|AUTORIZO|DEFIRO|INDEFIRO)\b",
    re.IGNORECASE,
)
REGEX_DATA_TEXTUAL = re.compile(
    r"\b(\d{1,2})\s+de\s+(janeiro|fevereiro|mar[çc]o|abril|maio|junho|"
    r"julho|agosto|setembro|outubro|novembro|dezembro)\s+de\s+(\d{4})\b",
    re.IGNORECASE,
)
_MESES = {
    "janeiro": "01", "fevereiro": "02", "março": "03", "marco": "03",
    "abril": "04", "maio": "05", "junho": "06", "julho": "07",
    "agosto": "08", "setembro": "09", "outubro": "10",
    "novembro": "11", "dezembro": "12",
}


# ==============================================================================
# FUNÇÕES ORIGINAIS (preservadas)
# ==============================================================================

def localizar_empenhos(texto: str) -> List[str]:
    return sorted(set(m.group(0).strip() for m in REGEX_EMPENHO.finditer(texto or "")))


def localizar_subempenhos(texto: str) -> List[str]:
    return sorted(set(REGEX_SUBEMPENHO.findall(texto or "")))


def localizar_valores(texto: str) -> List[str]:
    return sorted(set(REGEX_VALOR.findall(texto or "")))


def localizar_datas(texto: str) -> List[str]:
    return sorted(set(REGEX_DATA.findall(texto or "")))


def localizar_ordens_bancarias(texto: str) -> List[str]:
    return sorted(set(REGEX_OB.findall(texto or "")))


def possui_liquidacao(texto: str) -> bool:
    return bool(REGEX_LIQUIDACAO.search(texto or ""))


def possui_pagamento(texto: str) -> bool:
    t = (texto or "").lower()
    return any(s in t for s in _SINAIS_PAGAMENTO)


def empenho_cancelado(texto: str) -> bool:
    """CORREÇÃO: verifica se há menção a cancelamento/anulação/estorno de empenho."""
    return bool(REGEX_CANCELAMENTO_EMPENHO.search(texto or ""))


def status_empenho(texto: str) -> str:
    """CORREÇÃO: verifica cancelamento antes de PAGO/LIQUIDADO."""
    if empenho_cancelado(texto):
        return "CANCELADO"
    if possui_pagamento(texto):
        return "PAGO"
    if possui_liquidacao(texto):
        return "LIQUIDADO"
    if localizar_empenhos(texto):
        return "EMPENHADO"
    return "SEM EMPENHO"


def gerar_alertas(dados: Dict) -> List[str]:
    alertas = []
    if not dados["empenhos"]:
        alertas.append("Nenhum empenho identificado.")
    if dados.get("status") == "CANCELADO":
        alertas.append("Empenho cancelado/anulado/estornado identificado nos autos.")
    if dados["empenhos"] and not dados["liquidado"] and dados.get("status") != "CANCELADO":
        alertas.append("Empenho sem liquidação.")
    if dados["liquidado"] and not dados["pago"]:
        alertas.append("Liquidação sem pagamento.")
    return alertas


def consolidar_empenhos(texto: str) -> List[Dict]:
    resultado = []
    for numero in localizar_empenhos(texto):
        resultado.append({
            "numero": numero,
            "valor": localizar_valores(texto),
            "datas": localizar_datas(texto),
            "liquidado": possui_liquidacao(texto),
            "pago": possui_pagamento(texto),
            "ordens_bancarias": localizar_ordens_bancarias(texto),
            "status": status_empenho(texto),
        })
    return resultado


def analisar_empenho(texto: str, numero_processo: str = ""):
    dados = {
        "numero_processo": numero_processo,
        "empenhos": localizar_empenhos(texto),
        "subempenhos": localizar_subempenhos(texto),
        "ordens_bancarias": localizar_ordens_bancarias(texto),
        "valores": localizar_valores(texto),
        "datas": localizar_datas(texto),
        "liquidado": possui_liquidacao(texto),
        "pago": possui_pagamento(texto),
        "status": status_empenho(texto),
    }
    dados["possui_empenho"] = bool(dados["empenhos"])
    dados["alertas"] = gerar_alertas(dados)
    return dados


def resumo_dashboard(elementos: List[Dict]) -> Dict:
    pagos = liquidados = empenhados = sem_empenho = cancelados = 0
    for item in elementos:
        status = item.get("status", "")
        if status == "PAGO":
            pagos += 1
        elif status == "LIQUIDADO":
            liquidados += 1
        elif status == "EMPENHADO":
            empenhados += 1
        elif status == "SEM EMPENHO":
            sem_empenho += 1
        elif status == "CANCELADO":
            cancelados += 1
    return {
        "total": len(elementos),
        "pagos": pagos,
        "liquidados": liquidados,
        "empenhados": empenhados,
        "sem_empenho": sem_empenho,
        "cancelados": cancelados,
    }


# ==============================================================================
# NORMALIZAÇÃO / PARSING
# ==============================================================================

def _norm(texto: Any) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).casefold().strip()


def _parse_valor_br(valor_str: str) -> float:
    """
    Converte 'R$ 1.234,56' ou '1,234.56' para float.
    CORREÇÃO: trata ambos formatos BR e US.
    """
    try:
        s = str(valor_str).replace("R$", "").strip()
        if "," in s and "." in s:
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        return float(s.strip())
    except (ValueError, TypeError):
        return 0.0


def _parse_data_br(data_str: str) -> Optional[str]:
    try:
        dt = datetime.strptime(data_str, "%d/%m/%Y")
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def _parse_data_textual(texto: str) -> Optional[str]:
    m = REGEX_DATA_TEXTUAL.search(texto or "")
    if not m:
        return None
    dia, mes, ano = m.group(1), m.group(2).casefold(), m.group(3)
    mes_num = _MESES.get(mes)
    if not mes_num:
        return None
    return f"{ano}-{mes_num}-{int(dia):02d}"


def _normalizar_competencia(nf_composta: str) -> str:
    m = REGEX_NF_COMPOSTA.search(nf_composta or "")
    if not m:
        return ""
    mes = _MESES.get(m.group(2).casefold())
    if not mes:
        return ""
    return f"{mes}/{m.group(3)}"


def _extrair_valor_e_data_proximos(texto: str, pos_inicio: int, pos_fim: int) -> Dict[str, Any]:
    inicio = max(0, pos_inicio - 300)
    fim = min(len(texto), pos_fim + 300)
    contexto = texto[inicio:fim]
    valor_m = REGEX_VALOR_SIMPLES.search(contexto)
    data_m = REGEX_DATA.search(contexto)
    return {
        "valor": _parse_valor_br(valor_m.group(1)) if valor_m else 0.0,
        "valor_texto": valor_m.group(1) if valor_m else "",
        "data": _parse_data_br(data_m.group(0)) if data_m else None,
        "data_texto": data_m.group(0) if data_m else "",
    }


# ==============================================================================
# CLASSIFICAÇÃO POR FONTE (OGU vs OGE)
# ==============================================================================

FONTE_OGU = "OGU"
FONTE_OGE = "OGE"
FONTE_NAO_IDENTIFICADA = "NÃO IDENTIFICADA"

_FONTES_OGU_PREFIXOS = ("0.6.31.",)
_FONTES_OGE_PREFIXOS = ("1.5.00.",)
_EVENTO_CONTRAPARTIDA = "511004"
_EVENTOS_REPASSE = ("511007", "511006", "511001", "541003")


def classificar_fonte(
    fonte_recurso: str = "",
    evento: str = "",
    valor: float = 0.0,
    contrapartida_ref: float = 0.0,
    repasse_ref: float = 0.0,
) -> str:
    """
    Classifica a fonte de pagamento como OGU (repasse) ou OGE (contrapartida).
    Prioridade:
      1. Fonte de recurso (0.6.31.* -> OGU; 1.5.00.* -> OGE)
      2. Evento de lançamento (511004 -> OGE; 511007/511006/511001 -> OGU)
      3. Valor (bate com contrapartida_ref -> OGE; bate com repasse_ref -> OGU)
    """
    fr = str(fonte_recurso or "").strip()
    ev = str(evento or "").strip()

    if fr:
        if any(fr.startswith(p) for p in _FONTES_OGU_PREFIXOS):
            return FONTE_OGU
        if any(fr.startswith(p) for p in _FONTES_OGE_PREFIXOS):
            return FONTE_OGE

    if ev:
        if ev == _EVENTO_CONTRAPARTIDA:
            return FONTE_OGE
        if ev in _EVENTOS_REPASSE:
            return FONTE_OGU

    if valor and contrapartida_ref and abs(valor - contrapartida_ref) < 0.01:
        return FONTE_OGE
    if valor and repasse_ref and abs(valor - repasse_ref) < 0.01:
        return FONTE_OGU

    return FONTE_NAO_IDENTIFICADA


# ==============================================================================
# DETECÇÃO DE TIPO DE DOCUMENTO
# ==============================================================================

def detectar_tipo_documento(texto: str) -> str:
    t = (texto or "").casefold()
    if "relatório resumo do empreendimento" in t or "rre - relatório" in t:
        return "RRE_CAIXA"
    if "despacho decis" in t:
        return "DESPACHO_DECISORIO"
    if "atesto de servi" in t:
        return "ATESTO_SERVICO"
    if "nota fiscal servi" in t or "despesa certificada" in t:
        return "NFS"
    if "liquidação despesa" in t or "liquidacao despesa" in t:
        return "LIQUIDACAO"
    if "ordem bancária" in t or "ordem bancaria" in t:
        return "ORDEM_BANCARIA"
    if "autorização de desbloqueio" in t or "transferegov" in t:
        return "AUTORIZACAO_DESBLOQUEIO"
    if REGEX_EMPENHO.search(texto or ""):
        return "EMPENHO"
    return "OUTRO"


# ==============================================================================
# EXTRATORES ESPECÍFICOS
# ==============================================================================

def localizar_notas_fiscais(texto: str) -> List[str]:
    return sorted(set(REGEX_NF.findall(texto or "")))


def localizar_empresas(texto: str) -> List[Dict[str, str]]:
    texto = str(texto or "")
    empresas: List[Dict[str, str]] = []

    def _adicionar(nome: str, cnpj: str) -> None:
        nome = re.sub(r"\s+", " ", nome).strip(" .,-")
        corte = _PALAVRAS_CORTE_EMPRESA.search(nome)
        if corte:
            nome = nome[:corte.start()].strip(" .,-")
        if len(nome) < 5:
            return
        if any(_norm(e["nome"]) == _norm(nome) for e in empresas):
            return
        empresas.append({"nome": nome, "cnpj": cnpj})

    # 1. Rótulo + [CNPJ] + nome (REGEX_EMPRESA)
    for m in REGEX_EMPRESA.finditer(texto):
        _adicionar(m.group(1), "")

    # 2. Nome + CNPJ entre parênteses/hífen (REGEX_EMPRESA_CNPJ)
    for m in REGEX_EMPRESA_CNPJ.finditer(texto):
        _adicionar(m.group(1), m.group(2))

    # 3. CNPJ + nome (ex.: "27.607.675/0001-50 ENGEVAC ENGENHARIA LTDA")
    for m in REGEX_CNPJ.finditer(texto):
        inicio = m.end()
        resto = texto[inicio:inicio + 120]
        nome_m = re.match(
            r"\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s\.\-&]{4,90})",
            resto,
        )
        if nome_m:
            _adicionar(nome_m.group(1), m.group(0))

    return empresas


def extrair_empenhos_detalhado(texto: str) -> List[Dict[str, Any]]:
    texto = str(texto or "")
    empenhos: List[Dict[str, Any]] = []
    vistos = set()
    for m in REGEX_EMPENHO.finditer(texto):
        numero = re.sub(r"\s+", "", m.group(0))
        if numero in vistos:
            continue
        vistos.add(numero)
        info = _extrair_valor_e_data_proximos(texto, m.start(), m.end())
        empenhos.append({
            "numero": numero,
            "valor": info["valor"],
            "valor_texto": info["valor_texto"],
            "data": info["data"],
            "data_texto": info["data_texto"],
            "id_sei": "",
            "fonte": FONTE_NAO_IDENTIFICADA,
        })
    return empenhos


def extrair_notas_fiscais_detalhado(texto: str) -> List[Dict[str, Any]]:
    texto = str(texto or "")
    notas: List[Dict[str, Any]] = []
    vistos = set()
    for m in REGEX_NF.finditer(texto):
        numero = m.group(1)
        if numero in vistos:
            continue
        vistos.add(numero)
        info = _extrair_valor_e_data_proximos(texto, m.start(), m.end())
        notas.append({
            "numero": numero,
            "valor": info["valor"],
            "valor_texto": info["valor_texto"],
            "data": info["data"],
            "data_texto": info["data_texto"],
            "id_sei": "",
        })
    return notas


def extrair_metadados_transferegov(texto: str) -> Dict[str, Any]:
    texto = str(texto or "")
    meta: Dict[str, Any] = {
        "contrato_repasse": "",
        "operacao": "",
        "conta_vinculada": "",
        "repasse": 0.0,
        "contrapartida": 0.0,
        "rendimentos": 0.0,
        "total_autorizado": 0.0,
    }
    m = REGEX_CONTRATO_REPASSE.search(texto)
    if m:
        meta["contrato_repasse"] = m.group(1).strip()
    m = REGEX_OPERACAO.search(texto)
    if m:
        meta["operacao"] = m.group(1).strip()
    m = REGEX_CONTA_VINCULADA.search(texto)
    if m:
        meta["conta_vinculada"] = m.group(1).strip()
    m = REGEX_REPASSE.search(texto)
    if m:
        meta["repasse"] = _parse_valor_br(m.group(1))
    m = REGEX_CONTRAPARTIDA.search(texto)
    if m:
        meta["contrapartida"] = _parse_valor_br(m.group(1))
    m = REGEX_RENDIMENTOS.search(texto)
    if m:
        meta["rendimentos"] = _parse_valor_br(m.group(1))
    m = REGEX_TOTAL_AUTORIZADO.search(texto)
    if m:
        meta["total_autorizado"] = _parse_valor_br(m.group(1))
    return meta


def extrair_nfs(texto: str) -> Optional[Dict[str, Any]]:
    """
    Extrai dados da Nota Fiscal de Serviço (NFS).
    CORREÇÃO: gate case-insensitive (antes era 'Nota Fiscal Servi' case-sensitive).
    """
    texto = str(texto or "")
    texto_lower = texto.lower()
    if "nota fiscal servi" not in texto_lower and "nfs" not in texto_lower:
        return None

    nfs_m = REGEX_NFS_NUM.search(texto) or REGEX_NFS.search(texto)
    cnpj_m = REGEX_CNPJ.search(texto)
    valor_m = re.search(r"Valor\s+([\d\.]+,\d{2})", texto)
    emissao_m = re.search(r"Data\s+Emiss[ãa]o\s+(\d{2}/\d{2}/\d{4})", texto)
    apresentacao_m = re.search(r"Data\s+Apresenta[çc][ãa]o\s+(\d{2}/\d{2}/\d{4})", texto)
    aceite_m = re.search(r"Data\s+Aceite\s+(\d{2}/\d{2}/\d{4})", texto)
    vencimento_m = re.search(r"Data\s+Vencimento\s+(\d{2}/\d{2}/\d{4})", texto)
    proc_m = REGEX_PROCESSO_ADM.search(texto)
    obs_m = re.search(r"Observa[çc][ãa]o\s+(.+?)(?=Situa[çc][ãa]o|\Z)", texto, re.DOTALL)
    situacao_m = REGEX_SITUACAO_NFS.search(texto)
    atestador_m = REGEX_ATESTADOR.search(texto)
    competencia_m = REGEX_COMPETENCIA.search(texto)
    despesa_m = REGEX_DESPESA_CERTIFICADA.search(texto)
    ug_m = REGEX_UNIDADE_GESTORA.search(texto)
    gestao_m = REGEX_GESTAO.search(texto)
    lancamentos = [
        {"nota_lancamento": m.group(1), "data": m.group(2)}
        for m in REGEX_NOTA_LANCAMENTO.finditer(texto)
    ]

    return {
        "numero_nfs": nfs_m.group(1) if nfs_m else "",
        "cnpj_favorecido": cnpj_m.group(0) if cnpj_m else "",
        "valor": _parse_valor_br(valor_m.group(1)) if valor_m else 0.0,
        "data_emissao": _parse_data_br(emissao_m.group(1)) if emissao_m else None,
        "data_apresentacao": _parse_data_br(apresentacao_m.group(1)) if apresentacao_m else None,
        "data_aceite": _parse_data_br(aceite_m.group(1)) if aceite_m else None,
        "data_vencimento": _parse_data_br(vencimento_m.group(1)) if vencimento_m else None,
        "processo": proc_m.group(1) if proc_m else "",
        "observacao": re.sub(r"\s+", " ", obs_m.group(1)).strip() if obs_m else "",
        "situacao": situacao_m.group(1) if situacao_m else "",
        "atestador": {
            "documento": atestador_m.group(1) if atestador_m else "",
            "nome": atestador_m.group(2).strip() if atestador_m else "",
        } if atestador_m else None,
        "competencia": competencia_m.group(1) if competencia_m else "",
        "despesa_certificada": despesa_m.group(1) if despesa_m else "",
        "unidade_gestora": {
            "codigo": ug_m.group(1) if ug_m else "",
            "nome": ug_m.group(2).strip() if ug_m else "",
        } if ug_m else None,
        "gestao": {
            "codigo": gestao_m.group(1) if gestao_m else "",
            "nome": gestao_m.group(2).strip() if gestao_m else "",
        } if gestao_m else None,
        "notas_lancamento": lancamentos,
    }


def extrair_liquidacoes(texto: str) -> List[Dict[str, Any]]:
    texto = str(texto or "")
    liquidacoes = []
    blocos = re.split(r"(?=Liquidação\s+Despesa|Unidade\s+Gestora)", texto)
    for bloco in blocos:
        if "Nota Empenho" not in bloco and not REGEX_EMPENHO.search(bloco):
            continue
        ne_m = REGEX_EMPENHO.search(bloco)
        nl_m = re.search(r"\b(\d{4}NL\d+)\b", bloco)
        cnpj_m = REGEX_CNPJ.search(bloco)
        valor_m = re.search(r"([\d\.]+,\d{2})", bloco)
        nfs_m = REGEX_NFS.search(bloco)
        proc_m = REGEX_PROCESSO_ADM.search(bloco)
        ret_m = REGEX_RETENCAO.search(bloco)
        liquidacoes.append({
            "nota_liquidacao": nl_m.group(1) if nl_m else "",
            "nota_empenho": re.sub(r"\s+", "", ne_m.group(0)) if ne_m else "",
            "cnpj_favorecido": cnpj_m.group(0) if cnpj_m else "",
            "valor": _parse_valor_br(valor_m.group(1)) if valor_m else 0.0,
            "nfs": nfs_m.group(1) if nfs_m else "",
            "processo": proc_m.group(1) if proc_m else "",
            "retencao": {
                "tipo": ret_m.group(1) if ret_m else "",
                "base": _parse_valor_br(ret_m.group(2)) if ret_m else 0.0,
                "percentual": ret_m.group(3) if ret_m else "",
                "valor_retido": _parse_valor_br(ret_m.group(4)) if ret_m else 0.0,
            } if ret_m else None,
            "fonte": FONTE_NAO_IDENTIFICADA,
        })
    return liquidacoes


def extrair_lancamentos_por_empenho(texto: str) -> Dict[str, List[Dict[str, Any]]]:
    """
    Extrai lançamentos por empenho, deduplicando contrapartidas contábeis.
    Para cada empenho, pega apenas o evento 511004 (valor principal) e os
    eventos de retenção (521070/521079/521040). Os eventos 511007/511006/
    541003/511001 são contrapartidas contábeis do mesmo valor.
    """
    texto = str(texto or "")
    resultado: Dict[str, List[Dict[str, Any]]] = {}

    blocos = re.split(r"(?=Liquidação\s+Despesa|Unidade\s+Gestora)", texto)
    for bloco in blocos:
        ne_m = REGEX_EMPENHO.search(bloco)
        if not ne_m:
            continue
        ne = re.sub(r"\s+", "", ne_m.group(0))

        lanc_m = re.search(
            r"Lan[çc]amentos\s*(.+?)(?=P[áa]gina|Unidade\s+Gestora|\Z)",
            bloco,
            re.DOTALL | re.IGNORECASE,
        )
        if not lanc_m:
            continue
        secao = lanc_m.group(1)

        eventos_principais = {"511004"}
        eventos_retencao = {"521070", "521079", "521040"}

        for linha in secao.splitlines():
            linha = linha.strip()
            if not linha or not re.match(r"^\d{2}\s", linha):
                continue
            partes = linha.split()
            if len(partes) < 3:
                continue
            evento = partes[1] if len(partes) > 1 else ""
            if evento not in eventos_principais and evento not in eventos_retencao:
                continue
            valor_m = re.search(r"([\d\.]+,\d{2})\s*$", linha)
            valor = _parse_valor_br(valor_m.group(1)) if valor_m else 0.0
            fonte_m = REGEX_FONTE_RECURSO.search(linha)
            fonte_recurso = fonte_m.group(1) if fonte_m else ""
            lancamento = {
                "evento": evento,
                "valor": valor,
                "fonte_recurso": fonte_recurso,
                "fonte": classificar_fonte(
                    fonte_recurso=fonte_recurso, evento=evento, valor=valor
                ),
                "tipo": "principal" if evento in eventos_principais else "retencao",
            }
            resultado.setdefault(ne, []).append(lancamento)

    return resultado


def extrair_ordens_bancarias_detalhado(texto: str) -> List[Dict[str, Any]]:
    """
    Extrai Ordens Bancárias com número, valor, data, favorecido e
    tipo de pagamento (principal, retenção INSS, retenção ISS).
    """
    texto = str(texto or "")
    obs: List[Dict[str, Any]] = []
    vistos = set()

    for m in REGEX_OB_VALOR.finditer(texto):
        numero = m.group(1)
        if numero in vistos:
            continue
        vistos.add(numero)
        valor = _parse_valor_br(m.group(2))
        inicio = max(0, m.start() - 500)
        fim = min(len(texto), m.end() + 500)
        contexto = texto[inicio:fim]
        cnpj_m = REGEX_CNPJ.search(contexto)
        data_m = re.search(
            r"Data\s+(?:de\s+)?(?:Lan[çc]amento|Pagamento)\s+(\d{2}/\d{2}/\d{4})",
            contexto,
        )
        tipo_pag = "principal"
        ctx_lower = contexto.casefold()
        if "inss" in ctx_lower or "previd" in ctx_lower:
            tipo_pag = "retencao_inss"
        elif "iss" in ctx_lower or "municipio" in ctx_lower:
            tipo_pag = "retencao_iss"
        obs.append({
            "numero": numero,
            "valor": valor,
            "data": _parse_data_br(data_m.group(1)) if data_m else None,
            "data_texto": data_m.group(1) if data_m else "",
            "cnpj_favorecido": cnpj_m.group(0) if cnpj_m else "",
            "tipo_pagamento": tipo_pag,
            "fonte": FONTE_NAO_IDENTIFICADA,
        })
    return obs


def extrair_atesto(texto: str) -> Optional[Dict[str, Any]]:
    texto = str(texto or "")
    if "ATESTO DE SERVI" not in texto.upper():
        return None
    contrato_m = REGEX_ATESTO_CONTRATO.search(texto)
    prestador_m = REGEX_ATESTO_PRESTADOR.search(texto)
    servico_m = REGEX_ATESTO_SERVICO.search(texto)
    medicao_m = REGEX_ATESTO_MEDICAO.search(texto)
    valor_m = REGEX_ATESTO_VALOR.search(texto)
    nf_m = REGEX_ATESTO_NF.search(texto)
    periodo_m = REGEX_ATESTO_PERIODO.search(texto)
    cnpj_m = REGEX_CNPJ.search(texto)
    data_iso = _parse_data_textual(texto)
    fiscal_m = re.search(
        r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s]+?)\s+Engenheiro\s+Fiscal",
        texto,
    )
    docs_sei = [{"id": m.group(1)} for m in REGEX_DOC_SEI.finditer(texto)]
    return {
        "contrato": contrato_m.group(1).strip() if contrato_m else "",
        "prestador": re.sub(r"\s+", " ", prestador_m.group(1)).strip() if prestador_m else "",
        "cnpj": cnpj_m.group(0) if cnpj_m else "",
        "servico": re.sub(r"\s+", " ", servico_m.group(1)).strip() if servico_m else "",
        "boletim_medicao": re.sub(r"\s+", " ", medicao_m.group(1)).strip() if medicao_m else "",
        "valor_medicao": _parse_valor_br(valor_m.group(1)) if valor_m else 0.0,
        "numero_nf": nf_m.group(1).strip() if nf_m else "",
        "competencia_nf": _normalizar_competencia(nf_m.group(1)) if nf_m else "",
        "periodo_inicio": _parse_data_br(periodo_m.group(1)) if periodo_m else None,
        "periodo_fim": _parse_data_br(periodo_m.group(2)) if periodo_m else None,
        "data_atesto": data_iso,
        "fiscal": fiscal_m.group(1).strip() if fiscal_m else "",
        "documentos_sei": docs_sei,
    }


def extrair_despacho_decisorio(texto: str) -> Optional[Dict[str, Any]]:
    texto = str(texto or "")
    if "DESPACHO DECIS" not in texto.upper():
        return None
    num_m = REGEX_DESPACHO_NUM.search(texto)
    proc_m = REGEX_DESPACHO_PROCESSO.search(texto)
    int_m = REGEX_DESPACHO_INTERESSADO.search(texto)
    contrato_m = REGEX_DESPACHO_CONTRATO.search(texto)
    medicao_m = REGEX_DESPACHO_MEDICAO.search(texto)
    rel_m = REGEX_DESPACHO_RELATORIO.search(texto)
    unid_m = REGEX_DESPACHO_UNIDADE.search(texto)
    dec_m = REGEX_DESPACHO_DECISAO.search(texto)
    return {
        "numero_despacho": num_m.group(1) if num_m else "",
        "processo": proc_m.group(1) if proc_m else "",
        "interessado": re.sub(r"\s+", " ", int_m.group(1)).strip() if int_m else "",
        "contrato": contrato_m.group(1).strip() if contrato_m else "",
        "medicao": medicao_m.group(1) if medicao_m else "",
        "relatorio_conformidade": {
            "numero": rel_m.group(1) if rel_m else "",
            "id_sei": rel_m.group(2) if rel_m else "",
        } if rel_m else None,
        "unidade_destino": unid_m.group(1) if unid_m else "",
        "decisao": dec_m.group(1).upper() if dec_m else "",
    }


def extrair_rre(texto: str) -> Optional[Dict[str, Any]]:
    texto = str(texto or "")
    if "RELATÓRIO RESUMO DO EMPREENDIMENTO" not in texto.upper() and "RRE - RELATÓRIO" not in texto.upper():
        return None
    operacao_m = REGEX_OPERACAO.search(texto)
    convenio_m = re.search(r"N[º°]\s*CONV[ÊE]NIO\s*([\d/]+)", texto, re.IGNORECASE)
    medicao_m = re.search(r"Medi[çc][ãa]o\s*n[º°]?\s*(\d+)", texto, re.IGNORECASE)
    exec_m = re.search(r"(\d{1,3},\d{2})\s*%", texto)
    lote_m = re.search(r"Lote\s+de\s+Licita[çc][ãa]o\s*(\d+/\d{4}-[A-Z]+)", texto, re.IGNORECASE)
    valores = {
        "repasse": 0.0,
        "contrapartida": 0.0,
        "investimento": 0.0,
        "total_periodo": 0.0,
    }
    rep_m = re.search(r"Repasse\s+([\d\.]+,\d{2})", texto)
    if rep_m:
        valores["repasse"] = _parse_valor_br(rep_m.group(1))
    cp_m = re.search(r"Contrapartida\s+([\d\.]+,\d{2})", texto)
    if cp_m:
        valores["contrapartida"] = _parse_valor_br(cp_m.group(1))
    inv_m = re.search(r"Investimento\s+([\d\.]+,\d{2})", texto)
    if inv_m:
        valores["investimento"] = _parse_valor_br(inv_m.group(1))
    tp_m = re.search(r"No\s+Per[íi]odo\s+([\d\.]+,\d{2})", texto)
    if tp_m:
        valores["total_periodo"] = _parse_valor_br(tp_m.group(1))
    return {
        "operacao": operacao_m.group(1) if operacao_m else "",
        "convenio": convenio_m.group(1) if convenio_m else "",
        "medicao": medicao_m.group(1) if medicao_m else "",
        "execucao_fisica": f"{exec_m.group(1)}%" if exec_m else "",
        "lote_licitacao": lote_m.group(1) if lote_m else "",
        "valores": valores,
        "data": _parse_data_textual(texto),
    }


# ==============================================================================
# TOTAIS POR FONTE
# ==============================================================================

def calcular_totais_por_fonte(
    empenhos: List[Dict[str, Any]],
    liquidacoes: List[Dict[str, Any]],
    lancamentos_por_empenho: Dict[str, List[Dict[str, Any]]],
    transferegov: Optional[Dict[str, Any]] = None,
    rre: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Calcula totais separados por fonte (OGU vs OGE).
    """
    transferegov = transferegov or {}
    rre = rre or {}
    rre_vals = rre.get("valores") or {}

    total_ogu = 0.0
    total_oge = 0.0
    total_ni = 0.0
    empenhos_ogu: List[str] = []
    empenhos_oge: List[str] = []
    detalhe: Dict[str, Dict[str, float]] = {}

    if lancamentos_por_empenho:
        for ne, lancs in lancamentos_por_empenho.items():
            ogu_ne = sum(l["valor"] for l in lancs if l["fonte"] == FONTE_OGU)
            oge_ne = sum(l["valor"] for l in lancs if l["fonte"] == FONTE_OGE)
            ni_ne = sum(l["valor"] for l in lancs if l["fonte"] == FONTE_NAO_IDENTIFICADA)
            detalhe[ne] = {
                "ogu": round(ogu_ne, 2),
                "oge": round(oge_ne, 2),
                "total": round(ogu_ne + oge_ne + ni_ne, 2),
            }
            total_ogu += ogu_ne
            total_oge += oge_ne
            total_ni += ni_ne
            if ogu_ne > 0:
                empenhos_ogu.append(ne)
            if oge_ne > 0:
                empenhos_oge.append(ne)

    if total_ogu == 0 and total_oge == 0 and transferegov:
        total_ogu = transferegov.get("repasse", 0.0)
        total_oge = transferegov.get("contrapartida", 0.0)

    if total_ogu == 0 and total_oge == 0 and rre_vals:
        total_ogu = rre_vals.get("repasse", 0.0)
        total_oge = rre_vals.get("contrapartida", 0.0)

    if total_ogu == 0 and total_oge == 0:
        total_ni = sum(e.get("valor", 0.0) for e in empenhos)
        if total_ni == 0:
            total_ni = sum(l.get("valor", 0.0) for l in liquidacoes)

    return {
        "total_ogu": round(total_ogu, 2),
        "total_oge": round(total_oge, 2),
        "total_nao_identificado": round(total_ni, 2),
        "total_geral": round(total_ogu + total_oge + total_ni, 2),
        "empenhos_ogu": empenhos_ogu,
        "empenhos_oge": empenhos_oge,
        "detalhe_por_empenho": detalhe,
    }


# ==============================================================================
# CONSOLIDAÇÃO DE PAGAMENTOS DO CONTRATO
# ==============================================================================

def consolidar_pagamentos_contrato(
    empenhos: List[Dict[str, Any]],
    liquidacoes: List[Dict[str, Any]],
    ordens_bancarias: List[Dict[str, Any]],
    lancamentos_por_empenho: Dict[str, List[Dict[str, Any]]],
    nfs: Optional[Dict[str, Any]] = None,
    transferegov: Optional[Dict[str, Any]] = None,
    rre: Optional[Dict[str, Any]] = None,
    contrato_numero: str = "",
    contrato_valor_total: float = 0.0,
) -> Dict[str, Any]:
    """
    Consolida todos os pagamentos vinculados ao mesmo contrato, separando
    por fonte (OGU/OGE) e por tipo (principal, retenção INSS, retenção ISS).
    Calcula total pago, saldo restante e percentual pago.
    """
    pagamentos: List[Dict[str, Any]] = []
    total_ogu = 0.0
    total_oge = 0.0
    total_ni = 0.0
    total_principal = 0.0
    total_retencao_inss = 0.0
    total_retencao_iss = 0.0
    total_outras_retencoes = 0.0

    for emp in empenhos:
        numero = emp.get("numero", "")
        detalhe = lancamentos_por_empenho.get(numero) or []
        if detalhe:
            for lanc in detalhe:
                if lanc.get("tipo") == "principal":
                    pagamentos.append({
                        "tipo": "empenho",
                        "documento": numero,
                        "data": emp.get("data") or emp.get("data_texto") or "",
                        "valor": lanc["valor"],
                        "fonte": lanc.get("fonte", FONTE_NAO_IDENTIFICADA),
                        "descricao": f"Empenho {numero} (evento {lanc.get('evento')})",
                    })
                    total_principal += lanc["valor"]
        else:
            valor = emp.get("valor", 0.0)
            if valor <= 0:
                continue
            pagamentos.append({
                "tipo": "empenho",
                "documento": numero,
                "data": emp.get("data") or emp.get("data_texto") or "",
                "valor": valor,
                "fonte": emp.get("fonte", FONTE_NAO_IDENTIFICADA),
                "descricao": f"Empenho {numero}",
            })
            total_principal += valor

    if not lancamentos_por_empenho:
        for liq in liquidacoes:
            valor = liq.get("valor", 0.0)
            if valor <= 0:
                continue
            pagamentos.append({
                "tipo": "liquidacao",
                "documento": liq.get("nota_liquidacao", ""),
                "data": liq.get("data", ""),
                "valor": valor,
                "fonte": liq.get("fonte", FONTE_NAO_IDENTIFICADA),
                "descricao": (
                    f"Liquidação {liq.get('nota_liquidacao', '')} → "
                    f"{liq.get('nota_empenho', '')}"
                ),
            })
            total_principal += valor

    for ob in ordens_bancarias:
        valor = ob.get("valor", 0.0)
        if valor <= 0:
            continue
        tipo_pag = ob.get("tipo_pagamento", "principal")
        pagamentos.append({
            "tipo": "ordem_bancaria",
            "documento": ob.get("numero", ""),
            "data": ob.get("data") or ob.get("data_pagamento") or "",
            "valor": valor,
            "fonte": ob.get("fonte", FONTE_NAO_IDENTIFICADA),
            "tipo_pagamento": tipo_pag,
            "descricao": f"OB {ob.get('numero', '')} ({tipo_pag})",
        })
        if tipo_pag == "retencao_inss":
            total_retencao_inss += valor
        elif tipo_pag == "retencao_iss":
            total_retencao_iss += valor
        elif tipo_pag == "retencao":
            total_outras_retencoes += valor
        else:
            total_principal += valor

    if not ordens_bancarias:
        for liq in liquidacoes:
            ret = liq.get("retencao") or {}
            if ret and ret.get("valor_retido", 0.0) > 0:
                tipo_ret = ret.get("tipo", "").upper()
                valor_ret = ret.get("valor_retido", 0.0)
                pagamentos.append({
                    "tipo": "retencao",
                    "documento": liq.get("nota_liquidacao", ""),
                    "data": liq.get("data", ""),
                    "valor": valor_ret,
                    "fonte": liq.get("fonte", FONTE_NAO_IDENTIFICADA),
                    "tipo_pagamento": f"retencao_{tipo_ret.lower()}",
                    "descricao": (
                        f"Retenção {tipo_ret} da liquidação "
                        f"{liq.get('nota_liquidacao', '')}"
                    ),
                })
                if tipo_ret == "INSS":
                    total_retencao_inss += valor_ret
                elif tipo_ret == "ISS":
                    total_retencao_iss += valor_ret
                else:
                    total_outras_retencoes += valor_ret

    for p in pagamentos:
        fonte = p.get("fonte", FONTE_NAO_IDENTIFICADA)
        if fonte == FONTE_OGU:
            total_ogu += p["valor"]
        elif fonte == FONTE_OGE:
            total_oge += p["valor"]
        else:
            total_ni += p["valor"]

    if not pagamentos and transferegov:
        total_ogu = transferegov.get("repasse", 0.0)
        total_oge = transferegov.get("contrapartida", 0.0)
        pagamentos.append({
            "tipo": "transferegov",
            "documento": "Autorização de Desbloqueio",
            "data": "",
            "valor": total_ogu + total_oge,
            "fonte": FONTE_OGU,
            "descricao": "Repasse + Contrapartida (Transferegov)",
        })
    elif not pagamentos and rre:
        vals = rre.get("valores") or {}
        total_ogu = vals.get("repasse", 0.0)
        total_oge = vals.get("contrapartida", 0.0)

    total_pago = total_ogu + total_oge + total_ni

    saldo_restante = 0.0
    percentual_pago = 0.0
    if contrato_valor_total > 0:
        saldo_restante = round(contrato_valor_total - total_pago, 2)
        percentual_pago = round((total_pago / contrato_valor_total) * 100, 2)

    alertas: List[str] = []
    if contrato_valor_total > 0 and total_pago > contrato_valor_total:
        alertas.append(
            f"Total pago (R$ {total_pago:,.2f}) excede o valor total do contrato "
            f"(R$ {contrato_valor_total:,.2f})."
        )
    if nfs and nfs.get("valor", 0.0) > 0:
        if abs(nfs["valor"] - total_pago) > 0.01 and total_pago > 0:
            alertas.append(
                f"Valor da NFS (R$ {nfs['valor']:,.2f}) difere do total pago "
                f"(R$ {total_pago:,.2f})."
            )

    return {
        "contrato_numero": contrato_numero,
        "contrato_valor_total": contrato_valor_total,
        "pagamentos": sorted(
            pagamentos,
            key=lambda x: (x.get("data") or "", x.get("tipo") or ""),
        ),
        "totais_por_fonte": {
            "ogu": round(total_ogu, 2),
            "oge": round(total_oge, 2),
            "nao_identificado": round(total_ni, 2),
        },
        "totais_por_tipo": {
            "principal": round(total_principal, 2),
            "retencao_inss": round(total_retencao_inss, 2),
            "retencao_iss": round(total_retencao_iss, 2),
            "outras_retencoes": round(total_outras_retencoes, 2),
        },
        "total_pago": round(total_pago, 2),
        "saldo_restante": saldo_restante,
        "percentual_pago": percentual_pago,
        "alertas": alertas,
    }


# ==============================================================================
# AGREGAÇÃO POR EMPRESA
# ==============================================================================

def agregar_por_empresa(
    empenhos: List[Dict[str, Any]],
    notas_fiscais: List[Dict[str, Any]],
    empresas: List[Dict[str, str]],
    contratos_compras: Optional[List[Dict[str, Any]]] = None,
    arps_compras: Optional[List[Dict[str, Any]]] = None,
    nfs: Optional[Dict[str, Any]] = None,
    liquidacoes: Optional[List[Dict[str, Any]]] = None,
    transferegov: Optional[Dict[str, Any]] = None,
    atesto: Optional[Dict[str, Any]] = None,
    despacho: Optional[Dict[str, Any]] = None,
    rre: Optional[Dict[str, Any]] = None,
    lancamentos_por_empenho: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ordens_bancarias: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    contratos_compras = contratos_compras or []
    arps_compras = arps_compras or []
    liquidacoes = liquidacoes or []
    lancamentos_por_empenho = lancamentos_por_empenho or {}
    ordens_bancarias = ordens_bancarias or []

    if not empresas:
        empresas = [{"nome": "Empresa não identificada", "cnpj": ""}]

    totais_fonte = calcular_totais_por_fonte(
        empenhos, liquidacoes, lancamentos_por_empenho, transferegov, rre
    )

    blocos = []
    for emp in empresas:
        nome = emp.get("nome") or "Empresa não identificada"
        cnpj = emp.get("cnpj") or ""

        contrato_valor = 0.0
        contrato_numero = ""
        for c in contratos_compras:
            c_cnpj = str(c.get("niFornecedor") or c.get("cnpjFornecedor") or "")
            c_nome = str(c.get("nomeFornecedor") or c.get("fornecedor") or "")
            if (cnpj and c_cnpj and re.sub(r"\D", "", cnpj) in re.sub(r"\D", "", c_cnpj)) or (
                nome and c_nome and _norm(nome)[:20] in _norm(c_nome)
            ):
                # CORREÇÃO: usa _parse_valor_br (trata string "1.234,56") em vez de float()
                contrato_valor = _parse_valor_br(
                    str(c.get("valorGlobal") or c.get("valorContrato") or 0)
                )
                contrato_numero = str(c.get("numeroContrato") or "")
                break

        if not contrato_numero:
            contrato_numero = (
                (atesto or {}).get("contrato")
                or (despacho or {}).get("contrato")
                or ""
            )

        if contrato_valor == 0.0 and rre:
            vals = rre.get("valores") or {}
            contrato_valor = vals.get("investimento", 0.0) or (
                vals.get("repasse", 0.0) + vals.get("contrapartida", 0.0)
            )

        pagamentos_contrato = consolidar_pagamentos_contrato(
            empenhos=empenhos,
            liquidacoes=liquidacoes,
            ordens_bancarias=ordens_bancarias,
            lancamentos_por_empenho=lancamentos_por_empenho,
            nfs=nfs,
            transferegov=transferegov,
            rre=rre,
            contrato_numero=contrato_numero,
            contrato_valor_total=contrato_valor,
        )

        arp_info = None
        for a in arps_compras:
            objeto = str(a.get("objeto") or "")
            if nome and _norm(nome)[:15] in _norm(objeto):
                arp_info = {
                    "numero": a.get("numeroAtaRegistroPreco") or "",
                    "valor_total": _parse_valor_br(str(a.get("valorTotal") or 0)),
                    "vigencia_final": a.get("dataVigenciaFinal") or "",
                    "objeto": objeto,
                }
                break

        blocos.append({
            "empresa": nome,
            "cnpj": cnpj,
            "contrato_numero": contrato_numero,
            "contrato_valor_total": contrato_valor,
            "empenhos": sorted(empenhos, key=lambda x: x.get("data") or ""),
            "notas_fiscais": sorted(notas_fiscais, key=lambda x: x.get("data") or ""),
            "total_empenhos": round(sum(e["valor"] for e in empenhos), 2),
            "total_notas_fiscais": round(sum(n["valor"] for n in notas_fiscais), 2),
            "total_geral": totais_fonte["total_geral"],
            "totais_por_fonte": totais_fonte,
            "pagamentos_contrato": pagamentos_contrato,
            "arp": arp_info,
            "nfs": nfs,
            "liquidacoes": liquidacoes,
            "transferegov": transferegov,
            "atesto": atesto,
            "despacho": despacho,
            "rre": rre,
        })
    return blocos


# ==============================================================================
# VALIDAÇÃO CRUZADA E ALERTAS
# ==============================================================================

def validar_e_alertar(bloco: Dict[str, Any]) -> List[str]:
    alertas: List[str] = []
    nfs = bloco.get("nfs") or {}
    empenhos = bloco.get("empenhos") or []
    liquidacoes = bloco.get("liquidacoes") or []
    atesto = bloco.get("atesto") or {}
    despacho = bloco.get("despacho") or {}
    rre = bloco.get("rre") or {}
    transf = bloco.get("transferegov") or {}
    pagamentos = bloco.get("pagamentos_contrato") or {}

    valor_nfs = nfs.get("valor", 0.0) if nfs else 0.0
    total_pago = pagamentos.get("total_pago", 0.0) if pagamentos else 0.0

    if valor_nfs and total_pago and abs(valor_nfs - total_pago) > 0.01:
        alertas.append(
            f"Valor da NFS (R$ {valor_nfs:,.2f}) difere do total pago "
            f"(R$ {total_pago:,.2f})."
        )

    c_atesto = _norm(atesto.get("contrato") or "")
    c_desp = _norm(despacho.get("contrato") or "")
    c_rre = _norm(rre.get("lote_licitacao") or "")
    if c_atesto and c_rre and c_atesto != c_rre:
        alertas.append(
            f"Divergência de contrato: Atesto '{atesto.get('contrato')}' vs "
            f"RRE '{rre.get('lote_licitacao')}'."
        )
    if c_desp and c_rre and c_desp != c_rre:
        alertas.append(
            f"Divergência de contrato: Despacho '{despacho.get('contrato')}' vs "
            f"RRE '{rre.get('lote_licitacao')}'."
        )

    for liq in liquidacoes:
        ret = liq.get("retencao") or {}
        if ret and ret.get("tipo", "").upper() == "INSS":
            base = ret.get("base", 0.0)
            pct = ret.get("percentual", "")
            valor_ret = ret.get("valor_retido", 0.0)
            if base and pct and valor_ret:
                esperado = base * (_parse_valor_br(pct) / 100.0)
                if abs(esperado - valor_ret) > 1.0:
                    alertas.append(
                        f"Retenção INSS da liquidação {liq.get('nota_liquidacao')}: "
                        f"base R$ {base:,.2f} × {pct}% = R$ {esperado:,.2f}, "
                        f"mas retido R$ {valor_ret:,.2f}."
                    )

    total_transf = transf.get("total_autorizado", 0.0) if transf else 0.0
    if total_transf and valor_nfs and abs(total_transf - valor_nfs) > 0.01:
        alertas.append(
            f"Total autorizado no Transferegov (R$ {total_transf:,.2f}) difere "
            f"da NFS (R$ {valor_nfs:,.2f})."
        )

    if rre:
        vals = rre.get("valores") or {}
        soma_rre = vals.get("repasse", 0.0) + vals.get("contrapartida", 0.0)
        total_rre = vals.get("total_periodo", 0.0)
        if soma_rre and total_rre and abs(soma_rre - total_rre) > 0.01:
            alertas.append(
                f"RRE: repasse + contrapartida (R$ {soma_rre:,.2f}) difere do "
                f"total do período (R$ {total_rre:,.2f})."
            )

    if pagamentos:
        alertas.extend(pagamentos.get("alertas") or [])

    return alertas


# ==============================================================================
# CONSULTA AO COMPRAS.GOV.BR
# ==============================================================================

COMPRAS_BASE = "https://dadosabertos.compras.gov.br"


def consultar_contratos_comprasgov(
    cnpj_orgao: str = "",
    numero_contrato: str = "",
    ano: Optional[int] = None,
    timeout: int = 15,
) -> List[Dict[str, Any]]:
    url = f"{COMPRAS_BASE}/modulo-contratos/1_consultarContratos"
    params: Dict[str, Any] = {"pagina": 1, "tamanhoPagina": 50}
    if cnpj_orgao:
        params["codigoOrgao"] = re.sub(r"\D", "", cnpj_orgao)[:8]
    if numero_contrato:
        params["numeroContrato"] = numero_contrato
    if ano:
        params["dataVigenciaInicialMin"] = f"{ano}-01-01"
        params["dataVigenciaInicialMax"] = f"{ano}-12-31"
    try:
        resp = requests.get(
            url, params=params, timeout=timeout,
            headers={"Accept": "application/json", "User-Agent": "COADI-SPI-GAEB/1.0"},
        )
        resp.raise_for_status()
        dados = resp.json()
        if isinstance(dados, dict):
            return dados.get("resultado") or dados.get("data") or []
        if isinstance(dados, list):
            return dados
        return []
    except Exception:
        return []


def consultar_arp_comprasgov(
    numero_ata: str = "",
    data_vigencia_inicial: str = "",
    data_vigencia_final: str = "",
    timeout: int = 15,
) -> List[Dict[str, Any]]:
    url = f"{COMPRAS_BASE}/modulo-arp/1_consultarARP"
    params: Dict[str, Any] = {"pagina": 1, "tamanhoPagina": 50}
    if numero_ata:
        params["numeroAtaRegistroPreco"] = numero_ata
    if data_vigencia_inicial:
        params["dataVigenciaInicialMin"] = data_vigencia_inicial
    if data_vigencia_final:
        params["dataVigenciaFinal"] = data_vigencia_final
    try:
        resp = requests.get(
            url, params=params, timeout=timeout,
            headers={"Accept": "application/json", "User-Agent": "COADI-SPI-GAEB/1.0"},
        )
        resp.raise_for_status()
        dados = resp.json()
        if isinstance(dados, dict):
            return dados.get("resultado") or dados.get("data") or []
        if isinstance(dados, list):
            return dados
        return []
    except Exception:
        return []


# ==============================================================================
# PIPELINE COMPLETO
# ==============================================================================

def analisar_empenhos(
    texto_sei: str,
    numero_processo: str = "",
    cnpj_orgao: str = "",
    ano: Optional[int] = None,
    usar_comprasgov: bool = True,
) -> Dict[str, Any]:
    t0 = time.time()
    texto_sei = str(texto_sei or "")
    tipo = detectar_tipo_documento(texto_sei)

    empenhos = extrair_empenhos_detalhado(texto_sei)
    notas_fiscais = extrair_notas_fiscais_detalhado(texto_sei)
    empresas = localizar_empresas(texto_sei)
    nfs = extrair_nfs(texto_sei)
    liquidacoes = extrair_liquidacoes(texto_sei)
    transferegov = extrair_metadados_transferegov(texto_sei)
    atesto = extrair_atesto(texto_sei)
    despacho = extrair_despacho_decisorio(texto_sei)
    rre = extrair_rre(texto_sei)
    lancamentos_por_empenho = extrair_lancamentos_por_empenho(texto_sei)
    ordens_bancarias = extrair_ordens_bancarias_detalhado(texto_sei)

    for emp in empenhos:
        detalhe = lancamentos_por_empenho.get(emp["numero"]) or []
        fontes = {l["fonte"] for l in detalhe if l.get("fonte") != FONTE_NAO_IDENTIFICADA}
        if FONTE_OGU in fontes and FONTE_OGE in fontes:
            emp["fonte"] = FONTE_NAO_IDENTIFICADA
        elif fontes:
            emp["fonte"] = next(iter(fontes))

    contratos: List[Dict[str, Any]] = []
    arps: List[Dict[str, Any]] = []
    if usar_comprasgov:
        try:
            contratos = consultar_contratos_comprasgov(cnpj_orgao=cnpj_orgao, ano=ano)
            arps = consultar_arp_comprasgov(
                data_vigencia_inicial=f"{ano or datetime.now().year}-01-01",
                data_vigencia_final=f"{ano or datetime.now().year}-12-31",
            )
        except Exception:
            pass

    blocos = agregar_por_empresa(
        empenhos, notas_fiscais, empresas, contratos, arps,
        nfs=nfs, liquidacoes=liquidacoes, transferegov=transferegov,
        atesto=atesto, despacho=despacho, rre=rre,
        lancamentos_por_empenho=lancamentos_por_empenho,
        ordens_bancarias=ordens_bancarias,
    )

    for bloco in blocos:
        bloco["alertas"] = validar_e_alertar(bloco)

    total_ogu = sum(b["totais_por_fonte"]["total_ogu"] for b in blocos)
    total_oge = sum(b["totais_por_fonte"]["total_oge"] for b in blocos)
    total_geral = sum(b["totais_por_fonte"]["total_geral"] for b in blocos)

    return {
        "numero_processo": numero_processo,
        "tipo_documento": tipo,
        "empresas": blocos,
        "resumo": {
            "total_empresas": len(blocos),
            "total_ogu": round(total_ogu, 2),
            "total_oge": round(total_oge, 2),
            "total_geral": round(total_geral, 2),
            "fonte_comprasgov": bool(contratos or arps),
        },
        "dados_brutos_sei": {
            "empenhos": empenhos,
            "notas_fiscais": notas_fiscais,
            "empresas": empresas,
            "nfs": nfs,
            "liquidacoes": liquidacoes,
            "transferegov": transferegov,
            "atesto": atesto,
            "despacho": despacho,
            "rre": rre,
            "lancamentos_por_empenho": lancamentos_por_empenho,
            "ordens_bancarias": ordens_bancarias,
        },
        "tempo_ms": int((time.time() - t0) * 1000),
    }