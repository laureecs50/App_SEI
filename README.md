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
