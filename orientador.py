# orientador.py
# Motor de Orientação Processual e Ações Acertadas para o SEI-RN
# Especializado em SEAD-RN e SESAP-RN (Leis 14.133/2021 e 8.666/1993)

from typing import Dict, List, Any, Optional
from workflow_engine import proxima_unidade_sugerida, determinar_fluxo
from modelos_sei import CATALOGO_MODELOS, gerar_minuta_customizada


# ==============================================================================
# DIAGNÓSTICO E OPÇÕES DE PRÓXIMAS AÇÕES ACERTADAS
# ==============================================================================

def diagnosticar_e_orientar(dados_processo: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analisa individualmente o processo e retorna:
      - Diagnóstico executivo (órgão, regime, conformidade)
      - Lista de opções de próximas ações viáveis e acertadas (com recomendação primária)
      - Unidade de destino e tipo de documento para cada opção
      - Minuta padrão gerada para a ação recomendada
    """
    proc = dados_processo.get("processo") or dados_processo
    analise = dados_processo.get("analise") or {}

    tipo = proc.get("tipo_processo") or analise.get("tipo_processo") or "GERAL"
    tipo = tipo.upper()

    orgao = proc.get("orgao") or "Não identificado"
    regime = proc.get("regime_legal") or {}
    regime_str = (
        regime.get("regime") or "Não identificado — confirmar no edital e no contrato"
        if isinstance(regime, dict)
        else str(regime or "Não identificado — confirmar no edital e no contrato")
    )
    is_14133 = "14.133" in regime_str and "8.666" not in regime_str
    is_8666 = "8.666" in regime_str and "14.133" not in regime_str

    # Elementos extraídos
    empenhos = proc.get("empenhos") or []
    nfs = proc.get("notas_fiscais") or []
    medicoes = proc.get("medicoes") or []
    contratos = proc.get("contratos") or []
    valores = proc.get("valores") or []
    ids_doc = proc.get("ids_documentos") or []

    # Determinar unidade de destino padrão
    destino_padrao = proxima_unidade_sugerida(tipo, orgao)

    # Gerar leque de opções acertadas conforme o tipo de processo
    opcoes = _gerar_opcoes_por_tipo(
        tipo=tipo,
        orgao=orgao,
        is_14133=is_14133,
        is_8666=is_8666,
        tem_nf=bool(nfs),
        tem_empenho=bool(empenhos),
        tem_medicao=bool(medicoes),
        destino_padrao=destino_padrao,
    )

    # Identifica a opção recomendada
    opcao_recomendada = next((o for o in opcoes if o.get("recomendada")), opcoes[0])

    # Gera a minuta da opção recomendada
    minuta_info = gerar_minuta_customizada(
        id_modelo=opcao_recomendada["modelo_id"],
        dados_processo=proc,
    )

    # Diagnóstico textual sucinto
    diagnostico_texto = _construir_diagnostico_resumido(
        tipo=tipo,
        orgao=orgao,
        regime_str=regime_str,
        tem_nf=bool(nfs),
        tem_empenho=bool(empenhos),
        tem_contrato=bool(contratos),
        qtd_ids=len(ids_doc),
        processos_relacionados=proc.get("processos_relacionados"),
        docs_em_relacionados=proc.get("documentos_em_processos_relacionados"),
    )

    return {
        "orgao": orgao,
        "regime_legal": regime_str,
        "tipo_processo": tipo,
        "diagnostico": diagnostico_texto,
        "processos_relacionados": proc.get("processos_relacionados") or [],
        "documentos_em_processos_relacionados": proc.get("documentos_em_processos_relacionados") or [],
        "opcoes_acoes": opcoes,
        "acao_recomendada": opcao_recomendada,
        "minuta_padrao": minuta_info["texto_minuta"],
        "unidade_destino": opcao_recomendada["unidade_destino"],
        "tipo_documento_sei": opcao_recomendada["documento_sei"],
        "urgencia": opcao_recomendada["urgencia"],
    }


# ==============================================================================
# MOTOR DE GERAÇÃO DE AÇÕES INTELIGENTES
# ==============================================================================

def _gerar_opcoes_por_tipo(
    tipo: str,
    orgao: str,
    is_14133: bool,
    is_8666: bool,
    tem_nf: bool,
    tem_empenho: bool,
    tem_medicao: bool,
    destino_padrao: str,
) -> List[Dict[str, Any]]:
    """Gera 2 a 4 opções concretas de próximas ações administrativas acertadas."""
    is_sesap = "SESAP" in orgao.upper()
    setor_fin = "SESAP - FES / COFIN (confirmar unidade competente no SEI)" if is_sesap else "Unidade financeira competente (confirmar no SEI)"
    setor_cont = "SESAP - SGC / unidade gestora (confirmar no SEI)" if is_sesap else "Unidade gestora do contrato (confirmar no SEI)"
    setor_jur = "SESAP - ASJUR / unidade jurídica competente (se exigido; confirmar no SEI)" if is_sesap else "Unidade jurídica competente (se exigido; confirmar no SEI)"

    regime_aditivo = (
        "regime e dispositivos aplicáveis, a confirmar no edital e contrato"
        if not (is_14133 or is_8666)
        else "Lei 14.133/2021" if is_14133 else "Lei 8.666/1993"
    )
    base_legal_aditivo = (
        "arts. 107/111 da Lei 14.133/2021, conforme objeto"
        if is_14133 else "art. 57 da Lei 8.666/1993" if is_8666
        else "[ARTIGOS A CONFERIR NO REGIME DO CONTRATO]"
    )
    base_legal_apostila = (
        "art. 136 da Lei 14.133/2021"
        if is_14133 else "art. 65, § 8º da Lei 8.666/1993" if is_8666
        else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"
    )

    if tipo in ("MEDICAO", "OBRA"):
        return [
            {
                "id": "acao_atestar_medicao",
                "titulo": "Opção A: Conferir a medição e a instrução (Recomendada)",
                "descricao": "A unidade deve conferir os documentos e o fiscal designado deve atestar somente o que foi efetivamente verificado. O sistema não confirma execução, regularidade nem aptidão para pagamento.",
                "modelo_id": "despacho_atesto_medicao",
                "unidade_destino": "SESAP - COADI / COAD / SPI / SEENG ou unidade demandante (confirmar competência e unidade no SEI)",
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": True,
            },
            {
                "id": "acao_notificar_inconsistencia",
                "titulo": "Opção B: Notificar Empresa / Solicitar Ajustes de Documentos",
                "descricao": "Se houver atraso de cronograma, CNDs vencidas ou divergência de valores na medição, notificar a contratada para regularização prévia.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA (Notificação SEI)",
                "documento_sei": "Notificação",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
            {
                "id": "acao_recebimento_definitivo",
                "titulo": "Opção C: Lavrar Termo de Recebimento Definitivo",
                "descricao": "Caso se trate da última medição e encerramento da obra/serviço, lavrar o termo oficial de recebimento.",
                "modelo_id": "termo_recebimento_definitivo",
                "unidade_destino": setor_cont,
                "documento_sei": "Termo de Recebimento",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("PAGAMENTO", "EMPENHO"):
        return [
            {
                "id": "acao_liquidar_fatura",
                "titulo": "Opção A: Conferir a instrução para eventual liquidação (Recomendada)",
                "descricao": f"Conferir recebimento/atesto, nota fiscal, empenho e demais documentos aplicáveis antes de propor providência à unidade financeira ({setor_fin}). A extração não comprova liquidação nem pagamento.",
                "modelo_id": "informacao_liquidacao_pagamento",
                "unidade_destino": setor_fin,
                "documento_sei": "Informação Técnica",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_solicitar_reforco_empenho",
                "titulo": "Opção B: Solicitar Emissão ou Reforço de Nota de Empenho",
                "descricao": "Caso o saldo do empenho atual seja insuficiente para cobrir o valor total da nota fiscal apresentada.",
                "modelo_id": "despacho_solicitacao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": False,
            },
            {
                "id": "acao_diligencia_fiscal",
                "titulo": "Opção C: Diligenciar Regularidade Fiscal (CNDs Pendentes)",
                "descricao": "Notificar a contratada caso conste certidão negativa de débitos vencida que impeça a liquidação.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA",
                "documento_sei": "Notificação",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("APOSTILAMENTO",):
        return [
            {
                "id": "acao_formalizar_apostilamento",
                "titulo": "Opção A: Conferir o pedido de apostilamento (Recomendada)",
                "descricao": f"Conferir hipótese, cláusula, regime e cálculo antes de decidir o instrumento e eventual publicação ({base_legal_apostila}).",
                "modelo_id": "termo_apostilamento_reajuste",
                "unidade_destino": setor_cont,
                "documento_sei": "Termo de Apostilamento",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_solicitar_reforco_empenho_reajuste",
                "titulo": "Opção B: Solicitar Reforço de Empenho para Cobertura do Reajuste",
                "descricao": "Solicitar suplementação orçamentária para acobertar a diferença de valor resultante da variação do índice.",
                "modelo_id": "despacho_solicitacao_empenho",
                "unidade_destino": setor_fin,
                "documento_sei": "Despacho",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    elif tipo in ("ADITIVO", "CONTRATO"):
        return [
            {
                "id": "acao_instruir_aditivo",
                "titulo": "Opção A: Conferir a instrução do aditivo (Recomendada)",
                "descricao": f"Conferir pedido, contrato e documentos aplicáveis; submeter à unidade jurídica apenas quando exigido ({base_legal_aditivo}; regime a confirmar: {regime_aditivo}).",
                "modelo_id": "despacho_instrucao_aditivo",
                "unidade_destino": setor_jur,
                "documento_sei": "Despacho",
                "urgencia": "ALTA",
                "recomendada": True,
            },
            {
                "id": "acao_consulta_juridica",
                "titulo": "Opção B: Consulta Jurídica Prévia com Quesitos",
                "descricao": "Sanar dúvidas jurídicas específicas sobre reequilíbrio econômico-financeiro ou limite legal de alteração contratual.",
                "modelo_id": "despacho_consulta_pge",
                "unidade_destino": setor_jur,
                "documento_sei": "Despacho",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
            {
                "id": "acao_notificar_infracao",
                "titulo": "Opção C: Notificar Empresa por Descumprimento Contratual",
                "descricao": "Caso haja falhas na prestação dos serviços antes da renovação contratual, oportunizando prazo para defesa.",
                "modelo_id": "notificacao_descumprimento_contratual",
                "unidade_destino": "EMPRESA CONTRATADA",
                "documento_sei": "Notificação",
                "urgencia": "ALTA",
                "recomendada": False,
            },
        ]

    elif tipo in (
        "AQUISICAO_BENS",
        "MATERIAL_HOSPITALAR",
        "EQUIPAMENTO",
        "COMPRA",
        "LOCACAO",
        "SERVICO_TERCEIRIZADO",
        "DFD",
        "ETP",
        "TR",
        "ARP",
        "DISPENSA",
        "INEXIGIBILIDADE",
    ):
        return [
            {
                "id": "acao_conferir_instrucao_aquisicao",
                "titulo": "Opção A: Conferir a instrução da compra ou contratação (Recomendada)",
                "descricao": "Identificar necessidade, objeto, unidade demandante e documentos já existentes. Verificar no regime e nas normas locais quais peças se aplicam; não presumir obrigatoriedade, dispensa ou aprovação.",
                "modelo_id": "informacao_instrucao_aquisicao",
                "unidade_destino": destino_padrao,
                "documento_sei": "Informação",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_diligenciar_instrucao_aquisicao",
                "titulo": "Opção B: Solicitar complementação da instrução",
                "descricao": "Usar somente se a conferência identificar peça ou informação faltante; especificar item e documento-fonte sem criar pendência presumida.",
                "modelo_id": "informacao_instrucao_aquisicao",
                "unidade_destino": "SESAP - unidade demandante (identificar no processo)",
                "documento_sei": "Memorando / Comunicação Interna (confirmar tipo disponível)",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]

    else:
        # Padrão Geral / Demanda Administrativa
        return [
            {
                "id": "acao_encaminhamento_geral",
                "titulo": "Opção A: Registrar triagem e identificar a próxima unidade (Recomendada)",
                "descricao": f"Registrar documentos efetivamente conferidos, fontes e pendências; confirmar a competência e o destino no SEI ({destino_padrao}).",
                "modelo_id": "informacao_triagem",
                "unidade_destino": destino_padrao,
                "documento_sei": "Informação (confirmar tipo disponível na unidade)",
                "urgencia": "MÉDIA",
                "recomendada": True,
            },
            {
                "id": "acao_liquidacao_geral",
                "titulo": "Opção B: Proceder à Liquidação e Pagamento",
                "descricao": "Verificar se há notas fiscais e empenhos aptos para quitação financeira no SIAFE-RN.",
                "modelo_id": "informacao_liquidacao_pagamento",
                "unidade_destino": setor_fin,
                "documento_sei": "Informação Técnica",
                "urgencia": "MÉDIA",
                "recomendada": False,
            },
        ]


def _construir_diagnostico_resumido(
    tipo: str,
    orgao: str,
    regime_str: str,
    tem_nf: bool,
    tem_empenho: bool,
    tem_contrato: bool,
    qtd_ids: int,
    processos_relacionados: Optional[List[str]] = None,
    docs_em_relacionados: Optional[List[str]] = None,
) -> str:
    """Gera diagnóstico sucinto com raio-x do processo e consolidação de processos relacionados."""
    partes = [
        f"Processo vinculado à **{orgao}**, classificado como **{tipo}**, sob o regime da **{regime_str}**."
    ]
    status_doc = []
    if tem_contrato:
        status_doc.append("contrato identificado")
    if tem_empenho:
        status_doc.append("empenho localizado")
    if tem_nf:
        status_doc.append("nota fiscal presente")
    if qtd_ids > 0:
        status_doc.append(f"{qtd_ids} ID(s) de documentos SEI mapeados")

    if status_doc:
        partes.append(f"Elementos essenciais: {', '.join(status_doc)}.")
    else:
        partes.append("Processo em fase preliminar ou sem anexos financeiros identificados no texto.")

    # Alerta explícito de processos relacionados e documentos já presentes neles
    if processos_relacionados:
        partes.append(f"🔗 **Processo(s) Relacionado(s) identificado(s):** {', '.join(processos_relacionados)}.")
    if docs_em_relacionados:
        partes.append(f"💡 **Documentos já contidos no(s) processo(s) vinculado(s) (não repetir pedidos):** {', '.join(docs_em_relacionados)}.")

    return " ".join(partes)


def calcular_alerta_visual(urgencia: str) -> Dict[str, str]:
    """Retorna cores e textos para badges na interface visual."""
    u = (urgencia or "").upper()
    if u == "ALTA":
        return {
            "cor_bg": "#fef2f2",
            "cor_texto": "#b91c1c",
            "cor_borda": "#fca5a5",
            "icone": "🔴",
            "texto": "ALTA URGÊNCIA (Tratar Hoje)",
        }
    elif u in ("MEDIA", "MÉDIA"):
        return {
            "cor_bg": "#fffbeb",
            "cor_texto": "#b45309",
            "cor_borda": "#fcd34d",
            "icone": "🟡",
            "texto": "MÉDIA (Tratar esta Semana)",
        }
    return {
        "cor_bg": "#f0fdf4",
        "cor_texto": "#15803d",
        "cor_borda": "#86efac",
        "icone": "🟢",
        "texto": "REGULAR (Prazo Normal)",
    }


# ==============================================================================
# CONSULTOR DE TRAMITAÇÃO SEI: VERDE (APTO) OU VERMELHO (ESPERAR OUTRO SETOR)
# ==============================================================================

def avaliar_status_tramitacao(dados_processo: Dict[str, Any]) -> Dict[str, Any]:
    """Apresenta sinais de extração sem declarar o processo apto ou inapto para tramitar."""
    proc = dados_processo.get("processo") or dados_processo
    tipo = (proc.get("tipo_processo") or "GERAL").upper()
    orgao = proc.get("orgao") or "SESAP-RN"
    ids_documentos = proc.get("ids_documentos") or []
    if isinstance(ids_documentos, str):
        ids_documentos = [item.strip() for item in ids_documentos.split(",") if item.strip()]
    sinais = []
    for campo, rotulo in (
        ("contratos", "referência a contrato"),
        ("empenhos", "referência a empenho"),
        ("notas_fiscais", "referência a nota fiscal"),
        ("medicoes", "referência a medição"),
        ("ordens_bancarias", "referência a ordem bancária"),
    ):
        if proc.get(campo):
            sinais.append(rotulo)
    if ids_documentos:
        sinais.append(f"{len(ids_documentos)} ID(s) de documento citado(s)")
    destino = proxima_unidade_sugerida(tipo, orgao)
    return {
        "status_cor": "AMARELO",
        "titulo": "Conferência humana necessária",
        "unidade_destino": destino,
        "o_que_o_setor_vai_fazer": "Destino indicativo; confirmar competência e fluxo na árvore e no cadastro vigente do SEI.",
        "pode_tramitar": None,
        "motivo_espera": "A extração de termos e IDs não comprova validade, suficiência, recebimento, liquidação ou aprovação.",
        "documento_a_esperar": "Identificar pendências somente após conferir os documentos-fonte e os requisitos aplicáveis.",
        "documentos_identificados": sinais,
        "documentos_necessarios_na_remessa": [],
    }


def consultar_destino_documento(tipo_doc: str, orgao: str = "SESAP-RN") -> Dict[str, str]:
    """Sugere uma área de referência sem afirmar competência ou tramitação definitiva."""
    from utils import identificar_tipo_processo

    tipo_processo = identificar_tipo_processo(tipo_doc or "")
    destino = proxima_unidade_sugerida(tipo_processo, orgao or "SESAP-RN")
    return {
        "setor_destino": destino,
        "o_que_o_setor_vai_fazer": (
            "Sugestão de triagem. Confirme a unidade real, o tipo documental e a competência "
            "na árvore/cadastro do SEI-RN antes de tramitar."
        ),
    }
