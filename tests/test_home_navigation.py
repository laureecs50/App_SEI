from pathlib import Path

import banco
import robo_sei
import analisador_sei
import orientador
from streamlit.testing.v1 import AppTest


def test_card_da_central_abre_area_correspondente(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    navegadores_abertos = []

    class RoboDesconectado:
        def __init__(self):
            self.conectado = False

        def esta_conectado(self):
            return self.conectado

        def abrir_navegador(self):
            navegadores_abertos.append(True)
            self.conectado = True
            return None

        def status_tarefa_background(self):
            return {
                "id": "",
                "tipo": "",
                "ativa": False,
                "status": "OCIOSO",
            }

        def tarefa_background_ativa(self):
            return False

    robo_teste = RoboDesconectado()
    monkeypatch.setattr(robo_sei, "get_robo", lambda: robo_teste)
    app_path = Path(__file__).resolve().parents[1] / "app.py"

    app = AppTest.from_file(str(app_path), default_timeout=20).run()

    assert not app.exception
    assert not navegadores_abertos
    assert not any(
        "Aguardando login e leitura automática do SEI" in item.value
        for item in app.get("markdown")
    )
    assert not any(
        "Conecte-se ao SEI uma única vez" in item.value
        or "Nenhum processo foi lido nesta sessão" in item.value
        for item in app.get("info")
    )
    assert app.sidebar.radio(key="menu_principal").value == "0. Central de comando"
    assert len(app.get("markdown")) > 0
    cards = [
        item.value
        for item in app.get("markdown")
        if 'class="flip-card"' in item.value
    ]
    assert "SEI-RN oficial" in cards[0]
    assert "ÁREA 01" in cards[0]
    sei_button = next(
        item for item in app.get("button") if item.key == "home_open_sei"
    )
    assert sei_button.label == "Usar sessão SEI"
    catalogo_button = next(
        item
        for item in app.get("button")
        if item.key == "home_open_processos_tipo"
    )
    assert catalogo_button.label == "Abrir processos agrupados"

    app.button(key="home_open_medicoes").click().run()

    assert not app.exception
    assert app.session_state["menu_principal"] == "3. Medições e pagamentos"
    assert any("Medições e pagamentos" in item.value for item in app.title)

    app.sidebar.radio(key="menu_principal").set_value("5. Robô e leitura SEI").run()

    assert not app.exception
    assert navegadores_abertos == [True]
    assert any("janela única do SEI está aberta" in item.value for item in app.get("success"))


def test_aba_robo_mostra_erro_se_chrome_nao_conectar(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")

    class RoboSemDriver:
        def __init__(self):
            self.tentativas = 0

        def esta_conectado(self):
            return False

        def abrir_navegador(self):
            self.tentativas += 1
            return None

    robo_teste = RoboSemDriver()
    monkeypatch.setattr(robo_sei, "get_robo", lambda: robo_teste)
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=45)
    app.run()
    app.sidebar.radio(key="menu_principal").set_value("5. Robô e leitura SEI").run()

    assert not app.exception
    assert robo_teste.tentativas == 1
    assert any(
        "WebDriver não confirmou uma sessão ativa" in item.value
        for item in app.get("error")
    )
    assert any(
        item.key == "tentar_abrir_chrome_sei"
        for item in app.get("button")
    )
    app.run()
    assert robo_teste.tentativas == 1


def test_numero_do_card_abre_a_analise_do_processo_clicado(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")

    class RoboDesconectado:
        def esta_conectado(self):
            return False

        def abrir_navegador(self):
            return None

        def status_tarefa_background(self):
            return {
                "id": "",
                "tipo": "",
                "ativa": False,
                "status": "OCIOSO",
            }

        def tarefa_background_ativa(self):
            return False

    monkeypatch.setattr(robo_sei, "get_robo", lambda: RoboDesconectado())
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    numero_1 = "00610054.000987/2026-13"
    numero_2 = "00610054.000988/2026-13"

    def criar_analise(numero, resumo):
        local = analisador_sei.extrair_dados_locais(
            f"Processo SEI {numero}. Processo administrativo de exemplo.",
            numero,
        )
        return {
            "numero": numero,
            "local": local,
            "ia": {"resumo": resumo, "tema": "Processo de exemplo"},
            "orientacao": orientador.diagnosticar_e_orientar(local),
        }

    analise_1 = criar_analise(numero_1, "Análise do processo um")
    analise_2 = criar_analise(numero_2, "Análise do processo dois")
    app = AppTest.from_file(str(app_path), default_timeout=20)
    app.session_state["processos_atribuidos_resultado"] = [analise_1, analise_2]
    app.run()

    chave_botao = "home_processo_00610054000988202613_1"
    assert not app.exception
    app.button(key=chave_botao).click().run()

    assert not app.exception
    assert app.session_state["processo_ativo"] == numero_2
    assert app.session_state["resultado_analise"]["ia"]["resumo"] == (
        "Análise do processo dois"
    )
    assert app.session_state["menu_principal"] == "1. Análise de processo"


def test_aba_atribuidos_inicia_leitura_completa_apos_login(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")

    class DriverSEI:
        current_url = (
            "https://sei.rn.gov.br/sei/controlador.php?"
            "acao=procedimento_controlar"
        )
        current_window_handle = "aba-sei"

    class RoboSEI:
        driver = DriverSEI()

        def __init__(self):
            self.inicios_leitura = []
            self.leitura_ativa = False

        def esta_conectado(self):
            return True

        def verificar_login_realizado(self):
            return True

        def status_tarefa_background(self):
            if self.leitura_ativa:
                return {
                    "id": "leitura-1",
                    "tipo": "ATRIBUIDOS",
                    "ativa": True,
                    "status": "EM_EXECUCAO",
                }
            return {"id": "", "tipo": "", "ativa": False, "status": "OCIOSO"}

        def iniciar_leitura_atribuidos_background(self, **kwargs):
            self.inicios_leitura.append(kwargs)
            self.leitura_ativa = True
            return {
                "id": "leitura-1",
                "tipo": "ATRIBUIDOS",
                "ativa": True,
                "status": "AGENDADA",
            }

        def tarefa_background_ativa(self):
            return self.leitura_ativa

    robo_teste = RoboSEI()
    monkeypatch.setattr(robo_sei, "get_robo", lambda: robo_teste)
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20)
    app.session_state["menu_principal"] = "2. Processos e histórico"
    app.session_state["sei_login_confirmado"] = True

    app.run()

    assert not app.exception
    assert len(robo_teste.inicios_leitura) == 1
    assert robo_teste.inicios_leitura[0]["limite"] is None
    assert any(
        "Leitura de todos os processos atribuídos em andamento"
        in item.value
        for item in app.get("info")
    )


def test_numero_do_historico_carrega_a_ultima_analise_salva(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    numero = "00610054.000777/2025-11"
    monkeypatch.setattr(
        banco,
        "buscar_processos",
        lambda **_kwargs: [{
            "numero": numero,
            "tema": "Aquisição de materiais",
            "orgao": "SESAP-RN",
            "regime_legal": "Não identificado",
            "tipo_processo": "COMPRA",
            "urgencia": "MÉDIA",
        }],
    )
    monkeypatch.setattr(
        banco,
        "obter_detalhe_processo",
        lambda _numero: {
            "processo": {
                "texto": "",
                "resumo": "Resumo anterior do processo",
                "tema": "Aquisição de materiais",
                "tipo_processo": "COMPRA",
                "urgencia": "MÉDIA",
            },
            "analise": {
                "resumo": "Última análise salva",
                "proximos_passos": "Conferir a documentação fiscal",
                "destino_sugerido": "Unidade a confirmar",
                "erros_encontrados": "Confirmar os anexos",
            },
            "tramitacoes": [],
        },
    )

    class RoboDesconectado:
        def esta_conectado(self):
            return False

        def abrir_navegador(self):
            return None

        def status_tarefa_background(self):
            return {
                "id": "",
                "tipo": "",
                "ativa": False,
                "status": "OCIOSO",
            }

        def tarefa_background_ativa(self):
            return False

    monkeypatch.setattr(robo_sei, "get_robo", lambda: RoboDesconectado())
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20)
    app.session_state["menu_principal"] = "2. Processos e histórico"
    app.run()
    assert not app.exception

    app.button(key=f"btn_abrir_{numero}").click().run()

    assert not app.exception
    assert app.session_state["processo_ativo"] == numero
    assert app.session_state["resultado_analise"]["ia"]["resumo"] == (
        "Última análise salva"
    )
    assert app.session_state["resultado_analise"]["ia"]["proximos_passos"] == (
        "Conferir a documentação fiscal"
    )


def test_catalogo_sei_por_tipo_usa_resultado_da_sessao_sem_banco_precarregado(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    numero = "00610054.000987/2026-13"
    resultado_lista = {
        "sucesso": True,
        "lista_origem": "Processos recebidos",
        "resultados": [
            {
                "numero_processo": numero,
                "id_procedimento": "proc-1",
                "sucesso": True,
                "resumo": "Compra de equipamentos para unidades de saúde.",
                "documentos_lidos": 1,
                "documentos_identificados": 1,
                "falhas_leitura": [],
                "escopo_leitura": {"sem_falhas_detectadas": True},
                "analise": {
                    "local": {
                        "tipo_processo": "COMPRA",
                        "documentos_sei": [
                            {
                                "nome": "Documento de Formalização da Demanda",
                            }
                        ],
                    },
                    "ia": {
                        "tema": "Aquisição de aparelhos de ar condicionado",
                        "resumo": "Compra de equipamentos para unidades de saúde.",
                    },
                },
            }
        ],
    }

    class RoboComListaSEI:
        class Driver:
            current_url = "about:blank"

        driver = Driver()

        def esta_conectado(self):
            return True

        def abrir_navegador(self):
            return None

        def status_tarefa_background(self):
            return {
                "id": "",
                "tipo": "LISTA",
                "ativa": False,
                "status": "CONCLUIDA",
                "resultado": resultado_lista,
            }

        def tarefa_background_ativa(self):
            return False

        def verificar_login_realizado(self):
            return False

        def iniciar_leitura_lista_background(self):
            raise AssertionError("A lista concluída não deve ser lida novamente.")

    monkeypatch.setattr(robo_sei, "get_robo", lambda: RoboComListaSEI())
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20)
    app.session_state["menu_principal"] = "8. SEI por tipo de processo"
    app.run()

    assert not app.exception
    assert any(
        item.label == "Abrir processo selecionado"
        for item in app.get("button")
    )
    assert any(
        item.label.startswith("COMPRA · Aquisição de aparelhos de ar condicionado")
        for item in app.get("expander")
    )
