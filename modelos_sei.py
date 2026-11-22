# modelos_sei.py
# Biblioteca de rascunhos documentais para revisão no SEI-RN

from typing import Dict, List, Any
from utils import hoje_br


# ==============================================================================
# RASCUNHOS DOCUMENTAIS PARA REVISÃO NO SEI-RN
# ==============================================================================

CATALOGO_MODELOS = {
    "despacho_atesto_medicao": {
        "id": "despacho_atesto_medicao",
        "titulo": "Despacho de Atesto e Encaminhamento de Medição",
        "orgao": "SEAD-RN / SESAP-RN (Obras e Infraestrutura)",
        "tipo_documento_sei": "Despacho",
        "unidade_destino_sugerida": "SESAP - unidade competente para a etapa seguinte (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Atesto formal de medição de obras/serviços de engenharia, conferência de diário de obras, CNDs e autorização de liquidação.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

DESPACHO DE FISCALIZAÇÃO E ATESTO DE MEDIÇÃO

Processo SEI nº: {numero_processo}
Contrato Administrativo nº: {contrato}
Contratada: {empresa} (CNPJ: {cnpj})
Objeto: {objeto}
Referência: {medicao} | Valor Atestado: {valor}
Documentos SEI Vinculados: {ids_documentos_sei}

1. RELATÓRIO SUCINTO
Descrever a solicitação com base nas peças localizadas. Referências extraídas para conferência: {medicao}, Contrato nº {contrato}, valor {valor}, Nota Fiscal nº {nota_fiscal} (SEI nº {id_nf}).

2. DA FISCALIZAÇÃO E CONFERÊNCIA
Registrar o período, os itens e as quantidades efetivamente conferidos, divergências e ressalvas. Não declarar execução integral ou conformidade sem atesto do fiscal e suporte documental.
Boletim/memória: SEI nº {id_boletim}; registro fotográfico/diário: SEI nº {id_diario}; nota fiscal: SEI nº {id_nf}; certidões, quando exigíveis: SEI nº {id_cnds}.

3. FUNDAMENTAÇÃO LEGAL
A instrução processual cumpre os ditames da {regime_legal} (em especial o regramento de recebimento e liquidação de serviços) e das cláusulas do Contrato nº {contrato}.

4. CONCLUSÃO E ENCAMINHAMENTO
Após o atesto formal pelo responsável competente e a conferência das peças aplicáveis, encaminhem-se os autos à {unidade_destino} para análise da providência cabível. Não afirmar regularidade, liquidação ou pagamento sem comprovação nos autos. Empenho referido: {empenho}.

Natal/RN, {data_hoje}.

[Nome do Fiscal / Matrícula / Cargo]
Fiscal do Contrato
""",
    },

    "informacao_liquidacao_pagamento": {
        "id": "informacao_liquidacao_pagamento",
        "titulo": "Informação Técnica de Liquidação e Pagamento (Fornecimento / Serviços)",
        "orgao": "SESAP-RN (FES / CAF / Hospitais) / SEAD-RN",
        "tipo_documento_sei": "Informação Técnica",
        "unidade_destino_sugerida": "SESAP - unidade financeira competente (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Instrução técnica para liquidação de faturas de compras, medicamentos, locações ou contratos de mão de obra.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

INFORMAÇÃO TÉCNICA Nº ___/{ano}

Processo SEI nº: {numero_processo}
Interessado: {empresa} (CNPJ: {cnpj})
Contrato / ARP nº: {contrato}
Nota Fiscal nº: {nota_fiscal} (SEI nº {id_nf})
Nota de Empenho nº: {empenho} | Valor da Liquidação: {valor}
IDs Documentais SEI: {ids_documentos_sei}

1. DA INSTRUÇÃO PROCESSUAL
Descrever a despesa, o período e o vínculo contratual conforme documentos dos autos. Nota Fiscal nº {nota_fiscal}; não presumir data de emissão, recebimento ou liquidação.

2. DO RECEBIMENTO E DA INSTRUÇÃO FINANCEIRA
Informar o resultado da conferência e apontar a peça comprobatória de recebimento/atesto (SEI nº {id_atesto}), certidões aplicáveis (SEI nº {id_cnds}) e a verificação de saldo do empenho nº {empenho}. Registrar pendências quando não houver comprovação; não presumir saldo, regularidade ou recebimento.

3. PARECER TÉCNICO E ENCAMINHAMENTO
Registrar a manifestação técnica e a providência proposta com base nos elementos efetivamente conferidos. Valor informado: {valor}. Regime aplicável a confirmar: {regime_legal}. Não antecipar decisão da unidade competente.

Remetam-se os autos à {unidade_destino} para emissão de Ordem Bancária (OB) e quitação no SIAFE-RN.

Natal/RN, {data_hoje}.

[Nome do Servidor / Matrícula]
Responsável pela Liquidação
""",
    },

    "termo_apostilamento_reajuste": {
        "id": "termo_apostilamento_reajuste",
        "titulo": "Termo de Apostilamento de Reajuste de Preços",
        "orgao": "SEAD-RN (COPCON) / SESAP-RN",
        "tipo_documento_sei": "Termo de Apostilamento",
        "unidade_destino_sugerida": "SESAP - unidade gestora do contrato (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Rascunho para registrar apostilamento quando cabível; confirmar o instrumento adequado no contrato e nas normas aplicáveis.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
SETOR DE CONTRATOS - SEI-RN

TERMO DE APOSTILAMENTO Nº ___/{ano} AO CONTRATO Nº {contrato}

Processo SEI nº: {numero_processo}
Contratante: ESTADO DO RIO GRANDE DO NORTE, através da {cabecalho_orgao}
Contratada: {empresa} (CNPJ nº {cnpj})
Objeto Contratual: {objeto}
Fundamentação Legal: {artigo_apostilamento} da {regime_legal}
Documentos SEI: {ids_documentos_sei}

1. DO OBJETO DO APOSTILAMENTO
O presente Termo de Apostilamento tem por objeto formalizar o REAJUSTE DE PREÇOS contratual, em conformidade com o direito adquirido previsto na Cláusula de Reajuste do Contrato nº {contrato}.

2. DO ÍNDICE E DA MEMÓRIA DE CÁLCULO
I - Registrar datas de referência e verificar o interregno aplicável segundo o contrato e o regime jurídico;
II - Identificar o índice contratual e a memória de cálculo (Doc. SEI nº {id_calculo}), conferindo os cálculos pela unidade competente;
III - Valores anterior, atualizado e diferença: {valor_anterior}, {valor} e {valor_diferenca}, sujeitos a conferência.

3. DA DOTAÇÃO ORÇAMENTÁRIA
Indicar informação orçamentária e empenho somente após confirmação pela unidade responsável. Referência localizada: {empenho}.

4. DA PUBLICAÇÃO
Submeter o instrumento à unidade competente para confirmar a forma jurídica, a necessidade de aditivo e as providências de publicação antes de colher assinaturas.

Natal/RN, {data_hoje}.

[Nome da Autoridade / Ordenador de Despesas]
Secretaria de Estado
""",
    },

    "despacho_instrucao_aditivo": {
        "id": "despacho_instrucao_aditivo",
        "titulo": "Despacho de Instrução para Termo Aditivo de Prorrogação de Prazo",
        "orgao": "SEAD-RN / SESAP-RN",
        "tipo_documento_sei": "Despacho",
        "unidade_destino_sugerida": "SESAP - SGC / unidade jurídica competente, se exigido (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Instrução para prorrogação de vigência contratual (aditivo), com demonstração de vantajosidade e dotação orçamentária.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

DESPACHO DE INSTRUÇÃO PROCESSUAL - TERMO ADITIVO DE VIGÊNCIA

Processo SEI nº: {numero_processo}
Contrato nº: {contrato}
Contratada: {empresa} (CNPJ: {cnpj})
Objeto: {objeto}
Fim da Vigência Atual: {vigencia_atual} | Nova Vigência Proposta: {nova_vigencia}
Documentos SEI da Instrução: {ids_documentos_sei}

1. DA SÍNTESE DO PEDIDO
Descrever o pedido, o instrumento e o prazo pretendido conforme a solicitação e o contrato. Vigência indicada para conferência: {vigencia_atual}; proposta: {nova_vigencia}.

2. DA JUSTIFICATIVA TÉCNICA E VANTAJOSIDADE
Apresentar justificativa específica e resultado da verificação dos documentos aplicáveis: anuência (SEI nº {id_anuencia}); relatório de fiscalização (SEI nº {id_relatorio_fiscal}); pesquisa/justificativa de preços (SEI nº {id_pesquisa}); informação orçamentária (SEI nº {id_orcamento}); certidões, quando exigíveis (SEI nº {id_cnds}). Registrar peças ausentes como pendências, não como requisitos atendidos.

3. FUNDAMENTAÇÃO LEGAL
A prorrogação encontra amparo no {artigo_aditivo_prazo} da {regime_legal}.

4. ENCAMINHAMENTO
Após conferência da instrução e confirmação de competência, encaminhem-se os autos à {unidade_destino} para análise jurídica, quando exigida pelo regime e pelas normas aplicáveis. Regime e fundamento devem ser conferidos no edital e no contrato.

Natal/RN, {data_hoje}.

[Nome do Gestor de Contratos / Matrícula]
Gestão de Contratos Administrativos
""",
    },

    "notificacao_descumprimento_contratual": {
        "id": "notificacao_descumprimento_contratual",
        "titulo": "Notificação Prévia de Descumprimento Contratual (Defesa Prévia)",
        "orgao": "SEAD-RN / SESAP-RN",
        "tipo_documento_sei": "Notificação",
        "unidade_destino_sugerida": "Contratada (via Correio Eletrônico / SEI Acesso Externo)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Notificação formal à empresa com descrição da irregularidade e concessão de prazo para contraditório e ampla defesa.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

NOTIFICAÇÃO ADMINISTRATIVA Nº ___/{ano}

À Empresa: {empresa}
CNPJ nº: {cnpj} | E-mail: {email_contato}
Endereço: {endereco_empresa}
Ref.: Processo SEI nº {numero_processo} | Contrato Administrativo nº {contrato}

Prezado(a) Representante Legal,

1. Pela presente, fica essa empresa formalmente NOTIFICADA do descumprimento de obrigação pactuada no Contrato nº {contrato}, cujo objeto é {objeto}.

2. DOS FATOS A APURAR
Descrever fatos objetivos, período, obrigação contratual e eventual manifestação da contratada, com referência ao documento de origem (SEI nº {id_relatorio_fiscal}). Relato informado para conferência: {descricao_infracao}. Não qualificar ocorrência como infração antes da análise competente.

3. DA BASE LEGAL E DAS PENALIDADES APLICÁVEIS
Indicar as regras contratuais e legais aplicáveis após confirmação do regime ({regime_legal}) e análise pela unidade competente. Esta minuta não conclui pela ocorrência de infração nem recomenda sanção.

4. DO PRAZO PARA DEFESA PRÉVIA
Após validação jurídica do rito e do prazo aplicável ({prazo_defesa}), oportunizar manifestação da interessada, com observância do contraditório e da ampla defesa.
A defesa deverá ser peticionada através do Sistema Eletrônico de Informações (SEI-RN) nos autos do Processo nº {numero_processo} ou encaminhada ao e-mail institucional {email_setor}.

Natal/RN, {data_hoje}.

[Nome da Autoridade Notificante / Fiscal]
Comissão de Fiscalização Contratual
""",
    },

    "despacho_consulta_pge": {
        "id": "despacho_consulta_pge",
        "titulo": "Despacho de Encaminhamento para Parecer da ASSEJUR / PGE-RN",
        "orgao": "SEAD-RN / SESAP-RN (Geral)",
        "tipo_documento_sei": "Despacho",
        "unidade_destino_sugerida": "SESAP - ASJUR / unidade jurídica competente (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Remessa formal de autos com formulação de quesitos jurídicos claros e indicação de IDs no SEI.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
GABINETE / DIRETORIA GERAL

DESPACHO DE ENCAMINHAMENTO JURÍDICO

Processo SEI nº: {numero_processo}
Interessado: {empresa} / {cabecalho_orgao}
Assunto: {tema_processo}
Documentos SEI Relevantes: {ids_documentos_sei}

Senhor(a) Procurador(a) / Assessor(a) Jurídico(a),

1. Encaminho os autos do processo em epígrafe para pronunciamento jurídico acerca da viabilidade legal da providência pretendida pela Administração, a saber: {providencia_pretendida}.

2. Peças localizadas ou a conferir:
a) Manifestação técnica / justificativa (Doc. SEI nº {id_justificativa});
b) Informação orçamentária, quando aplicável (Doc. SEI nº {id_orcamento});
c) Minuta, se houver (Doc. SEI nº {id_minuta});
d) Regularidade fiscal, quando exigível (Doc. SEI nº {id_cnds}).
Não afirmar que a instrução está completa sem conferir os requisitos aplicáveis.

3. Diante do exposto e da {regime_legal}, submeto o feito à douta apreciação dessa Consultoria Jurídica, formulando-se os seguintes quesitos:
I - Encontram-se preenchidos os requisitos formais e materiais para a prática do ato pretendido?
II - A minuta de termo acostada atende à legislação e aos modelos padronizados do Estado?

Encaminhem-se os autos à {unidade_destino}.

Natal/RN, {data_hoje}.

[Nome da Autoridade Competente]
Titular da Unidade
""",
    },

    "termo_recebimento_definitivo": {
        "id": "termo_recebimento_definitivo",
        "titulo": "Termo de Recebimento Provisório / Definitivo de Obras e Serviços",
        "orgao": "SEAD-RN (SPI / COADI) / SESAP-RN (Engenharia)",
        "tipo_documento_sei": "Termo de Recebimento",
        "unidade_destino_sugerida": "SESAP - SGPL / unidade requisitante (confirmar no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Rascunho para registrar vistoria e recebimento; verificar hipótese, competência e fundamento no regime contratual aplicável.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
COMISSÃO DE RECEBIMENTO DE OBRAS E SERVIÇOS DE ENGENHARIA

TERMO DE RECEBIMENTO DEFINITIVO DE OBRA / SERVIÇO

Processo SEI nº: {numero_processo}
Contrato nº: {contrato}
Contratada: {empresa} (CNPJ nº {cnpj})
Objeto: {objeto}
Valor Final Global da Execução: {valor}
Documentos SEI: {ids_documentos_sei}

Aos {data_hoje}, a Comissão de Recebimento constituída pela Portaria nº ___/{ano}, reunida com a finalidade de proceder à vistoria final das obras do Contrato nº {contrato}, lavra o presente instrumento:

1. DA VISTORIA TÉCNICA
Registrar a vistoria efetivamente realizada, os itens verificados, as inconformidades e as ressalvas, com referência aos documentos de suporte. Não declarar conclusão ou conformidade sem evidência.

2. DO RECEBIMENTO DEFINITIVO
Registrar se houve recebimento provisório, quais pendências foram sanadas e a decisão da comissão competente (Doc. SEI nº {id_recebimento_provisorio}). Confirmar artigo e regime ({artigo_recebimento}; {regime_legal}) antes de assinar.

3. DAS OBRIGAÇÕES REMANESCENTES
Registrar responsabilidades, garantias e prazos conforme o objeto, o contrato e as normas aplicáveis; não presumir prazo ou alcance de responsabilidade.

Remeta-se o processo à unidade gestora para encerramento das obrigações contratuais e providências de arquivamento.

Natal/RN, {data_hoje}.

[Assinatura dos membros da Comissão]
Comissão de Fiscalização e Recebimento
""",
    },

    "despacho_solicitacao_empenho": {
        "id": "despacho_solicitacao_empenho",
        "titulo": "Despacho de Solicitação de Emissão / Reforço de Nota de Empenho",
        "orgao": "SEAD-RN / SESAP-RN",
        "tipo_documento_sei": "Despacho",
        "unidade_destino_sugerida": "SESAP - COFIN / SOF (confirmar unidade competente no SEI)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Solicitação formal para reserva orçamentária e emissão de empenho ordinário ou estimativo no SIAFE-RN.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

SOLICITAÇÃO DE EMISSÃO / REFORÇO DE NOTA DE EMPENHO

Processo SEI nº: {numero_processo}
Favorecido: {empresa} (CNPJ: {cnpj})
Contrato / Procedimento nº: {contrato}
Valor Solicitado: {valor}
Documentos SEI de Instrução: {ids_documentos_sei}

1. DA DEMANDA
Solicita-se a emissão / reforço de Nota de Empenho (NE) para cobertura das despesas inerentes ao Contrato nº {contrato}, referente ao objeto: {objeto}.

2. DA ESPECIFICAÇÃO DA DESPESA
I - Credor: {empresa} (CNPJ: {cnpj});
II - Valor a empenhar: {valor};
III - Natureza da Despesa / Elemento: Conforme programa de trabalho da Unidade;
IV - Fonte de Recursos: Tesouro Estadual / Recursos Próprios.

3. DA JUSTIFICATIVA
A emissão prévia do empenho é imperativo da Lei Federal nº 4.320/1964 (art. 60) e da {regime_legal}, indispensável para assegurar a continuidade do cronograma e o adimplemento pontual das obrigações assumidas pelo Estado.

Remetam-se os autos à {unidade_destino} para a emissão da Nota de Empenho no SIAFE-RN e posterior restituição a este setor.

Natal/RN, {data_hoje}.

[Nome do Gestor / Matrícula]
Ordenação da Despesa
""",
    },

    "notificacao_emissao_empenho": {
        "id": "notificacao_emissao_empenho",
        "titulo": "Notificação à Empresa sobre Emissão de Nota de Empenho",
        "orgao": "SEAD-RN / SESAP-RN",
        "tipo_documento_sei": "Notificação",
        "unidade_destino_sugerida": "Empresa Contratada (via Notificação SEI / E-mail)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Comunicação formal à contratada informando a emissão da Nota de Empenho, valor, e instruções para emissão da correspondente Nota Fiscal.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

NOTIFICAÇÃO DE EMISSÃO DE NOTA DE EMPENHO Nº ___/{ano}

À Empresa: {empresa}
CNPJ nº: {cnpj} | E-mail: {email_contato}
Ref.: Processo SEI nº {numero_processo} | Contrato Administrativo nº {contrato}

Prezado(a) Senhor(a),

1. Usar esta comunicação somente após confirmar a emissão da Nota de Empenho nos autos. Dados a conferir:

- Número da Nota de Empenho: {empenho}
- Data de Emissão: {data_hoje}
- Valor Empenhado: {valor}
- Objeto: {objeto}
- Documento SEI da Nota de Empenho: {id_empenho}

2. Indicar instruções de faturamento e certidões somente conforme o contrato e o fluxo vigente; confirmar se a documentação é exigível e a unidade responsável pela conferência.

Natal/RN, {data_hoje}.

[Nome do Fiscal / Gestor do Contrato]
Gestão e Fiscalização Contratual
""",
    },

    "notificacao_pagamento_fatura": {
        "id": "notificacao_pagamento_fatura",
        "titulo": "Notificação à Empresa sobre Atesto e Pagamento de Fatura",
        "orgao": "SEAD-RN / SESAP-RN",
        "tipo_documento_sei": "Notificação",
        "unidade_destino_sugerida": "Empresa Contratada (via Notificação SEI / E-mail)",
        "regime_padrao": "Confirmar no edital e no contrato",
        "descricao": "Comunicação formal à empresa sobre o atesto da medição/serviço e ordem de pagamento bancário efetuado.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
{cabecalho_orgao}
{setor_origem}

NOTIFICAÇÃO DE ATESTO E PAGAMENTO Nº ___/{ano}

À Empresa: {empresa}
CNPJ nº: {cnpj} | E-mail: {email_contato}
Ref.: Processo SEI nº {numero_processo} | Contrato nº {contrato}

Prezado(a) Senhor(a),

1. Informar o atesto da Nota Fiscal nº {nota_fiscal} somente após conferência do documento SEI nº {id_atesto}, e identificar o empenho nº {empenho}.

2. Informar valor, data e comprovante somente quando a efetiva quitação estiver comprovada; valor localizado para conferência: {valor}.

Natal/RN, {data_hoje}.

[Nome do Responsável / Matrícula]
Setor Financeiro e Fiscalização
""",
    },

    "informacao_instrucao_aquisicao": {
        "id": "informacao_instrucao_aquisicao",
        "titulo": "Informação de Instrução de Compra ou Contratação",
        "orgao": "SESAP-RN · COADI / COAD · Patrimônio e Infraestrutura",
        "tipo_documento_sei": "Informação",
        "unidade_destino_sugerida": "SESAP - unidade demandante / SGL / unidade técnica (confirmar competência no SEI)",
        "regime_padrao": "Confirmar no edital, contrato e documentos de origem",
        "descricao": "Rascunho para instrução de bens, consumo, materiais hospitalares, equipamentos, locação, serviços e mão de obra.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
SECRETARIA DE ESTADO DA SAÚDE PÚBLICA - SESAP/RN
{setor_origem}

INFORMAÇÃO — INSTRUÇÃO DE COMPRA / CONTRATAÇÃO

Processo SEI nº: {numero_processo}
Unidade demandante: [IDENTIFICAR NOS AUTOS]
Objeto: {objeto}
Categoria: [BENS / MATERIAL HOSPITALAR / EQUIPAMENTO / LOCAÇÃO / SERVIÇO / MÃO DE OBRA / OUTRA]
Documentos SEI identificados:
{ids_documentos_sei}

1. SÍNTESE DA DEMANDA
Descrever a necessidade, o público/unidade atendida, quantidades e resultado pretendido com base no documento de origem.

2. ELEMENTOS DE INSTRUÇÃO A CONFERIR
Registrar a existência, a pertinência e as pendências dos documentos aplicáveis ao caso: formalização da demanda; ETP ou justificativa para sua não elaboração; pesquisa/estimativa de preços; análise de riscos, quando exigida; termo de referência/projeto básico; especificações e critérios de recebimento; informação orçamentária; minuta de edital/contrato/ata, quando cabível.
Não afirmar que algum documento é obrigatório, dispensado ou aprovado sem verificar o regime, a hipótese e as normas vigentes.

3. CONFERÊNCIA E ENCAMINHAMENTO
Indicar os fatos verificados, as peças-fonte e as pendências. Encaminhar à unidade competente para a próxima etapa, a confirmar na árvore e no fluxo vigente do SEI: {unidade_destino}.

Regime jurídico: {regime_legal}
Fundamentação específica: [CONFERIR NO EDITAL, CONTRATO E NORMAS VIGENTES]

Natal/RN, {data_hoje}.

[Nome / matrícula / cargo]
""",
    },

    "informacao_triagem": {
        "id": "informacao_triagem",
        "titulo": "Informação de Triagem e Conferência de Processo",
        "orgao": "SESAP-RN · COADI / COAD · Patrimônio e Infraestrutura",
        "tipo_documento_sei": "Informação",
        "unidade_destino_sugerida": "Unidade competente a identificar nos autos e na árvore do SEI",
        "regime_padrao": "Não identificado",
        "descricao": "Rascunho para registrar o que foi encontrado, as fontes consultadas e as pendências sem presumir conclusão.",
        "template": """ESTADO DO RIO GRANDE DO NORTE
SECRETARIA DE ESTADO DA SAÚDE PÚBLICA - SESAP/RN
{setor_origem}

INFORMAÇÃO DE TRIAGEM

Processo SEI nº: {numero_processo}
Assunto: {tema_processo}
Documentos SEI identificados:
{ids_documentos_sei}

1. OBJETO E ESCOPO DA CONFERÊNCIA
Descrever o objeto e quais documentos foram efetivamente examinados. Registrar se a consulta incluiu processos relacionados e quais não puderam ser acessados.

2. ELEMENTOS IDENTIFICADOS
{objeto}
Contrato: {contrato}; empresa/interessado: {empresa}; valor: {valor}.
Os campos acima são extrações automáticas e devem ser conferidos contra os documentos-fonte indicados. Informação ausente não significa requisito cumprido.

3. PENDÊNCIAS E ENCAMINHAMENTO
Indicar pendências comprovadas, documento-fonte e unidade competente a confirmar no cadastro/árvore do SEI: {unidade_destino}.
Regime jurídico: {regime_legal}. Confirmar no edital, contrato e normas vigentes antes de indicar fundamento legal.

Natal/RN, {data_hoje}.

[Nome / matrícula / cargo]
""",
    },
}


# ==============================================================================
# FUNÇÃO GERADORA DE MINUTA PERSONALIZADA
# ==============================================================================

def gerar_minuta_customizada(
    id_modelo: str,
    dados_processo: Dict[str, Any],
    campos_extras: Dict[str, str] = None,
) -> Dict[str, Any]:
    """
    Gera texto final da minuta formatado e preenchido, pronto para copiar para o SEI-RN.
    Retorna dict com o texto, metadados, e unidade de tramitação recomendada.
    """
    modelo = CATALOGO_MODELOS.get(id_modelo)
    if not modelo:
        raise ValueError(f"Modelo SEI não encontrado: {id_modelo}")

    template = modelo["template"]
    extras = campos_extras or {}

    # Dados base do processo
    num_proc = dados_processo.get("numero") or dados_processo.get("numero_processo") or "SEI nº [PENDENTE]"
    orgao = dados_processo.get("orgao") or "SESAP-RN"
    if "SESAP" in orgao.upper():
        cabecalho = "SECRETARIA DE ESTADO DA SAÚDE PÚBLICA - SESAP/RN"
        setor_origem = extras.get(
            "setor_origem",
            "COADI / COAD · Subcoordenadoria de Patrimônio e Infraestrutura (SPI) · SESAP-RN",
        )
        unidade_destino = extras.get(
            "unidade_destino",
            modelo.get("unidade_destino_sugerida", "SESAP - unidade competente (confirmar no SEI)"),
        )
    else:
        cabecalho = f"{orgao}"
        setor_origem = extras.get(
            "setor_origem",
            "COADI / COAD · Subcoordenadoria de Patrimônio e Infraestrutura (SPI)",
        )
        unidade_destino = extras.get(
            "unidade_destino",
            modelo.get("unidade_destino_sugerida", "Unidade competente (confirmar na árvore SEI)"),
        )

    regime_info = dados_processo.get("regime_legal") or {}
    if isinstance(regime_info, dict):
        regime_str = regime_info.get("regime") or "[REGIME: CONFIRMAR NO EDITAL E NO CONTRATO]"
        artigos = regime_info.get("artigos_chave", {})
    else:
        regime_str = str(regime_info) if regime_info else "[REGIME: CONFIRMAR NO EDITAL E NO CONTRATO]"
        artigos = {}

    is_14133 = "14.133" in regime_str and "8.666" not in regime_str
    is_8666 = "8.666" in regime_str and "14.133" not in regime_str

    # Keep document IDs tied to their title; never assign an ID by its position.
    documentos_sei = dados_processo.get("documentos_sei") or []
    if not isinstance(documentos_sei, list):
        documentos_sei = []
    ids_lista = dados_processo.get("ids_documentos") or []
    if isinstance(ids_lista, str):
        ids_lista = [item.strip() for item in ids_lista.split(",") if item.strip()]
    ids_lista = [str(item) for item in ids_lista]
    if documentos_sei:
        referencias = [
            f"{doc.get('nome') or 'Documento sem título'} — Doc. SEI nº {doc['id_documento']}"
            for doc in documentos_sei
            if doc.get("id_documento")
        ]
        ids_str = "\n".join(f"- {item}" for item in referencias) or "[IDs a conferir na árvore do SEI]"
    elif ids_lista:
        ids_str = "\n".join(
            f"- Documento sem classificação — Doc. SEI nº {doc_id}"
            for doc_id in ids_lista
        )
    else:
        ids_str = "[Nenhum ID de documento foi extraído; conferir a árvore do SEI]"

    def id_por_titulo(palavras: List[str], fallback: str) -> str:
        for doc in documentos_sei:
            titulo = str(doc.get("nome") or "").casefold()
            if doc.get("id_documento") and any(p.casefold() in titulo for p in palavras):
                return str(doc["id_documento"])
        return fallback

    # Mapeamento de preenchimento
    valores_lista = dados_processo.get("valores") or []
    valor_principal = valores_lista[0] if valores_lista else extras.get("valor", "R$ [VALOR]")

    contratos_lista = dados_processo.get("contratos") or []
    contrato_str = contratos_lista[0] if contratos_lista else extras.get("contrato", "[Nº DO CONTRATO]")

    empenhos_lista = dados_processo.get("empenhos") or []
    empenho_str = empenhos_lista[0] if empenhos_lista else extras.get("empenho", "[Nº NOTA DE EMPENHO]")

    nfs_lista = dados_processo.get("notas_fiscais") or []
    nf_str = nfs_lista[0] if nfs_lista else extras.get("nota_fiscal", "[Nº NOTA FISCAL]")

    medicoes_lista = dados_processo.get("medicoes") or []
    medicao_str = medicoes_lista[0] if medicoes_lista else extras.get("medicao", "[NÚMERO/PERÍODO DA MEDIÇÃO]")

    cnpjs_lista = dados_processo.get("cnpjs") or []
    cnpj_str = cnpjs_lista[0] if cnpjs_lista else extras.get("cnpj", "[CNPJ]")

    empresa_str = dados_processo.get("empresa") or extras.get("empresa", "[IDENTIFICAR NOS AUTOS]")
    objeto_str = dados_processo.get("tema") or dados_processo.get("objeto") or extras.get("objeto", "[DESCREVER CONFORME DOCUMENTO DE ORIGEM]")

    # IDs individuais auxiliares
    id_nf = extras.get("id_nf", id_por_titulo(["nota fiscal", "danfe"], "[ID SEI DA NOTA FISCAL — CONFERIR]"))
    id_boletim = extras.get("id_boletim", id_por_titulo(["boletim de medição", "boletim de medicao"], "[ID SEI DO BOLETIM — CONFERIR]"))
    id_diario = extras.get("id_diario", id_por_titulo(["diário de obra", "diario de obra"], "[ID SEI DO DIÁRIO — CONFERIR]"))
    id_cnds = extras.get("id_cnds", id_por_titulo(["certidão", "certidao", "cnd"], "[ID SEI DAS CERTIDÕES — CONFERIR]"))
    id_atesto = extras.get("id_atesto", id_por_titulo(["atesto", "recebimento"], "[ID SEI DO ATESTO/RECEBIMENTO — CONFERIR]"))
    id_empenho = extras.get("id_empenho", id_por_titulo(["nota de empenho", "empenho"], "[ID/ARQUIVO DO EMPENHO — CONFERIR]"))
    id_calculo = extras.get("id_calculo", id_por_titulo(["memória de cálculo", "memoria de calculo", "planilha"], "[ID SEI DO CÁLCULO — CONFERIR]"))
    id_anuencia = extras.get("id_anuencia", id_por_titulo(["anuência", "anuencia"], "[ID SEI DA ANUÊNCIA — CONFERIR]"))
    id_relatorio_fiscal = extras.get("id_relatorio_fiscal", id_por_titulo(["relatório de fiscalização", "relatorio de fiscalizacao", "relatório do fiscal"], "[ID SEI DO RELATÓRIO — CONFERIR]"))
    id_pesquisa = extras.get("id_pesquisa", id_por_titulo(["pesquisa de preços", "pesquisa de precos"], "[ID SEI DA PESQUISA — CONFERIR]"))
    id_orcamento = extras.get("id_orcamento", id_por_titulo(["orçamento", "orcamento", "dotação", "dotacao"], "[ID SEI DA INFORMAÇÃO ORÇAMENTÁRIA — CONFERIR]"))
    id_recebimento_provisorio = extras.get("id_recebimento_provisorio", id_por_titulo(["recebimento provisório", "recebimento provisorio"], "[ID SEI DO RECEBIMENTO PROVISÓRIO — CONFERIR]"))
    id_justificativa = extras.get("id_justificativa", id_por_titulo(["justificativa", "manifestação técnica", "manifestacao tecnica"], "[ID SEI DA JUSTIFICATIVA — CONFERIR]"))
    id_minuta = extras.get("id_minuta", id_por_titulo(["minuta"], "[ID SEI DA MINUTA — CONFERIR]"))

    # Artigos jurídicos específicos
    art_apostilamento = "Art. 136 da Lei 14.133/2021" if is_14133 else "Art. 65, § 8º da Lei 8.666/1993" if is_8666 else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"
    art_aditivo = "Arts. 107/111 da Lei 14.133/2021, conforme objeto" if is_14133 else "Art. 57 da Lei 8.666/1993" if is_8666 else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"
    art_sancoes = "Arts. 156 e 157 da Lei 14.133/2021" if is_14133 else "Arts. 86 a 88 da Lei 8.666/1993" if is_8666 else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"
    art_recebimento = "Art. 140 da Lei 14.133/2021" if is_14133 else "Art. 73 da Lei 8.666/1993" if is_8666 else "[ARTIGO A CONFERIR NO REGIME DO CONTRATO]"

    texto_preenchido = template.format(
        cabecalho_orgao=cabecalho,
        setor_origem=setor_origem,
        numero_processo=num_proc,
        contrato=contrato_str,
        empresa=empresa_str,
        cnpj=cnpj_str,
        objeto=objeto_str,
        valor=valor_principal,
        nota_fiscal=nf_str,
        empenho=empenho_str,
        medicao=medicao_str,
        ids_documentos_sei=ids_str,
        regime_legal=regime_str,
        unidade_destino=unidade_destino,
        data_hoje=hoje_br(),
        ano=datetime_agora().year,
        id_nf=id_nf,
        id_boletim=id_boletim,
        id_diario=id_diario,
        id_cnds=id_cnds,
        id_atesto=id_atesto,
        id_empenho=id_empenho,
        id_calculo=id_calculo,
        id_anuencia=id_anuencia,
        id_relatorio_fiscal=id_relatorio_fiscal,
        id_pesquisa=id_pesquisa,
        id_orcamento=id_orcamento,
        id_recebimento_provisorio=id_recebimento_provisorio,
        id_justificativa=id_justificativa,
        id_minuta=id_minuta,
        valor_anterior=extras.get("valor_anterior", "[VALOR ANTERIOR]"),
        valor_diferenca=extras.get("valor_diferenca", "[DIFERENÇA / % REAJUSTE]"),
        vigencia_atual=extras.get("vigencia_atual", "[DATA FIM VIGÊNCIA ATUAL]"),
        nova_vigencia=extras.get("nova_vigencia", "[NOVA DATA FIM VIGÊNCIA]"),
        termo_aditivo_numero=extras.get("termo_aditivo_numero", "Termo Aditivo de Prorrogação"),
        email_contato=extras.get("email_contato", "[E-MAIL DA CONTRATADA]"),
        endereco_empresa=extras.get("endereco_empresa", "[ENDEREÇO DA CONTRATADA]"),
        descricao_infracao=extras.get("descricao_infracao", "descumprimento dos prazos de entrega previstos em contrato"),
        prazo_defesa=extras.get("prazo_defesa", "[PRAZO A VALIDAR PELA UNIDADE JURÍDICA]"),
        email_setor=extras.get("email_setor", "[E-MAIL INSTITUCIONAL A CONFIRMAR]"),
        tema_processo=objeto_str,
        providencia_pretendida=extras.get("providencia_pretendida", "celebração de aditamento contratual"),
        artigo_apostilamento=art_apostilamento,
        artigo_aditivo_prazo=art_aditivo,
        artigo_sancoes=art_sancoes,
        artigo_recebimento=art_recebimento,
    )

    aviso_rascunho = (
        "RASCUNHO PARA REVISÃO — confirme cada fato, referência, ID, competência, "
        "tipo documental e fundamento nos autos e nas normas vigentes antes de assinar ou tramitar.\n\n"
    )
    return {
        "id_modelo": id_modelo,
        "titulo": modelo["titulo"],
        "tipo_documento_sei": modelo["tipo_documento_sei"],
        "unidade_destino": unidade_destino,
        "regime_legal": regime_str,
        "texto_minuta": aviso_rascunho + texto_preenchido.strip(),
    }


def datetime_agora():
    from datetime import datetime
    return datetime.now()


def listar_catalogo() -> List[Dict[str, str]]:
    """Retorna lista simplificada dos modelos para exibição no menu/dropdown."""
    return [
        {
            "id": m["id"],
            "titulo": m["titulo"],
            "orgao": m["orgao"],
            "tipo_documento_sei": m["tipo_documento_sei"],
            "descricao": m["descricao"],
        }
        for m in CATALOGO_MODELOS.values()
    ]
