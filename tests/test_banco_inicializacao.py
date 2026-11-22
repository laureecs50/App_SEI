import sqlite3

import banco


def test_inicializacao_cria_esquema_completo_em_banco_novo(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")

    banco.inicializar()

    conn = sqlite3.connect(banco.DB_PATH)
    tabelas = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    conn.close()

    esperadas = {
        "processos",
        "analises",
        "tramitacoes",
        "obras",
        "medicoes",
        "contratos",
        "empenhos",
        "pagamentos",
        "processos_relacionados",
        "contatos",
        "workflow",
        "modelos",
        "configuracoes",
        "fiscais_contrato",
        "pedidos_itens",
        "pedidos_unidades",
        "casos_sucesso",
    }

    assert esperadas.issubset(tabelas)


def test_filtro_de_medicoes_combina_processo_e_contrato(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    banco.salvar_medicao_completa(
        numero_processo="00610023.001234/2024-56",
        contrato="CT-10",
        numero_medicao=1,
        documentos_sei='[{"id_documento":"1234567","nome":"Boletim de Medição"}]',
    )
    banco.salvar_medicao_completa(
        numero_processo="00610023.001235/2024-56",
        contrato="CT-20",
        numero_medicao=2,
    )

    registros = banco.listar_medicoes_e_pagamentos(
        filtro_contrato="CT-10",
        filtro_processo="1234",
    )
    assert len(registros) == 1
    assert registros[0]["numero_processo"] == "00610023.001234/2024-56"
    assert registros[0]["data_medicao"] == ""
    assert "1234567" in registros[0]["documentos_sei"]


def test_ficha_financeira_consulta_dados_sem_misturar_processos(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    processo = "00610023.001234/2024-56"
    banco.salvar_contrato(
        processo,
        "CT-10",
        empresa="Empresa A",
        cnpj="12.345.678/0001-90",
        fiscal="Fiscal cadastrado",
        vigencia="01/01/2025 a 31/12/2025",
    )
    banco.salvar_contrato(
        "00610023.001235/2024-56",
        "CT-10",
        empresa="Empresa B",
        cnpj="98.765.432/0001-10",
    )
    banco.salvar_contato(
        processo,
        "Contato A",
        "a@example.test",
        "1111",
        "12.345.678/0001-90",
    )
    banco.salvar_contato(
        "00610023.001235/2024-56",
        "Contato B",
        "b@example.test",
        "2222",
        "98.765.432/0001-10",
    )
    banco.salvar_fiscal(processo, "CT-10", "Fiscal A", matricula="A1")
    banco.salvar_fiscal("00610023.001235/2024-56", "CT-10", "Fiscal B", matricula="B1")
    banco.salvar_pagamento(
        processo,
        contrato="CT-10",
        numero_medicao="1",
        empenho="2025NE10",
        nota_fiscal="NF-10",
        ordem_bancaria="OB-10",
        valor="R$ 100,00",
        data_pagamento="10/02/2025",
        status="PAGO",
    )
    banco.salvar_pagamento(
        "00610023.001235/2024-56",
        contrato="CT-10",
        numero_medicao="2",
        empenho="2025NE10",
        nota_fiscal="NF-10",
        ordem_bancaria="OB-20",
        valor="R$ 200,00",
        data_pagamento="11/02/2025",
        status="PAGO",
    )

    contrato = banco.listar_contratos(processo, "CT-10")
    contatos = banco.listar_contatos(processo, cnpj="12345678000190")
    fiscais = banco.listar_fiscais(contrato="CT-10", numero_processo=processo)
    pagamentos = banco.listar_pagamentos(
        processo,
        contrato="CT-10",
        numero_medicao="1",
        empenho="2025NE10",
        nota_fiscal="NF-10",
        ordem_bancaria="OB-10",
    )

    assert [item["empresa"] for item in contrato] == ["Empresa A"]
    assert [item["nome"] for item in contatos] == ["Contato A"]
    assert [item["nome"] for item in fiscais] == ["Fiscal A"]
    assert len(pagamentos) == 1
    assert pagamentos[0]["data_pagamento"] == "10/02/2025"


def test_pagamentos_sao_separados_por_contrato_e_medicao(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    processo = "00610023.001234/2024-56"
    banco.salvar_pagamento(
        processo,
        contrato="CT-10",
        numero_medicao="1",
        nota_fiscal="NF-10",
        data_pagamento="10/02/2025",
        status="PAGO",
    )
    banco.salvar_pagamento(
        processo,
        contrato="CT-20",
        numero_medicao="1",
        nota_fiscal="NF-10",
        data_pagamento="11/02/2025",
        status="PAGO",
    )
    banco.salvar_pagamento(
        processo,
        contrato="CT-10",
        numero_medicao="1",
        nota_fiscal="NF-10",
        data_pagamento="01/02/2025",
        status="LIQUIDADO",
    )

    pagamentos = banco.listar_pagamentos(
        processo,
        contrato="CT-10",
        numero_medicao="1",
        nota_fiscal="NF-10",
    )

    assert len(pagamentos) == 2
    assert pagamentos[0]["contrato"] == "CT-10"
    assert [item["data_pagamento"] for item in pagamentos] == [
        "10/02/2025",
        "01/02/2025",
    ]


def test_medicoes_numeradas_iguais_em_contratos_distintos_sao_registros_separados(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    processo = "00610023.001234/2024-56"

    banco.salvar_medicao_completa(
        processo, contrato="CT-10", numero_medicao=1, valor_medicao="R$ 100,00"
    )
    banco.salvar_medicao_completa(
        processo, contrato="CT-20", numero_medicao=1, valor_medicao="R$ 200,00"
    )
    banco.salvar_medicao_completa(
        processo, contrato="CT-10", numero_medicao=1, valor_medicao="R$ 150,00"
    )

    registros = banco.listar_medicoes_e_pagamentos(filtro_processo=processo)
    assert len(registros) == 2
    assert {
        registro["contrato"]: registro["valor_medicao"] for registro in registros
    } == {
        "CT-10": "R$ 150,00",
        "CT-20": "R$ 200,00",
    }


def test_inicializacao_migra_identificadores_dos_pagamentos_existentes(
    tmp_path, monkeypatch
):
    database = tmp_path / "coadi.db"
    monkeypatch.setattr(banco, "DB_PATH", database)
    conn = sqlite3.connect(database)
    conn.execute(
        """CREATE TABLE pagamentos (
            id INTEGER PRIMARY KEY,
            numero_processo TEXT,
            empenho TEXT,
            nota_fiscal TEXT,
            ordem_bancaria TEXT,
            valor TEXT,
            data_pagamento TEXT,
            status TEXT
        )"""
    )
    conn.commit()
    conn.close()

    banco.inicializar()

    conn = sqlite3.connect(database)
    colunas = {row[1] for row in conn.execute("PRAGMA table_info(pagamentos)")}
    conn.close()
    assert {"contrato", "numero_medicao"}.issubset(colunas)
