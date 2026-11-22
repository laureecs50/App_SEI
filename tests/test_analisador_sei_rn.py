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
