# teste_empenhos.py
# Teste do pipeline de empenhos com o texto real do processo SVO Natal
# Processo: 02210140.000676/2026-60
# Contrato: 013/2024-SIN — ENGEVAC ENGENHARIA LTDA

from empenhos import analisar_empenhos

TEXTO_TESTE = """
=== AUTORIZAÇÃO DE DESBLOQUEIO (Transferegov) ===
Fundo Estadual de Saúde do RN
Assunto: Autorização de Desbloqueio e Prestação de Contas do desbloqueio realizado (Parcial)
Ref.: Contrato de Repasse OGU MS 907791/2020 - Operação 1074111-04 - Programa Vigilância em Saúde
Senhor Secretário,
1 Informamos que foi efetuada na data de hoje a Autorização de Desbloqueio do Contrato de
Repasse em epígrafe e que os valores abaixo estarão desbloqueados no Transferegov para
pagamento através de OPP aos fornecedores (ENGEVAC ENGENHARIA LTDA - CNPJ
27.607.675/0001-50). Atentar para o pagamento dentro da vigência do Contrato de Repasse.
Conta Vinculada: 0033.3709.574215332-1
Repasse: R$ 64.949,55
Contrapartida: R$ 6.199,59
Rendimentos: R$ 0,00
Total autorizado: R$ 71.149,14 – RRE 9
2 Os pagamentos deverão ocorrer através de OPP no Transferegov.
2.1 Após os pagamentos ao fornecedor e de tributos (se for o caso), solicitamos a gentileza de
providenciar a conciliação bancária de acordo com o Manual disponível no Transferegov.
2.1.1 Alertamos que para Contrato de Repasse que opera por OPP (antigo OBTV), deve ser
observada a compatibilidade do(s) valor(es) da(s) retenção(ões) informado(s) no documento fiscal
com o valor do pagamento via OPP Tributos.
2.2 Para Contrato de Repasse inserido no Transferegov, a autorização de desbloqueio da 2ª
parcela e subsequentes, inclusive a última, requer a prestação de contas (comprovação da execução
financeira) da parcela anterior, mediante o preenchimento pelo Convenente/Recebedor, na Aba
Execução daquele Sistema, das informações relativas aos pagamentos realizados, conforme abaixo:
a. Após o pagamento aos fornecedores: acessar o Transferegov > Aba Execução > Execução
Convenente > Relatórios de Execução: elaborar

=== RRE CAIXA — RELATÓRIO RESUMO DO EMPREENDIMENTO (doc 45174602) ===
RRE - RELATÓRIO RESUMO DO EMPREENDIMENTO
Nº OPERAÇÃO 1074111-04
Nº CONVÊNIO P+B 907791/2020
GESTOR MINISTÉRIO DA SAÚDE
PROGRAMA ESTRUTURAÇÃO DE UNIDADE DE ATENÇÃO ESPECIALIZADA EM SAÚDE
AÇÃO / MODALIDADE CONTRATO DE REPASSE
RECURSO OGU não-PAC
CONVENENTE/COMPROMISSÁRIO/CONTRATADO FUNDO ESTADUAL DE SAÚDE DO RIO GRANDE DO NORTE
MUNICÍPIO / UF NATAL/RN
LOCALIDADE / ENDEREÇO RUA DOS CAMPOS, S/N, FELIPE CAMARÃO, NATAL/RN
APELIDO DO EMPREENDIMENTO CONSTRUÇÃO DE CENTRO DE VERIFICAÇÃO DE ÓBITOS - SVO
OBJETO CONSTRUÇÃO DE CENTRO DE VERIFICAÇÃO DE ÓBITOS - SVO
REPASSE 2.400.000,00
CONTRAPARTIDA 229.085,87
INVESTIMENTO 2.629.085,87
VALORES CONTRATADOS (R$) REPASSE 2.400.000,00 CONTRAPARTIDA 229.085,87 INVESTIMENTO 2.629.085,87
Situação do TC/CR/CT: Atrasada
Percentual previsto em: out-26 100,00%
Medição nº: 9
Saldo a Reprogramar: 0,00
Repasse (R$) 0,00
Contrapartida (R$) 0,00
Acumulado Anterior: 47,49%
Etapa: TOTAL
Meta/Submeta: AMPLIAÇÃO DE UNIDADE DE ATENÇÃO ESPECIALIZADA EM SAÚDE CONSTRUÇÃO DE CENTRO DE VERIFICAÇÃO DE ÓBITOS - SVO
Situação: Licitado / Em Execução
Quantidade: 600,00 m²
Lote de Licitação: 013/2025-SIN
Nº do BM: 9
Valor Total (R$): 2.629.085,87
Acum. Período Anterior: 1.248.646,75
No Período: 71.149,14
Acum. incluindo o Período: 1.319.795,89
Execução Física Acum.: 50,20%
Repasse: 1.139.845,69
CP. Financ.: 108.801,06
Outros: 0,00
Investimento: 2.629.085,87
Local: NATAL/RN
Data: 27 de outubro de 2026
Responsável Técnico: Luciano Cavalcanti Xavier — Fiscal de Obras — ART/RRT Fiscal: RN20240747176
Representante do Convenente/Compromissário/Contratado: ALEXANDRE MOTTA CÂMARA — SECRETÁRIA DE ESTADO DA SAÚDE PÚBLICA
Responsável Social: Rafael Vieira Arruda Câmara — Engenheiro Civil

=== LIQUIDAÇÃO DE DESPESA — 2026NL061904 e 2026NL061906 ===
Unidade Gestora 240131 Fundo de Saúde do RN - FUSERN
Número 2026NL061904
Data Referência 13/08/2026
Gestão Fundo de Saúde
Favorecido 2026CE016303
Despesa Certificada 2026CE016303
Nota Empenho 2026NE002420
Nota Fiscal Serviço 8
Número Série Subsérie Modelo Data
71.149,14
Tipo Documento Valor
240131
24131
27.607.675/0001-50 ENGEVAC ENGENHARIA LTDA
11/08/2026 00:00:00
Observação
NFS 8 - Período 28/04/2026 A 31/07/2026. Ref a 9ª medição da contratação de empresa especializada para a
construção do Serviço de Verificação de Óbito. Credor: ENGEVAC ENGENHARIA LTDA. Proc:
02210140.000676/2026-60.
Certificador 131.520.184-44 ANA BEATRIZ ALVES DE LIMA
Liquidante 131.520.184-44 ANA BEATRIZ ALVES DE LIMA
Retenções Sugeridas
Retenção Valor Base Cálculo % Retenção Valor Retido
INSS 71.149,14 11,00 7.826,41
Retenções Realizadas
Retenção Prefeitura Valor Base Cálculo % Retenção Valor Retido
INSS 35.574,54 11,00 3.913,20
Lançamentos
Nº Evento Inscrição Classificação Fonte Recurso Valor
01 511004 2026NE002420 6.199,59
02 521001 2026NL061904 2.286,39
03 511007 44905110 1.2.3.2.1.06.01.01 1.5.00.000000 6.199,59
04 511006 126478 2.1.3.1.1.01.01.02 1.5.00.000000 6.199,59
05 541003 026 1.5.00.000000 6.199,59
06 511001 2026NL061904 1.5.00.000000 6.199,59
07 521070 2026NE002420 2.1.3.1.1.01.01.02 1.5.00.000000 3.913,20
08 521079 2026RT012702 8.9.8.2.2.01.00.00 1.5.00.000000 3.913,20
09 521040 1.5.00.000000 3.913,20
ANA BEATRIZ ALVES DE LIMA Página: 1 de 2
Sistema Integrado de Planejamento e Gestão Fiscal
Desenvolvido por INDRA
Módulo: Programação e Execução Financeira
Data e Hora da Emissão: 10/09/2026 às 11:57
ESTADO DO RIO GRANDE DO NORTE
Ano Base: 2026
Liquidação Despesa

Unidade Gestora 240131 Fundo de Saúde do RN - FUSERN
Número 2026NL061906
Data Referência 13/08/2026
Gestão Fundo de Saúde
Favorecido 2026CE016303
Despesa Certificada 2026CE016303
Nota Empenho 2026NE002419
Nota Fiscal Serviço 8
Número Série Subsérie Modelo Data
71.149,14
Tipo Documento Valor
240131
24131
27.607.675/0001-50 ENGEVAC ENGENHARIA LTDA
11/08/2026 00:00:00
Observação
NFS 8 - Período 28/04/2026 A 31/07/2026. Ref a 9ª medição da contratação de empresa especializada para a
construção do Serviço de Verificação de Óbito. Credor: ENGEVAC ENGENHARIA LTDA. Proc:
02210140.000676/2026-60.
Certificador 131.520.184-44 ANA BEATRIZ ALVES DE LIMA
Liquidante 131.520.184-44 ANA BEATRIZ ALVES DE LIMA
Retenções Sugeridas
Retenção Valor Base Cálculo % Retenção Valor Retido
ISS
Retenções Realizadas
Retenção Prefeitura Valor Base Cálculo % Retenção Valor Retido
ISS 08.241.747/0001-43 MUNICIPIO DE NATAL 64.949,55 3,83 2.490,22
Lançamentos
Nº Evento Inscrição Classificação Fonte Recurso Valor
01 511004 2026NE002419 64.949,55
02 521001 2026NL061906 62.459,33
03 511007 44905110 1.2.3.2.1.06.01.01 0.6.31.907791 64.949,55
04 511006 126478 2.1.3.1.1.01.01.02 0.6.31.907791 64.949,55
05 511001 2026NL061906 0.6.31.907791 64.949,55
06 521070 2026NE002419 2.1.3.1.1.01.01.02 0.6.31.907791 2.490,22
07 521079 2026RT012704 8.9.8.2.2.07.00.00 0.6.31.907791 2.490,22
08 521041 001380 0.6.31.907791 2.490,22

=== ORDEM BANCÁRIA 2026OB101546 ===
Ordem Bancária 2026OB101546 Data Lançamento 16/09/2026
Número 2026PP029516 Data Referência 16/09/2026
Documento Original 2026NL061904
Unidade Gestora 240131 Fundo de Saúde do RN - FUSERN
Gestão 24131 Fundo de Saúde
Retenção 2026RT012702 Tipo Ordem Bancária Descentralizada
Código Pagamento 2640 Identificador 27.607.675/0001-50
Nota Empenho Original 2026NE002420 Fonte Recurso 1.5.00.000000
Favorecido 29.979.036/0251-35 INSTITUTO NACIONAL DO SEGURO SOCIAL
Domicílio Bancário Destino
Valor Principal 3.913,20 Competência (Mês/Ano) Agosto / 2026
Outras Entidades PP Outras Entidades
Multa / Juros PP Multa / Juros
Observação INSS - NFS 8 - Período 28/04/2026 A 31/07/2026. Ref a 9ª medição da contratação de
empresa especializada para a
construção do Serviço de Verificação de Óbito. Credor: ENGEVAC ENGENHARIA LTDA.
Proc: 02210140.000676/2026-60.
Situação Confirmada Pagamento Banco Data 17/09/2026
Número Autenticação EF27EDBBA092B381
Transação Origem 2135 Manter Pagamento DCTFWeb
Usuário Lançado em 16/09/2026 às 13:35 por ANA BEATRIZ ALVES DE LIMA

=== NOTA FISCAL SERVIÇO 8 — 2026CE016303 ===
Unidade Gestora 240131 Fundo de Saúde do RN - FUSERN
Gestão 24131 Fundo de Saúde
Despesa Certificada 2026CE016303
Tipo Documento Nota Fiscal Serviço Número 8
Série Subsérie
Modelo Sigla
Favorecido 27.607.675/0001-50 ENGEVAC ENGENHARIA LTDA
Valor 71.149,14 AIDF
Data Emissão 11/08/2026 Data Apresentação 13/08/2026
Data Aceite 13/08/2026 Data Vencimento 31/12/2026
Observação NFS 8 - Período 28/04/2026 A 31/07/2026. Ref a 9ª medição da contratação de empresa
especializada para a construção do Serviço de Verificação de Óbito. Credor: ENGEVAC
ENGENHARIA LTDA. Proc: 02210140.000676/2026-60.
Situação Liquidada
Situação Registro Ativo
Atestador 130.502.574-15 LUCIANO CAVALCANTE XAVIER Competência 08/2026
Usuário Incluído/Alterado em 10/09/2026 às 11:44 por ANA BEATRIZ ALVES DE LIMA
Nota Lançamento
Número Data Referência
2026NL061904 13/08/2026
Centro Custo
Código Centro Custo Valor R$ Valor %
2026NL061906 13/08/2026
Centro Custo
Código Centro Custo Valor R$ Valor %

=== ATESTO DE SERVIÇO ===
ATESTO DE SERVIÇO
NÚMERO DO CONTRATO
013/2024-SIN
PRESTADOR DE SERVIÇO
ENGEVAC ENGENHARIA LTDA
CNPJ
27.607.675/0001-50
SERVIÇO PRESTADO
CONSTRUÇÃO DO SERVIÇO DE VERIFICAÇÃO DE ÓBITO - SVO, NATAL/RN.
BOLETIM DE MEDIÇÃO
9ª (NONA) (OGU) MEDIÇÃO - Nº 143/2026-SIN
VALOR DA MEDIÇÃO
R$ 71.149,14
NÚMERO DA NOTA FISCAL
0000008/AGOSTO/2026
PERÍODO DO SERVIÇO
28/04/2026 A 31/07/2026
Em atendimento a orientação da Controladoria Geral do Estado ao que determina o Art. 117 da Lei 14.133/2021, e na responsabilidade da fiscalização do serviço acima descrito, anexo ao presente documento a NOTA FISCAL nº 0000008/2026 (43428419), Competência de AGOSTO/2026, bem como a Fatura (43428440) e o Boletim da 9ª (NONA) (OGU) Medição - Nº 143/2026-SIN (43428282) do prestador de serviços, servindo o mesmo para o atesto.
Natal (RN), 13 de Agosto de 2026.
LUCIANO CAVALCANTI XAVIER
Engenheiro Fiscal

=== DESPACHO DECISÓRIO 43558880/2026/SESAP ===
SECRETARIA DE ESTADO DA SAÚDE PÚBLICA
Despacho Decisório nº 43558880/2026/SESAP - ET GAB/SESAP - SECRETARIO
Processo nº 02210140.000676/2026-60
Interessado: A ENGEVAC ENGENHARIA LTDA,
Trata-se de solicitação de pagamento à empresa ENGEVAC Engenharia Ltda, referente ao pagamento da 9ª (Nona) Medição do Contrato Nº 13/2024-SIN, que tem como objeto a Contratação de empresa especializada para a construção do Serviço de Verificação de Óbito - SVO.
Sobre o assunto, a Unidade de Controle Interno manifestou-se pelo prosseguimento do feito por encontrar-se de acordo com o permissivo legal, pugnando pela adoção das demais medidas necessárias ao seu regular andamento.
Nessa perspectiva, em face da documentação disposta nos presentes autos, ACATO o Relatório de Conformidade 14827 (id 43557650) e determino a remessa à UNFIN, para pagamento.
"""

resultado = analisar_empenhos(
    texto_sei=TEXTO_TESTE,
    numero_processo="02210140.000676/2026-60",
    usar_comprasgov=False,
)

print("=" * 70)
print("Tipo detectado:", resultado.get("tipo_documento"))
print("Resumo:", resultado.get("resumo"))
print("Empresas:", len(resultado.get("empresas") or []))
print("=" * 70)

for b in resultado.get("empresas") or []:
    print("\n--- BLOCO DA EMPRESA ---")
    print("Empresa:", b.get("empresa"))
    print("CNPJ:", b.get("cnpj"))
    print("Contrato:", b.get("contrato_numero"))
    print("Valor total do contrato:", b.get("contrato_valor_total"))
    print("Totais por fonte:", b.get("totais_por_fonte"))
    pag = b.get("pagamentos_contrato") or {}
    print("Total pago:", pag.get("total_pago"))
    print("Saldo restante:", pag.get("saldo_restante"))
    print("Percentual pago:", pag.get("percentual_pago"))
    print("Totais por tipo:", pag.get("totais_por_tipo"))
    print("Alertas:", b.get("alertas"))

print("\n" + "=" * 70)
print("Tempo (ms):", resultado.get("tempo_ms"))