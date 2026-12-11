# utils.py
# Utilitários centrais: regexes, extração, identificação legal e tratamento de dados
# Otimizado para SEI-RN (SEAD-RN, SESAP-RN, COADI, SPI, GAEB)

import re
import unicodedata
from datetime import datetime
from typing import List, Optional, Dict, Any


# =====================================================
# REGEXES ESPECIALIZADAS PARA O SEI-RN
# =====================================================

# Padrões de processo no SEI-RN:
# 17 dígitos: 00610023.001234/2024-56 ou 00610.001234/2024-56
# 20 dígitos: 00610023.00001234/2024-56
REGEX_PROCESSO = re.compile(
    r"\b\d{5,8}\.?\d{6,8}/?\d{4}-?\d{2}\b"
)

# IDs de documentos gerados no SEI-RN (geralmente números de 6 a 10 dígitos)
REGEX_ID_DOCUMENTO = re.compile(
    r"(?:id_documento\s*[=:]?\s*(\d{5,10})|"
    r"(?:doc(?:umento)?\.?|nº|numero)\s*(?:sei)?\s*[:\.]?\s*(\d{6,10})|"
    r"(?:sei\s*n[º°o.]?\s*)(\d{6,10}))",
    re.IGNORECASE,
)

# CNPJ e CPF
REGEX_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
REGEX_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")

# Valores monetários em Real
REGEX_VALOR = re.compile(r"R\$\s*[\d\.]+(?:,\d{2})?", re.IGNORECASE)

# Empenhos (ex: 2024NE000123 ou 2023NE00145)
REGEX_EMPENHO = re.compile(r"\b\d{4}NE\d+\b", re.IGNORECASE)

# Notas Fiscais (NF / DANFE / NF-e / Nota Fiscal Eletrônica)
REGEX_NOTA_FISCAL = re.compile(
    r"(?:nota\s*fiscal(?:\s*eletr[ôo]nica)?|danfe|nf-?e?|nf)[\sº°n:.-]*(\d{1,9})",
    re.IGNORECASE,
)

# Ordens Bancárias (OB / Siafe)
REGEX_ORDEM_BANCARIA = re.compile(
    r"(?:ordem\s*banc[áa]ria|ob)[\sº°n:.-]*([\w\-\/\.]+)",
    re.IGNORECASE,
)

# Contratos e Aditivos
REGEX_CONTRATO = re.compile(
    r"(?:contrato(?:\s+administrativo)?|ct)[\sº°n:.-]*(\d{1,5}(?:/\d{4})?)",
    re.IGNORECASE,
)
REGEX_ADITIVO = re.compile(
    r"(\d+)[º°ªa]?\s*(?:termo\s*)?aditivo",
    re.IGNORECASE,
)

# Medições de obras e serviços
REGEX_MEDICAO = re.compile(
    r"(\d+)[º°ªa]?\s*mediç[aã]o",
    re.IGNORECASE,
)

# Datas em formato brasileiro
REGEX_DATA = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")

# Contatos
REGEX_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
REGEX_TELEFONE = re.compile(r"(?:\+55\s?)?(?:\(?\d{2}\)?\s?)?(?:9?\d{4})[-\s]?\d{4}")

# Fiscais de Contrato (Portarias de Designação de Fiscais)
REGEX_FISCAL = re.compile(
    r"(?:fiscal(?:\s+(?:titular|substitut[oa]|t[ée]cnic[oa]|administrativ[oa]))?|gestor(?:\s+do\s+contrato)?|engenheiro\s+fiscal)"
    r"\s*[:\-]?\s*"
    r"([A-ZÀ-Ü][a-zà-ü]+(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ü][a-zà-ü]+){1,6})"
    r"(?:\s*[,\-/]?\s*(?:mat(?:rícula|ricula)?\.?\s*[:nº°]*\s*(\d{3,8}))?)"
    r"(?:\s*[,\-/]?\s*(?:lot(?:ação|acao|ado\s+n[oa])?\.?\s*[:]*\s*([A-ZÀ-Ü/\-\s]{3,40}))?)?",
    re.IGNORECASE,
)

# Portaria de designação de fiscal
REGEX_PORTARIA_FISCAL = re.compile(
    r"(?:portaria|designa[çc][ãa]o)\s*(?:n[º°o.]?|se[iI])?\s*(\d{1,6}(?:/\d{4})?)",
    re.IGNORECASE,
)

# Itens / Materiais / Equipamentos / Mão de Obra / Serviços
REGEX_ITEM_PEDIDO = re.compile(
    r"(?:item|material|equipamento|m[ãa]o\s*de\s*obra|servi[çc]o|insumo|medicamento|produto)"
    r"\s*[:.\-]?\s*"
    r"(.+?)(?:\n|;|$)",
    re.IGNORECASE,
)

# Unidades administrativas (setores / órgãos do RN)
REGEX_UNIDADE_ADMIN = re.compile(
    r"(?:SEAD|SESAP|COADI|SPI|GAEB|COPCON|FES|CAF|COF|CPL|ASSEJUR|PGE|CONTROL|"
    r"Hospital\s+[A-ZÀ-Ü][a-zà-ü]+(?:\s+[A-ZÀ-Ü][a-zà-ü]+)*|"
    r"CCOMP|GAB(?:INETE)?|UAS[A-Z]*|SUBCONT|SUAG|"
    r"[A-Z]{2,6}/SEAD|[A-Z]{2,6}/SESAP)",
    re.IGNORECASE,
)


# =====================================================
# DATAS E HORAS
# =====================================================

def agora() -> str:
    """Retorna timestamp ISO formatado."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoje_br() -> str:
    """Retorna data de hoje em formato brasileiro DD/MM/AAAA."""
    return datetime.now().strftime("%d/%m/%Y")


def formatar_data_br(data_iso: Optional[str]) -> str:
    """Converte ISO para formato brasileiro amigável."""
    if not data_iso:
        return "—"
    try:
        dt = datetime.fromisoformat(data_iso)
        return dt.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(data_iso)


# =====================================================
# NORMALIZAÇÃO DE NÚMERO DE PROCESSO
# =====================================================

def normalizar_processo(numero: str) -> str:
    """Padroniza formato de processo SEI-RN."""
    if not numero:
        return ""
    apenas_digitos = re.sub(r"\D", "", str(numero))
    if len(apenas_digitos) == 17:
        # Ex: 00610.001234/2024-56
        return f"{apenas_digitos[:5]}.{apenas_digitos[5:11]}/{apenas_digitos[11:15]}-{apenas_digitos[15:]}"
    elif len(apenas_digitos) == 20:
        # Ex: 00610023.001234/2024-56
        return f"{apenas_digitos[:8]}.{apenas_digitos[8:14]}/{apenas_digitos[14:18]}-{apenas_digitos[18:]}"
    return numero.strip()


def extrair_numero_processo(texto: str) -> Optional[str]:
    """Localiza o primeiro número de processo no texto."""
    if not texto:
        return None
    m = REGEX_PROCESSO.search(texto)
    if m:
        return normalizar_processo(m.group(0))
    return None


def extrair_todos_processos(texto: str) -> List[str]:
    """Localiza e normaliza todos os números de processo únicos."""
    if not texto:
        return []
    encontrados = []
    for item in REGEX_PROCESSO.findall(texto):
        p = normalizar_processo(item)
        if p and p not in encontrados:
            encontrados.append(p)
    return encontrados


# =====================================================
# EXTRAÇÃO DE IDENTIFICADORES E DADOS DE PROCESSO
# =====================================================

def extrair_ids_documento(texto: str) -> List[str]:
    """
    Extrai identificadores únicos de documentos do SEI-RN (IDs de 6 a 10 dígitos).
    """
    if not texto:
        return []
    ids = set()
    for match in REGEX_ID_DOCUMENTO.finditer(texto):
        # A regex tem 3 grupos de captura alternados
        for g in match.groups():
            if g and len(g.strip()) >= 5:
                ids.add(g.strip())
    # Também busca números isolados precedidos de 'SEI' ou 'Doc'
    outros = re.findall(r"(?:SEI|Doc(?:umento)?)\s*[:#º°]?\s*(\d{6,9})", texto, re.IGNORECASE)
    ids.update(outros)
    return sorted(list(ids))


def extrair_contratos(texto: str) -> List[str]:
    """Extrai menções a números de contratos."""
    if not texto:
        return []
    contratos = set()
    for m in REGEX_CONTRATO.finditer(texto):
        c = m.group(1).strip()
        if c:
            contratos.add(c)
    return sorted(list(contratos))


def extrair_aditivos(texto: str) -> List[str]:
    """Extrai referências a termos aditivos (ex: 1º Aditivo, 2º Termo Aditivo)."""
    if not texto:
        return []
    aditivos = set()
    for m in REGEX_ADITIVO.finditer(texto):
        num = m.group(1)
        aditivos.add(f"{num}º Termo Aditivo")
    return sorted(list(aditivos))


def extrair_medicoes(texto: str) -> List[str]:
    """Extrai menções a medições de obras (ex: 1ª Medição, 3ª Medição)."""
    if not texto:
        return []
    medicoes = set()
    for m in REGEX_MEDICAO.finditer(texto):
        num = m.group(1)
        medicoes.add(f"{num}ª Medição")
    return sorted(list(medicoes))


def extrair_empenhos(texto: str) -> List[str]:
    """Extrai números de notas de empenho."""
    if not texto:
        return []
    return sorted(set(REGEX_EMPENHO.findall(texto)))


def extrair_notas_fiscais(texto: str) -> List[str]:
    """Extrai números de Notas Fiscais."""
    if not texto:
        return []
    nfs = set()
    for m in REGEX_NOTA_FISCAL.finditer(texto):
        nf = m.group(1).strip()
        if nf and len(nf) <= 9:
            nfs.add(nf)
    return sorted(list(nfs))


def extrair_ordens_bancarias(texto: str) -> List[str]:
    """Extrai números de Ordens Bancárias (OBs)."""
    if not texto:
        return []
    obs = set()
    for m in REGEX_ORDEM_BANCARIA.finditer(texto):
        ob = m.group(1).strip()
        if ob:
            obs.add(ob)
    return sorted(list(obs))


def extrair_valores(texto: str) -> List[str]:
    """Extrai valores monetários em Real (R$)."""
    if not texto:
        return []
    return sorted(set(REGEX_VALOR.findall(texto)))


def parse_valor_monetario(valor_str: str) -> float:
    """Converte 'R$ 123.456,78' para float 123456.78."""
    if not valor_str:
        return 0.0
    limpo = re.sub(r"[^\d,\.]", "", valor_str)
    limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return 0.0


def formatar_moeda_br(valor: float) -> str:
    """Formata valor float para string 'R$ 1.234,56'."""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def extrair_cnpjs(texto: str) -> List[str]:
    """Extrai CNPJs únicos."""
    if not texto:
        return []
    return sorted(set(REGEX_CNPJ.findall(texto)))


def extrair_cpfs(texto: str) -> List[str]:
    """Extrai CPFs únicos."""
    if not texto:
        return []
    return sorted(set(REGEX_CPF.findall(texto)))


def extrair_datas(texto: str) -> List[str]:
    """Extrai datas no padrão DD/MM/AAAA."""
    if not texto:
        return []
    return sorted(set(REGEX_DATA.findall(texto)))


def extrair_emails(texto: str) -> List[str]:
    """Extrai endereços de e-mail."""
    if not texto:
        return []
    return sorted(set(REGEX_EMAIL.findall(texto)))


def extrair_telefones(texto: str) -> List[str]:
    """Extrai números de telefone."""
    if not texto:
        return []
    return sorted(set(REGEX_TELEFONE.findall(texto)))


def extrair_empresa(texto: str) -> Optional[str]:
    """Extrai razão social ou nome fantasia da empresa contratada/interessada."""
    if not texto:
        return None
    # 1. Padrão precedido por 'Contratada:', 'Empresa:', 'Interessado:', 'Favorecido:'
    m = re.search(
        r"(?:contratada|empresa|favorecido|interessado|credor)\s*[:\-]?\s*([^,\n\r]+?)(?=,|\bcnpj\b|\bcpf\b|\n|$)",
        texto,
        re.IGNORECASE,
    )
    if m:
        emp = m.group(1).strip()
        emp = re.sub(r"\s+", " ", emp)
        if len(emp) > 3:
            return emp.upper()

    # 2. Padrão linha contendo termo societário
    linhas = texto.splitlines()
    palavras = [" ltda", " s/a", " s.a.", " eireli", " me ", " epp ", " construtora", " distribuidora"]
    for linha in linhas:
        l_low = f" {linha.lower()} "
        if any(p in l_low for p in palavras):
            limpo = re.sub(r"(?:empresa|contratada|interessado|favorecido)\s*[:\-]?\s*", "", linha, flags=re.IGNORECASE).strip()
            limpo = re.split(r"(?:,|\bcnpj\b|\bcpf\b)", limpo, flags=re.IGNORECASE)[0].strip()
            if 3 < len(limpo) < 90:
                return limpo.upper()

    return None


# =====================================================
# IDENTIFICAÇÃO DE ÓRGÃO (SEAD-RN / SESAP-RN)
# =====================================================

def identificar_orgao(texto: str) -> str:
    """
    Identifica se o processo é primordialmente da SEAD-RN, SESAP-RN ou outro órgão estadual.
    """
    t = (texto or "").lower()

    score_sead = 0
    score_sesap = 0

    termos_sead = [
        "sead", "secretaria de estado da administração", "secretaria de administracao",
        "copcon", "coadi", "spi", "subsecretaria de projetos e infraestrutura",
        "gaeb/sead", "patrimonio", "compras corporativas", "cpl/sead"
    ]
    for termo in termos_sead:
        if termo in t:
            score_sead += 2

    termos_sesap = [
        "sesap", "secretaria de estado da saúde pública", "secretaria de saude",
        "saúde pública", "fes", "fundo estadual de saúde", "caf", "medicamento",
        "hospital", "leito", "insumo hospitalar", "urgência e emergência",
        "walfredo gurgel", "deoclecio marques", "tarcisio maia", "samu", "ccomp"
    ]
    for termo in termos_sesap:
        if termo in t:
            score_sesap += 2

    if score_sesap > score_sead:
        return "SESAP-RN"
    elif score_sead > score_sesap:
        return "SEAD-RN"
    elif score_sead > 0 and score_sead == score_sesap:
        return "SEAD-RN / SESAP-RN"
    return "GOV-RN (Geral)"


# =====================================================
# IDENTIFICAÇÃO DO REGIME JURÍDICO (LEI 14.133 / LEI 8.666)
# =====================================================

def identificar_regime_legal(texto: str) -> Dict[str, Any]:
    """
    Identifica se o processo/contrato é regido pela Nova Lei de Licitações (Lei 14.133/2021)
    ou pelo regime anterior (Lei 8.666/1993), apontando os artigos fundamentais.
    """
    t = (texto or "").lower()

    mencoes_14133 = len(re.findall(r"14\.?133", t))
    mencoes_8666 = len(re.findall(r"8\.?666", t))

    # Critério temporal se houver data de contrato/edital
    if mencoes_14133 and mencoes_8666:
        regime = "Menções às Leis 14.133/2021 e 8.666/1993 — confirmar o regime do contrato"
        descricao = "Há referências aos dois regimes; confirmar qual rege o objeto e o contrato"
        artigos_chave = {}
    elif mencoes_14133:
        regime = "Lei 14.133/2021"
        descricao = "Nova Lei de Licitações e Contratos Administrativos"
        artigos_chave = {
            "aditivo_prazo": "Art. 107 (serviços contínuos) ou Art. 111 (escopo predeterminado)",
            "aditivo_valor": "Art. 124 a 126 (limites de 25% para acréscimos/supressões)",
            "apostilamento": "Art. 136 (reajuste por índice, repactuação, variações cambiais)",
            "medicao_obras": "Art. 140 (recebimento provisório e definitivo)",
            "notificacao": "Art. 156 e 157 (sanções e prazo para defesa prévia)",
            "dispensa": "Art. 75",
            "inexigibilidade": "Art. 74",
        }
    elif mencoes_8666:
        regime = "Lei 8.666/1993"
        descricao = "Regime Jurídico Anterior (Contratos Vigentes/Legados)"
        artigos_chave = {
            "aditivo_prazo": "Art. 57, § 1º (motivos justificados) ou Art. 57, II (contínuos)",
            "aditivo_valor": "Art. 65, § 1º (limite legal de 25% ou 50% para reformas)",
            "apostilamento": "Art. 65, § 8º (reajuste por variação de índice)",
            "medicao_obras": "Art. 73 (recebimento e liquidação)",
            "notificacao": "Art. 86 a 88 (penalidades e contraditório)",
            "dispensa": "Art. 24",
            "inexigibilidade": "Art. 25",
        }
    else:
        regime = "Não identificado"
        descricao = "Confirmar o regime no edital, contrato e documentos de origem"
        artigos_chave = {}

    return {
        "regime": regime,
        "descricao": descricao,
        "mencoes_14133": mencoes_14133,
        "mencoes_8666": mencoes_8666,
        "artigos_chave": artigos_chave,
    }


# =====================================================
# IDENTIFICAÇÃO DO TIPO DE PROCESSO
# =====================================================

def identificar_tipo_processo(texto: str) -> str:
    """
    Classifica com precisão o tipo de processo administrativo.
    """
    t = (texto or "").lower()

    if any(k in t for k in ["medição", "medicao", "boletim de medição", "boletim de medicao"]):
        return "MEDICAO"
    if any(k in t for k in [
        "liquidação", "liquidacao", "ordem bancária", "ordem bancaria",
        "pagamento de fatura", "pagamento da nota fiscal", "atesto de nota fiscal",
    ]):
        return "PAGAMENTO"
    if any(k in t for k in ["termo de apostilamento", "apostilamento", "reajuste de preço", "reajuste salarial"]):
        return "APOSTILAMENTO"
    if any(k in t for k in ["termo aditivo", "aditamento", "prorrogação de prazo", "prorrogacao"]):
        return "ADITIVO"
    if any(k in t for k in ["dispensa de licitação", "dispensa de licitacao", "art. 75", "art. 24"]):
        return "DISPENSA"
    if any(k in t for k in ["inexigibilidade", "art. 74", "art. 25"]):
        return "INEXIGIBILIDADE"
    if any(k in t for k in ["ata de registro de preços", "ata de registro de precos", "adesão à ata", "carona"]):
        return "ARP"
    if any(k in t for k in ["terceirização de mão de obra", "terceirizacao de mao de obra", "mão de obra terceirizada", "mao de obra terceirizada"]):
        return "SERVICO_TERCEIRIZADO"
    if any(k in t for k in ["locação", "locacao", "aluguel"]):
        return "LOCACAO"
    if any(k in t for k in ["material hospitalar", "insumo hospitalar", "material médico", "material medico", "medicamento", "produto para saúde", "produto para saude"]):
        return "MATERIAL_HOSPITALAR"
    if any(k in t for k in ["equipamento", "aparelho médico", "aparelho medico", "equipamento hospitalar"]):
        return "EQUIPAMENTO"
    if any(k in t for k in ["bem de consumo", "bens de consumo", "material de consumo", "aquisição de bens", "aquisicao de bens"]):
        return "AQUISICAO_BENS"
    if any(k in t for k in ["obra", "reforma", "engenharia", "construção", "construcao"]):
        return "OBRA"
    if any(k in t for k in ["documento de formalização da demanda", "dfd"]):
        return "DFD"
    if any(k in t for k in ["estudo técnico preliminar", "etp"]):
        return "ETP"
    if any(k in t for k in ["termo de referência", "termo de referencia", "tr "]):
        return "TR"
    if any(k in t for k in ["aquisição", "aquisicao", "compra de", "processo de compras", "licitação", "licitacao"]):
        return "COMPRA"
    if any(k in t for k in ["notificação", "notificacao", "penalidade", "advertência", "multa contratual"]):
        return "PENALIDADE"
    if "contrato" in t:
        return "CONTRATO"
    if "nota de empenho" in t or "empenho" in t:
        return "EMPENHO"

    return "GERAL"


def _normalizar_classificacao(texto: str) -> str:
    texto_sem_acentos = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(
        caractere
        for caractere in texto_sem_acentos
        if not unicodedata.combining(caractere)
    ).casefold()


def identificar_categoria_objeto(texto: str) -> str:
    """Classifica a natureza geral do objeto sem confundi-la com a modalidade."""
    t = _normalizar_classificacao(texto)
    if re.search(r"\b(obra|obras|construcao|reforma|ampliacao|engenharia)\b", t):
        return "OBRA"
    if re.search(r"\b(locacao|aluguel)\b", t):
        return "LOCAÇÃO"
    if re.search(r"\b(servico|servicos|terceirizacao|consultoria)\b", t):
        return "SERVIÇO"
    if re.search(
        r"\b(compra|compras|aquisicao|aquisicoes|fornecimento|material|"
        r"materiais|equipamento|equipamentos|aparelho|aparelhos|produto|produtos)\b",
        t,
    ):
        return "COMPRA"
    return "NÃO IDENTIFICADA"


def identificar_modalidade_licitacao(texto: str) -> str:
    """Retorna modalidade/forma expressamente mencionada, sem escolher entre conflitos."""
    t = _normalizar_classificacao(texto)
    padroes = (
        ("PREGÃO ELETRÔNICO", r"\bpregao\s+eletronico\b"),
        ("PREGÃO PRESENCIAL", r"\bpregao\s+presencial\b"),
        ("PREGÃO", r"\bpregao\b"),
        ("CONCORRÊNCIA", r"\bconcorrencia\b"),
        ("CONCURSO", r"\bconcurso\b"),
        ("LEILÃO", r"\bleilao\b"),
        ("DIÁLOGO COMPETITIVO", r"\bdialogo\s+competitivo\b"),
        ("DISPENSA DE LICITAÇÃO", r"\bdispensa\s+(?:de|da)\s+licitacao\b"),
        ("INEXIGIBILIDADE", r"\binexigibilidade(?:\s+de\s+licitacao)?\b"),
        ("CREDENCIAMENTO", r"\bcredenciamento\b"),
    )
    encontradas = {
        modalidade
        for modalidade, padrao in padroes
        if modalidade != "PREGÃO" and re.search(padrao, t)
    }
    if "PREGÃO ELETRÔNICO" in encontradas or "PREGÃO PRESENCIAL" in encontradas:
        encontradas.discard("PREGÃO")
    elif re.search(r"\bpregao\b", t):
        encontradas.add("PREGÃO")
    if len(encontradas) == 1:
        return next(iter(encontradas))
    if encontradas:
        return "MÚLTIPLAS MENÇÕES — CONFIRMAR"
    return "NÃO IDENTIFICADA"


def identificar_fase_licitacao(texto: str) -> str:
    """Identifica a fase apenas por marcadores explícitos nos documentos."""
    t = _normalizar_classificacao(texto)
    if re.search(r"\b(revogada|revogacao|anulada|anulacao)\b", t):
        return "REVOGADA / ANULADA"
    if re.search(r"\b(fracassada|fracasso|deserta)\b", t):
        return "FRACASSADA / DESERTA"
    if re.search(r"\b(homologacao|adjudicacao|resultado final)\b", t):
        return "REALIZADA / CONCLUÍDA"
    if re.search(
        r"\b(edital publicado|aviso de licitacao|sessao publica|"
        r"recebimento de propostas|fase de julgamento|em disputa)\b",
        t,
    ):
        return "EM ANDAMENTO"
    if re.search(
        r"\b(planejamento da contratacao|contratacao planejada|"
        r"licitacao planejada|prevista a contratacao|solicitacao de abertura "
        r"de procedimento)\b",
        t,
    ):
        return "PLANEJAMENTO"
    return "NÃO IDENTIFICADA"


# =====================================================
# CHECKLIST DE CONFORMIDADE PROCESSUAL
# =====================================================

def gerar_checklist(tipo_processo: str, regime: str = "Não identificado") -> List[Dict[str, Any]]:
    """
    Retorna pontos de conferência; a aplicabilidade deve ser avaliada por pessoa.
    """
    t = (tipo_processo or "").upper()
    regime_texto = str(regime or "")
    is_14133 = "14.133" in regime_texto and "8.666" not in regime_texto
    is_8666 = "8.666" in regime_texto and "14.133" not in regime_texto
    if is_14133:
        base_legal_apostilamento = "Conferir art. 136 da Lei 14.133/2021 e a hipótese aplicável"
    elif is_8666:
        base_legal_apostilamento = "Conferir art. 65, § 8º, da Lei 8.666/1993 e a hipótese aplicável"
    else:
        base_legal_apostilamento = "Confirmar regime, fundamento e hipótese de apostilamento"

    checklists = {
        "MEDICAO": [
            {"item": "Boletim de Medição assinado pelo Fiscal/Engenheiro", "obrigatorio": True},
            {"item": "Diário de Obra e Relatório Fotográfico anexos no SEI", "obrigatorio": True},
            {"item": "Nota Fiscal / Fatura correspondente com valor exato", "obrigatorio": True},
            {"item": "CNDs atualizadas da Contratada (FGTS, CNDT, Federal, Estadual)", "obrigatorio": True},
            {"item": "Nota de Empenho vinculada com saldo suficiente", "obrigatorio": True},
            {"item": "Atesto formal da fiscalização no corpo do processo", "obrigatorio": True},
        ],
        "PAGAMENTO": [
            {"item": "Nota Fiscal eletrônica regular com atesto de recebimento", "obrigatorio": True},
            {"item": "Comprovação de regularidade fiscal e trabalhista (CNDs vigentes)", "obrigatorio": True},
            {"item": "Nota de Empenho (NE) devidamente liquidada", "obrigatorio": True},
            {"item": "Despacho de autorização do Ordenador de Despesas", "obrigatorio": True},
            {"item": "Conta bancária da contratada validada no SIAFE-RN", "obrigatorio": True},
        ],
        "APOSTILAMENTO": [
            {"item": "Previsão expressa no contrato ou edital quanto ao índice de reajuste", "obrigatorio": True},
            {"item": "Cumprimento do interregno mínimo de 1 (um) ano", "obrigatorio": True},
            {"item": "Memória de cálculo detalhada com base no índice oficial (IPCA/INCC)", "obrigatorio": True},
            {"item": "Certidão de regularidade fiscal e trabalhista", "obrigatorio": True},
            {"item": base_legal_apostilamento, "obrigatorio": False},
        ],
        "ADITIVO": [
            {"item": "Justificativa técnica detalhada e tempestiva formulada pelo Fiscal/Gestor", "obrigatorio": True},
            {"item": "Pesquisa de mercado demonstrando a vantajosidade da continuidade", "obrigatorio": True},
            {"item": "Declaração de disponibilidade orçamentária para o novo período/valor", "obrigatorio": True},
            {"item": "Manifestação de interesse formal da contratada", "obrigatorio": True},
            {"item": "Parecer Jurídico favorável da ASSEJUR / PGE-RN", "obrigatorio": True},
            {"item": "Autorização formal da Autoridade Competente (Secretário(a))", "obrigatorio": True},
        ],
        "OBRA": [
            {"item": "Projeto Básico/Executivo e Memorial Descritivo no processo", "obrigatorio": True},
            {"item": "Planilha Orçamentária balizada pelo SINAPI/SICRO com BDI discriminado", "obrigatorio": True},
            {"item": "ART/RRT de projeto e fiscalização anexadas", "obrigatorio": True},
            {"item": "Portaria de Designação da Comissão de Fiscalização", "obrigatorio": True},
            {"item": "Cronograma Físico-Financeiro aprovado", "obrigatorio": True},
        ],
        "PENALIDADE": [
            {"item": "Relatório circunstanciado de infração emitido pela Fiscalização", "obrigatorio": True},
            {"item": "Notificação formal com comprovação de recebimento pela empresa", "obrigatorio": True},
            {"item": "Abertura de prazo legal para Defesa Prévia (5 ou 15 dias úteis)", "obrigatorio": True},
            {"item": "Parecer Jurídico antes da decisão definitiva sancionatória", "obrigatorio": True},
        ],
    }

    itens = checklists.get(t, [
        {"item": "Identificação do Objeto e Unidade Demandante", "obrigatorio": True},
        {"item": "Documento de Formalização da Demanda (DFD)", "obrigatorio": True},
        {"item": "Disponibilidade orçamentária e financeira", "obrigatorio": True},
        {"item": "Manifestação da autoridade competente", "obrigatorio": True},
    ])
    return [
        {
            "item": f"Verificar conforme hipótese, objeto e fluxo: {item['item']}",
            "obrigatorio": False,
            "condicional": True,
            "observacao": (
                "A aplicabilidade não foi determinada automaticamente; conferir a norma, "
                "o edital, o contrato e as regras vigentes."
            ),
        }
        for item in itens
    ]


# =====================================================
# EXTRAÇÃO DE FISCAIS DE CONTRATO
# =====================================================

def extrair_fiscais(texto: str) -> List[Dict[str, str]]:
    """
    Extrai dados de fiscais de contrato (nome, matrícula, setor, tipo)
    de portarias, despachos ou termos contratuais do SEI-RN.
    """
    if not texto:
        return []

    fiscais = []
    vistos = set()

    # 1. Padrão estruturado via regex
    for m in REGEX_FISCAL.finditer(texto):
        nome = (m.group(1) or "").strip()
        matricula = (m.group(2) or "").strip()
        setor = (m.group(3) or "").strip()

        if not nome or len(nome) < 5:
            continue

        chave = nome.upper()
        if chave in vistos:
            continue
        vistos.add(chave)

        # Detectar tipo de fiscal pelo contexto precedente
        inicio = max(0, m.start() - 60)
        contexto = texto[inicio:m.start()].lower()
        tipo = "TITULAR"
        if "substitut" in contexto:
            tipo = "SUBSTITUTO"
        elif "técnic" in contexto or "tecnic" in contexto:
            tipo = "TÉCNICO"
        elif "administrativ" in contexto:
            tipo = "ADMINISTRATIVO"
        elif "gestor" in contexto:
            tipo = "GESTOR"
        elif "engenheiro" in contexto:
            tipo = "ENGENHEIRO FISCAL"

        fiscais.append({
            "nome": nome.title(),
            "matricula": matricula,
            "setor": setor.strip().upper() if setor else "",
            "tipo_fiscal": tipo,
        })

    # 2. Padrão por linhas com "Fiscal:" ou "Matrícula:"
    linhas = texto.splitlines()
    for i, linha in enumerate(linhas):
        l_low = linha.lower().strip()
        if ("fiscal" in l_low or "gestor do contrato" in l_low) and ":" in l_low:
            partes = linha.split(":", 1)
            if len(partes) == 2:
                nome_cand = partes[1].strip()
                # Limpar matrícula se junto
                mat = ""
                mat_m = re.search(r"mat(?:rícula)?\.?\s*[:nº°]*\s*(\d{3,8})", nome_cand, re.IGNORECASE)
                if mat_m:
                    mat = mat_m.group(1)
                    nome_cand = nome_cand[:mat_m.start()].strip().rstrip(",- ")

                if 5 < len(nome_cand) < 70:
                    chave = nome_cand.upper()
                    if chave not in vistos:
                        vistos.add(chave)
                        tipo = "TITULAR"
                        if "substitut" in l_low:
                            tipo = "SUBSTITUTO"
                        elif "gestor" in l_low:
                            tipo = "GESTOR"

                        fiscais.append({
                            "nome": nome_cand.title(),
                            "matricula": mat,
                            "setor": "",
                            "tipo_fiscal": tipo,
                        })

    return fiscais


def extrair_portaria_fiscal(texto: str) -> Optional[str]:
    """Extrai número de Portaria de Designação de Fiscal."""
    if not texto:
        return None
    m = REGEX_PORTARIA_FISCAL.search(texto)
    return m.group(1) if m else None


# =====================================================
# EXTRAÇÃO DE ITENS / MATERIAIS / SERVIÇOS DO PROCESSO
# =====================================================

def extrair_itens_pedido(texto: str) -> List[Dict[str, str]]:
    """
    Extrai itens, materiais, equipamentos, serviços e mão de obra
    solicitados no texto do processo SEI.
    """
    if not texto:
        return []

    itens = []
    vistos = set()

    # 1. Regex para padrões estruturados
    for m in REGEX_ITEM_PEDIDO.finditer(texto):
        desc = m.group(1).strip()
        if len(desc) < 5 or len(desc) > 200:
            continue
        chave = desc.upper()[:60]
        if chave in vistos:
            continue
        vistos.add(chave)

        # Detectar tipo
        contexto = texto[max(0, m.start()-30):m.start()].lower()
        tipo = "MATERIAL"
        if "servi" in contexto:
            tipo = "SERVIÇO"
        elif "equipamento" in contexto:
            tipo = "EQUIPAMENTO"
        elif "mão de obra" in contexto or "mao de obra" in contexto:
            tipo = "MÃO DE OBRA"
        elif "medicamento" in contexto or "insumo" in contexto:
            tipo = "MEDICAMENTO/INSUMO"

        itens.append({"descricao": desc, "tipo": tipo})

    # 2. Tabelas com numeração (Item 01, Item 02, etc.)
    for m in re.finditer(r"(?:item|lote)\s*(?:n[º°o.]?\s*)?(\d{1,3})\s*[-:.]?\s*(.+?)(?:\n|;|$)", texto, re.IGNORECASE):
        desc = m.group(2).strip()
        if 5 < len(desc) < 200:
            chave = desc.upper()[:60]
            if chave not in vistos:
                vistos.add(chave)
                itens.append({"descricao": desc, "tipo": "MATERIAL", "numero_item": m.group(1)})

    return itens


def extrair_unidades_administrativas(texto: str) -> List[str]:
    """Extrai nomes de unidades administrativas / setores do Governo RN mencionados no texto."""
    if not texto:
        return []
    unidades = set()
    for m in REGEX_UNIDADE_ADMIN.finditer(texto):
        u = m.group(0).strip().upper()
        if u and len(u) >= 2:
            unidades.add(u)
    return sorted(list(unidades))
