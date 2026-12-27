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
- Painéis e cards de processos exibem números clicáveis; ao selecionar um número,
  o painel abre a análise correspondente, preservando o resultado específico do
  processo quando disponível.
- Leitura de documentos do processo e dos processos vinculados na árvore,
  navegando sequencialmente na mesma aba do Chrome e retornando à página original.
- O login é feito uma vez na sessão única do Chrome controlada pelo app; a troca
  entre processos vinculados não abre novas abas nem solicita outro login.
- O Chrome controlado pelo robô reutiliza um perfil local em `dados/perfil_chrome_sei`
  e reabre a última página do SEI salva em `dados/ultima_pagina_sei.txt`. Esses
  dados permanecem somente neste computador; o próprio SEI pode exigir novo login
  quando sua sessão expirar ou a política institucional solicitar autenticação.
- Ao entrar em “Robô e leitura SEI”, o app abre ou reutiliza automaticamente a
  janela única do Chrome e a mantém aberta enquanto a sessão do app estiver ativa.
  Não é necessário iniciar a conexão manualmente; faça login apenas se o SEI
  solicitar autenticação.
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
- A área de modelos pode adaptar os documentos disponíveis ao processo atual
  com até três documentos históricos SEI-RN semelhantes já lidos. Os fatos e
  IDs do rascunho vêm apenas dos autos atuais; modelos sem precedente compatível
  não são apresentados como oficiais.
- Relatório descritivo de preços praticados consultado pela API oficial
  Compras.gov.br, por código CATMAT/CATSER/PDM e período, com filtro opcional
  de UF, registros consultados, estatísticas e origem identificável.
- Minutas de despacho exibem a unidade/setor sugerido para envio no SEI e
  relacionam IDs por título apenas quando localizados no processo atual.
  Destino sugerido precisa ser confirmado no cadastro, competência e fluxo
  vigente antes de tramitar.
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
  sequencial e pode demorar. A extração e a seleção local de exemplos históricos
  não acessam serviços externos por si só; o envio à Gemini/Groq depende da
  autorização descrita abaixo.
- O Selenium controla uma sessão própria do Chrome iniciada pelo aplicativo;
  não se conecta a outras janelas abertas manualmente. Processos sem vínculo
  confirmado na árvore não são lidos automaticamente. O robô não executa
  tramitação como parte da análise.
- A leitura dos processos vinculados ocorre na mesma aba autenticada. Documentos
  sem texto extraível ou que excedam o tempo de espera são registrados como
  falha, não como leitura concluída.
- Documentos reais de outros processos já lidos podem servir como exemplos
  históricos semelhantes, selecionados por tipo, categoria, regime e conteúdo.
  Seus textos nunca são evidência dos autos atuais nem devem fornecer fatos,
  prazos, valores, IDs ou conclusões para o processo em análise.
- PDFs de processos completos podem ser usados como referências locais. A pasta
  padrão é `N:\LAUREE\Todo_processo_SEI_Policlinica_canguaretama`; configure
  `SEI_EXEMPLOS_PDF_DIR` para usar outra pasta. Para reduzir custo e tempo, o
  app extrai somente as seis primeiras e as dez últimas páginas de cada PDF,
  remove duplicatas pelo número SEI e seleciona trechos relevantes.
- A consulta de preços usa a API de dados abertos do Compras.gov.br e envia
  somente o código do catálogo, período e UF escolhidos; não envia texto dos
  autos nem dados pessoais do processo. O relatório pode ser parcial quando a
  API indicar mais de cinco páginas de resultados. Estatísticas são descritivas
  e os registros exigem conferência de comparabilidade pela unidade competente.
- O resumo gerado por IA pode conter erros e precisa ser revisado por servidor.
  Gemini, Groq e Ollama usam o mesmo perfil especialista em Transferegov,
  SEI-RN, licitações e rotinas administrativas da SESAP-RN/COADI-SPI-GAEB.
  Com autorização para envio externo, o app pode enviar os autos e até três
  trechos de processos semelhantes, tenta Gemini, depois Groq e, se necessário,
  Ollama; sem autorização, usa somente Ollama. A autorização é controlada na
  barra lateral; não habilite para conteúdo restrito ou pessoal sem autorização
  institucional. Para caber no contexto dos modelos, a análise
  semântica envia até 15 mil caracteres, priorizando início e fim do texto; o
  painel informa quando trechos intermediários foram omitidos. O texto extraído
  integral permanece na base local, mas não significa que o modelo tenha processado
  cada caractere.
- A pesquisa jurídica online é controlada por autorização própria na barra
  lateral. Ela usa Gemini/Google Search, consulta o Diário Oficial
  do Estado do RN (DORN3) quando pertinente e envia apenas termos genéricos
  selecionados de uma lista permitida; não envia o texto do processo nem anexos.
  As fontes retornadas são filtradas para domínios oficiais, mas os fundamentos
  e a vigência ainda devem ser conferidos pelo servidor.
- Configure `GEMINI_API_KEY` e `GROQ_API_KEY` em `.streamlit/secrets.toml` ou
  `.env`; opcionalmente, configure `GROQ_MODEL`. Não inclua chaves no código,
  no banco ou em arquivos versionados.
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

O projeto também contém configuração de Dev Container, mas ela não monta
automaticamente a unidade Windows `N:` nem configura o Chrome do robô. Para usar
PDFs dentro de um container, monte ou copie os arquivos para um caminho acessível
no container e defina `SEI_EXEMPLOS_PDF_DIR` para esse caminho. A execução pelo
launcher Windows usa diretamente a unidade `N:` quando ela estiver disponível.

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
