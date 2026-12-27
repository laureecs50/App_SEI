import sys
import io
from pathlib import Path

import pytest
from selenium.common.exceptions import TimeoutException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import utils
import modelos_sei
import orientador
import preenchedor_docx
import analisador_sei
import ia_local
import banco
import robo_sei
from robo_sei import (
    GerenciadorSEI,
    _id_procedimento_url,
    _selecionar_documentos_modelo,
)
from processos_relacionados import consolidar_dados_com_relacionados


def test_extracao_orgao():
    texto_sead = "Secretaria de Estado da Administração - SEAD/RN. Coordenadoria de Patrimônio e Contratos (COPCON)."
    assert utils.identificar_orgao(texto_sead) == "SEAD-RN"

    texto_sesap = "Secretaria de Estado da Saúde Pública - SESAP/RN. Fundo Estadual de Saúde (FES). Hospital Walfredo Gurgel."
    assert utils.identificar_orgao(texto_sesap) == "SESAP-RN"


def test_regime_legal():
    texto_14133 = "Processo instruído com base na Lei 14.133/2021, art. 75, inciso II (dispensa de licitação)."
    info_14133 = utils.identificar_regime_legal(texto_14133)
    assert "14.133" in info_14133["regime"]

    texto_8666 = "Contrato administrativo legado celebrado sob a vigência da Lei 8.666/1993 e suas alterações."
    info_8666 = utils.identificar_regime_legal(texto_8666)
    assert "8.666" in info_8666["regime"]

    ambiguo = utils.identificar_regime_legal(
        "O processo cita a Lei 14.133/2021 e a Lei 8.666/1993."
    )
    assert "confirmar" in ambiguo["regime"].lower()
    assert not ambiguo["artigos_chave"]


def test_checklist_nao_presume_obrigatoriedade_ou_regime():
    itens = utils.gerar_checklist("PAGAMENTO")
    assert itens
    assert all(item["obrigatorio"] is False for item in itens)
    assert all(item["condicional"] is True for item in itens)
    assert not any("14.133" in item["item"] for item in itens)


def test_classifica_aquisicao_de_material_hospitalar():
    texto = "Aquisição de material hospitalar para abastecimento das unidades da SESAP."
    assert utils.identificar_tipo_processo(texto) == "MATERIAL_HOSPITALAR"


def test_classifica_objeto_modalidade_e_fase_sem_inferir_conflitos():
    texto = (
        "Aquisição de aparelhos de ar condicionado por pregão eletrônico. "
        "Edital publicado e sessão pública."
    )
    assert utils.identificar_categoria_objeto(texto) == "COMPRA"
    assert utils.identificar_modalidade_licitacao(texto) == "PREGÃO ELETRÔNICO"
    assert utils.identificar_fase_licitacao(texto) == "EM ANDAMENTO"
    assert utils.identificar_modalidade_licitacao(
        "Pregão eletrônico ou concorrência, conforme decisão futura."
    ) == "MÚLTIPLAS MENÇÕES — CONFIRMAR"
    assert utils.identificar_fase_licitacao(
        "Aquisição de aparelhos de ar condicionado."
    ) == "NÃO IDENTIFICADA"


def test_analisador_prioriza_evidencia_atual_e_persiste_classificacao(monkeypatch):
    chamadas_salvar = {}
    texto = (
        "Aquisição de aparelhos de ar condicionado por pregão eletrônico. "
        "Edital publicado. "
    ) * 4
    monkeypatch.setattr(
        analisador_sei,
        "resumir_processo",
        lambda *_args, **_kwargs: {
            "resumo": "Resumo",
            "tema": "Aparelhos de ar condicionado",
            "categoria_objeto": "SERVIÇO",
            "objeto_licitacao": "Aparelhos de ar condicionado",
            "modalidade_licitacao": "DISPENSA DE LICITAÇÃO",
            "fase_licitacao": "PLANEJAMENTO",
            "urgencia": "MÉDIA",
        },
    )
    monkeypatch.setattr(
        "processos_relacionados.consolidar_dados_com_relacionados",
        lambda dados, *_args, **_kwargs: dados,
    )
    monkeypatch.setattr(
        analisador_sei,
        "diagnosticar_e_orientar",
        lambda _dados: {
            "diagnostico": "Diagnóstico",
            "acao_recomendada": {"descricao": "Conferir", "modelo_id": ""},
            "unidade_destino": "Unidade",
            "tipo_documento_sei": "Despacho",
            "minuta_padrao": "Minuta",
        },
    )
    monkeypatch.setattr(
        analisador_sei,
        "salvar_processo_completo",
        lambda **kwargs: chamadas_salvar.update(kwargs),
    )
    monkeypatch.setattr(analisador_sei, "salvar_analise", lambda **_kwargs: None)
    monkeypatch.setattr(analisador_sei, "salvar_tramitacao", lambda **_kwargs: None)

    resultado = analisador_sei.analisar(
        "00610023.001234/2024-56",
        texto,
    )

    assert resultado["ia"]["categoria_objeto"] == "COMPRA"
    assert resultado["ia"]["modalidade_licitacao"] == "PREGÃO ELETRÔNICO"
    assert resultado["ia"]["fase_licitacao"] == "EM ANDAMENTO"
    assert chamadas_salvar["categoria_objeto"] == "COMPRA"
    assert chamadas_salvar["modalidade_licitacao"] == "PREGÃO ELETRÔNICO"
    assert chamadas_salvar["fase_licitacao"] == "EM ANDAMENTO"


def test_modelo_nao_associa_id_sem_titulo_de_documento():
    minuta_sem_fonte = modelos_sei.gerar_minuta_customizada(
        "despacho_atesto_medicao",
        {
            "numero": "00610023.001234/2024-56",
            "ids_documentos": ["1234567"],
            "documentos_sei": [
                {"id_documento": "1234567", "nome": "Nota de Empenho"}
            ],
        },
    )["texto_minuta"]
    assert "SEI nº 1234567" not in minuta_sem_fonte.split("nota fiscal: SEI nº ")[-1].split(";")[0]
    assert "[ID SEI DA NOTA FISCAL — CONFERIR]" in minuta_sem_fonte

    minuta_com_fonte = modelos_sei.gerar_minuta_customizada(
        "despacho_atesto_medicao",
        {
            "numero": "00610023.001234/2024-56",
            "documentos_sei": [
                {"id_documento": "7654321", "nome": "Nota Fiscal eletrônica"}
            ],
        },
    )["texto_minuta"]
    assert "nota fiscal: SEI nº 7654321" in minuta_com_fonte

    minuta_relacionada = modelos_sei.gerar_minuta_customizada(
        "despacho_atesto_medicao",
        {
            "numero": "00610023.001234/2024-56",
            "documentos_sei": [
                {
                    "id_documento": "8888888",
                    "nome": "Nota Fiscal eletrônica",
                    "processo": "00610023.001235/2024-56",
                }
            ],
        },
    )["texto_minuta"]
    assert "[ID SEI DA NOTA FISCAL — CONFERIR]" in minuta_relacionada
    assert (
        "Nota Fiscal eletrônica — Doc. SEI nº 8888888 — "
        "Processo SEI nº 00610023.001235/2024-56"
    ) in minuta_relacionada


def test_minuta_de_etapa_indica_unidade_para_envio_no_sei():
    minuta = orientador._minuta_encaminhamento_etapa(
        {
            "numero": "00610023.001234/2024-56",
            "tema": "Aquisição de equipamentos",
            "documentos_sei": [
                {
                    "id_documento": "1234567",
                    "nome": "Documento de Formalização da Demanda",
                    "processo": "00610023.001234/2024-56",
                }
            ],
        },
        {
            "destino": "SESAP-RN / unidade técnica a confirmar",
            "pedido": "Analisar a demanda e indicar providências.",
            "referencia": "Fluxo histórico a conferir no SEI.",
        },
    )

    assert (
        "Unidade/setor de destino sugerido no SEI (confirmar competência): "
        "SESAP-RN / unidade técnica a confirmar"
    ) in minuta
    assert "À unidade destinatária — SESAP-RN / unidade técnica a confirmar" in minuta
    assert "Doc. SEI nº 1234567" in minuta


def test_abrir_navegador_abre_controle_de_processos_uma_vez(
    monkeypatch,
    tmp_path,
):
    chamadas_url = []
    criacoes_driver = []

    class Opcoes:
        def add_argument(self, _argumento):
            pass

        def add_experimental_option(self, _nome, _valor):
            pass

    class Driver:
        current_url = ""

        def get(self, url):
            chamadas_url.append(url)
            self.current_url = url

    class GerenciadorDriver:
        def install(self):
            return "chromedriver"

    class Servico:
        def __init__(self, _caminho):
            pass

    def criar_driver(**_kwargs):
        driver = Driver()
        criacoes_driver.append(driver)
        return driver

    monkeypatch.setattr(robo_sei, "inicializar", lambda: None)
    monkeypatch.setattr(robo_sei.webdriver, "ChromeOptions", Opcoes)
    monkeypatch.setattr(robo_sei.webdriver, "Chrome", criar_driver)
    monkeypatch.setattr(robo_sei, "ChromeDriverManager", GerenciadorDriver)
    monkeypatch.setattr(robo_sei, "Service", Servico)
    monkeypatch.setattr(
        robo_sei,
        "ARQUIVO_ULTIMA_PAGINA_SEI",
        tmp_path / "ultima_pagina_sei.txt",
    )

    robo = GerenciadorSEI()
    primeiro = robo.abrir_navegador()
    segundo = robo.abrir_navegador()

    assert primeiro is segundo
    assert chamadas_url == [robo_sei.URL_SEI_CONTROLE_PROCESSOS]
    assert len(criacoes_driver) == 1


def test_timeout_de_leitura_preserva_a_sessao_do_navegador():
    class Driver:
        current_url = robo_sei.URL_SEI_CONTROLE_PROCESSOS

    robo = GerenciadorSEI()
    driver = Driver()
    robo.driver = driver

    def falhar_com_timeout():
        raise TimeoutException("carregamento temporário")

    with pytest.raises(TimeoutException):
        robo._executar_tarefa_background(
            "tarefa-timeout",
            falhar_com_timeout,
            (),
            {},
        )

    assert robo.driver is driver
    assert robo.esta_conectado()


def test_minuta_informa_precedentes_historicos_sem_copiar_dados(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar setor A",
            "resultado": "CONCLUIDO_COM_EXITO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
        }],
    )

    resultado = orientador.diagnosticar_e_orientar({
        "numero": "00610023.001999/2025-11",
        "orgao": "SEAD-RN",
        "regime_legal": {"regime": "Lei 14.133/2021"},
        "tipo_processo": "MEDICAO",
        "tema": "Reforma hospitalar setor B",
        "contratos": [],
        "empenhos": [],
        "notas_fiscais": [],
        "medicoes": [],
        "valores": [],
        "ids_documentos": [],
    })

    assert "REFERÊNCIAS HISTÓRICAS PARA ADEQUAÇÃO" in resultado["minuta_padrao"]
    assert "00610023.001234/2024-56" in resultado["minuta_padrao"]
    assert "Não copiar fatos, valores, IDs, nomes, responsáveis ou conclusões" in (
        resultado["minuta_padrao"]
    )


def test_gemini_exige_autorizacao_explicita(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ia_local, "ollama_disponivel", lambda: False)
    monkeypatch.setattr(ia_local, "get_gemini_key", lambda: "chave-teste")
    monkeypatch.setattr(ia_local, "get_groq_key", lambda: None)
    monkeypatch.setattr(
        ia_local,
        "chamar_gemini",
        lambda *args, **kwargs: chamadas.append((args, kwargs)) or "ok",
    )

    with pytest.raises(RuntimeError, match="IA externa desabilitada"):
        ia_local._chamar("texto do processo")
    assert not chamadas

    assert ia_local._chamar("consulta", permitir_ia_externa=True) == "ok"
    assert len(chamadas) == 1


def test_ollama_e_gemini_recebem_o_mesmo_perfil_sei(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ia_local, "ollama_disponivel", lambda: True)
    monkeypatch.setattr(
        ia_local,
        "chamar_ollama",
        lambda prompt, system, temperatura: chamadas.append(
            ("ollama", prompt, system, temperatura)
        ) or "resposta local",
    )
    assert ia_local._chamar("analisar processo") == "resposta local"
    assert chamadas[-1][2] == ia_local.SYSTEM_ANALISTA_SEI

    monkeypatch.setattr(ia_local, "ollama_disponivel", lambda: False)
    monkeypatch.setattr(ia_local, "get_gemini_key", lambda: "chave-teste")
    monkeypatch.setattr(ia_local, "get_groq_key", lambda: None)
    monkeypatch.setattr(
        ia_local,
        "chamar_gemini",
        lambda prompt, system, temperatura: chamadas.append(
            ("gemini", prompt, system, temperatura)
        ) or "resposta externa",
    )
    assert ia_local._chamar(
        "analisar processo", permitir_ia_externa=True
    ) == "resposta externa"
    assert chamadas[-1][2] == ia_local.SYSTEM_ANALISTA_SEI
    assert "Transferegov" in ia_local.SYSTEM_ANALISTA_SEI
    assert "COADI-SPI-GAEB" in ia_local.SYSTEM_ANALISTA_SEI
    assert "SESAP-RN" in ia_local.SYSTEM_ANALISTA_SEI


def test_fallback_ia_tenta_gemini_groq_e_ollama_em_ordem(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ia_local, "get_gemini_key", lambda: "gemini-teste")
    monkeypatch.setattr(ia_local, "get_groq_key", lambda: "groq-teste")
    monkeypatch.setattr(ia_local, "ollama_disponivel", lambda: True)

    def falhar_gemini(*args, **kwargs):
        chamadas.append("Gemini")
        raise RuntimeError("indisponível")

    def falhar_groq(*args, **kwargs):
        chamadas.append("Groq")
        raise RuntimeError("indisponível")

    def responder_ollama(*args, **kwargs):
        chamadas.append("Ollama")
        return "resposta local"

    monkeypatch.setattr(ia_local, "chamar_gemini", falhar_gemini)
    monkeypatch.setattr(ia_local, "chamar_groq", falhar_groq)
    monkeypatch.setattr(ia_local, "chamar_ollama", responder_ollama)

    resultado = ia_local._chamar("analisar", permitir_ia_externa=True)

    assert resultado == "resposta local"
    assert chamadas == ["Gemini", "Groq", "Ollama"]


def test_chamada_groq_usa_endpoint_e_formato_compatíveis(monkeypatch):
    chamadas = []

    class Resposta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "Resposta Groq"}}]}

    monkeypatch.setattr(ia_local, "get_groq_key", lambda: "chave-teste")
    monkeypatch.setattr(
        ia_local.requests,
        "post",
        lambda *args, **kwargs: chamadas.append((args, kwargs)) or Resposta(),
    )

    resultado = ia_local.chamar_groq(
        "pergunta",
        system="perfil SEI",
        temperatura=0.1,
    )

    assert resultado == "Resposta Groq"
    assert chamadas[0][0][0] == ia_local.GROQ_API_URL
    assert chamadas[0][1]["headers"]["Authorization"] == "Bearer chave-teste"
    assert chamadas[0][1]["json"]["model"] == ia_local.GROQ_MODEL
    assert chamadas[0][1]["json"]["messages"][0] == {
        "role": "system",
        "content": "perfil SEI",
    }


def test_resumo_ia_recebe_cobertura_e_limites_do_contexto(monkeypatch):
    prompts = []
    monkeypatch.setattr(
        ia_local,
        "_chamar",
        lambda prompt, **_kwargs: prompts.append(prompt) or '{"resumo":"Resumo teste"}',
    )
    texto = "INÍCIO " + ("conteúdo intermediário " * 900) + " FIM DO PROCESSO"
    escopo = {
        "sem_falhas_detectadas": False,
        "processos_identificados": ["00610023.001234/2024-56"],
        "processos_lidos": ["00610023.001234/2024-56"],
        "documentos_identificados": 8,
        "documentos_lidos": 6,
        "falhas_leitura": ["Documento digitalizado sem texto extraível"],
    }

    resultado = ia_local.resumir_processo(texto, escopo_leitura=escopo)

    assert "se houver falhas" in prompts[0].lower()
    assert "Documento digitalizado sem texto extraível" in prompts[0]
    assert "TRECHOS INTERMEDIÁRIOS OMITIDOS" in prompts[0]
    assert "INÍCIO" in prompts[0]
    assert "FIM DO PROCESSO" in prompts[0]
    assert resultado["contexto_modelo"]["trechos_intermediarios_omitidos"] is True
    assert resultado["contexto_modelo"]["caracteres_enviados"] <= 15000
    assert resultado["cobertura_leitura"]["documentos_identificados"] == 8
    assert resultado["cobertura_leitura"]["documentos_com_texto_extraido"] == 6


def test_documentos_historicos_entram_no_contexto_quando_autorizado(monkeypatch):
    prompts = []
    monkeypatch.setattr(
        ia_local,
        "_chamar",
        lambda prompt, **_kwargs: prompts.append(prompt) or '{"resumo":"Resumo teste"}',
    )
    documentos_modelo = [{
        "processo": "00610054.000111/2025-01",
        "nome": "Despacho de encaminhamento",
        "data_coleta": "2026-12-01",
        "texto": "Texto do documento histórico de referência",
        "categoria_objeto": "COMPRA",
        "objeto_licitacao": "Aparelhos de ar condicionado",
        "modalidade_licitacao": "PREGÃO ELETRÔNICO",
        "fase_licitacao": "REALIZADA / CONCLUÍDA",
    }]

    resultado_local = ia_local.resumir_processo(
        "Texto do processo atual. " * 20,
        documentos_modelo=documentos_modelo,
    )
    resultado_externo = ia_local.resumir_processo(
        "Texto do processo atual. " * 20,
        permitir_ia_externa=True,
        documentos_modelo=documentos_modelo,
    )

    assert "Texto do documento histórico de referência" in prompts[0]
    assert "Aparelhos de ar condicionado" in prompts[0]
    assert "não copie fatos, modalidade, fase, valores, prazos, IDs ou conclusões" in prompts[0]
    assert "Texto do documento histórico de referência" in prompts[1]
    assert resultado_local["contexto_modelo"]["documentos_historicos_de_referencia"] == 1
    assert resultado_externo["contexto_modelo"]["documentos_historicos_de_referencia"] == 1
    assert resultado_externo["contexto_modelo"]["referencias_historicas_enviadas_externamente"]


def test_pesquisa_juridica_envia_somente_termos_genericos():
    consulta = ia_local._consulta_juridica_publica(
        "No processo SEI 00610054.000987/2026-13, contrato Empresa Confidencial, "
        "CNPJ 12.345.678/0001-90, qual prazo de defesa prévia na Lei 14.133/2021, art. 157?"
    )

    assert "lei 14.133/2021" in consulta
    assert "art. 157" in consulta
    assert "defesa prévia" in consulta
    assert "00610054" not in consulta
    assert "Confidencial" not in consulta
    assert "12.345.678" not in consulta


def test_fontes_pesquisadas_devem_ser_de_dominio_oficial():
    assert ia_local._url_fonte_oficial("https://www.planalto.gov.br/lei.htm")
    assert ia_local._url_fonte_oficial("https://www.rn.gov.br/legislacao")
    assert not ia_local._url_fonte_oficial("https://exemplo.com/lei")
    assert not ia_local._url_fonte_oficial("https://gov.br.exemplo.com/lei")


def test_extrai_id_procedimento_da_url():
    assert _id_procedimento_url(
        "https://sei.rn.gov.br/sei/controlador.php?acao=procedimento&id_procedimento=98765"
    ) == "98765"


def test_robo_le_processos_mesmo_com_a_aba_em_segundo_plano(monkeypatch):
    class AbaEmSegundoPlano:
        current_url = "https://sei.rn.gov.br/sei/controlador.php?acao=procedimento&id_procedimento=123"
        current_window_handle = "aba-processo"
        window_handles = ["aba-processo"]

    robo = GerenciadorSEI()
    robo.driver = AbaEmSegundoPlano()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(robo, "_sair_iframes", lambda: None)
    monkeypatch.setattr(robo, "_fechar_overlays", lambda: None)
    monkeypatch.setattr(robo, "_identificar_numero_tela", lambda: "00610054.000987/2026-13")
    monkeypatch.setattr(robo, "_extrair_id_procedimento", lambda: "123")
    monkeypatch.setattr(
        robo,
        "_extrair_arvore_documentos",
        lambda: {
            "documentos": [],
            "texto_resumo": "Árvore do processo",
            "processos_relacionados": [],
            "erro": "",
        },
    )
    monkeypatch.setattr(robo, "_extrair_texto_visualizador", lambda: "Texto do processo. " * 30)
    monkeypatch.setattr(robo, "_ler_todos_documentos_arvore", lambda _arvore: ("", [], []))
    monkeypatch.setattr(robo_sei, "analisar", lambda **kwargs: {})

    resultado = robo.capturar_processo_tela_atual()

    assert resultado["sucesso"] is True
    assert resultado["processo"] == "00610054.000987/2026-13"


def test_le_processo_relacionado_na_mesma_aba_e_retorna_ao_original(monkeypatch):
    url_raiz = (
        "https://sei.rn.gov.br/sei/controlador.php?"
        "acao=procedimento_trabalhar&id_procedimento=123"
    )
    url_relacionado = (
        "https://sei.rn.gov.br/sei/controlador.php?"
        "acao=procedimento_trabalhar&id_procedimento=456"
    )

    class Driver:
        current_url = url_raiz
        window_handles = ["aba-unica"]

        def __init__(self):
            self.urls_visitadas = []

        def get(self, url):
            self.urls_visitadas.append(url)
            self.current_url = url

    class EsperaImediata:
        def __init__(self, _driver, _timeout):
            pass

        def until(self, _condicao):
            return True

    driver = Driver()
    robo = GerenciadorSEI()
    robo.driver = driver
    documentos_salvos = []
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(robo, "_sair_iframes", lambda: None)
    monkeypatch.setattr(robo, "_fechar_overlays", lambda: None)
    monkeypatch.setattr(
        robo,
        "_identificar_numero_tela",
        lambda: (
            "00610054.000987/2026-13"
            if _id_procedimento_url(driver.current_url) == "123"
            else "00610054.000988/2026-13"
        ),
    )
    monkeypatch.setattr(robo, "_extrair_id_procedimento", lambda: "123")

    def extrair_arvore():
        if _id_procedimento_url(driver.current_url) == "123":
            return {
                "documentos": [{"id_documento": "11111", "nome": "Despacho"}],
                "texto_resumo": "Árvore do processo principal",
                "processos_relacionados": [{
                    "numero": "00610054.000988/2026-13",
                    "id_procedimento": "456",
                }],
                "erro": "",
            }
        return {
            "documentos": [{"id_documento": "22222", "nome": "Despacho"}],
            "texto_resumo": "Árvore do processo relacionado",
            "processos_relacionados": [],
            "erro": "",
        }

    monkeypatch.setattr(robo, "_extrair_arvore_documentos", extrair_arvore)
    monkeypatch.setattr(robo, "_extrair_texto_visualizador", lambda: "Texto. " * 60)
    monkeypatch.setattr(
        robo,
        "_ler_todos_documentos_arvore",
        lambda arvore: (
            "Documento lido. " * 30,
            [{
                "id_documento": arvore["documentos"][0]["id_documento"],
                "nome": arvore["documentos"][0]["nome"],
                "texto": "Conteúdo de referência. " * 20,
            }],
            [],
        ),
    )
    monkeypatch.setattr(
        robo_sei,
        "WebDriverWait",
        EsperaImediata,
    )
    monkeypatch.setattr(
        robo_sei,
        "salvar_documento_sei_cache",
        lambda **kwargs: documentos_salvos.append(kwargs),
    )
    monkeypatch.setattr(robo_sei, "obter_documentos_sei_cache", lambda **_kwargs: [])
    monkeypatch.setattr(robo_sei, "analisar", lambda **kwargs: {})

    resultado = robo.capturar_processo_tela_atual()

    assert resultado["sucesso"] is True
    assert resultado["escopo_leitura"]["processos_lidos"] == [
        "00610054.000987/2026-13",
        "00610054.000988/2026-13",
    ]
    assert driver.urls_visitadas == [url_relacionado, url_raiz]
    assert driver.window_handles == ["aba-unica"]
    assert {doc["id_procedimento"] for doc in documentos_salvos} == {"123", "456"}


def test_modelos_historicos_sao_limitados_a_tipos_semelhantes_e_outros_processos(
    monkeypatch,
):
    monkeypatch.setattr(robo_sei, "_obter_referencias_pdf", lambda: [])
    monkeypatch.setattr(
        robo_sei,
        "obter_documentos_sei_cache",
        lambda **_kwargs: [
            {
                "numero_processo": "00610054.000999/2025-01",
                "nome_documento": "Despacho de encaminhamento",
                "texto": "Modelo recente",
                "data_coleta": "2026-12-01",
            },
            {
                "numero_processo": "00610054.000987/2026-13",
                "nome_documento": "Despacho de encaminhamento",
                "texto": "Processo atual não pode ser modelo",
            },
            {
                "numero_processo": "00610054.000998/2025-01",
                "nome_documento": "Nota fiscal",
                "texto": "Tipo documental diferente",
            },
        ],
    )
    monkeypatch.setattr(
        robo_sei,
        "obter_processo",
        lambda numero: {
            "categoria_objeto": "COMPRA",
            "objeto_licitacao": "Aparelhos de ar condicionado",
            "modalidade_licitacao": "PREGÃO ELETRÔNICO",
            "fase_licitacao": "REALIZADA / CONCLUÍDA",
        },
    )

    modelos = _selecionar_documentos_modelo(
        [{"nome": "Despacho de encaminhamento"}],
        ["00610054.000987/2026-13"],
    )

    assert [modelo["texto"] for modelo in modelos] == ["Modelo recente"]
    assert modelos[0]["categoria_objeto"] == "COMPRA"
    assert modelos[0]["modalidade_licitacao"] == "PREGÃO ELETRÔNICO"


def test_referencia_pdf_prioriza_paginas_relevantes_e_deduplica_processo(monkeypatch):
    numero_modelo = "02210140.000351/2025-04"
    monkeypatch.setattr(robo_sei, "obter_documentos_sei_cache", lambda **_kwargs: [])
    monkeypatch.setattr(
        robo_sei,
        "_obter_referencias_pdf",
        lambda: [
            {
                "numero_processo": numero_modelo,
                "nome_documento": "Processo completo (PDF de referência)",
                "texto": (
                    "Relatório administrativo sem informações sobre medições."
                    "\n\nBoletim de medição da obra vinculada ao Transferegov."
                ),
                "_caminho_pdf_referencia": "referencia.pdf",
                "_paginas_pdf_referencia": (
                    {
                        "pagina": 1,
                        "texto": "Relatório administrativo de rotina.",
                    },
                    {
                        "pagina": 8,
                        "texto": (
                            "Boletim de medição da obra vinculada ao Transferegov "
                            "e à execução do convênio."
                        ),
                    },
                ),
                "_metadados_pdf_referencia": {
                    "categoria_objeto": "OBRA",
                    "tipo_processo": "CONVÊNIO",
                },
            },
            {
                "numero_processo": numero_modelo,
                "nome_documento": "Cópia duplicada",
                "texto": "Boletim de medição da obra vinculada ao Transferegov.",
                "_metadados_pdf_referencia": {
                    "categoria_objeto": "OBRA",
                    "tipo_processo": "CONVÊNIO",
                },
            },
        ],
    )
    monkeypatch.setattr(robo_sei, "obter_processo", lambda _numero: {})

    modelos = _selecionar_documentos_modelo(
        [{
            "nome": "Boletim de medição",
            "texto": "Medição de obra vinculada ao Transferegov e execução do convênio.",
        }],
        [],
        contexto_atual={
            "categoria_objeto": "OBRA",
            "tipo_processo": "CONVÊNIO",
        },
    )

    assert len(modelos) == 1
    assert modelos[0]["processo"] == numero_modelo
    assert "[Página 8]" in modelos[0]["texto"]
    assert "Boletim de medição" in modelos[0]["texto"]


def test_ultima_pagina_sei_e_persistida_sem_aceitar_outros_sites(tmp_path, monkeypatch):
    arquivo = tmp_path / "ultima_pagina_sei.txt"
    monkeypatch.setattr(robo_sei, "ARQUIVO_ULTIMA_PAGINA_SEI", arquivo)
    pagina = (
        "https://sei.rn.gov.br/sei/controlador.php?"
        "acao=procedimento_controlar&infra_unidade_atual=110001319"
    )

    robo_sei._salvar_ultima_pagina_sei(pagina)

    assert robo_sei._ultima_pagina_sei() == pagina
    robo_sei._salvar_ultima_pagina_sei("https://example.com/")
    assert robo_sei._ultima_pagina_sei() == pagina


def test_indexa_somente_processos_sei_da_lista_atual(monkeypatch):
    class Linha:
        def __init__(self, texto):
            self.text = texto

    class Link:
        def __init__(self, href="", onclick="", texto="", numero=""):
            self.href = href
            self.onclick = onclick
            self.text = texto
            self.linha = Linha(numero)

        def get_attribute(self, nome):
            return {"href": self.href, "onclick": self.onclick}.get(nome, "")

        def find_elements(self, _by, _seletor):
            return [self.linha] if self.linha.text else []

    class Pagina:
        current_url = (
            "https://sei.rn.gov.br/sei/controlador.php?"
            "acao=procedimento_controlar&infra_unidade_atual=123"
        )
        title = "SEI - Controle de Processos"

        def find_element(self, _by, seletor):
            assert seletor == "body"
            return type("Corpo", (), {
                "text": "Processos recebidos Processos gerados Atribuídos a mim"
            })()

        def find_elements(self, _by, seletor):
            assert seletor == "a"
            return [
                Link(
                    href=(
                        "https://sei.rn.gov.br/sei/controlador.php?"
                        "acao=procedimento_trabalhar&id_procedimento=123"
                    ),
                    numero="00610023.001234/2024-56",
                ),
                Link(
                    onclick="abrir('id_procedimento=456')",
                    numero="00610023.001235/2024-56",
                ),
                Link(
                    href="https://outro.example/processo?id_procedimento=789",
                    numero="00610023.001236/2024-56",
                ),
            ]

    gravados = []
    robo = GerenciadorSEI()
    robo.driver = Pagina()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(
        robo_sei,
        "salvar_indice_processo_sei",
        lambda **kwargs: gravados.append(kwargs),
    )

    resultado = robo.indexar_processos_lista_atual()

    assert resultado["sucesso"] is True
    assert [item["id_procedimento"] for item in resultado["processos"]] == [
        "123",
        "456",
    ]
    assert resultado["processos"][0]["numero_processo"] == "00610023.001234/2024-56"
    assert len(gravados) == 2


def test_indexa_lista_recupera_link_que_ficou_stale(monkeypatch):
    class Linha:
        text = "00610023.001234/2026-56"

    class LinkEstavel:
        text = "Processo SEI"

        def get_attribute(self, nome):
            return {
                "href": (
                    "https://sei.rn.gov.br/sei/controlador.php?"
                    "acao=procedimento_trabalhar&id_procedimento=123"
                ),
                "onclick": "",
            }.get(nome, "")

        def find_elements(self, *_args):
            return [Linha()]

    class LinkDesatualizado:
        def get_attribute(self, _nome):
            raise robo_sei.WebDriverException("stale element")

    class Pagina:
        current_url = (
            "https://sei.rn.gov.br/sei/controlador.php?"
            "acao=procedimento_controlar"
        )
        title = "SEI - Controle de Processos"

        def __init__(self):
            self.consultas_links = 0
            self.consultas_corpo = 0

        def find_element(self, *_args):
            self.consultas_corpo += 1
            if self.consultas_corpo == 1:
                class CorpoDesatualizado:
                    @property
                    def text(self):
                        raise robo_sei.WebDriverException("stale body")

                return CorpoDesatualizado()
            return type(
                "Corpo",
                (),
                {"text": "Processos recebidos Processos gerados"},
            )()

        def find_elements(self, _by, seletor):
            assert seletor == "a"
            self.consultas_links += 1
            if self.consultas_links == 1:
                return [LinkDesatualizado()]
            return [LinkEstavel()]

    gravados = []
    robo = GerenciadorSEI()
    robo.driver = Pagina()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(robo_sei.time, "sleep", lambda _segundos: None)
    monkeypatch.setattr(
        robo_sei,
        "salvar_indice_processo_sei",
        lambda **kwargs: gravados.append(kwargs),
    )

    resultado = robo.indexar_processos_lista_atual()

    assert resultado["sucesso"] is True
    assert resultado["erros"] == []
    assert resultado["processos"][0]["id_procedimento"] == "123"
    assert resultado["processos"][0]["numero_processo"] == "00610023.001234/2026-56"
    assert len(gravados) == 1
    assert robo.driver.consultas_corpo == 2


@pytest.mark.parametrize(
    ("cobertura_completa", "sucesso_esperado"),
    [(True, True), (False, False)],
)
def test_leitura_em_lote_reporta_cobertura_parcial(
    monkeypatch, cobertura_completa, sucesso_esperado
):
    class Driver:
        current_url = (
            "https://sei.rn.gov.br/sei/controlador.php?acao=procedimento_controlar"
        )

        def get(self, url):
            self.current_url = url

    class EsperaImediata:
        def __init__(self, _driver, _timeout):
            pass

        def until(self, _condicao):
            return True

    driver = Driver()
    robo = GerenciadorSEI()
    robo.driver = driver
    monkeypatch.setattr(
        robo,
        "indexar_processos_lista_atual",
        lambda: {
            "sucesso": True,
            "processos": [{
                "id_procedimento": "123",
                "numero_processo": "00610023.001234/2024-56",
                "url": "https://sei.rn.gov.br/sei/controlador.php?id_procedimento=123",
            }],
            "quantidade": 1,
            "lista_origem": "Controle de Processos",
        },
    )
    monkeypatch.setattr(
        robo_sei,
        "atualizar_leitura_processo_sei",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        robo,
        "capturar_processo_tela_atual",
        lambda **_kwargs: {
            "sucesso": True,
            "mensagem": "Leitura realizada",
            "processo": "00610023.001234/2024-56",
            "analise": {
                "ia": {"resumo": "Processo em fase de conferência."},
                "orientacao": {
                    "acao_recomendada": {"descricao": "Conferir a documentação."},
                    "unidade_destino": "COADI-SPI-GAEB",
                },
            },
            "escopo_leitura": {
                "sem_falhas_detectadas": cobertura_completa,
                "documentos_identificados": 3,
                "documentos_lidos": 2,
                "falhas_leitura": (
                    [] if cobertura_completa else ["Documento sem texto extraível"]
                ),
            },
        },
    )
    monkeypatch.setattr(robo_sei, "WebDriverWait", EsperaImediata)
    monkeypatch.setattr(robo_sei.EC, "presence_of_element_located", lambda *_args: True)

    resultado = robo.ler_processos_lista_atual()

    assert resultado["sucesso"] is sucesso_esperado
    assert resultado["resultados"][0]["sucesso"] is sucesso_esperado
    assert resultado["resultados"][0]["proxima_acao"] == "Conferir a documentação."
    assert resultado["resultados"][0]["destino_sugerido"] == "COADI-SPI-GAEB"
    assert driver.current_url.endswith("acao=procedimento_controlar")
    if not sucesso_esperado:
        assert resultado["falhas_leitura"]


def test_gemini_pesquisa_adiciona_somente_citacoes_oficiais(monkeypatch):
    chamadas = []

    class Resposta:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "candidates": [{
                    "content": {"parts": [{"text": "A regra consta na norma consultada."}]},
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"title": "Planalto", "uri": "https://www.planalto.gov.br/lei"}},
                            {
                                "web": {
                                    "title": "Diário Oficial do RN",
                                    "uri": "https://diariooficial.rn.gov.br/dei/dorn3/",
                                }
                            },
                            {"web": {"title": "Não oficial", "uri": "https://exemplo.com/lei"}},
                        ]
                    },
                }]
            }

    monkeypatch.setattr(ia_local, "get_gemini_key", lambda: "chave-teste")
    monkeypatch.setattr(
        ia_local.requests,
        "post",
        lambda *args, **kwargs: chamadas.append(kwargs) or Resposta(),
    )

    resposta = ia_local.chamar_gemini(
        "Consulta jurídica genérica",
        pesquisar_fontes_oficiais=True,
    )

    assert chamadas[0]["json"]["tools"] == [{"google_search": {}}]
    assert "planalto.gov.br" in resposta
    assert "diariooficial.rn.gov.br" in resposta
    assert "exemplo.com" not in resposta


def test_consulta_juridica_busca_diario_oficial_sem_enviar_dados_do_processo():
    consulta = ia_local._consulta_juridica_publica(
        "Verifique a publicação da SESAP no Diário Oficial do RN para o processo "
        "00610012.000123/2026-45."
    )

    assert "site:diariooficial.rn.gov.br" in consulta
    assert "site:webdisk.diariooficial.rn.gov.br" in consulta
    assert "00610012.000123/2026-45" not in consulta


def test_mencao_textual_nao_consolida_processo_relacionado(monkeypatch):
    numero_relacionado = "00610023.001235/2024-56"
    monkeypatch.setattr(
        banco,
        "obter_processo",
        lambda numero: {"texto": "Contrato nº 123/2024"} if numero == numero_relacionado else None,
    )
    dados = {
        "numero": "00610023.001234/2024-56",
        "contratos": [],
        "empenhos": [],
        "notas_fiscais": [],
        "valores": [],
        "ids_documentos": [],
    }

    resultado = consolidar_dados_com_relacionados(
        dados,
        f"Este documento menciona o processo {numero_relacionado}.",
    )
    assert resultado["processos_relacionados"] == []
    assert resultado["contratos"] == []

    confirmado = consolidar_dados_com_relacionados(
        dados,
        "",
        processos_relacionados=[numero_relacionado],
    )
    assert confirmado["processos_relacionados"] == [numero_relacionado]
    assert confirmado["contratos"] == ["123/2024"]


def test_extracao_ids_sei():
    texto_ids = "Conforme Nota Fiscal (Doc. SEI nº 1984521), Boletim de Medição sob o SEI nº 1984522 e id_documento=1984523."
    ids = utils.extrair_ids_documento(texto_ids)
    assert "1984521" in ids
    assert "1984522" in ids
    assert "1984523" in ids


def test_orientador_acoes_acertadas():
    dados = {
        "numero": "00610023.001234/2024-56",
        "orgao": "SEAD-RN",
        "regime_legal": {"regime": "Lei 14.133/2021"},
        "tipo_processo": "MEDICAO",
        "empenhos": ["2024NE000123"],
        "notas_fiscais": ["4521"],
        "medicoes": ["2ª Medição"],
        "contratos": ["015/2023"],
        "valores": ["R$ 50.000,00"],
        "ids_documentos": ["1234567", "1234568"],
    }
    resultado = orientador.diagnosticar_e_orientar(dados)

    assert len(resultado["opcoes_acoes"]) >= 2
    assert resultado["acao_recomendada"]["recomendada"] is True
    assert "confirmar" in resultado["unidade_destino"].lower()
    assert "Despacho" in resultado["tipo_documento_sei"]
    assert len(resultado["minuta_padrao"]) > 100


def test_fluxo_historico_exige_dois_casos_de_sucesso_com_mesma_rota(monkeypatch):
    casos = [
        {
            "numero_processo": f"00610023.00123{numero}/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar setor A",
            "resultado": "CONCLUIDO_COM_EXITO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
            "documentos_utilizados": "Boletim de medição; nota fiscal",
            "data_conclusao": f"2025-0{numero}-01",
        }
        for numero in ("1", "2")
    ]
    monkeypatch.setattr(orientador, "listar_casos_sucesso", lambda: casos)

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar setor B",
    )

    assert fluxo["decisao_historico"] == "fluxo recorrente da unidade"
    assert len(fluxo["precedentes"]) == 2
    assert [etapa["destino"] for etapa in fluxo["etapas"]] == [
        "Fiscalização técnica", "SPI", "COFIN"
    ]
    assert all("IDs SEI" in etapa["pedido"] for etapa in fluxo["etapas"])


def test_fluxo_historico_usa_caso_real_unico_como_referencia_nao_recorrente(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar",
            "resultado": "CONCLUIDO_COM_EXITO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
        }],
    )

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["decisao_historico"] == "referência de caso real da unidade"
    assert len(fluxo["precedentes"]) == 1
    assert fluxo["etapas"][0]["destino"] == "Fiscalização técnica"
    assert "não um padrão recorrente" in fluxo["fonte"]


def test_caso_concluido_pode_ser_referencia_sem_classificar_resultado(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar",
            "resultado": "CONCLUIDO_REFERENCIA",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
        }],
    )

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["decisao_historico"] == "referência de caso real da unidade"
    assert fluxo["etapas"][0]["destino"] == "Fiscalização técnica"
    assert "resultado não classificado" in fluxo["fonte"]


def test_historico_legado_com_prova_de_tramitacao_na_unidade_e_considerado(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar",
            "resultado": "CONCLUIDO_REFERENCIA",
            "fluxo_tramitacao": "Fiscalização -> COADI-SPI-GAEB -> COFIN",
        }],
    )

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["decisao_historico"] == "referência de caso real da unidade"
    assert len(fluxo["precedentes"]) == 1


def test_fluxo_historico_sem_precedentes_usa_referencia_cadastrada(monkeypatch):
    monkeypatch.setattr(orientador, "listar_casos_sucesso", lambda: [])

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["decisao_historico"] == "referência do aplicativo"
    assert fluxo["precedentes"] == []
    assert fluxo["etapas"]
    assert "Nenhum caso concluído semelhante" in fluxo["fonte"]


def test_fluxo_historico_exclui_regime_incompativel(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 8.666/1993",
            "objeto": "Reforma hospitalar",
            "resultado": "CONCLUIDO_COM_EXITO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
        }],
    )

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["precedentes"] == []
    assert fluxo["decisao_historico"] == "referência do aplicativo"


def test_fluxos_em_andamento_da_unidade_sao_provisorios_e_nao_definem_a_rota(
    monkeypatch,
):
    casos = [
        {
            "numero_processo": f"00610023.00123{numero}/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "COADI-SPI-GAEB",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar setor A",
            "resultado": "EM_ANDAMENTO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
            "documentos_utilizados": "Boletim de medição",
        }
        for numero in ("1", "2")
    ]
    monkeypatch.setattr(orientador, "listar_casos_sucesso", lambda: casos)

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar setor B",
    )

    assert fluxo["decisao_historico"] == "referência do aplicativo"
    assert fluxo["precedentes"] == []
    assert len(fluxo["fluxos_provisorios"]) == 2
    assert all(
        "Em andamento" in caso["situacao"]
        for caso in fluxo["fluxos_provisorios"]
    )
    assert fluxo["etapas"][0]["destino"] != "Fiscalização técnica"


def test_fluxo_historico_ignora_casos_que_nao_passaram_pela_unidade(monkeypatch):
    monkeypatch.setattr(
        orientador,
        "listar_casos_sucesso",
        lambda: [{
            "numero_processo": "00610023.001234/2024-56",
            "tipo_processo": "MEDICAO",
            "orgao": "SEAD-RN",
            "unidade_participante": "OUTRA-UNIDADE",
            "regime_legal": "Lei 14.133/2021",
            "objeto": "Reforma hospitalar",
            "resultado": "CONCLUIDO_COM_EXITO",
            "fluxo_tramitacao": "Fiscalização técnica -> SPI -> COFIN",
        }],
    )

    fluxo = orientador.montar_fluxo_com_precedentes(
        "MEDICAO",
        "SEAD-RN",
        "Lei 14.133/2021",
        "Reforma hospitalar",
    )

    assert fluxo["precedentes"] == []
    assert fluxo["fluxos_provisorios"] == []


def test_minuta_por_etapa_inclui_referencias_sem_inventar_destinatario(monkeypatch):
    monkeypatch.setattr(orientador, "listar_casos_sucesso", lambda: [])
    dados = {
        "numero": "00610023.001234/2024-56",
        "orgao": "SEAD-RN",
        "regime_legal": {"regime": "Lei 14.133/2021"},
        "tipo_processo": "MEDICAO",
        "tema": "Reforma da unidade hospitalar",
        "contratos": ["015/2023"],
        "ids_documentos": ["1234567"],
        "documentos_sei": [
            {"id_documento": "1234567", "nome": "Boletim de medição"}
        ],
        "processos_relacionados": ["00610023.001235/2024-56"],
    }

    orientacao = orientador.diagnosticar_e_orientar(dados)
    minuta = orientacao["fluxo_historico"]["etapas"][0]["minuta"]

    assert "00610023.001234/2024-56" in minuta
    assert "015/2023" in minuta
    assert "Boletim de medição — Doc. SEI nº 1234567" in minuta
    assert "00610023.001235/2024-56" in minuta
    assert "Responsável nominal: não identificado automaticamente" in minuta
    assert orientacao["fluxo_historico"]["etapas"][0]["responsavel_nominal"]


def test_gerador_docx():
    minuta_texto = "ESTADO DO RIO GRANDE DO NORTE\nSEAD/RN\nDESPACHO DE ENCAMINHAMENTO\nProcesso regular."
    bytes_doc = preenchedor_docx.gerar_docx_minuta(
        titulo="DESPACHO DE TESTE",
        texto_minuta=minuta_texto + "\n[PREENCHER DADO ATUAL]",
        dados_processo={"numero": "00610023.001234/2024-56"},
        destacar_campos_pendentes=True,
    )
    assert len(bytes_doc) > 1000
    assert bytes_doc[:2] == b"PK"  # Formato ZIP/DOCX válido
    from docx import Document

    documento = Document(io.BytesIO(bytes_doc))
    runs = [run for paragrafo in documento.paragraphs for run in paragrafo.runs]
    marcador_vermelho = next(run for run in runs if run.text == "[PREENCHER DADO ATUAL]")
    assert str(marcador_vermelho.font.color.rgb) == "C62828"


def test_gerar_rascunho_substitui_identificadores_dos_precedentes(monkeypatch):
    prompt_recebido = {}

    def chamar_ollama(prompt, **kwargs):
        prompt_recebido["texto"] = prompt
        return (
            "Processo 00610079.000129/2026-82, documento 39531038, "
            "e parecer 45687240. [PREENCHER DADO ATUAL]"
        )

    monkeypatch.setattr(ia_local, "_chamar", chamar_ollama)
    rascunho = ia_local.gerar_rascunho_modelo_sei(
        tipo_documento="Termo de Referência",
        texto_processo="Objeto atual em fase de planejamento.",
        dados_processo={"numero": "00610023.001234/2026-56"},
        documentos_referencia=[
            {
                "numero_processo": "00610079.000129/2026-82",
                "id_documento": "39531038",
                "nome_documento": "DFD",
                "texto": "Referência histórica.",
            },
            {
                "numero_processo": "00610079.000129/2026-82",
                "id_documento": "45687240",
                "nome_documento": "Parecer técnico",
                "texto": "Parecer histórico.",
            },
        ],
    )

    assert "00610079.000129/2026-82" not in rascunho
    assert "39531038" not in rascunho
    assert "45687240" not in rascunho
    assert "[NÚMERO DO PROCESSO ATUAL]" in rascunho
    assert rascunho.count("[ID SEI DO DOCUMENTO ATUAL]") == 2
    assert "[PREENCHER DADO ATUAL]" in rascunho
    assert "Lei 14.133/2021" in prompt_recebido["texto"]
    assert "autos atuais" in prompt_recebido["texto"].lower()


def test_gerar_rascunho_contextualiza_ids_atuais_e_destino(monkeypatch):
    prompt_recebido = {}

    def chamar_ollama(prompt, **kwargs):
        prompt_recebido["texto"] = prompt
        return "Despacho para revisão."

    monkeypatch.setattr(ia_local, "_chamar", chamar_ollama)
    ia_local.gerar_rascunho_modelo_sei(
        tipo_documento="Despacho de encaminhamento",
        texto_processo="Demanda atual documentada nos autos.",
        dados_processo={
            "numero": "00610023.001234/2026-56",
            "unidade_destino": "SESAP-RN / unidade técnica a confirmar",
            "documentos_sei": [
                {
                    "id_documento": "1111111",
                    "nome": "DFD atual",
                    "processo": "00610023.001234/2026-56",
                },
                {
                    "id_documento": "2222222",
                    "nome": "Documento relacionado",
                    "processo": "00610023.001235/2026-56",
                },
            ],
        },
        documentos_referencia=[
            {"numero_processo": "00610023.000001/2025-01", "texto": "Exemplo histórico."}
        ],
    )

    assert '"id_documento": "1111111"' in prompt_recebido["texto"]
    assert '"id_documento": "2222222"' not in prompt_recebido["texto"]
    assert "SESAP-RN / unidade técnica a confirmar" in prompt_recebido["texto"]


if __name__ == "__main__":
    test_extracao_orgao()
    test_regime_legal()
    test_extracao_ids_sei()
    test_orientador_acoes_acertadas()
    test_gerador_docx()
    print("Todos os novos testes de conformidade SEI-RN passaram com sucesso!")
