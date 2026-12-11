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
        "processos_sei_indexados",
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
    conn = sqlite3.connect(banco.DB_PATH)
    colunas_casos = {
        row[1] for row in conn.execute("PRAGMA table_info(casos_sucesso)")
    }
    colunas_processos = {
        row[1] for row in conn.execute("PRAGMA table_info(processos)")
    }
    colunas_indice_sei = {
        row[1] for row in conn.execute("PRAGMA table_info(processos_sei_indexados)")
    }
    conn.close()
    assert "unidade_participante" in colunas_casos
    assert {
        "categoria_objeto",
        "objeto_licitacao",
        "modalidade_licitacao",
        "fase_licitacao",
    }.issubset(colunas_processos)
    assert {
        "status_leitura",
        "data_leitura",
        "documentos_identificados",
        "documentos_lidos",
        "erro_leitura",
    }.issubset(colunas_indice_sei)


def test_salvar_processo_completo_preserva_texto_acima_de_60_mil_caracteres(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    texto = "Conteúdo integral do documento. " * 3000
    numero = "00610023.001234/2024-56"

    banco.salvar_processo_completo(numero=numero, texto=texto)

    assert banco.obter_processo(numero)["texto"] == texto


def test_salvar_processo_completo_persiste_classificacao_de_licitacao(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    numero = "00610023.001234/2024-56"

    banco.salvar_processo_completo(
        numero=numero,
        categoria_objeto="COMPRA",
        objeto_licitacao="Aparelhos de ar condicionado",
        modalidade_licitacao="PREGÃO ELETRÔNICO",
        fase_licitacao="EM ANDAMENTO",
    )

    processo = banco.obter_processo(numero)
    assert processo["categoria_objeto"] == "COMPRA"
    assert processo["objeto_licitacao"] == "Aparelhos de ar condicionado"
    assert processo["modalidade_licitacao"] == "PREGÃO ELETRÔNICO"
    assert processo["fase_licitacao"] == "EM ANDAMENTO"


def test_busca_documentos_referencia_com_numero_sei_sem_ponto(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    banco.salvar_documento_sei_cache(
        id_procedimento="proc-1",
        numero_processo="00610079.000129/2026-82",
        id_documento="39531038",
        nome_documento="DFD",
        texto="Documento de formalização da demanda.",
    )
    banco.salvar_documento_sei_cache(
        id_procedimento="proc-2",
        numero_processo="00610079.000130/2026-82",
        id_documento="39531038",
        nome_documento="DFD de outro processo",
        texto="Não deve ser retornado.",
    )

    documentos = banco.obter_documentos_sei_cache_por_ids(
        "00610079000129/2026-82",
        ["39531038"],
    )

    assert len(documentos) == 1
    assert documentos[0]["nome_documento"] == "DFD"
    assert documentos[0]["texto"] == "Documento de formalização da demanda."


def test_inicializacao_migra_campos_de_classificacao_em_banco_existente(
    tmp_path, monkeypatch
):
    database = tmp_path / "coadi.db"
    monkeypatch.setattr(banco, "DB_PATH", database)
    conn = sqlite3.connect(database)
    conn.execute(
        "CREATE TABLE processos (id INTEGER PRIMARY KEY, numero TEXT, orgao TEXT, tipo_processo TEXT)"
    )
    conn.commit()
    conn.close()

    banco.inicializar()

    conn = sqlite3.connect(database)
    colunas = {row[1] for row in conn.execute("PRAGMA table_info(processos)")}
    conn.close()
    assert {
        "categoria_objeto",
        "objeto_licitacao",
        "modalidade_licitacao",
        "fase_licitacao",
    }.issubset(colunas)


def test_indice_sei_registra_cobertura_e_falhas_da_ultima_leitura(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    banco.salvar_indice_processo_sei(
        "123", "00610023.001234/2024-56", "Controle de Processos"
    )

    banco.atualizar_leitura_processo_sei(
        id_procedimento="123",
        lista_origem="Controle de Processos",
        status_leitura="PARCIAL",
        documentos_identificados=4,
        documentos_lidos=2,
        erro_leitura="Documento digitalizado sem texto extraível",
    )

    registro = banco.listar_processos_sei_indexados()[0]
    assert registro["status_leitura"] == "PARCIAL"
    assert registro["documentos_identificados"] == 4
    assert registro["documentos_lidos"] == 2
    assert "sem texto extraível" in registro["erro_leitura"]
    assert registro["data_leitura"]


def test_inicializacao_migra_indice_sei_existente_para_rastrear_leituras(
    tmp_path, monkeypatch
):
    database = tmp_path / "coadi.db"
    monkeypatch.setattr(banco, "DB_PATH", database)
    conn = sqlite3.connect(database)
    conn.execute(
        """CREATE TABLE processos_sei_indexados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_procedimento TEXT NOT NULL,
            numero_processo TEXT DEFAULT '',
            lista_origem TEXT DEFAULT '',
            data_indexacao TEXT,
            UNIQUE (id_procedimento, lista_origem)
        )"""
    )
    conn.execute(
        """INSERT INTO processos_sei_indexados (
            id_procedimento, numero_processo, lista_origem
        ) VALUES ('123', '00610023.001234/2024-56', 'Controle de Processos')"""
    )
    conn.commit()
    conn.close()

    banco.inicializar()
    banco.atualizar_leitura_processo_sei(
        "123", "Controle de Processos", "INTEGRAL", 2, 2
    )

    registro = banco.listar_processos_sei_indexados()[0]
    assert registro["status_leitura"] == "INTEGRAL"
    assert registro["documentos_lidos"] == "2"
    assert registro["data_leitura"]


def test_fluxo_em_andamento_pode_ser_atualizado_sem_duplicar_o_caso(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    banco.inicializar()
    numero = "00610023.001234/2024-56"
    banco.salvar_caso_sucesso(
        numero_processo=numero,
        tipo_processo="MEDICAO",
        orgao="SEAD-RN",
        resultado="EM_ANDAMENTO",
        fluxo_tramitacao="Fiscal -> COADI-SPI-GAEB",
        unidade_participante="COADI-SPI-GAEB",
    )

    atualizados = banco.atualizar_caso_sucesso(
        numero_processo=numero,
        tipo_processo="MEDICAO",
        orgao="SEAD-RN",
        resultado="CONCLUIDO_COM_EXITO",
        fluxo_tramitacao="Fiscal -> COADI-SPI-GAEB -> COFIN",
        unidade_participante="COADI-SPI-GAEB",
    )

    casos = banco.listar_casos_sucesso()
    assert atualizados == 1
    assert len(casos) == 1
    assert casos[0]["resultado"] == "CONCLUIDO_COM_EXITO"
    assert casos[0]["unidade_participante"] == "COADI-SPI-GAEB"
    assert "COFIN" in casos[0]["fluxo_tramitacao"]


def test_inicializacao_migra_unidade_participante_em_historico_existente(
    tmp_path, monkeypatch
):
    database = tmp_path / "coadi.db"
    monkeypatch.setattr(banco, "DB_PATH", database)
    conn = sqlite3.connect(database)
    conn.execute(
        """CREATE TABLE casos_sucesso (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_processo TEXT,
            tipo_processo TEXT,
            orgao TEXT,
            regime_legal TEXT,
            objeto TEXT,
            empresa TEXT,
            contrato TEXT,
            valor TEXT,
            resultado TEXT,
            documentos_utilizados TEXT,
            fluxo_tramitacao TEXT,
            observacoes TEXT,
            data_conclusao TEXT,
            data_registro TEXT
        )"""
    )
    conn.execute(
        """INSERT INTO casos_sucesso (
            numero_processo, tipo_processo, orgao, resultado, fluxo_tramitacao
        ) VALUES (?, ?, ?, ?, ?)""",
        (
            "00610023.001234/2024-56",
            "MEDICAO",
            "SEAD-RN",
            "CONCLUIDO_COM_EXITO",
            "Fiscal -> COADI-SPI-GAEB",
        ),
    )
    conn.commit()
    conn.close()

    banco.inicializar()

    caso = banco.listar_casos_sucesso()[0]
    assert caso["numero_processo"] == "00610023.001234/2024-56"
    assert caso["unidade_participante"] is None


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
