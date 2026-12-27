# workflow_engine.py
# Motor de fluxo e tramitação processual do SEI-RN
# Especializado em SEAD-RN, SESAP-RN, COADI, SPI, GAEB, COPCON e FES

from typing import Dict, List, Optional, Any


UNIDADES_SESAP = {
    "Alta direção e assessoramento": [
        ("GAB", "Gabinete do Secretário de Estado da Saúde Pública"),
        ("SAES", "Secretaria Adjunta de Estado da Saúde"),
        ("ASCOM", "Assessoria de Comunicação Social"),
        ("ASJUR / CJUR", "Assessoria / Consultoria Jurídica"),
        ("ASSEPLAN", "Assessoria Técnica de Planejamento e Gestão"),
        ("COGEP / OUVIDORIA", "Ouvidoria Estadual do SUS e Controle Social"),
        ("UCI / CONTROLE INTERNO", "Unidade de Controle Interno"),
    ],
    "Administração e infraestrutura (COAD)": [
        ("COAD", "Coordenadoria de Administração e Infraestrutura"),
        ("SGA", "Subcoordenadoria de Gestão Administrativa"),
        ("SGC", "Subcoordenadoria de Gestão de Contratos e Convênios"),
        ("SGL", "Subcoordenadoria de Licitações e Compras"),
        ("SGPL", "Subcoordenadoria de Patrimônio e Logística"),
        ("SEENG", "Setor de Engenharia e Arquitetura Hospitalar"),
    ],
    "Finanças, pessoas e assistência": [
        ("COFIN", "Coordenadoria de Planejamento, Orçamento e Finanças"),
        ("SOF", "Subcoordenadoria de Orçamento e Finanças"),
        ("SCON", "Subcoordenadoria de Contabilidade"),
        ("FES", "Fundo Estadual de Saúde"),
        ("CGRH", "Coordenadoria de Gestão do Trabalho e da Educação na Saúde"),
        ("SGP", "Subcoordenadoria de Gestão de Pessoas"),
        ("SGES", "Subcoordenadoria de Gestão da Educação na Saúde"),
        ("SESMT / QVT", "Segurança do Trabalho e Qualidade de Vida"),
        ("COAS", "Coordenadoria de Atenção à Saúde"),
        ("SAPS", "Subcoordenadoria de Atenção Primária à Saúde e Condições Crônicas"),
        ("SAE", "Subcoordenadoria de Atenção Especializada"),
        ("SUAS", "Subcoordenadoria de Urgência, Emergência e Atenção Hospitalar"),
        ("SAF", "Subcoordenadoria de Assistência Farmacêutica (UNICAT)"),
    ],
    "Vigilância, regulação e rede": [
        ("CPS", "Coordenadoria de Promoção à Saúde"),
        ("SUVIGE", "Subcoordenadoria de Vigilância Epidemiológica"),
        ("SUVISA", "Subcoordenadoria de Vigilância Sanitária"),
        ("SUVAM", "Subcoordenadoria de Vigilância Ambiental"),
        ("CEREST", "Centro de Referência em Saúde do Trabalhador"),
        ("LACEN-RN", "Laboratório Central Dr. Almino Fernandes"),
        ("CORAC", "Coordenadoria de Regulação em Saúde e Avaliação"),
        ("SUREG", "Subcoordenadoria de Regulação do Acesso"),
        ("SUAV", "Subcoordenadoria de Auditoria e Avaliação"),
        ("URSAPs / Hospitais", "Unidades regionais e hospitalares; confirmar a unidade específica no SEI"),
    ],
}

UNIDADES_SEAD = {
    "Direção, apoio e gestão documental": [
        ("GAB / SEADJ", "Gabinete e Secretaria Adjunta"),
        ("ASCOM / ASJUR / UCI", "Comunicação, Assessoria Jurídica e Controle Interno"),
        ("EGRN", "Escola de Governo Cardeal Dom Eugênio de Araújo Sales"),
        ("IPERN", "Instituto de Previdência dos Servidores Estaduais"),
        ("CODOC / Arquivo Público", "Gestão documental e Arquivo Público Estadual"),
    ],
    "Administração, patrimônio e compras": [
        ("COAD", "Coordenadoria de Administração Geral"),
        ("SGA / SGPAT / SGT", "Gestão Administrativa, Patrimônio e Transportes"),
        ("COMAT", "Coordenadoria de Material e Patrimônio"),
        ("SGC / SGL", "Compras Governamentais e Registro de Preços"),
        ("CL", "Central de Licitações do Estado"),
    ],
    "Pessoas, tecnologia e finanças": [
        ("COGEP / SGFOP / SGCS", "Gestão de pessoas, folha, cadastro e movimentação"),
        ("COTIC / PE SEI-RN / GSD", "Tecnologia, suporte e administração do SEI-RN"),
        ("COFIN / SOF / SCON", "Orçamento, execução financeira e contabilidade"),
        ("COAC", "Coordenadoria de Atendimento ao Cidadão"),
    ],
}

UNIDADES_OUTROS = {
    "Administração direta": [
        (sigla, nome)
        for sigla, nome in [
            ("GAC", "Governadoria"),
            ("SEFAZ", "Secretaria da Fazenda"),
            ("SEPLAN", "Secretaria do Planejamento"),
            ("SEEC", "Secretaria da Educação"),
            ("SESED", "Secretaria da Segurança Pública"),
            ("SEJUC", "Secretaria da Administração Penitenciária"),
            ("SIN", "Secretaria da Infraestrutura"),
            ("SETHAS", "Secretaria do Trabalho, Habitação e Assistência Social"),
            ("SEMJIDH", "Secretaria das Mulheres, Juventude, Igualdade Racial e Direitos Humanos"),
            ("SAPE", "Secretaria da Agricultura"),
            ("SEDRAF", "Secretaria do Desenvolvimento Rural"),
            ("SEDEC", "Secretaria do Desenvolvimento Econômico"),
            ("SETUR", "Secretaria do Turismo"),
            ("SEMARH", "Secretaria do Meio Ambiente e Recursos Hídricos"),
            ("SECULT", "Secretaria da Cultura"),
            ("SEL", "Secretaria do Esporte e Lazer"),
            ("PGE", "Procuradoria-Geral do Estado"),
            ("CONTROL", "Controladoria-Geral do Estado"),
        ]
    ],
    "Autarquias, fundações e vinculadas": [
        (sigla, nome)
        for sigla, nome in [
            ("DETRAN-RN", "Departamento Estadual de Trânsito"),
            ("IDEMA", "Instituto de Desenvolvimento Sustentável e Meio Ambiente"),
            ("IPERN", "Instituto de Previdência dos Servidores Estaduais"),
            ("JUCERN", "Junta Comercial do Estado"),
            ("ARSEP", "Agência Reguladora de Serviços Públicos"),
            ("DEI", "Departamento Estadual de Imprensa"),
            ("FAPERN", "Fundação de Amparo e Promoção da Ciência, Tecnologia e Inovação"),
            ("FJA", "Fundação José Augusto"),
            ("ITEP-RN", "Instituto Técnico-Científico de Perícia"),
            ("UERN", "Universidade do Estado do Rio Grande do Norte"),
            ("IGARN", "Instituto de Gestão das Águas do Estado"),
            ("EMATER-RN", "Instituto de Assistência Técnica e Extensão Rural"),
        ]
    ],
}

# CORREÇÃO: removida a menção ao artefato "Omega" do item Ofício
DOCUMENTOS_SEI_REFERENCIA = [
    {
        "tipo": "Memorando / Comunicação Interna",
        "origem": "Documento interno SEI",
        "uso": "Comunicação entre unidades do mesmo órgão; confirme o tipo disponível na árvore da unidade.",
        "condicao": "Usar para comunicação interna rotineira, quando adequado ao fluxo.",
    },
    {
        "tipo": "Ofício",
        "origem": "Documento interno SEI",
        "uso": "Comunicação formal institucional ou com destinatário externo.",
        "condicao": "Confirmar destinatário, representação e tipo documental disponível.",
    },
    {
        "tipo": "Despacho",
        "origem": "Documento interno SEI",
        "uso": "Encaminhamento, decisão ou restituição no fluxo.",
        "condicao": "Registrar a providência, o fundamento e a unidade destinatária sem presumir aprovação.",
    },
    {
        "tipo": "Requerimento",
        "origem": "Documento interno ou peticionamento externo",
        "uso": "Solicitações de direitos ou providências de servidores e interessados.",
        "condicao": "Aplicar conforme o assunto e o procedimento específico.",
    },
    {
        "tipo": "Estudo Técnico Preliminar (ETP)",
        "origem": "Documento interno SEI",
        "uso": "Planejamento de contratação.",
        "condicao": "Verificar a legislação vigente, hipótese de contratação e regras locais; não presumir obrigatoriedade nem dispensa.",
    },
    {
        "tipo": "Termo de Referência / Projeto Básico",
        "origem": "Documento interno SEI",
        "uso": "Definição do objeto, requisitos, medição, prazos e obrigações.",
        "condicao": "Adequar à natureza do objeto e à modalidade de contratação.",
    },
    {
        "tipo": "Mapa de Riscos",
        "origem": "Documento interno SEI",
        "uso": "Identificação e tratamento de riscos da contratação.",
        "condicao": "Exigir conforme a legislação e as normas aplicáveis ao caso concreto.",
    },
    {
        "tipo": "Parecer Técnico / Jurídico",
        "origem": "Documento interno SEI",
        "uso": "Manifestação especializada técnica ou jurídica.",
        "condicao": "Emitido pela unidade competente quando exigido; o sistema não substitui nem antecipa o parecer.",
    },
    {
        "tipo": "Termo de Contrato / Ata de Registro de Preços",
        "origem": "Documento interno SEI",
        "uso": "Formalização do vínculo ou registro de preços.",
        "condicao": "Utilizar a minuta aprovada vigente e submeter à análise/assinaturas pertinentes.",
    },
    {
        "tipo": "Portaria",
        "origem": "Documento interno SEI",
        "uso": "Designações, comissões e atos administrativos.",
        "condicao": "Verificar competência, autoridade, publicação e regras locais.",
    },
    {
        "tipo": "Nota de Empenho / documento financeiro",
        "origem": "Documento externo ou integração financeira, conforme o sistema",
        "uso": "Comprovação do empenho e instrução financeira.",
        "condicao": "Empenho não comprova, por si só, recebimento, liquidação ou pagamento; conferir cada etapa e seus documentos próprios.",
    },
    {
        "tipo": "Atesto / Termo de Recebimento",
        "origem": "Documento interno SEI",
        "uso": "Registro do recebimento do bem ou da prestação do serviço pelo responsável competente.",
        "condicao": "Só declarar o recebimento depois de conferência efetiva e identificar documento-fonte.",
    },
]


# ==============================================================================
# FLUXOS PROCESSUAIS OFICIAIS DO SEI-RN POR ÓRGÃO E DEMANDA
# ==============================================================================

FLUXOS_SEAD = {
    "MEDICAO_OBRA": [
        "FISCALIZAÇÃO TÉCNICA (SPI / COADI)",
        "SPI - SUBSECRETARIA DE PROJETOS E INFRAESTRUTURA",
        "COADI - COORDENADORIA DE ADMINISTRAÇÃO INTEGRADA",
        "COF - COORDENADORIA FINANCEIRA (LIQUIDAÇÃO)",
        "SEAD - ORDENADOR DE DESPESAS (AUTORIZAÇÃO OB)",
    ],
    "CONTRATO_ADITIVO": [
        "FISCAL / GESTOR DO CONTRATO",
        "COPCON - COORDENADORIA DE PATRIMÔNIO E CONTRATOS",
        "ASSEJUR - ASSESSORIA JURÍDICA / PGE-RN",
        "GABINETE DO SECRETÁRIO (SEAD - GAEB)",
        "COPCON (FORMALIZAÇÃO E DOE)",
    ],
    "APOSTILAMENTO": [
        "SETOR DEMANDANTE / FISCAL",
        "COPCON - COORDENADORIA DE PATRIMÔNIO E CONTRATOS",
        "COF - RESERVA ORÇAMENTÁRIA",
        "SEAD - ASSINATURA E PUBLICAÇÃO DOE",
    ],
    "COMPRA_LICITACAO": [
        "UNIDADE DEMANDANTE",
        "COADI - COORDENAÇÃO DE COMPRAS",
        "ASSEJUR / PGE-RN (PARECER EDITAL/TR)",
        "CPL - COMISSÃO PERMANENTE DE LICITAÇÃO",
        "GABINETE DO SECRETÁRIO (HOMOLOGAÇÃO)",
        "COPCON (CONTRATO)",
        "COF (EMPENHO)",
    ],
    "DISPENSA": [
        "UNIDADE DEMANDANTE",
        "COADI - PESQUISA DE PREÇOS E DFD/TR",
        "ASSEJUR (ANÁLISE ART. 75 LEI 14.133)",
        "GABINETE DO SECRETÁRIO (AUTORIZAÇÃO)",
        "COF (EMPENHO E PAGAMENTO)",
    ],
}

FLUXOS_SESAP = {
    "MEDICAMENTOS_INSUMOS": [
        "SESAP - SAF / unidade demandante (validar competência e unidade no SEI)",
        "SESAP - almoxarifado / unidade de recebimento (confirmar unidade nos autos)",
        "SESAP - SGL (compras e licitações; confirmar fluxo vigente)",
        "FES - LIQUIDAÇÃO E CONFERÊNCIA FISCAL",
        "FES - FUNDO ESTADUAL DE SAÚDE (EMISSÃO DE OB)",
    ],
    "PAGAMENTO_HOSPITALAR": [
        "DIRETORIA DA UNIDADE HOSPITALAR",
        "FISCAL DO CONTRATO HOSPITALAR",
        "COAD - COORDENADORIA DE ADMINISTRAÇÃO",
        "FES - LIQUIDAÇÃO DA FATURA",
        "FES - PAGAMENTO",
    ],
    "PAGAMENTO_GENERICO": [
        "SESAP - unidade demandante (identificar nos autos)",
        "SESAP - COFIN / FES (liquidação da despesa)",
        "SESAP - COFIN / FES (pagamento)",
    ],
    "REFORMA_HOSPITAL": [
        "SESAP - COAD / SPI / SEENG (confirmar unidade vigente no SEI)",
        "FISCAL DA OBRA HOSPITALAR",
        "SESAP - unidade competente para autorização (confirmar nos autos)",
        "FES - LIQUIDAÇÃO E PAGAMENTO",
    ],
    "ADESAO_ARP_SAUDE": [
        "ÁREA TÉCNICA DEMANDANTE (SESAP)",
        "CCOMP - COORDENAÇÃO DE COMPRAS",
        "ASSEJUR-SESAP (PARECER JURÍDICO)",
        "GABINETE DA SECRETÁRIA (AUTORIZAÇÃO)",
        "FES (EMPENHO)",
    ],
}

# Fluxos genéricos complementares
FLUXOS_GERAIS = {
    "MEDICAO": [
        "FISCALIZAÇÃO",
        "SUBSECRETARIA TÉCNICA",
        "COORDENADORIA ADMINISTRATIVA",
        "SETOR FINANCEIRO (LIQUIDAÇÃO)",
        "PAGAMENTO",
    ],
    "OBRA": [
        "ENGENHARIA",
        "ORÇAMENTO E PROJETOS",
        "ASSEJUR / PGE",
        "LICITAÇÃO / CONTRATO",
        "EXECUÇÃO E MEDIÇÕES",
        "RECEBIMENTO DEFINITIVO",
    ],
    "CONTRATO": [
        "FISCAL DO CONTRATO",
        "SETOR DE CONTRATOS",
        "ASSESSORIA JURÍDICA",
        "ORDENADOR DE DESPESAS",
        "FINANCEIRO",
    ],
    "PAGAMENTO": [
        "ATESTO DE NOTA FISCAL",
        "LIQUIDAÇÃO DA DESPESA",
        "AUTORIZAÇÃO DO ORDENADOR",
        "EMISSÃO DE ORDEM BANCÁRIA (OB)",
    ],
    "GERAL": [
        "SESAP - COADI / Subcoordenadoria de Patrimônio e Infraestrutura",
        "Unidade técnica / demandante competente (identificar nos autos)",
        "Unidade de contratos, compras ou patrimônio competente (validar no SEI)",
        "Assessoria jurídica, quando exigida e após instrução técnica",
    ],
}


# ==============================================================================
# DETERMINAÇÃO DINÂMICA DE FLUXO
# ==============================================================================

def determinar_fluxo(tipo_processo: str, orgao: str = "Não identificado") -> Dict[str, Any]:
    """
    Retorna o fluxo sequencial recomendado para o processo no SEI-RN.
    CORREÇÃO: PAGAMENTO no SESAP agora é roteado para PAGAMENTO_GENERICO
    (antes caía em MEDICAMENTOS_INSUMOS, errado para pagamentos não
    relacionados a medicamentos).
    """
    tipo = (tipo_processo or "GERAL").upper()
    org = (orgao or "").upper()

    if "SESAP" in org:
        if tipo in ("MEDICAMENTO", "INSUMO", "MATERIAL_HOSPITALAR"):
            fluxo = FLUXOS_SESAP["MEDICAMENTOS_INSUMOS"]
        elif tipo == "PAGAMENTO":
            # CORREÇÃO: pagamento genérico (FES/COFIN), não medicamentos
            fluxo = FLUXOS_SESAP["PAGAMENTO_GENERICO"]
        elif tipo in ("MEDICAO", "OBRA"):
            fluxo = FLUXOS_SESAP["REFORMA_HOSPITAL"]
        elif tipo in ("AQUISICAO_BENS", "COMPRA", "EQUIPAMENTO", "DFD", "ETP", "TR", "DISPENSA", "INEXIGIBILIDADE", "ARP"):
            fluxo = FLUXOS_SESAP["ADESAO_ARP_SAUDE"]
        elif tipo in ("LOCACAO", "SERVICO_TERCEIRIZADO", "CONTRATO", "ADITIVO"):
            fluxo = FLUXOS_SESAP["PAGAMENTO_HOSPITALAR"]
        else:
            fluxo = FLUXOS_SESAP["PAGAMENTO_GENERICO"]
    elif "SEAD" in org:
        if tipo in ("MEDICAO", "OBRA"):
            fluxo = FLUXOS_SEAD["MEDICAO_OBRA"]
        elif tipo in ("ADITIVO", "CONTRATO"):
            fluxo = FLUXOS_SEAD["CONTRATO_ADITIVO"]
        elif tipo == "APOSTILAMENTO":
            fluxo = FLUXOS_SEAD["APOSTILAMENTO"]
        elif tipo in ("COMPRA", "TR", "ETP", "DFD"):
            fluxo = FLUXOS_SEAD["COMPRA_LICITACAO"]
        elif tipo in ("DISPENSA", "INEXIGIBILIDADE"):
            fluxo = FLUXOS_SEAD["DISPENSA"]
        else:
            fluxo = FLUXOS_GERAIS.get(tipo, FLUXOS_GERAIS["GERAL"])
    else:
        fluxo = FLUXOS_GERAIS.get(tipo, FLUXOS_GERAIS["GERAL"])

    return {
        "tipo_processo": tipo,
        "orgao": orgao,
        "etapas": fluxo,
        "total_etapas": len(fluxo),
    }


def proxima_unidade_sugerida(tipo_processo: str, orgao: str = "Não identificado", etapa_atual: Optional[str] = None) -> str:
    """
    Sugere uma unidade de referência, que deve ser confirmada no cadastro vigente do SEI.
    CORREÇÃO: PAGAMENTO no SESAP agora retorna FES/COFIN (pagamento genérico),
    não SAF (medicamentos) — antes caía na mesma cláusula de MATERIAL_HOSPITALAR
    por ausência de branch específico.
    """
    tipo = (tipo_processo or "").upper()
    org = (orgao or "").upper()

    if "SESAP" in org:
        if tipo in ("MEDICAO", "OBRA"):
            return "SESAP - COAD / SPI / SEENG (confirmar unidade e competência no SEI)"
        if tipo in ("MATERIAL_HOSPITALAR",):
            return "SESAP - SAF / unidade demandante; compras via SGL (confirmar fluxo no SEI)"
        if tipo == "PAGAMENTO":
            # CORREÇÃO: pagamento genérico → FES/COFIN
            return "SESAP - FES / COFIN (confirmar unidade competente e fluxo no SEI)"
        if tipo in ("AQUISICAO_BENS", "COMPRA", "DFD", "ETP", "TR", "DISPENSA", "INEXIGIBILIDADE", "ARP"):
            return "SESAP - SGL / unidade demandante (confirmar unidade competente no SEI)"
        if tipo == "EQUIPAMENTO":
            return "SESAP - SGPL / SEENG / unidade demandante (confirmar competência no SEI)"
        if tipo == "LOCACAO":
            return "SESAP - SGC / unidade demandante (confirmar competência no SEI)"
        if tipo == "SERVICO_TERCEIRIZADO":
            return "SESAP - SGC / fiscalização do contrato (confirmar unidade no SEI)"
        if tipo in ("ADITIVO", "CONTRATO"):
            return "SESAP - SGC / unidade gestora do contrato (validar fluxo no SEI)"
        if tipo == "APOSTILAMENTO":
            return "SESAP - COADI-SPI-GAEB / SGC (confirmar competência e unidade no SEI)"
        if tipo == "LIQUIDACAO":
            return "SESAP - FES / COFIN (confirmar unidade competente e fluxo no SEI)"
        return "SESAP - COADI / Subcoordenadoria de Patrimônio e Infraestrutura"
    if "SEAD" in org:
        if tipo in ("MEDICAO", "OBRA"):
            return "SEAD - COAD / unidade de patrimônio ou infraestrutura (confirmar no SEI)"
        if tipo in ("ADITIVO", "CONTRATO"):
            return "SEAD - SGC / unidade gestora; ASJUR/PGE se exigido (confirmar no SEI)"
        if tipo == "APOSTILAMENTO":
            return "SEAD - SGC/SGL / unidade gestora (confirmar no SEI)"
        if tipo in ("PAGAMENTO", "LIQUIDACAO"):
            return "SEAD - COFIN / SOF / SCON (confirmar unidade competente no SEI)"
        if tipo in ("COMPRA", "TR", "ETP", "DFD", "AQUISICAO_BENS", "EQUIPAMENTO", "ARP"):
            return "SEAD - COMAT / SGC-SGL (confirmar fluxo e unidade no SEI)"
        if tipo == "PENALIDADE":
            return "SEAD - unidade gestora / ASJUR se exigido (confirmar no SEI)"
        return "SEAD - unidade demandante competente (confirmar no cadastro do SEI)"
    return "Unidade demandante ou técnica competente (órgão e destino a confirmar no cadastro do SEI)"


def explicar_fluxo_formatado(tipo_processo: str, orgao: str = "Não identificado") -> str:
    """Retorna o fluxo formatado em linha do tempo numerada para exibição em tela."""
    dados = determinar_fluxo(tipo_processo, orgao)
    linhas = []
    for idx, e in enumerate(dados["etapas"], 1):
        linhas.append(f"{idx}º. {e}")
    return "\n".join(linhas)