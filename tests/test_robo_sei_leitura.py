import socket

from selenium.common.exceptions import TimeoutException

import robo_sei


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
