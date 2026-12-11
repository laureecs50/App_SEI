import socket

from selenium.common.exceptions import TimeoutException, WebDriverException

import robo_sei


def test_sessao_invalida_desconecta_driver_com_erro_webdriver():
    class Driver:
        @property
        def current_url(self):
            raise WebDriverException("connection refused")

    robo = robo_sei.GerenciadorSEI()
    robo.driver = Driver()

    assert not robo.esta_conectado()
    assert robo.driver is None
    assert robo.status == "DESCONECTADO"


def test_endereco_debugger_reutiliza_porta_persistida(tmp_path, monkeypatch):
    profile = tmp_path / "profile"
    profile.mkdir()
    arquivo_porta = tmp_path / "sei_chrome_debugger_port.txt"
    with socket.socket() as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen()
        porta = servidor.getsockname()[1]
        arquivo_porta.write_text(str(porta), encoding="utf-8")
        monkeypatch.setattr(robo_sei, "PASTA_PERFIL_SEI", profile)
        monkeypatch.setattr(
            robo_sei,
            "ARQUIVO_PORTA_DEBUGGER_SEI",
            arquivo_porta,
        )

        assert robo_sei._endereco_debugger_chrome() == f"127.0.0.1:{porta}"


def test_indexa_link_de_processo_com_id_no_onclick(tmp_path, monkeypatch):
    numero = "00610023.001234/2026-56"
    id_procedimento = "987654321"

    class Linha:
        text = f"{numero} Processo de exemplo"

    class Link:
        text = "Abrir processo"

        def get_attribute(self, nome):
            if nome == "href":
                return "javascript:void(0);"
            if nome == "onclick":
                return f"infraAbrirJanela('id_procedimento={id_procedimento}')"
            return ""

        def find_elements(self, *_args):
            return [Linha()]

    class Corpo:
        text = "Processos Recebidos Processos Gerados Atribuídos a mim"

    class Driver:
        current_url = robo_sei.URL_SEI_CONTROLE_PROCESSOS
        title = "Controle de Processos"

        def find_element(self, *_args):
            return Corpo()

        def find_elements(self, *_args):
            return [Link()]

    indices_salvos = []
    monkeypatch.setattr(
        robo_sei,
        "salvar_indice_processo_sei",
        lambda **registro: indices_salvos.append(registro),
    )
    robo = robo_sei.GerenciadorSEI()
    robo.driver = Driver()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)

    resultado = robo.indexar_processos_lista_atual()

    assert resultado["sucesso"]
    assert resultado["processos"] == [{
        "id_procedimento": id_procedimento,
        "numero_processo": numero,
        "url": (
            f"{robo_sei.URL_SEI}controlador.php?acao=procedimento_trabalhar"
            f"&id_procedimento={id_procedimento}"
        ),
    }]
    assert indices_salvos[0]["numero_processo"] == numero


def test_varrer_atribuidos_usa_indice_de_links_incluindo_onclick(monkeypatch):
    numero = "00610023.001234/2026-56"
    url_processo = (
        f"{robo_sei.URL_SEI}controlador.php?acao=procedimento_trabalhar"
        "&id_procedimento=987654321"
    )
    navegacoes = []

    class Driver:
        current_url = robo_sei.URL_SEI_CONTROLE_PROCESSOS

        def get(self, url):
            navegacoes.append(url)
            self.current_url = url

    class LinkAtribuidos:
        pass

    class Espera:
        def __init__(self, *_args, **_kwargs):
            pass

        def until(self, _condicao):
            return LinkAtribuidos()

    robo = robo_sei.GerenciadorSEI()
    robo.driver = Driver()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(robo, "verificar_login_realizado", lambda: True)
    monkeypatch.setattr(robo, "_sair_iframes", lambda: None)
    monkeypatch.setattr(robo, "_fechar_overlays", lambda: None)
    monkeypatch.setattr(robo, "_clicar_seguro", lambda *_args: True)
    monkeypatch.setattr(robo_sei, "WebDriverWait", Espera)
    monkeypatch.setattr(robo_sei.time, "sleep", lambda _segundos: None)
    monkeypatch.setattr(
        robo,
        "indexar_processos_lista_atual",
        lambda: {
            "sucesso": True,
            "processos": [{
                "id_procedimento": "987654321",
                "numero_processo": numero,
                "url": url_processo,
            }],
            "erros": [],
        },
    )
    monkeypatch.setattr(
        robo,
        "capturar_processo_tela_atual",
        lambda **_kwargs: {
            "sucesso": True,
            "analise": {"numero": numero},
            "escopo_leitura": {"documentos_lidos": 1},
            "mensagem": "Leitura concluída",
        },
    )

    resultado = robo.varrer_processos_atribuidos()

    assert resultado["sucesso"]
    assert [processo["numero"] for processo in resultado["processos"]] == [numero]
    assert navegacoes == [robo_sei.URL_SEI + "controlador.php?acao=procedimento_controlar",
                         url_processo, robo_sei.URL_SEI_CONTROLE_PROCESSOS]


def test_varrer_atribuidos_nao_navega_sem_login_confirmado(monkeypatch):
    class Driver:
        current_url = robo_sei.URL_SEI_CONTROLE_PROCESSOS

        def get(self, _url):
            raise AssertionError("não deve navegar antes da autenticação")

    robo = robo_sei.GerenciadorSEI()
    robo.driver = Driver()
    monkeypatch.setattr(robo, "esta_conectado", lambda: True)
    monkeypatch.setattr(robo, "verificar_login_realizado", lambda: False)

    resultado = robo.varrer_processos_atribuidos()

    assert not resultado["sucesso"]
    assert resultado["processos"] == []
    assert "Autentique-se no SEI" in resultado["mensagem"]


def test_leitura_tenta_novamente_documento_apos_timeout_temporario(monkeypatch):
    class ElementoDocumento:
        text = "Documento de Formalização da Demanda"
        cliques = 0

        def get_attribute(self, nome):
            return {"id": "id_documento_12345"}.get(nome, "")

        def click(self):
            self.cliques += 1

    class AlternadorFrame:
        def default_content(self):
            return None

        def frame(self, _nome):
            return None

    class DriverFalso:
        switch_to = AlternadorFrame()

        def __init__(self):
            self.elemento = ElementoDocumento()

        def find_elements(self, *_args):
            return [self.elemento]

    class EsperaImediata:
        chamadas = 0

        def __init__(self, driver, *_args, **_kwargs):
            self.driver = driver

        def until(self, condicao):
            self.__class__.chamadas += 1
            resultado = condicao(self.driver)
            if not resultado:
                raise TimeoutException("visualizador ainda carregando")
            return resultado

    monkeypatch.setattr(robo_sei, "WebDriverWait", EsperaImediata)
    monkeypatch.setattr(robo_sei.time, "sleep", lambda _segundos: None)
    robo = object.__new__(robo_sei.GerenciadorSEI)
    robo.driver = DriverFalso()
    textos = iter(("", "Texto carregado após a primeira tentativa"))
    robo._extrair_texto_visualizador = lambda: next(textos)

    texto, documentos, falhas = robo._ler_todos_documentos_arvore(
        {
            "documentos": [
                {
                    "id_documento": "12345",
                    "nome": "Documento de Formalização da Demanda",
                    "assinatura": "id_documento_12345",
                }
            ]
        }
    )

    assert "Texto carregado após a primeira tentativa" in texto
    assert documentos[0]["texto"] == "Texto carregado após a primeira tentativa"
    assert falhas == []
    assert robo.driver.elemento.cliques == 2
    assert EsperaImediata.chamadas == 2
