from modelos_sei import (
    gerar_minuta_customizada,
    TIPOS_DOCUMENTAIS_SEI,
    gerar_rascunho_tipo_documento_sei,
)


def test_catalogo_de_tipos_sei_tem_nomes_unicos_e_tipos_de_referencia():
    assert len(TIPOS_DOCUMENTAIS_SEI) == len(set(TIPOS_DOCUMENTAIS_SEI))
    assert "Externo" in TIPOS_DOCUMENTAIS_SEI
    assert "Contrato" in TIPOS_DOCUMENTAIS_SEI
    assert "SESAP - Declação de Doador - Com Leis" in TIPOS_DOCUMENTAIS_SEI


def test_rascunho_usa_processo_e_documentos_confirmados():
    texto = gerar_rascunho_tipo_documento_sei(
        "Despacho",
        {
            "numero": "00610023.001234/2024-56",
            "documentos_sei": [
                {"id_documento": "1234567", "nome": "Nota Técnica"},
                {"id_documento": "", "nome": "Sem identificador"},
            ],
        },
    )

    assert "Tipo de documento no SEI: Despacho" in texto
    assert "Processo SEI nº: 00610023.001234/2024-56" in texto
    assert "SEI nº 1234567 — Nota Técnica" in texto
    assert "NÃO É MODELO OFICIAL DO SEI" in texto
    assert "SEI nº Sem identificador" not in texto


def test_rascunho_sem_dados_nao_inventa_referencias_ou_processo():
    texto = gerar_rascunho_tipo_documento_sei("Ata", {})

    assert "Processo SEI nº: [NÚMERO DO PROCESSO SEI]" in texto
    assert "[Localizar título e ID do documento na árvore do SEI]" in texto


def test_minuta_preenche_ids_do_processo_atual_e_setor_sugerido():
    texto = gerar_minuta_customizada(
        "despacho_atesto_medicao",
        {
            "numero": "00610023.001234/2024-56",
            "documentos_sei": [
                {
                    "id_documento": "1234567",
                    "nome_documento": "Nota Fiscal Eletrônica",
                    "numero_processo": "00610023.001234/2024-56",
                },
                {
                    "id_documento": "7654321",
                    "nome_documento": "Boletim de Medição",
                    "numero_processo": "00610023.001234/2024-56",
                },
                {
                    "id_documento": "8888888",
                    "nome_documento": "Nota Fiscal",
                    "numero_processo": "00610023.001235/2024-56",
                },
            ],
        },
        campos_extras={
            "unidade_destino": "SESAP-RN — Unidade técnica a confirmar no SEI",
        },
    )["texto_minuta"]

    assert "nota fiscal: SEI nº 1234567" in texto
    assert "SEI nº 7654321" in texto
    assert "nota fiscal: SEI nº 8888888" not in texto
    assert "SEI nº 8888888 — Processo SEI nº 00610023.001235/2024-56" in texto
    assert "SESAP-RN — Unidade técnica a confirmar no SEI" in texto
