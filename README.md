# Painel SEI-RN · COADI-SPI-GAEB

Aplicação de apoio à análise e à instrução de processos administrativos da
Subcoordenadoria de Patrimônio e Infraestrutura da COADI, na SESAP-RN.
Também permite consultar processos e referências de unidades de outros órgãos
que utilizam o SEI-RN.

## Recursos

- Central inicial com busca e cards interativos para abrir cada área, incluindo
  um card com o logo SEI-RN que abre o portal oficial em nova guia. O verso dos
  cards resume os recursos disponíveis. Tema escuro azul-petróleo com acentos
  ciano/violeta e contraste ajustado para leitura prolongada.
- Análise de texto colado, PDFs e processos consultados pelo robô Selenium.
- Leitura opcional de outras abas SEI abertas na janela controlada pelo robô;
  abas adicionais só são lidas quando o processo está vinculado na árvore do
  processo em análise.
- O robô abre itens da árvore no visualizador e pode ler abas SEI inativas sem
  exigir que cada documento esteja previamente aberto na tela.
- Pesquisa jurídica online opcional via Google Search, com consultas formadas
  por termos jurídicos genéricos e referências normativas, sem envio do texto
  dos autos, anexos, IDs, partes, contratos ou valores para a pesquisa.
- Área “Atribuídos a mim” com leitura sob demanda, resumos e sugestões de
  solução da IA, referências de contratos/medições/pagamentos e rascunhos de
  despachos e documentos por processo.
- Leitura em lote, sob comando, dos processos exibidos na lista atual do
  “Controle de Processos” (recebidos, gerados e visualizações selecionadas).
  O robô indexa os IDs, visita os processos sequencialmente no Chrome próprio,
  salva localmente o texto extraído sem truncamento e apresenta cobertura e
  falhas por processo. O estado, a data e a contagem da última leitura ficam
  registrados na base local para orientar novas conferências.
- Em cada processo analisado, apresenta fontes/IDs, justificativa da rota
  sugerida, setor de destino, destinatário externo/empresa e perfis funcionais
  de assinatura a confirmar antes do envio.
- Exibe, por etapa do fluxo, a lógica e um pedido de despacho sugerido. Também
  usa como referência processos de mesmo tipo e órgão que tramitaram pela
  COADI-SPI-GAEB, mesmo quando a unidade não foi a origem do processo. Casos
  concluídos servem como referência histórica mesmo quando o resultado não foi
  classificado; os casos com êxito confirmado são identificados separadamente.
  Processos em andamento aparecem como fluxos provisórios. Só identifica uma
  rota como recorrente quando pelo menos dois casos concluídos registram a mesma
  sequência.
- Gera uma minuta de encaminhamento para cada etapa, pronta para copiar e
  revisar, com número do processo, contratos, IDs e processos relacionados
  encontrados. Dados ausentes são explicitados; o robô não inventa responsável
  nominal nem trata a unidade sugerida como destinatário validado.
- Permite registrar e atualizar manualmente o fluxo e a situação de processos
  reais após conferência dos autos, incluindo número SEI, tipo, órgão, regime,
  objeto, documentos/IDs e unidade participante.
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
- Catálogo pesquisável dos tipos documentais transcritos das capturas do
  SEI-RN. Para tipos sem modelo pronto, o painel prepara somente uma estrutura
  genérica identificada como rascunho não oficial; tipos “Externo” e de teste
  recebem orientação específica e não geram minuta.
- Quando houver tipo documental nativo, use o modelo como apoio e crie/assine o
  documento no editor SEI; o arquivo exportado é rascunho, não substituto para
  um documento interno.
- Referência de unidades e tipos documentais; confirme siglas, competências,
  modelos nativos e destinatários na árvore e no cadastro vigente do SEI-RN.

## Limites importantes

- Classificações, checklists e destinos são sugestões. Não comprovam
  obrigatoriedade documental, regularidade, recebimento, pagamento ou aptidão
  para tramitação.
- Um fluxo histórico é referência administrativa da unidade, não precedente
  jurídico vinculante nem confirmação automática de competência. Casos só são
  comparados   quando tramitaram pela COADI-SPI-GAEB, o tipo e o órgão correspondem, o objeto
  tem similaridade textual e os regimes informados não são incompatíveis. Uma
  rota só é chamada de recorrente com pelo menos dois casos concluídos iguais;
  confirme cada destino e pedido nos autos, nas normas vigentes e no cadastro
  do SEI-RN. O banco de dados é local.
- O robô tenta ler os documentos e processos relacionados acessíveis à sessão
  autenticada. Permissões, estrutura da página, documentos digitalizados e
  falhas de navegação podem limitar a cobertura; confira o relatório e a árvore
  do processo.
- A leitura em lote cobre somente os links presentes na lista atualmente
  carregada no Chrome controlado pelo robô. Ela não percorre páginas não
  carregadas nem abre automaticamente todas as opções do menu lateral; outras
  áreas devem ser consultadas quando pertinentes ao processo. A leitura é
  sequencial, pode demorar e não envia documentos ao Gemini.
- O Selenium controla uma janela própria do Chrome iniciada pelo aplicativo;
  não se conecta a outras janelas do Chrome abertas manualmente. A leitura de
  abas adicionais é opcional, começa desativada e fica restrita a abas do SEI-RN
  cujo processo esteja vinculado na árvore. O robô não lê abas sem vínculo nem
  executa tramitação como parte da análise.
- O robô tenta ler abas inativas/minimizadas pela sessão autenticada. O navegador
  pode pausar carregamentos em janelas minimizadas; documentos sem texto extraível
  ou que excedam o tempo de espera são registrados como falha, não como leitura
  concluída.
- O resumo gerado por IA pode conter erros e precisa ser revisado por servidor.
  Ollama é priorizado localmente. Ollama e Gemini usam o mesmo perfil de análise
  especializado no SEI-RN. O envio ao Gemini fica desabilitado por padrão e requer
  autorização explícita na barra lateral; não autorize para conteúdo restrito ou
  pessoal sem autorização institucional. Para caber no contexto dos modelos, a
  análise semântica envia até 15 mil caracteres, priorizando início e fim do texto;
  o painel informa quando trechos intermediários foram omitidos. O texto extraído
  integral permanece na base local, mas não significa que o modelo tenha processado
  cada caractere.
- A pesquisa jurídica online também fica desabilitada por padrão e requer
  autorização própria. Ela usa Gemini/Google Search e envia apenas termos
  genéricos selecionados de uma lista permitida; não envia o texto do processo
  nem os anexos. As fontes retornadas são filtradas para domínios oficiais,
  mas os fundamentos e a vigência ainda devem ser conferidos pelo servidor.
- A lista de unidades é referência fornecida para triagem, não uma validação
  automática do cadastro atual do SEI-RN.

## Executar no Windows

Para iniciar com duplo clique, use `iniciar_app.bat`. O script cria o ambiente
virtual local se necessário, verifica as dependências do app e instala as que
faltam na primeira execução. É necessário ter Python 3 instalado e internet
para baixar dependências. Depois, inicia o painel e abre o SEI-RN no navegador
padrão; um painel saudável é reutilizado ou uma porta local entre 8501 e 8510
é selecionada.

### Usar a pasta em outro computador

Copie a pasta do projeto completa, mas não copie a `.venv`: ela é específica do
computador e será criada pelo launcher. No computador de destino, instale
Python 3, conecte-se à internet na primeira execução e abra `iniciar_app.bat`.
O login do SEI é feito separadamente no portal oficial.

Para criar um ZIP copiável sem ambiente virtual, banco de dados, documentos
locais ou segredos, execute `.\empacotar_portatil.ps1`. O arquivo será criado em
`dist/`; na primeira execução no outro PC, o launcher baixará as dependências.

Não distribua `.streamlit/secrets.toml`, arquivos `.env`, o banco em `dados/`
ou documentos locais. Esses arquivos podem conter credenciais ou dados de
processos; transfira dados necessários separadamente e com proteção adequada.

### Executar diretamente pelo Streamlit

Também é possível iniciar sem o duplo clique. No terminal do VS Code/PowerShell,
na pasta do projeto:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

Ou sem ativar o ambiente:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

O SEI-RN requer login próprio. O painel não armazena nem substitui as
credenciais de acesso ao SEI.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
