# medicoes.py
# Gestão de medições de obras — COADI / SPI / GAEB
# Integrado a:
#   - SEI-RN (cache incremental via banco; empenhos autorizados)
#   - Transferegov (API Transferências Especiais + CSV Discricionárias)
#   - Compras.gov.br (preços CATMAT/CATSER para conferência)
#   - Obrasgov.br (API de projetos de investimento em infraestrutura)
#   - IA obrigatória (ia_local: Gemini -> Groq -> Ollama -> fallback)
#   - Robô Selenium (robo_sei: leitura incremental)
# Estrutura de saída:
#   - Agrupado por obra: nome, contrato, município, tipo de obra
#   - Medições ordenadas por data, com valores
#   - Percentual medido, percentual pago (via empenhos do SEI)
#   - Observações: o que precisa ir para o Transferegov, o que falta no SEI
#   - Datas de início/fim segundo contrato SEI
#   - Valores totais: pago (amarelo) / falta pagar (vermelho) para gráfico pizza
#   - Empresa executora e fiscal do contrato
# Nunca quebra: toda função pública retorna dict/list.

import json
import re
import time
import unicodedata
from functools import lru_cache
from typing import Dict, List, Optional, Any, Tuple

import requests

# IA obrigatória
from ia_local import (
    enriquecer_analise_com_ia,
    perguntar_ia,
    analisar_com_ia,
    SYSTEM_ANALISTA_SEI,
)

# Banco (cache incremental SEI)
try:
    from banco import (
        obter_documentos_sei_cache,
        obter_processo,
        documento_ja_lido,
        processo_precisa_reler,
        listar_medicoes_e_pagamentos,
    )
except Exception:
    def obter_documentos_sei_cache(*a, **k): return []
    def obter_processo(*a, **k): return None
    def documento_ja_lido(*a, **k): return False
    def processo_precisa_reler(*a, **k): return True
    def listar_medicoes_e_pagamentos(*a, **k): return []

# Robô (exemplos de referência Transferegov/SEI)
try:
    from robo_sei import _obter_referencias_pdf, _selecionar_documentos_modelo
except Exception:
    def _obter_referencias_pdf(): return []
    def _selecionar_documentos_modelo(*a, **k): return []


# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================

LIMITE_TEXTO_IA = 6000
COMPRAS_TIMEOUT = 20
TRANSFEREGOV_TIMEOUT = 20
OBRASGOV_TIMEOUT = 20

# Compras.gov.br — API de Dados Abertos
COMPRAS_PRECO_MATERIAL = "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial"
COMPRAS_PRECO_SERVICO = "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/3_consultarServico"

# Transferegov — Transferências Especiais (API disponível)
TRANSFEREGOV_ESPECIAIS = "https://api-publica.transferegov.gestao.gov.br/especiais"
TRANSFEREGOV_ESPECIAIS_EMPENHOS = f"{TRANSFEREGOV_ESPECIAIS}/empenhos-especiais"
TRANSFEREGOV_ESPECIAIS_PLANOS = f"{TRANSFEREGOV_ESPECIAIS}/planos-acao-especiais"

# Obrasgov.br — API de projetos de investimento (nova)
OBRASGOV_API = "https://api-publica.obrasgov.gestao.gov.br/obras"
OBRASGOV_PROJETOS = f"{OBRASGOV_API}/projetos-investimento"


# ==============================================================================
# REGEX (mantidos e ampliados)
# ==============================================================================

REGEX_MEDICAO = re.compile(r"(\d+)\s*(?:ª|a)?\s*mediç[aã]o", re.IGNORECASE)
REGEX_EMPENHO = re.compile(r"\b\d{4}\s?NE\s?\d+\b", re.IGNORECASE)
REGEX_NOTA_FISCAL = re.compile(r"(?:nota\s*fiscal|nf)[\sº°n:.-]*(\d+)", re.IGNORECASE)
REGEX_VALOR = re.compile(r"R\$\s*[\d\.]+(?:,\d{2})?", re.IGNORECASE)
REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")

# Novos: contrato, município, tipo de obra, empresa, fiscal, engenheiro
REGEX_CONTRATO = re.compile(
    r"\b(?:contrato|ctr)\s*(?:n[ºo.]?\s*)?(\d{1,4}/\d{2,4}(?:-[A-Z0-9]+)?)",
    re.IGNORECASE,
)
REGEX_MUNICIPIO = re.compile(
    r"\b(?:munic[íi]pio|municipal)\s*(?:de\s+)?([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+(?:\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+)*)",
    re.IGNORECASE,
)
REGEX_CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b|\b\d{14}\b")
REGEX_TIPO_OBRA = re.compile(
    r"\b(reforma|ampliação|ampliacao|construção|construcao|pavimentação|pavimentacao|"
    r"drenagem|saneamento|habitação|habitacao|hospital|upa|unidade\s+de\s+saúde|"
    r"unidade\s+de\s+saude|escola|creche|ponte|viaduto|infraestrutura)\b",
    re.IGNORECASE,
)

# Cancelamento de empenho
REGEX_CANCELAMENTO_EMPENHO = re.compile(
    r"(?:empenho\s+(?:foi\s+)?(?:cancelado|anulado|estornado)|"
    r"cancelamento\s+do\s+empenho|anula[çc][ãa]o\s+do\s+empenho|"
    r"estorno\s+de\s+empenho)",
    re.IGNORECASE,
)


# ==============================================================================
# UTILITÁRIOS
# ==============================================================================

def _normalizar(texto: Any) -> str:
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).lower().strip()


def _limitar(texto: Any, max_chars: int = LIMITE_TEXTO_IA) -> str:
    s = str(texto or "")
    return s if len(s) <= max_chars else s[:max_chars] + "\n[...truncado...]"


def _hash(texto: Any) -> str:
    import hashlib
    return hashlib.sha256(str(texto or "").encode("utf-8", "ignore")).hexdigest()


def _valor_para_float(valor: Any) -> Optional[float]:
    """
    Converte 'R$ 1.234,56' ou '1234.56' ou '1,234.56' para float. None se inválido.
    CORREÇÃO: trata ambos formatos BR e US.
    """
    if valor is None:
        return None
    s = str(valor or "").strip()
    if not s:
        return None
    s = re.sub(r"[^\d,.]", "", s)
    if not s:
        return None
    if "," in s and "." in s:
        # Decide pelo último separador
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _formatar_moeda(valor: Optional[float]) -> str:
    if valor is None:
        return ""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ==============================================================================
# EXTRAÇÃO DE METADADOS DA OBRA
# ==============================================================================

def identificar_medicao(texto: str) -> Optional[int]:
    if not texto:
        return None
    m = REGEX_MEDICAO.search(texto)
    return int(m.group(1)) if m else None


def identificar_todas_medicoes(texto: str) -> List[int]:
    if not texto:
        return []
    resultado = []
    for m in REGEX_MEDICAO.finditer(texto):
        numero = int(m.group(1))
        if numero not in resultado:
            resultado.append(numero)
    return sorted(resultado)


def localizar_empenhos(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(m.group(0).strip() for m in REGEX_EMPENHO.finditer(texto)))


def localizar_notas_fiscais(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_NOTA_FISCAL.findall(texto)))


def localizar_valores(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_VALOR.findall(texto)))


def localizar_datas(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_DATA.findall(texto)))


def localizar_contratos(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(m.group(1).strip(" .,;:-") for m in REGEX_CONTRATO.finditer(texto)))


def localizar_municipio(texto: str) -> str:
    if not texto:
        return ""
    m = REGEX_MUNICIPIO.search(texto)
    if m:
        return m.group(1).strip()
    m2 = re.search(
        r"(?:munic[íi]pio|prefeitura)\s+de\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+(?:\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+)*)",
        texto, re.IGNORECASE,
    )
    return m2.group(1).strip() if m2 else ""


def localizar_tipo_obra(texto: str) -> str:
    if not texto:
        return ""
    m = REGEX_TIPO_OBRA.search(texto)
    return m.group(1).strip() if m else ""


def localizar_cnpjs(texto: str) -> List[str]:
    if not texto:
        return []
    return sorted(set(REGEX_CNPJ.findall(texto)))


def localizar_empresa(texto: str) -> Optional[str]:
    """
    Extrai razão social da empresa executora.
    CORREÇÃO: usa regex rotulada (mais precisa) e só cai no fallback de linha
    se o rótulo não for encontrado.
    """
    if not texto:
        return None
    # 1. Rótulo explícito (mais confiável)
    m = re.search(
        r"(?:contratada|empresa|executora|construtora|fornecedor|favorecido)\s*[:\-]?\s*"
        r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s\.\-&]{4,90})"
        r"(?=\s*[,.;\n]|\s*cnpj|\s*$)",
        texto, re.IGNORECASE,
    )
    if m:
        emp = re.sub(r"\s+", " ", m.group(1)).strip(" .,-")
        if 4 < len(emp) < 90:
            return emp.upper()
    # 2. Fallback: linha com termo societário (evita pegar linha inteira se possível)
    palavras = ("ltda", "s/a", "s.a.", "eireli", "construtora", "engenharia", "serviços", "servicos")
    for linha in texto.splitlines():
        l = linha.lower()
        if any(p in l for p in palavras):
            limpo = re.sub(r"(?:empresa|contratada|executora|fornecedor|favorecido)\s*[:\-]?\s*", "", linha, flags=re.IGNORECASE).strip()
            limpo = re.split(r"(?:,|\bcnpj\b|\bcpf\b)", limpo, flags=re.IGNORECASE)[0].strip(" .,-")
            if 4 < len(limpo) < 90:
                return limpo.upper()
    return None


def localizar_fiscal(texto: str) -> Optional[str]:
    """
    Extrai nome do fiscal do contrato.
    CORREÇÃO: regex rotulada extrai só o nome, não a linha inteira.
    """
    if not texto:
        return None
    padrao = re.compile(
        r"(?:fiscal(?:\s+do\s+contrato)?|gestor\s+do\s+contrato|fiscaliza[çc][ãa]o)"
        r"\s*[:\-]?\s*"
        r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s]{4,80}?)"
        r"(?=\s*[,.;\n]|\s+matr[íi]cula|\s+portaria|\s+cargo|\Z)",
        re.IGNORECASE,
    )
    m = padrao.search(texto)
    if m:
        nome = re.sub(r"\s+", " ", m.group(1)).strip(" .,-")
        if 4 < len(nome) < 80:
            return nome
    return None


def localizar_engenheiro(texto: str) -> Optional[str]:
    if not texto:
        return None
    padrao = re.compile(
        r"(?:engenheiro|eng\.)\s*(?:fiscal)?\s*[:\-]?\s*"
        r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç\s]{4,80}?)"
        r"(?=\s*[,.;\n]|\s+crea|\s+cargo|\Z)",
        re.IGNORECASE,
    )
    m = padrao.search(texto)
    if m:
        nome = re.sub(r"\s+", " ", m.group(1)).strip(" .,-")
        if 4 < len(nome) < 80:
            return nome
    return None


def pagamento_identificado(texto: str) -> bool:
    texto = (texto or "").lower()
    palavras = (
        "pagamento efetuado", "pagamento realizado", "ordem bancária", "ordem bancaria",
        "liquidação", "liquidacao", "comprovante de pagamento", "valor pago",
    )
    return any(p in texto for p in palavras)


def pagamento_concluido(texto: str) -> bool:
    t = (texto or "").lower()
    termos = (
        "pagamento efetuado", "pagamento realizado", "pagamento concluído",
        "pagamento concluido", "crédito efetivado", "credito efetivado",
        "comprovante de pagamento", "ordem bancária paga", "ordem bancaria paga",
    )
    return any(termo in t for termo in termos)


def empenho_identificado(texto: str) -> bool:
    return len(localizar_empenhos(texto)) > 0


def nota_fiscal_identificada(texto: str) -> bool:
    return len(localizar_notas_fiscais(texto)) > 0


def empenho_cancelado(texto: str) -> bool:
    """CORREÇÃO: detecta cancelamento/anulação/estorno de empenho."""
    return bool(REGEX_CANCELAMENTO_EMPENHO.search(texto or ""))


# ==============================================================================
# STATUS DA MEDIÇÃO
# ==============================================================================

def status_medicao(texto: str) -> str:
    """
    CORREÇÃO: verifica cancelamento antes de PAGO/LIQUIDADO.
    """
    if empenho_cancelado(texto):
        return "EMPENHO CANCELADO"
    possui_empenho = empenho_identificado(texto)
    possui_nf = nota_fiscal_identificada(texto)
    pago = pagamento_concluido(texto)
    if pago:
        return "PAGA"
    if possui_empenho and possui_nf:
        return "AGUARDANDO PAGAMENTO"
    if possui_empenho:
        return "AGUARDANDO NF"
    return "SEM EMPENHO"


# ==============================================================================
# INTEGRAÇÃO COM TRANFEREGOV — EMPENHOS AUTORIZADOS
# ==============================================================================

def _consultar_empenhos_transferegov(
    numero_processo: str = "",
    contrato: str = "",
    municipio: str = "",
) -> List[Dict[str, Any]]:
    """
    Consulta empenhos no módulo Transferências Especiais do Transferegov.
    Usa filtros genéricos (sem dados sensíveis do caso).
    Retorna lista de empenhos com valores autorizados.
    Nunca lança exceção.
    """
    empenhos = []
    try:
        params = {"limit": 50}
        if municipio:
            params["nome_municipio"] = f"ilike.*{municipio}*"
        if contrato:
            params["numero_contrato"] = f"ilike.*{contrato}*"
        resp = requests.get(
            TRANSFEREGOV_ESPECIAIS_EMPENHOS,
            params=params,
            timeout=TRANSFEREGOV_TIMEOUT,
            headers={"Accept": "application/json"},
        )
        if resp.status_code == 200:
            dados = resp.json()
            registros = dados if isinstance(dados, list) else dados.get("data", [])
            for reg in registros[:50]:
                if not isinstance(reg, dict):
                    continue
                valor = _valor_para_float(
                    reg.get("valor_empenho") or reg.get("valor") or reg.get("valor_autorizado")
                )
                empenhos.append({
                    "numero": str(reg.get("numero_empenho") or reg.get("id") or ""),
                    "valor": valor,
                    "valor_formatado": _formatar_moeda(valor),
                    "data": str(reg.get("data_empenho") or reg.get("data") or ""),
                    "descricao": str(reg.get("descricao") or reg.get("objeto") or ""),
                    "origem": "transferegov_especiais",
                })
    except Exception:
        pass
    return empenhos


# ==============================================================================
# INTEGRAÇÃO COM OBRASGOV.BR
# ==============================================================================

def _consultar_obrasgov(
    municipio: str = "",
    uf: str = "",
    tipo_obra: str = "",
) -> List[Dict[str, Any]]:
    """
    Consulta projetos de investimento no Obrasgov.br.
    Retorna dados de obras semelhantes como referência.
    Nunca lança exceção.
    """
    obras = []
    try:
        params = {"page_size": 20}
        if uf:
            params["uf_principal"] = uf
        if municipio:
            params["municipio"] = f"ilike.*{municipio}*"
        if tipo_obra:
            params["descricao"] = f"ilike.*{tipo_obra}*"
        resp = requests.get(
            OBRASGOV_PROJETOS,
            params=params,
            timeout=OBRASGOV_TIMEOUT,
            headers={"Accept": "application/json"},
        )
        if resp.status_code == 200:
            dados = resp.json()
            registros = dados if isinstance(dados, list) else dados.get("data", [])
            for reg in registros[:20]:
                if not isinstance(reg, dict):
                    continue
                obras.append({
                    "id": str(reg.get("id_projeto_investimento") or reg.get("id") or ""),
                    "nome": str(reg.get("nome") or reg.get("descricao") or ""),
                    "municipio": str(reg.get("municipio") or ""),
                    "uf": str(reg.get("uf") or ""),
                    "situacao": str(reg.get("situacao") or ""),
                    "valor": _valor_para_float(reg.get("valor_total") or reg.get("valor")),
                    "origem": "obrasgov",
                })
    except Exception:
        pass
    return obras


# ==============================================================================
# INTEGRAÇÃO COM COMPRAS.GOV.BR (preços CATMAT/CATSER)
# ==============================================================================

def _consultar_precos_compras(
    codigo: str,
    tipo: str = "MATERIAL",
    limite: int = 10,
) -> Dict[str, Any]:
    """
    Consulta preços praticados no Compras.gov.br.
    CORREÇÃO: usa codigoItemCatalogo (obrigatório) e _valor_para_float.
    """
    resultado = {
        "codigo": codigo, "tipo": tipo, "consulta_ok": False,
        "quantidade": 0, "minimo": None, "mediana": None, "maximo": None,
        "amostras": [], "erro": "",
    }
    try:
        try:
            codigo_int = int(str(codigo).strip())
        except (ValueError, TypeError):
            resultado["erro"] = "Código inválido."
            return resultado
        url = COMPRAS_PRECO_SERVICO if tipo == "SERVICO" else COMPRAS_PRECO_MATERIAL
        resp = requests.get(
            url,
            params={"codigoItemCatalogo": codigo_int, "pagina": 1},
            timeout=COMPRAS_TIMEOUT,
            headers={"Accept": "application/json", "User-Agent": "COADI-SPI-GAEB/1.0"},
        )
        if resp.status_code != 200:
            resultado["erro"] = f"HTTP {resp.status_code}"
            return resultado
        dados = resp.json()
        registros = dados.get("resultado") or dados.get("data") or []
        precos = []
        amostras = []
        for reg in (registros[:limite] if isinstance(registros, list) else []):
            if not isinstance(reg, dict):
                continue
            preco = _valor_para_float(reg.get("precoUnitario"))
            if preco is None or preco <= 0:
                continue
            precos.append(preco)
            amostras.append({
                "preco": preco,
                "fornecedor": str(reg.get("nomeFornecedor") or ""),
                "data": str(reg.get("dataCompra") or ""),
            })
        if precos:
            precos.sort()
            n = len(precos)
            mediana = precos[n // 2] if n % 2 == 1 else (precos[n // 2 - 1] + precos[n // 2]) / 2
            resultado.update({
                "consulta_ok": True, "quantidade": n,
                "minimo": precos[0], "mediana": round(mediana, 2), "maximo": precos[-1],
                "amostras": amostras[:5],
            })
        else:
            resultado["erro"] = "Nenhum preço válido."
    except Exception as erro:
        resultado["erro"] = str(erro)
    return resultado


# ==============================================================================
# ESTRUTURA DE MEDIÇÕES POR OBRA (agrupamento)
# ==============================================================================

def _agrupar_por_obra(
    texto: str,
    numero_processo: str = "",
) -> Dict[str, Any]:
    """
    Agrupa medições por obra: nome, contrato, município, tipo de obra.
    Retorna dict com metadados da obra e lista de medições ordenadas por data.
    """
    contratos = localizar_contratos(texto)
    municipio = localizar_municipio(texto)
    tipo_obra = localizar_tipo_obra(texto)
    empresa = localizar_empresa(texto)
    fiscal = localizar_fiscal(texto)
    engenheiro = localizar_engenheiro(texto)
    cnpjs = localizar_cnpjs(texto)

    nome_obra = "OBRA NÃO IDENTIFICADA"
    for linha in (texto or "").splitlines():
        l = _normalizar(linha)
        if any(p in l for p in ("obra", "reforma", "ampliação", "construção", "pavimentação", "drenagem", "hospital", "upa", "escola", "creche", "ponte")):
            nome_obra = linha.strip()
            break

    datas = localizar_datas(texto)
    data_inicio = datas[0] if datas else ""
    data_fim = datas[-1] if len(datas) > 1 else ""

    return {
        "numero_processo": numero_processo,
        "nome_obra": nome_obra,
        "contrato": contratos[0] if contratos else "",
        "contratos_citados": contratos,
        "municipio": municipio,
        "tipo_obra": tipo_obra,
        "empresa": empresa,
        "cnpjs": cnpjs,
        "fiscal": fiscal,
        "engenheiro": engenheiro,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
    }


def _extrair_medicoes_por_data(texto: str) -> List[Dict[str, Any]]:
    """
    Extrai medições com data, valor e status.
    CORREÇÃO: associa data/valor por proximidade ao número da medição
    (não mais por índice de lista), evitando pareamentos errados.
    """
    medicoes = identificar_todas_medicoes(texto)
    empenhos = localizar_empenhos(texto)
    notas = localizar_notas_fiscais(texto)
    status = status_medicao(texto)

    resultado = []
    for numero in medicoes:
        # Encontra o trecho da menção "Nª medição" e extrai contexto próximo
        padrao = re.compile(
            rf"\b{numero}\s*(?:ª|a)?\s*mediç[aã]o",
            re.IGNORECASE,
        )
        m = padrao.search(texto or "")
        data = ""
        valor = None
        if m:
            inicio = max(0, m.start() - 200)
            fim = min(len(texto), m.end() + 200)
            contexto = texto[inicio:fim]
            data_m = REGEX_DATA.search(contexto)
            if data_m:
                data = data_m.group(0)
            valor_m = REGEX_VALOR.search(contexto)
            if valor_m:
                valor = _valor_para_float(valor_m.group(0))
        if not data:
            datas = localizar_datas(texto)
            data = datas[0] if datas else ""
        if valor is None:
            valores = localizar_valores(texto)
            valor = _valor_para_float(valores[0]) if valores else None
        resultado.append({
            "numero": numero,
            "data": data,
            "valor": valor,
            "valor_formatado": _formatar_moeda(valor),
            "empenhos": empenhos,
            "notas_fiscais": notas,
            "status": status,
        })

    def _chave_data(m):
        d = m.get("data") or ""
        try:
            dia, mes, ano = d.split("/")
            return (ano, mes, dia)
        except Exception:
            return ("9999", "99", "99")

    resultado.sort(key=_chave_data)
    return resultado


# ==============================================================================
# CÁLCULO DE PERCENTUAIS (medido / pago)
# ==============================================================================

def _calcular_percentuais(
    medicoes: List[Dict[str, Any]],
    empenhos_sei: List[Dict[str, Any]],
    valor_total_contrato: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calcula:
      - valor_total_medido: soma dos valores das medições
      - valor_total_pago: soma dos empenhos autorizados no SEI (com valor extraído)
      - percentual_medido: medido / total_contrato
      - percentual_pago: pago / total_contrato
      - valor_falta_pagar: total_contrato - pago
    """
    valor_medido = sum(m.get("valor") or 0 for m in medicoes if m.get("valor"))
    valor_pago = sum(e.get("valor") or 0 for e in empenhos_sei if e.get("valor"))

    total = valor_total_contrato
    if total is None:
        total = max(valor_medido, valor_pago) or 0

    percentual_medido = (valor_medido / total * 100) if total > 0 else 0
    percentual_pago = (valor_pago / total * 100) if total > 0 else 0
    falta_pagar = max(0, total - valor_pago)

    return {
        "valor_total_contrato": total,
        "valor_total_contrato_formatado": _formatar_moeda(total),
        "valor_total_medido": valor_medido,
        "valor_total_medido_formatado": _formatar_moeda(valor_medido),
        "valor_total_pago": valor_pago,
        "valor_total_pago_formatado": _formatar_moeda(valor_pago),
        "valor_falta_pagar": falta_pagar,
        "valor_falta_pagar_formatado": _formatar_moeda(falta_pagar),
        "percentual_medido": round(percentual_medido, 2),
        "percentual_pago": round(percentual_pago, 2),
        "percentual_falta": round(max(0, 100 - percentual_pago), 2),
    }


# ==============================================================================
# OBSERVAÇÕES: Transferegov vs SEI
# ==============================================================================

def _gerar_observacoes(
    metadados: Dict[str, Any],
    medicoes: List[Dict[str, Any]],
    empenhos_sei: List[Dict[str, Any]],
    empenhos_transferegov: List[Dict[str, Any]],
) -> List[str]:
    obs = []
    empenhos_sei_nums = {e.get("numero") for e in empenhos_sei}
    for m in medicoes:
        if m.get("status") == "SEM EMPENHO":
            obs.append(f"Medição {m['numero']}: sem empenho autorizado no SEI — verificar se o empenho já foi emitido ou se falta documento.")
        if m.get("status") == "EMPENHO CANCELADO":
            obs.append(f"Medição {m['numero']}: empenho cancelado/anulado/estornado — verificar se há novo empenho substituto.")
        if m.get("status") == "AGUARDANDO NF":
            obs.append(f"Medição {m['numero']}: aguardando nota fiscal — verificar se a NF já foi anexada ao SEI.")
        if m.get("status") == "AGUARDANDO PAGAMENTO":
            obs.append(f"Medição {m['numero']}: aguardando pagamento — conferir ordem bancária no SEI.")

    if empenhos_sei and not empenhos_transferegov:
        obs.append("Há empenhos autorizados no SEI, mas nenhum empenho correspondente foi localizado no Transferegov. Verificar se os dados de execução financeira precisam ser lançados no Transferegov.")
    elif empenhos_sei and empenhos_transferegov:
        nums_sei = {e.get("numero") for e in empenhos_sei if e.get("numero")}
        nums_tg = {e.get("numero") for e in empenhos_transferegov if e.get("numero")}
        faltando_tg = nums_sei - nums_tg
        if faltando_tg:
            obs.append(f"Empenhos do SEI não localizados no Transferegov: {', '.join(sorted(faltando_tg)[:5])}. Verificar lançamento no Transferegov.")

    if medicoes and not empenhos_transferegov:
        obs.append("As medições do SEI ainda não têm empenhos correspondentes no Transferegov. O boletim de medição precisa ser inserido no Transferegov pela contratada e atestado pelo fiscal.")

    if not metadados.get("contrato"):
        obs.append("Contrato não identificado no SEI — verificar se o contrato está anexado ao processo.")
    if not metadados.get("fiscal"):
        obs.append("Fiscal do contrato não identificado no SEI — verificar portaria de designação.")
    if not metadados.get("empresa"):
        obs.append("Empresa executora não identificada no SEI — verificar contrato ou empenho.")
    if not metadados.get("data_inicio") or not metadados.get("data_fim"):
        obs.append("Datas de início/fim da obra não identificadas no SEI — verificar cronograma contratual.")

    return obs


# ==============================================================================
# ANÁLISE PRINCIPAL (com IA obrigatória)
# ==============================================================================

_CACHE_MEDICOES: Dict[str, Dict[str, Any]] = {}


def _cache_obter(chave: str) -> Optional[Dict[str, Any]]:
    return _CACHE_MEDICOES.get(chave)


def _cache_salvar(chave: str, valor: Dict[str, Any]) -> None:
    if len(_CACHE_MEDICOES) > 64:
        for k in list(_CACHE_MEDICOES.keys())[:32]:
            _CACHE_MEDICOES.pop(k, None)
    _CACHE_MEDICOES[chave] = valor


def analisar_medicao(
    texto: str,
    numero_processo: str = "",
    usar_ia: bool = True,
    consultar_transferegov: bool = True,
    consultar_obrasgov: bool = True,
    consultar_compras: bool = True,
) -> Dict[str, Any]:
    """
    Análise completa de medições de obra.
    CORREÇÃO: extrai valor dos empenhos do SEI a partir do texto em cache,
    para que percentual_pago seja funcional (antes era sempre 0).
    """
    t0 = time.time()
    texto = str(texto or "")
    numero_processo = str(numero_processo or "")

    chave_cache = f"{numero_processo}::{_hash(texto)}"
    cache = _cache_obter(chave_cache)
    if cache and not usar_ia:
        cache["tempo_ms"] = 0
        cache["reutilizado"] = True
        return cache

    metadados = _agrupar_por_obra(texto, numero_processo)
    medicoes = _extrair_medicoes_por_data(texto)

    # CORREÇÃO: extrair empenhos do SEI COM valores do texto em cache
    empenhos_sei = []
    try:
        docs = obter_documentos_sei_cache(numero_processo=numero_processo, limite=200) or []
        texto_docs = "\n\n".join(
            str(d.get("texto") or "") for d in docs if str(d.get("texto") or "").strip()
        )
        nums_empenho = localizar_empenhos(texto_docs)
        for num in nums_empenho:
            # Procura o NE no texto e captura o valor mais próximo (R$ ...)
            padrao_ne = re.escape(num)
            match = re.search(padrao_ne, texto_docs, re.IGNORECASE)
            valor_empenho = None
            if match:
                inicio = max(0, match.start() - 200)
                fim = min(len(texto_docs), match.end() + 200)
                contexto = texto_docs[inicio:fim]
                valores = REGEX_VALOR.findall(contexto)
                if valores:
                    # Usa o primeiro valor encontrado no contexto
                    valor_empenho = _valor_para_float(valores[0])
            empenhos_sei.append({
                "numero": num,
                "valor": valor_empenho,
                "valor_formatado": _formatar_moeda(valor_empenho) if valor_empenho else "",
                "origem": "sei_cache",
            })
    except Exception:
        pass

    empenhos_transferegov = []
    if consultar_transferegov:
        empenhos_transferegov = _consultar_empenhos_transferegov(
            numero_processo=numero_processo,
            contrato=metadados.get("contrato", ""),
            municipio=metadados.get("municipio", ""),
        )

    obrasgov = []
    if consultar_obrasgov:
        obrasgov = _consultar_obrasgov(
            municipio=metadados.get("municipio", ""),
            tipo_obra=metadados.get("tipo_obra", ""),
        )

    percentuais = _calcular_percentuais(medicoes, empenhos_sei)

    grafico_pizza = {
        "pago": {
            "valor": percentuais["valor_total_pago"],
            "valor_formatado": percentuais["valor_total_pago_formatado"],
            "cor": "amarelo",
            "percentual": percentuais["percentual_pago"],
        },
        "falta_pagar": {
            "valor": percentuais["valor_falta_pagar"],
            "valor_formatado": percentuais["valor_falta_pagar_formatado"],
            "cor": "vermelho",
            "percentual": percentuais["percentual_falta"],
        },
        "total": {
            "valor": percentuais["valor_total_contrato"],
            "valor_formatado": percentuais["valor_total_contrato_formatado"],
        },
    }

    observacoes = _gerar_observacoes(metadados, medicoes, empenhos_sei, empenhos_transferegov)

    apoio_ia: Dict[str, Any]
    if usar_ia:
        pergunta = (
            "Analise estas medições de obra pública e retorne JSON com as chaves: "
            "resumo (str), alertas (list[str]), proximos_passos (list[str]). "
            "Considere os percentuais medido/pago, as observações sobre SEI e Transferegov. "
            "Se faltar dado, diga o que falta conferir. Seja conciso."
        )
        dados_para_ia = {
            "obra": metadados,
            "medicoes": medicoes,
            "percentuais": percentuais,
            "empenhos_sei": empenhos_sei,
            "empenhos_transferegov": empenhos_transferegov,
            "observacoes": observacoes,
        }
        try:
            apoio_ia = enriquecer_analise_com_ia(
                modulo="medicoes",
                dados=dados_para_ia,
                texto_documental=_limitar(texto, LIMITE_TEXTO_IA),
                pergunta_especifica=pergunta,
            )
        except Exception as erro:
            apoio_ia = {
                "modulo": "medicoes", "sucesso": False, "provedor": "fallback",
                "modelo": "", "resumo_ia": "", "alertas_ia": [],
                "proximos_passos_ia": [], "texto_bruto": "", "erro": str(erro),
            }
    else:
        apoio_ia = {
            "modulo": "medicoes", "sucesso": False, "provedor": "desativado",
            "modelo": "", "resumo_ia": "", "alertas_ia": [],
            "proximos_passos_ia": [], "texto_bruto": "", "erro": "IA desativada.",
        }

    resultado = {
        "numero_processo": numero_processo,
        "obra": metadados,
        "medicoes": medicoes,
        "percentuais": percentuais,
        "grafico_pizza": grafico_pizza,
        "empenhos_sei": empenhos_sei,
        "empenhos_transferegov": empenhos_transferegov,
        "obrasgov_referencia": obrasgov,
        "observacoes": observacoes,
        "apoio_ia": apoio_ia,
        "fonte_ia": apoio_ia.get("provedor", "fallback"),
        "alertas_ia": apoio_ia.get("alertas_ia", []),
        "proximos_passos_ia": apoio_ia.get("proximos_passos_ia", []),
        "resumo_ia": apoio_ia.get("resumo_ia", ""),
        "tempo_ms": int((time.time() - t0) * 1000),
        "reutilizado": False,
    }

    _cache_salvar(chave_cache, resultado)
    return resultado


# ==============================================================================
# DASHBOARD
# ==============================================================================

def resumo_dashboard(medicoes: List[Dict]) -> Dict[str, Any]:
    pagas = aguardando_pagamento = aguardando_nf = sem_empenho = canceladas = 0
    total_pago = total_medido = 0.0
    try:
        for m in medicoes or []:
            status = (m or {}).get("status", "")
            if status == "PAGA":
                pagas += 1
            elif status == "AGUARDANDO PAGAMENTO":
                aguardando_pagamento += 1
            elif status == "AGUARDANDO NF":
                aguardando_nf += 1
            elif status == "SEM EMPENHO":
                sem_empenho += 1
            elif status == "EMPENHO CANCELADO":
                canceladas += 1
            total_medido += (m or {}).get("valor") or 0
            if status == "PAGA":
                total_pago += (m or {}).get("valor") or 0
    except Exception:
        pass
    return {
        "total": len(medicoes or []),
        "pagas": pagas,
        "aguardando_pagamento": aguardando_pagamento,
        "aguardando_nf": aguardando_nf,
        "sem_empenho": sem_empenho,
        "empenho_cancelado": canceladas,
        "valor_total_medido": total_medido,
        "valor_total_pago": total_pago,
    }


# ==============================================================================
# EXECUÇÃO STANDALONE
# ==============================================================================

if __name__ == "__main__":
    print("=" * 65)
    print("TESTE DE ANÁLISE DE MEDIÇÕES (com Transferegov + Obrasgov + IA)")
    print("=" * 65)
    res = analisar_medicao(
        texto="1ª medição R$ 100.000,00 em 10/01/2025. Empenho 2025NE000123. "
              "Contrato 012/2024. Município de Canguaretama. Reforma de hospital. "
              "Empresa Construtora XYZ Ltda. Fiscal: João Silva.",
        numero_processo="00610023.001234/2024-56",
        usar_ia=True,
    )
    print(json.dumps({
        "obra": res.get("obra"),
        "medicoes": res.get("medicoes"),
        "percentuais": res.get("percentuais"),
        "grafico_pizza": res.get("grafico_pizza"),
        "observacoes": res.get("observacoes"),
        "fonte_ia": res.get("fonte_ia"),
        "tempo_ms": res.get("tempo_ms"),
    }, ensure_ascii=False, indent=2, default=str))