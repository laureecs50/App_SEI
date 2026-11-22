# Painel SEI-RN · COADI-SPI-GAEB

Aplicação de apoio à análise e à instrução de processos administrativos da
Subcoordenadoria de Patrimônio e Infraestrutura da COADI, na SESAP-RN.
Também permite consultar processos e referências de unidades de outros órgãos
que utilizam o SEI-RN.

## Recursos

- Análise de texto colado, PDFs e processos consultados pelo robô Selenium.
- Área “Atribuídos a mim” com leitura sob demanda, resumos e sugestões de
  solução da IA, referências de contratos/medições/pagamentos e rascunhos de
  despachos e documentos por processo.
- Em cada processo analisado, apresenta fontes/IDs, justificativa da rota
  sugerida, setor de destino, destinatário externo/empresa e perfis funcionais
  de assinatura a confirmar antes do envio.
- Triagem de compras, aquisições de bens e materiais hospitalares,
  equipamentos, obras, locações, serviços terceirizados, contratos, pagamentos
  e outros assuntos identificados no conteúdo.
- Ficha de medições com cadastro e consulta de data/valor, nota fiscal, empenho,
  ordem bancária e eventos de liquidação/pagamento; relaciona contrato, vigência,
  fiscais e contatos por processo, número contratual, medição e CNPJ quando disponíveis.
  Correspondências ambíguas não são atribuídas automaticamente à medição, e
  referências a empenho ou ordem bancária não provam quitação por si só.
- Modelos editáveis para copiar no editor SEI ou exportar como `.txt` e `.docx`.
  Dados ausentes e identificadores sem fonte/título confirmado permanecem
  sinalizados para conferência.
- Quando houver tipo documental nativo, use o modelo como apoio e crie/assine o
  documento no editor SEI; o arquivo exportado é rascunho, não substituto para
  um documento interno.
- Referência de unidades e tipos documentais; confirme siglas, competências,
  modelos nativos e destinatários na árvore e no cadastro vigente do SEI-RN.

## Limites importantes

- Classificações, checklists e destinos são sugestões. Não comprovam
  obrigatoriedade documental, regularidade, recebimento, pagamento ou aptidão
  para tramitação.
- O robô tenta ler os documentos e processos relacionados acessíveis à sessão
  autenticada. Permissões, estrutura da página, documentos digitalizados e
  falhas de navegação podem limitar a cobertura; confira o relatório e a árvore
  do processo.
- O resumo gerado por IA pode conter erros e precisa ser revisado por servidor.
  Ollama é priorizado localmente. O envio ao Gemini fica desabilitado por padrão
  e requer autorização explícita na barra lateral; não autorize para conteúdo
  restrito ou pessoal sem autorização institucional.
- A lista de unidades é referência fornecida para triagem, não uma validação
  automática do cadastro atual do SEI-RN.

## Executar no Windows

Use `iniciar_app.bat`. O script inicia o Streamlit minimizado e abre o painel
e o SEI-RN no navegador padrão. Ele reutiliza um painel saudável ou seleciona
uma porta local disponível entre 8501 e 8510. A janela minimizada do servidor
permanece ativa em segundo plano.

Para executar pelo terminal:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

O SEI-RN requer login próprio. O painel não armazena nem substitui as
credenciais de acesso ao SEI.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
