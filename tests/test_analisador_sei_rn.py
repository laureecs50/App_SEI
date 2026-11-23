import sys
from pathlib import Path

import pytest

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
from robo_sei import GerenciadorSEI, _aba_corresponde_processo, _id_procedimento_url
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


def test_gemini_exige_autorizacao_explicita(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ia_local, "ollama_disponivel", lambda: False)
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


def test_aba_adicional_so_corresponde_a_referencia_do_processo():
    aba = {
        "numero": "00610054.000987/2026-13",
        "id_procedimento": "98765",
    }

    assert _aba_corresponde_processo(aba, numero="00610054.000987/2026-13")
    assert _aba_corresponde_processo(aba, id_procedimento="98765")
    assert not _aba_corresponde_processo(aba, numero="00610054.000988/2026-13")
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
    assert "exemplo.com" not in resposta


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
        texto_minuta=minuta_texto,
        dados_processo={"numero": "00610023.001234/2024-56"},
    )
    assert len(bytes_doc) > 1000
    assert bytes_doc[:2] == b"PK"  # Formato ZIP/DOCX válido


if __name__ == "__main__":
    test_extracao_orgao()
    test_regime_legal()
    test_extracao_ids_sei()
    test_orientador_acoes_acertadas()
    test_gerador_docx()
    print("Todos os novos testes de conformidade SEI-RN passaram com sucesso!")
