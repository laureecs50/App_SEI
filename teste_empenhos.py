# teste_empenhos.py
from empenhos import analisar_empenhos

TEXTO_TESTE = """
Unidade Gestora 240131 Fundo de Saúde do RN - FUSERN
Gestão 24131 Fundo de Saúde
Despesa Certificada 2026CE016303
Tipo Documento Nota Fiscal Serviço Número 8
Favorecido 27.607.675/0001-50 ENGEVAC ENGENHARIA LTDA
Valor 71.149,14
Data Emissão 11/08/2026 Data Apresentação 13/08/2026
Data Aceite 13/08/2026 Data Vencimento 31/12/2026
Observação NFS 8 - Período 28/04/2026 A 31/07/2026. Ref a 9ª medição. Proc: 02210140.000676/2026-60.
Situação Liquidada
Atestador 130.502.574-15 LUCIANO CAVALCANTE XAVIER Competência 08/2026
Nota Lançamento
2026NL061904 13/08/2026
2026NL061906 13/08/2026
"""

resultado = analisar_empenhos(
    texto_sei=TEXTO_TESTE,
    numero_processo="02210140.000676/2026-60",
    usar_comprasgov=False,
)

print("Tipo detectado:", resultado.get("tipo_documento"))
print("Resumo:", resultado.get("resumo"))
print("Empresas:", len(resultado.get("empresas") or []))
for b in resultado.get("empresas") or []:
    print(" -", b.get("empresa"), "| CNPJ:", b.get("cnpj"))
    print("   Totais por fonte:", b.get("totais_por_fonte"))
    print("   Pagamentos:", (b.get("pagamentos_contrato") or {}).get("total_pago"))
    print("   Alertas:", b.get("alertas"))
print("Tempo (ms):", resultado.get("tempo_ms"))