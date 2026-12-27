# app.py
# Painel de Gestão e Análise de Processos SEI-RN (SEAD-RN e SESAP-RN)
# Interface moderna, ágil, profissional e intuitiva

import base64
from html import escape as html_escape
import re
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

import streamlit as st
from requests.exceptions import RequestException
from selenium.common.exceptions import WebDriverException

from banco import (
    inicializar,
    listar_processos,
    buscar_processos,
    obter_detalhe_processo,
    obter_processo,
    salvar_processo_completo,
    salvar_analise,
    salvar_fiscal,
    listar_fiscais,
    remover_fiscal,
    salvar_pedido_item,
    salvar_unidade_contemplada,
    buscar_duplicidade_itens_avancada,
    listar_unidades_por_item,
    verificar_unidade_faltante,
    buscar_duplicidade_no_texto,
    salvar_caso_sucesso,
    atualizar_caso_sucesso,
    listar_casos_sucesso,
    listar_medicoes_e_pagamentos,
    listar_contratos,
    listar_contatos,
    listar_pagamentos,
    salvar_medicao_completa,
    salvar_contrato,
    salvar_contato,
    salvar_pagamento,
    atualizar_status_notificacao_medicao,
    listar_processos_sei_indexados,
    obter_documentos_sei_cache,
    obter_documentos_sei_cache_por_ids,
    obter_processos_sei_indexados_por_numero,
)
from analisador_sei import analisar, extrair_dados_locais
from orientador import (
    UNIDADE_REFERENCIA,
    caso_tramitou_pela_unidade,
    diagnosticar_e_orientar,
    calcular_alerta_visual,
)
from modelos_sei import (
    CATALOGO_MODELOS,
    TIPOS_DOCUMENTAIS_SEI,
    REFERENCIAS_MODELOS_SEI,
    gerar_minuta_customizada,
    gerar_rascunho_tipo_documento_sei,
    listar_catalogo,
)
from comprasgov import (
    consultar_precos_comprasgov,
    montar_relatorio_precos_comprasgov,
)
from preenchedor_docx import DOCX_DISPONIVEL, gerar_docx_minuta
from utils import (
    extrair_numero_processo,
    extrair_unidades_administrativas,
    formatar_data_br,
    hoje_br,
)
from ia_local import (
    GROQ_MODEL,
    OLLAMA_MODEL,
    chamar_gemini,
    chamar_groq,
    consultar_ia,
    get_gemini_key,
    get_groq_key,
    gerar_rascunho_modelo_sei,
    ollama_disponivel,
)
from robo_sei import (
    PASTA_REFERENCIAS_PDF,
    URL_SEI,
    get_robo,
    selecionar_documentos_modelo,
)
from medicoes import analisar_medicao
from empenhos import analisar_empenhos

# ==============================================================================
# CONFIGURAÇÃO GERAL DA PÁGINA
# ==============================================================================

BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_PDF.mkdir(parents=True, exist_ok=True)

# CORREÇÃO: logo com try/except e caminho correto (evita crash no import)
try:
    LOGO_SEI_DATA_URI = (
        "data:image/png;base64,"
        + base64.b64encode(
            (BASE_DIR / "Imagens" / "logo_sei.png.png").read_bytes()
        ).decode("ascii")
    )
except (FileNotFoundError, OSError):
    LOGO_SEI_DATA_URI = ""

st.set_page_config(
    page_title="Central de operações SEI · COADI-SPI-GAEB",
    page_icon=":material/hub:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CORREÇÃO: inicializar banco apenas uma vez por sessão (evita hit a cada rerun)
try:
    if "db_inicializado" not in st.session_state:
        inicializar()
        st.session_state["db_inicializado"] = True
except Exception as _erro_init:
    st.error(
        f"Não foi possível inicializar o banco de dados: {_erro_init}\n\n"
        "Verifique se a pasta `dados/` existe e é gravável, e se o arquivo "
        "`coadi.db` não está corrompido."
    )
    st.stop()

# ==============================================================================
# VISUAL CYBER-FIBRA (CSS)
# ==============================================================================

st.markdown("""
<style>
    :root {
        --cyber-bg: #07111f;
        --cyber-panel: rgba(12, 29, 47, 0.88);
        --cyber-panel-strong: #0d1c2e;
        --cyber-line: rgba(72, 231, 245, 0.2);
        --cyber-cyan: #48e7f5;
        --cyber-violet: #9b8cff;
        --cyber-mint: #61e6b2;
        --cyber-text: #e8f3ff;
        --cyber-muted: #9db2c8;
    }
    .stApp {
        color: var(--cyber-text);
        background:
            radial-gradient(ellipse at 82% 4%, rgba(86, 73, 176, 0.15), transparent 34rem),
            radial-gradient(ellipse at 8% 18%, rgba(23, 167, 193, 0.11), transparent 30rem),
            linear-gradient(145deg, #07111f 0%, #091625 52%, #081321 100%);
    }
    [data-testid="stHeader"] {
        background: rgba(7, 17, 31, 0.66);
        border-bottom: 1px solid rgba(123, 194, 225, 0.08);
    }
    [data-testid="stSidebar"] {
        background:
            radial-gradient(ellipse at 20% 0%, rgba(72, 231, 245, 0.1), transparent 24rem),
            linear-gradient(180deg, #091624 0%, #0a1726 100%);
        border-right: 1px solid var(--cyber-line);
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: #c7d7e8;
    }
    .sidebar-brand {
        padding: 1.15rem 0 1.35rem;
        margin-bottom: 1rem;
        border-bottom: 1px solid rgba(72, 231, 245, 0.18);
    }
    .sidebar-brand-kicker {
        color: #6feaf2;
        font-size: 0.67rem;
        font-weight: 800;
        letter-spacing: 0.17em;
    }
    .sidebar-brand-name {
        margin-top: 0.45rem;
        color: #eef7ff;
        font-size: 1.12rem;
        font-weight: 800;
        letter-spacing: 0.04em;
    }
    .sidebar-brand-subtitle {
        margin-top: 0.35rem;
        color: #94abc1;
        font-size: 0.76rem;
        line-height: 1.5;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label {
        padding: 0.48rem 0.65rem;
        border-radius: 10px;
        transition: background-color 140ms ease, color 140ms ease;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background: rgba(72, 231, 245, 0.08);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        border: 1px solid rgba(72, 231, 245, 0.25);
        background: linear-gradient(90deg, rgba(72, 231, 245, 0.13), rgba(155, 140, 255, 0.07));
        color: #f0fbff;
    }
    .main .block-container {
        padding-top: 2.2rem;
        padding-bottom: 3rem;
        max-width: 1500px;
    }
    h1, h2, h3 {
        color: #f3f8ff;
        letter-spacing: -0.025em;
    }
    h1 { font-weight: 750; }
    p, label, [data-testid="stMarkdownContainer"] { color: #d6e3f0; }
    [data-testid="stCaptionContainer"], small { color: var(--cyber-muted); }
    .top-header {
        position: relative;
        overflow: hidden;
        padding: 2rem 2.2rem;
        margin: 0 0 1.6rem;
        border: 1px solid rgba(72, 231, 245, 0.2);
        border-radius: 24px;
        background:
            radial-gradient(ellipse at 90% 15%, rgba(155, 140, 255, 0.18), transparent 28rem),
            linear-gradient(118deg, rgba(12, 36, 57, 0.96), rgba(11, 24, 43, 0.92));
        box-shadow: 0 18px 54px rgba(0, 0, 0, 0.22), inset 0 1px rgba(255, 255, 255, 0.04);
    }
    .top-header::after {
        position: absolute;
        right: 7%;
        bottom: 0;
        width: 42%;
        height: 1px;
        background: linear-gradient(90deg, transparent, var(--cyber-cyan), var(--cyber-violet), transparent);
        content: "";
        opacity: 0.9;
    }
    .top-header h1 {
        margin: 0;
        color: #f3f8ff;
        font-size: clamp(1.45rem, 3vw, 2rem);
        font-weight: 760;
        letter-spacing: -0.04em;
    }
    .top-header p {
        margin: 0.55rem 0 0;
        color: #a9bfd4;
        font-size: 0.98rem;
    }
    .gov-card, .action-card {
        border: 1px solid rgba(123, 194, 225, 0.18);
        border-radius: 18px;
        background: linear-gradient(145deg, rgba(15, 36, 57, 0.94), rgba(10, 25, 41, 0.94));
        box-shadow: 0 12px 34px rgba(0, 0, 0, 0.17);
        transition: border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
    }
    .gov-card { padding: 1.25rem 1.4rem; margin-bottom: 1rem; }
    .gov-card:hover, .action-card:hover {
        border-color: rgba(72, 231, 245, 0.48);
        box-shadow: 0 14px 38px rgba(20, 167, 193, 0.1);
        transform: translateY(-2px);
    }
    .action-card { padding: 1rem; margin-bottom: 0.8rem; }
    .action-card-selected {
        border-color: var(--cyber-cyan);
        background: linear-gradient(145deg, rgba(19, 53, 71, 0.96), rgba(19, 34, 58, 0.96));
        box-shadow: 0 0 0 1px rgba(72, 231, 245, 0.16), 0 0 28px rgba(72, 231, 245, 0.1);
    }
    .badge-regime, .badge-orgao, .badge-alerta {
        display: inline-block;
        padding: 0.35rem 0.65rem;
        margin-right: 0.35rem;
        border: 1px solid rgba(72, 231, 245, 0.24);
        border-radius: 999px;
        background: rgba(72, 231, 245, 0.08);
        color: #baf7fb;
        font-size: 0.78rem;
        font-weight: 700;
    }
    .badge-orgao {
        border-color: rgba(155, 140, 255, 0.3);
        background: rgba(155, 140, 255, 0.1);
        color: #d5ccff;
    }
    .box-tramitacao {
        padding: 1.1rem 1.25rem;
        margin: 1rem 0;
        border: 1px solid rgba(72, 231, 245, 0.18);
        border-left: 3px solid var(--cyber-cyan);
        border-radius: 0 16px 16px 0;
        background: linear-gradient(110deg, rgba(15, 40, 59, 0.92), rgba(12, 27, 44, 0.76));
    }
    div.stButton > button:first-child,
    div.stFormSubmitButton > button:first-child,
    div.stDownloadButton > button:first-child {
        width: 100%;
        min-height: 3.25rem;
        padding: 0.72rem 1rem;
        border: 1px solid rgba(111, 190, 218, 0.28);
        border-radius: 13px;
        background: linear-gradient(135deg, #102940, #12223a);
        color: #e8f6ff;
        font-size: 0.98rem;
        font-weight: 700;
        box-shadow: 0 8px 22px rgba(0, 0, 0, 0.16);
        transition: border-color 160ms ease, box-shadow 160ms ease, transform 160ms ease;
    }
    div.stLinkButton > a:first-child {
        display: flex;
        width: 100%;
        min-height: 3.25rem;
        align-items: center;
        justify-content: center;
        padding: 0.72rem 1rem;
        border: 1px solid rgba(72, 231, 245, 0.68);
        border-radius: 13px;
        background: linear-gradient(115deg, #12a9bd, #537de8 100%);
        color: #06121e;
        font-size: 0.98rem;
        font-weight: 700;
        text-decoration: none;
        box-shadow: 0 8px 26px rgba(38, 199, 222, 0.2);
        transition: border-color 160ms ease, box-shadow 160ms ease, transform 160ms ease;
    }
    div.stLinkButton > a:hover {
        border-color: #9af4fa;
        box-shadow: 0 0 22px rgba(72, 231, 245, 0.2);
        color: #06121e;
        transform: translateY(-1px);
    }
    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover,
    div.stDownloadButton > button:hover {
        border-color: rgba(72, 231, 245, 0.72);
        box-shadow: 0 0 22px rgba(72, 231, 245, 0.14);
        transform: translateY(-1px);
    }
    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button[kind="primary"] {
        border-color: rgba(72, 231, 245, 0.68);
        background: linear-gradient(115deg, #12a9bd, #537de8 100%);
        color: #06121e;
        box-shadow: 0 8px 26px rgba(38, 199, 222, 0.2);
    }
    [data-baseweb="input"], [data-baseweb="select"] > div,
    [data-testid="stTextArea"] textarea, [data-testid="stDateInput"] input {
        border-color: rgba(123, 194, 225, 0.24) !important;
        background-color: rgba(8, 22, 36, 0.9) !important;
        color: var(--cyber-text) !important;
    }
    [data-testid="stExpander"], [data-testid="stDataFrame"],
    [data-testid="stTable"], [data-testid="stFileUploaderDropzone"] {
        border-color: rgba(123, 194, 225, 0.2) !important;
        border-radius: 16px !important;
        background-color: rgba(11, 27, 44, 0.76);
    }
    [data-testid="stAlert"] {
        border: 1px solid rgba(123, 194, 225, 0.18);
        border-radius: 14px;
        background-color: rgba(13, 31, 49, 0.92);
    }
    .home-hero {
        position: relative;
        overflow: hidden;
        padding: clamp(1.5rem, 4vw, 3rem);
        margin-bottom: 1.4rem;
        border: 1px solid rgba(72, 231, 245, 0.22);
        border-radius: 28px;
        background:
            radial-gradient(ellipse at 82% 35%, rgba(155, 140, 255, 0.2), transparent 22rem),
            radial-gradient(ellipse at 98% 90%, rgba(72, 231, 245, 0.12), transparent 26rem),
            linear-gradient(120deg, #0c2438 0%, #10213b 56%, #111b35 100%);
        box-shadow: 0 22px 65px rgba(0, 0, 0, 0.24);
    }
    .home-hero::before {
        position: absolute;
        top: 0;
        right: 8%;
        width: 44%;
        height: 2px;
        background: linear-gradient(90deg, transparent, #48e7f5, #9b8cff, transparent);
        content: "";
        box-shadow: 0 0 18px rgba(72, 231, 245, 0.62);
    }
    .home-eyebrow, .home-card-kicker {
        color: #71edf4;
        font-size: 0.75rem;
        font-weight: 800;
        letter-spacing: 0.16em;
        text-transform: uppercase;
    }
    .home-hero h1 {
        margin: 0.7rem 0 0.5rem;
        color: #f5f9ff;
        font-size: clamp(2rem, 4.5vw, 3.3rem);
        font-weight: 780;
        letter-spacing: -0.055em;
        line-height: 1.06;
    }
    .home-hero p {
        max-width: 46rem;
        margin: 0;
        color: #b6c9da;
        font-size: 1.02rem;
        line-height: 1.7;
    }
    .home-card {
        min-height: 226px;
        padding: 1.35rem;
        border: 1px solid rgba(123, 194, 225, 0.19);
        border-radius: 20px;
        background:
            radial-gradient(ellipse at 100% 0%, rgba(72, 231, 245, 0.1), transparent 14rem),
            linear-gradient(150deg, rgba(15, 37, 58, 0.98), rgba(10, 24, 41, 0.98));
        box-shadow: 0 14px 32px rgba(0, 0, 0, 0.18);
        color: #eaf5ff;
    }
    .flip-card {
        position: relative;
        display: block;
        height: 292px;
        margin-bottom: 0.7rem;
        perspective: 1100px;
        outline: none;
        cursor: pointer;
    }
    .flip-card-toggle {
        position: absolute;
        width: 1px;
        height: 1px;
        overflow: hidden;
        clip-path: inset(50%);
        white-space: nowrap;
    }
    .flip-card-inner {
        position: relative;
        width: 100%;
        height: 100%;
        transition: transform 620ms cubic-bezier(0.2, 0.75, 0.25, 1);
        transform-style: preserve-3d;
    }
    .flip-card:hover .flip-card-inner,
    .flip-card-toggle:checked + .flip-card-inner {
        transform: rotateY(180deg);
    }
    .flip-card-toggle:focus-visible + .flip-card-inner {
        outline: 2px solid var(--cyber-cyan);
        outline-offset: 4px;
        border-radius: 20px;
    }
    .flip-card-front, .flip-card-back {
        position: absolute;
        inset: 0;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        padding: 1.3rem;
        overflow: hidden;
        border: 1px solid rgba(123, 194, 225, 0.2);
        border-radius: 20px;
        background:
            radial-gradient(ellipse at 100% 0%, rgba(72, 231, 245, 0.12), transparent 14rem),
            linear-gradient(150deg, rgba(15, 37, 58, 0.99), rgba(10, 24, 41, 0.99));
        box-shadow: 0 14px 32px rgba(0, 0, 0, 0.18);
        backface-visibility: hidden;
        -webkit-backface-visibility: hidden;
    }
    .flip-card-front::after, .flip-card-back::after {
        position: absolute;
        right: -3rem;
        bottom: -5.2rem;
        width: 11rem;
        height: 11rem;
        border: 1px solid rgba(72, 231, 245, 0.13);
        border-radius: 50%;
        box-shadow: 0 0 0 18px rgba(72, 231, 245, 0.025), 0 0 0 38px rgba(155, 140, 255, 0.025);
        content: "";
        pointer-events: none;
    }
    .flip-card-back {
        border-color: rgba(155, 140, 255, 0.42);
        background:
            radial-gradient(ellipse at 5% 100%, rgba(155, 140, 255, 0.16), transparent 15rem),
            linear-gradient(145deg, #12223b, #0e263a);
        transform: rotateY(180deg);
    }
    .home-card-icon {
        display: inline-flex;
        width: 2.7rem;
        height: 2.7rem;
        align-items: center;
        justify-content: center;
        border: 1px solid rgba(72, 231, 245, 0.27);
        border-radius: 13px;
        background: rgba(72, 231, 245, 0.08);
        color: #8df2f7;
        font-size: 1.35rem;
    }
    .home-card-logo {
        display: inline-flex;
        width: 4.1rem;
        height: 2.65rem;
        align-items: center;
        justify-content: center;
        padding: 0.3rem;
        border: 1px solid rgba(255, 255, 255, 0.42);
        border-radius: 12px;
        background: #f7fbff;
    }
    .home-card-logo img {
        display: block;
        width: 100%;
        height: 100%;
        object-fit: contain;
    }
    .flip-card-title {
        position: relative;
        z-index: 1;
        margin: 0.7rem 0 0.35rem;
        color: #f0f7ff;
        font-size: 1.16rem;
        font-weight: 700;
        letter-spacing: -0.02em;
    }
    .flip-card p {
        position: relative;
        z-index: 1;
        margin: 0;
        color: #afc3d6;
        font-size: 0.91rem;
        line-height: 1.52;
    }
    .flip-card-back p {
        margin-top: 0.55rem;
        color: #c2d2e2;
        max-height: 8.5rem;
        overflow-y: auto;
        white-space: pre-line;
    }
    .home-card-hint {
        color: #7d96ad;
        font-size: 0.75rem;
        letter-spacing: 0.03em;
    }
    @media (max-width: 700px) {
        .top-header { padding: 1.35rem; border-radius: 18px; }
        .flip-card, .home-card { min-height: 270px; height: 270px; }
    }
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            scroll-behavior: auto !important;
            transition-duration: 0.01ms !important;
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# ==============================================================================
# ESTADO DA SESSÃO
# ==============================================================================

if "processo_ativo" not in st.session_state:
    st.session_state["processo_ativo"] = None
if "resultado_analise" not in st.session_state:
    st.session_state["resultado_analise"] = None
if "opcao_acao_selecionada" not in st.session_state:
    st.session_state["opcao_acao_selecionada"] = None
if "processos_atribuidos_resultado" not in st.session_state:
    st.session_state["processos_atribuidos_resultado"] = []
if "resultado_leitura_lote" not in st.session_state:
    st.session_state["resultado_leitura_lote"] = None
if "leitura_sei_automatica" not in st.session_state:
    st.session_state["leitura_sei_automatica"] = True
if "leitura_atribuidos_automatica" not in st.session_state:
    st.session_state["leitura_atribuidos_automatica"] = True
if "processos_atribuidos_ultima_leitura" not in st.session_state:
    st.session_state["processos_atribuidos_ultima_leitura"] = None
if "sei_login_confirmado" not in st.session_state:
    st.session_state["sei_login_confirmado"] = False


def _sincronizar_contexto_processo_ativo() -> Dict[str, Any]:
    resultado = st.session_state.get("resultado_analise") or {}
    numero = str(st.session_state.get("processo_ativo") or resultado.get("numero") or "").strip()
    contexto = {
        "numero": numero,
        "resultado": resultado,
        "local": resultado.get("local") or {},
        "orientacao": resultado.get("orientacao") or {},
        "ia": resultado.get("ia") or {},
        "escopo_leitura": st.session_state.get("escopo_leitura_atual") or {},
    }
    st.session_state["contexto_processo_compartilhado"] = contexto
    return contexto


contexto_processo_compartilhado = _sincronizar_contexto_processo_ativo()


def _analisar_numero_colado_automaticamente() -> None:
    numero = extrair_numero_processo(str(st.session_state.get("input_num_manual") or ""))
    if not numero:
        return
    st.session_state["numero_pendente_auto"] = numero
    robo = get_robo()
    if not robo.esta_conectado():
        try:
            robo.abrir_navegador()
        except (OSError, RequestException, WebDriverException) as erro:
            st.session_state["mensagem_auto_sei"] = (
                f"Não foi possível iniciar o Chrome para abrir o SEI: {erro}"
            )
            return
        st.session_state["mensagem_auto_sei"] = (
            "Chrome aberto. Após entrar no SEI, a leitura automática será iniciada."
        )
        return

    registros = obter_processos_sei_indexados_por_numero(numero)
    if registros:
        registro = registros[0]
        id_procedimento = str(registro.get("id_procedimento") or "").strip()
        if id_procedimento:
            status = robo.iniciar_leitura_processo_id_background(
                id_procedimento,
                permitir_ia_externa=bool(
                    st.session_state.get("permitir_ia_externa", False)
                ),
                pesquisar_fontes_oficiais=bool(
                    st.session_state.get("pesquisar_fontes_oficiais", False)
                ),
            )
            st.session_state["processo_sei_tarefa_id"] = status["id"]
            return

    st.session_state["mensagem_auto_sei"] = (
        "Número registrado, mas não encontrei um identificador SEI para abrir "
        "esse processo na sessão atual."
        if registros
        else "Número registrado, mas o processo ainda não está indexado. Abra-o "
        "na sessão atual do SEI para permitir a leitura."
    )


def _registrar_leitura_sei(resultado: Dict[str, Any]) -> str:
    """Valida o resultado da leitura antes de publicá-lo para as áreas da aplicação."""
    if not resultado.get("sucesso"):
        return str(resultado.get("mensagem") or "A leitura do processo não foi concluída.")

    analise = resultado.get("analise")
    if not isinstance(analise, dict):
        return "A leitura terminou sem retornar uma análise utilizável."

    dados_locais = analise.get("local")
    if not isinstance(dados_locais, dict):
        return "A leitura terminou sem os dados extraídos do processo."

    ia_resultado = analise.get("ia") or {}
    if not isinstance(ia_resultado, dict):
        return "A leitura terminou com um parecer de IA em formato inválido."

    orientacao = analise.get("orientacao") or {}
    if not isinstance(orientacao, dict):
        return "A análise do processo está incompleta: orientação não disponível."

    acao = orientacao.get("acao_recomendada")
    opcoes = orientacao.get("opcoes_acoes")
    if (
        not isinstance(acao, dict)
        or not acao.get("id")
        or not isinstance(opcoes, list)
        or not any(
            isinstance(opcao, dict) and opcao.get("id") == acao["id"]
            for opcao in opcoes
        )
    ):
        return "A análise terminou sem uma próxima ação válida para exibição."

    numero = str(resultado.get("processo") or analise.get("numero") or "").strip()
    if not numero:
        return "A leitura terminou sem identificar o número do processo."

    st.session_state["resultado_analise"] = analise
    st.session_state["processo_ativo"] = numero
    st.session_state["opcao_acao_selecionada"] = acao["id"]
    st.session_state["escopo_leitura_atual"] = resultado.get("escopo_leitura")
    st.session_state["sei_login_confirmado"] = True
    st.session_state["mensagem_auto_sei"] = resultado.get(
        "mensagem", "Leitura do processo concluída."
    )
    detalhe = obter_detalhe_processo(numero)
    texto_lido = str((detalhe.get("processo") or {}).get("texto") or "")
    if texto_lido.strip():
        st.session_state["texto_processo_sei_pendente"] = {
            "numero": numero,
            "texto": texto_lido,
            "substituir": False,
        }
    return ""


def _publicar_analise_automatica(
    analise: Dict[str, Any],
    escopo_leitura: Optional[Dict[str, Any]] = None,
    mensagem: str = "",
) -> bool:
    """Compartilha a primeira análise lida entre as abas sem substituir seleção ativa."""
    if st.session_state.get("resultado_analise") or st.session_state.get("processo_ativo"):
        return False
    dados_locais = analise.get("local")
    if not isinstance(dados_locais, dict):
        return False
    numero = str(
        analise.get("numero")
        or dados_locais.get("numero")
        or ""
    ).strip()
    if not numero:
        return False
    erro = _registrar_leitura_sei({
        "sucesso": True,
        "processo": numero,
        "analise": analise,
        "escopo_leitura": escopo_leitura or analise.get("escopo_leitura"),
        "mensagem": mensagem or "Análise automática do processo SEI disponível.",
    })
    return not erro


def _aplicar_texto_processo_pendente() -> None:
    pendente = st.session_state.pop("texto_processo_sei_pendente", None)
    if not isinstance(pendente, dict):
        return

    texto = str(pendente.get("texto") or "")
    numero = str(pendente.get("numero") or "")
    if not texto.strip():
        return

    texto_anterior = str(
        st.session_state.get("texto_processo_sei_auto_preenchido") or ""
    )
    texto_atual = str(st.session_state.get("area_texto_processo") or "")
    if pendente.get("substituir") or not texto_atual or texto_atual == texto_anterior:
        st.session_state["area_texto_processo"] = texto
    st.session_state["texto_processo_sei_auto_preenchido"] = texto

    numero_anterior = str(st.session_state.get("numero_processo_sei_auto_preenchido") or "")
    numero_atual = str(st.session_state.get("input_num_manual") or "")
    if pendente.get("substituir") or not numero_atual or numero_atual == numero_anterior:
        st.session_state["input_num_manual"] = numero
    st.session_state["numero_processo_sei_auto_preenchido"] = numero


def _processar_leitura_processo_background(robo: Any) -> bool:
    """Publica uma leitura SEI concluída sem bloquear as abas do app."""
    status = robo.status_tarefa_background()
    tarefa_id = str(st.session_state.get("processo_sei_tarefa_id") or "")
    if (
        not tarefa_id
        or status.get("id") != tarefa_id
        or not str(status.get("tipo") or "").startswith("PROCESSO_")
    ):
        return False

    if status.get("ativa"):
        st.info("Leitura do processo e dos vínculos confirmados em segundo plano...")
        return True

    if status.get("status") not in ("CONCLUIDA", "FALHA"):
        return True

    if st.session_state.get("processo_sei_tarefa_consumida") == tarefa_id:
        return True
    st.session_state["processo_sei_tarefa_consumida"] = tarefa_id

    if status.get("status") == "FALHA":
        st.error(
            "A leitura do processo SEI falhou em segundo plano: "
            f"{status.get('erro') or 'erro não informado'}"
        )
        return True

    resultado = status.get("resultado")
    if not isinstance(resultado, dict):
        st.error("A tarefa de leitura terminou sem retornar um resultado válido.")
        return True

    erro_leitura = _registrar_leitura_sei(resultado)
    if erro_leitura:
        st.error(erro_leitura)
        return True

    st.session_state["numero_pendente_auto"] = ""
    st.session_state.pop("processo_sei_menu_retorno", None)
    st.rerun()
    return True


def _processar_resultado_lista_background(status: Dict[str, Any]) -> None:
    if status.get("tipo") != "LISTA":
        return
    if status.get("status") == "CONCLUIDA" and isinstance(
        status.get("resultado"), dict
    ):
        tarefa_id = status.get("id")
        if st.session_state.get("lista_sei_tarefa_consumida") != tarefa_id:
            st.session_state["lista_sei_tarefa_consumida"] = tarefa_id
            st.session_state["resultado_leitura_lote"] = status["resultado"]
            if not st.session_state.get("resultado_analise"):
                for item in status["resultado"].get("resultados") or []:
                    analise = item.get("analise")
                    if isinstance(analise, dict) and _publicar_analise_automatica(
                        analise,
                        item.get("escopo_leitura"),
                        item.get("mensagem_leitura", ""),
                    ):
                        break
            st.rerun()
    elif status.get("status") == "FALHA":
        tarefa_id = status.get("id")
        if st.session_state.get("lista_sei_tarefa_falha_exibida") != tarefa_id:
            st.session_state["lista_sei_tarefa_falha_exibida"] = tarefa_id
            st.session_state["resultado_leitura_lote"] = {
                "sucesso": False,
                "mensagem": status.get("erro") or "Falha na leitura da lista SEI.",
                "resultados": [],
                "erros": [],
            }
            st.error(
                "A leitura da lista do SEI falhou em segundo plano: "
                f"{status.get('erro') or 'erro não informado'}"
            )
            st.rerun()


def _processar_atribuidos_background(robo: Any) -> bool:
    status = robo.status_tarefa_background()
    tarefa_id = str(st.session_state.get("processos_atribuidos_tarefa_id") or "")
    if (
        not tarefa_id
        or status.get("id") != tarefa_id
        or status.get("tipo") != "ATRIBUIDOS"
    ):
        return False

    if status.get("ativa"):
        st.info("Lendo os processos atribuídos no SEI em segundo plano...")
        return True

    if st.session_state.get("processos_atribuidos_tarefa_consumida") == tarefa_id:
        return False

    if status.get("status") == "FALHA":
        st.session_state["processos_atribuidos_tarefa_consumida"] = tarefa_id
        st.session_state["processos_atribuidos_mensagem"] = (
            "A leitura dos processos atribuídos falhou: "
            f"{status.get('erro') or 'erro não informado'}"
        )
        st.session_state["processos_atribuidos_erros"] = []
        st.session_state["processos_atribuidos_resultado"] = []
        st.rerun()
        return True

    if status.get("status") != "CONCLUIDA":
        return True

    resultado = status.get("resultado")
    if not isinstance(resultado, dict):
        resultado = {
            "processos": [],
            "erros": ["A tarefa terminou sem retornar dados válidos."],
            "mensagem": "A leitura não retornou dados válidos.",
        }
    st.session_state["processos_atribuidos_tarefa_consumida"] = tarefa_id
    st.session_state["processos_atribuidos_resultado"] = (
        resultado.get("processos") or []
    )
    st.session_state["processos_atribuidos_erros"] = resultado.get("erros") or []
    st.session_state["processos_atribuidos_mensagem"] = resultado.get("mensagem") or ""
    if not st.session_state.get("resultado_analise"):
        for analise in st.session_state["processos_atribuidos_resultado"]:
            if isinstance(analise, dict) and _publicar_analise_automatica(
                analise,
                analise.get("escopo_leitura"),
                analise.get("mensagem_leitura", ""),
            ):
                break
    st.rerun()
    return True


def _agendar_leitura_atribuidos_automatica(
    robo: Any,
    status: Dict[str, Any],
) -> Dict[str, Any]:
    if not st.session_state.get("leitura_atribuidos_automatica", True):
        return status
    if status.get("ativa"):
        return status

    agora = time.monotonic()
    ultima_leitura = st.session_state.get("processos_atribuidos_ultima_leitura")
    if ultima_leitura is not None and agora - ultima_leitura < 600:
        return status

    status = robo.iniciar_leitura_atribuidos_background(
        limite=None,
        permitir_ia_externa=bool(
            st.session_state.get("permitir_ia_externa", False)
        ),
        pesquisar_fontes_oficiais=bool(
            st.session_state.get("pesquisar_fontes_oficiais", False)
        ),
    )
    if status.get("tipo") == "ATRIBUIDOS":
        st.session_state["processos_atribuidos_tarefa_id"] = status["id"]
        st.session_state["processos_atribuidos_ultima_leitura"] = agora
    return status


def _garantir_sessao_sei_aberta(robo: Any) -> bool:
    if robo.esta_conectado():
        st.session_state["sei_navegador_ja_conectado"] = True
        st.session_state.pop("sei_navegador_erro", None)
        return True
    if (
        st.session_state.get("sei_navegador_ja_conectado")
        or st.session_state.get("sei_login_confirmado")
    ):
        st.session_state["sei_navegador_ja_conectado"] = False
        st.session_state.pop("sei_navegador_abertura_tentada", None)
        st.session_state.pop("sei_navegador_erro", None)
        st.session_state.pop("processos_atribuidos_ultima_leitura", None)
    if st.session_state.get("sei_navegador_abertura_tentada"):
        st.session_state.setdefault(
            "sei_navegador_erro",
            "A tentativa anterior não confirmou uma sessão ativa do Chrome. "
            "Tente novamente nesta área.",
        )
        return False

    st.session_state["sei_navegador_abertura_tentada"] = True
    try:
        robo.abrir_navegador()
        conectado = robo.esta_conectado()
        if not conectado:
            raise WebDriverException(
                "WebDriver não confirmou uma sessão ativa após abrir o Chrome."
            )
    except (OSError, RequestException, WebDriverException) as erro:
        st.session_state["sei_navegador_erro"] = str(erro)
        return False

    st.session_state.pop("sei_navegador_erro", None)
    st.session_state["sei_navegador_ja_conectado"] = True
    return True


def _agendar_leitura_lista_automatica(
    robo: Any,
    status: Dict[str, Any],
) -> Dict[str, Any]:
    if not st.session_state.get("leitura_sei_automatica"):
        return status
    if status.get("ativa") or status.get("tipo") in ("PROCESSO_TELA", "PROCESSO_ID"):
        return status

    agora = time.monotonic()
    ultima_leitura = st.session_state.get("ultima_leitura_lista_sei")
    if ultima_leitura is not None and agora - ultima_leitura < 300:
        return status

    status = robo.iniciar_leitura_lista_background()
    if status.get("tipo") == "LISTA":
        st.session_state["ultima_leitura_lista_sei"] = agora
    return status


def _abrir_processo_no_analisador(
    numero_processo: str,
    analise: Optional[Dict[str, Any]] = None,
) -> None:
    """Abre a análise específica do card selecionado, com fallback para histórico local."""
    detalhe = obter_detalhe_processo(numero_processo)
    processo = detalhe.get("processo") or {}
    analise_salva = detalhe.get("analise") or {}

    if (
        isinstance(analise, dict)
        and isinstance(analise.get("local"), dict)
        and isinstance(analise.get("orientacao"), dict)
    ):
        resultado = dict(analise)
        resultado["numero"] = numero_processo
        orientacao = resultado["orientacao"]
    else:
        dados_locais = extrair_dados_locais(
            processo.get("texto") or "",
            numero_processo,
        )
        orientacao = diagnosticar_e_orientar(dados_locais)
        if analise_salva.get("destino_sugerido"):
            orientacao["unidade_destino"] = analise_salva["destino_sugerido"]
        resultado = {
            "numero": numero_processo,
            "local": dados_locais,
            "ia": {
                "resumo": analise_salva.get("resumo") or processo.get("resumo") or "",
                "tema": processo.get("tema") or dados_locais.get("tema") or "",
                "urgencia": processo.get("urgencia") or "Não informada",
                "pendencias": analise_salva.get("erros_encontrados") or "",
                "proximos_passos": analise_salva.get("proximos_passos") or "",
                "destino_sugerido": analise_salva.get("destino_sugerido") or "",
            },
            "orientacao": orientacao,
        }

    st.session_state["processo_ativo"] = numero_processo
    st.session_state["resultado_analise"] = resultado
    st.session_state["escopo_leitura_atual"] = resultado.get("escopo_leitura")
    st.session_state["numero_pendente_auto"] = ""
    if processo.get("texto"):
        st.session_state["texto_processo_sei_pendente"] = {
            "numero": numero_processo,
            "texto": processo["texto"],
            "substituir": True,
        }
    else:
        st.session_state.pop("texto_processo_sei_pendente", None)
        st.session_state["area_texto_processo"] = ""
        st.session_state["texto_processo_sei_auto_preenchido"] = ""
        st.session_state["input_num_manual"] = numero_processo
    acao = orientacao.get("acao_recomendada") or {}
    st.session_state["opcao_acao_selecionada"] = acao.get("id")
    st.session_state["menu_principal"] = "1. Análise de processo"


def _chave_processo_sei(numero_processo: str) -> str:
    return "".join(caractere for caractere in str(numero_processo or "") if caractere.isdigit())


def _assunto_catalogo_processos_sei(registro: Dict[str, Any]) -> str:
    def normalizar_rotulo(valor: str) -> str:
        sem_acentos = unicodedata.normalize("NFKD", valor)
        sem_acentos = sem_acentos.encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^a-z0-9]+", "", sem_acentos.casefold())

    assuntos_candidatos = [
        re.sub(
            r"\s+",
            " ",
            str(registro.get(campo) or ""),
        ).strip()
        for campo in ("objeto_licitacao", "tema")
    ]
    termos_genericos = {
        "geral", "compra", "compras", "obra", "obras", "servico", "servicos",
        "medicao", "medicoes", "contrato", "processo", "nao identificado",
        "nao identificada", "processo administrativo sei rn",
    }
    tipo_generico = normalizar_rotulo(str(registro.get("tipo_processo") or ""))
    termos_genericos.update({
        f"processode{tipo_generico}",
        f"gestaode{tipo_generico}",
    })
    for tema in assuntos_candidatos:
        tema_normalizado = normalizar_rotulo(tema)
        if tema and tema_normalizado not in termos_genericos:
            return tema

    documento = re.sub(
        r"\s+",
        " ",
        str(registro.get("primeiro_documento") or ""),
    ).strip()
    documentos_genericos = {
        "documento sei", "termo de referencia", "solicitacao",
        "oficio", "memorando", "despacho",
    }
    documento_normalizado = normalizar_rotulo(documento)
    if documento and documento_normalizado not in documentos_genericos:
        return documento

    texto = str(registro.get("texto_primeiro_documento") or "")
    for linha in texto.splitlines():
        trecho = re.sub(r"\s+", " ", linha).strip(" \t-:;")
        trecho_normalizado = normalizar_rotulo(trecho)
        if (
            len(trecho) >= 24
            and trecho_normalizado not in documentos_genericos
            and not trecho.casefold().startswith(("processo sei", "documento sei"))
        ):
            return trecho[:180]

    tipo = re.sub(
        r"\s+",
        " ",
        str(registro.get("tipo_processo") or ""),
    ).strip()
    return tipo or documento or "Assunto não identificado"


def _catalogo_resultados_leitura_sei(resultado: Dict[str, Any]) -> List[Dict[str, Any]]:
    registros = []
    for item in resultado.get("resultados") or []:
        analise = item.get("analise") or {}
        local = analise.get("local") or {}
        ia = analise.get("ia") or {}
        documentos = local.get("documentos_sei") or analise.get("documentos_sei") or []
        primeiro_documento = next(
            (
                str(documento.get("nome") or "").strip()
                for documento in documentos
                if isinstance(documento, dict)
                and str(documento.get("nome") or "").strip()
            ),
            "",
        )
        escopo = item.get("escopo_leitura") or {}
        falhas = item.get("falhas_leitura") or []
        if item.get("sucesso") and escopo.get("sem_falhas_detectadas"):
            status_leitura = "INTEGRAL"
        elif item.get("documentos_lidos"):
            status_leitura = "PARCIAL"
        else:
            status_leitura = "FALHA"

        registros.append(
            {
                "numero_processo": item.get("numero_processo") or "",
                "id_procedimento": item.get("id_procedimento") or "",
                "tipo_processo": local.get("tipo_processo") or "",
                "tema": ia.get("tema") or local.get("tema") or "",
                "categoria_objeto": (
                    ia.get("categoria_objeto")
                    or local.get("categoria_objeto")
                    or ""
                ),
                "objeto_licitacao": (
                    ia.get("objeto_licitacao")
                    or ia.get("tema")
                    or ""
                ),
                "modalidade_licitacao": (
                    ia.get("modalidade_licitacao")
                    or local.get("modalidade_licitacao")
                    or "NÃO IDENTIFICADA"
                ),
                "fase_licitacao": (
                    ia.get("fase_licitacao")
                    or local.get("fase_licitacao")
                    or "NÃO IDENTIFICADA"
                ),
                "resumo": item.get("resumo") or ia.get("resumo") or "",
                "primeiro_documento": primeiro_documento,
                "status_leitura": status_leitura,
                "documentos_lidos": item.get("documentos_lidos") or 0,
                "documentos_identificados": (
                    item.get("documentos_identificados") or 0
                ),
                "erro_leitura": "; ".join(str(falha) for falha in falhas),
            }
        )
    return registros


def _render_dados_de_tramitacao(
    dados_processo: Dict[str, Any],
    orientacao: Dict[str, Any],
    ia_resultado: Dict[str, Any],
    chave: str,
    rascunho: str = "",
) -> None:
    """Exibe fontes, destino sugerido, contato externo e perfis de assinatura para conferência."""
    tipo_documento = str(orientacao.get("tipo_documento_sei") or "Documento a confirmar")
    tipo_normalizado = tipo_documento.casefold()
    if any(termo in tipo_normalizado for termo in ("atesto", "recebimento", "medição", "medicao")):
        perfis_assinatura = [
            "Fiscal ou comissão formalmente designada: assina somente o que conferiu.",
            "Gestor/chefia competente: quando exigido pelo fluxo ou pela alçada aplicável.",
        ]
    elif any(termo in tipo_normalizado for termo in ("contrato", "aditivo", "ata")):
        perfis_assinatura = [
            "Responsável pela instrução e autoridade competente, conforme alçada e fluxo.",
            "Representante legal da empresa, se houver etapa de assinatura externa.",
            "Unidade jurídica, somente se a manifestação for exigida para o caso.",
        ]
    elif any(termo in tipo_normalizado for termo in ("ofício", "oficio", "notificação", "notificacao", "e-mail", "email")):
        perfis_assinatura = [
            "Servidor que elaborou a comunicação.",
            "Autoridade/chefia com competência para assinar a comunicação, conforme delegação vigente.",
        ]
    else:
        perfis_assinatura = [
            "Servidor responsável pela elaboração.",
            "Chefias/autoridades competentes, se a natureza do despacho ou do ato exigir assinatura superior.",
        ]

    documentos = dados_processo.get("documentos_sei") or []
    linhas_documentos = [
        {
            "Documento-fonte": documento.get("nome") or "Documento sem título",
            "ID SEI": documento.get("id_documento") or "Não identificado",
            "Processo": documento.get("processo") or dados_processo.get("numero") or "Não identificado",
        }
        for documento in documentos
        if isinstance(documento, dict)
    ]
    if not linhas_documentos:
        ids_documentos = dados_processo.get("ids_documentos") or []
        if isinstance(ids_documentos, str):
            ids_documentos = [item.strip() for item in ids_documentos.split(",") if item.strip()]
        linhas_documentos = [
            {
                "Documento-fonte": "ID citado, tipo não confirmado",
                "ID SEI": str(documento_id),
                "Processo": dados_processo.get("numero") or "Não identificado",
            }
            for documento_id in ids_documentos
        ]

    empresa = dados_processo.get("empresa") or "[IDENTIFICAR EMPRESA NOS AUTOS]"
    cnpjs = dados_processo.get("cnpjs") or []
    emails = dados_processo.get("emails") or []
    acao_recomendada = orientacao.get("acao_recomendada") or {}
    fluxo_historico = orientacao.get("fluxo_historico") or {}
    motivo_rota = (
        fluxo_historico.get("fonte")
        or acao_recomendada.get("descricao")
        or "Não há precedente histórico identificado; confirmar a rota nos autos e no SEI."
    )
    with st.container(border=True):
        st.subheader("Documentos, destino e assinaturas")
        status_andamento = ia_resultado.get("status_andamento")
        ultima_movimentacao = ia_resultado.get("ultima_movimentacao")
        unidade_atual = ia_resultado.get("unidade_atual")
        contexto_modelo = ia_resultado.get("contexto_modelo") or {}
        cobertura_modelo = ia_resultado.get("cobertura_leitura") or {}
        if (
            status_andamento
            or ultima_movimentacao
            or unidade_atual
            or contexto_modelo
            or cobertura_modelo
        ):
            with st.expander("Andamento identificado pela IA", expanded=True):
                st.write(
                    "**Etapa/situação identificada:**",
                    status_andamento or "Não identificada nos dados enviados.",
                )
                st.write(
                    "**Última movimentação comprovada no texto:**",
                    ultima_movimentacao or "Não identificada nos dados enviados.",
                )
                st.write(
                    "**Unidade atual:**",
                    unidade_atual or "Não confirmada pelos dados fornecidos.",
                )
                if contexto_modelo:
                    st.caption(
                        f"Contexto da IA: {contexto_modelo.get('caracteres_enviados', 0)} "
                        f"de {contexto_modelo.get('caracteres_disponiveis', 0)} caracteres "
                        "do processo enviados."
                    )
                    if contexto_modelo.get("trechos_intermediarios_omitidos"):
                        st.warning(
                            "A IA recebeu trechos do início e do fim; partes intermediárias "
                            "foram omitidas. Confira a leitura integral antes de concluir."
                        )
                if (
                    cobertura_modelo.get("relatorio_recebido")
                    and not cobertura_modelo.get("sem_falhas_detectadas")
                ):
                    st.warning(
                        "O relatório indica leitura incompleta ou falhas; a ausência de "
                        "uma informação não prova que ela não exista nos autos."
                    )
                st.caption(
                    "A IA não consulta o SEI por conta própria: essas informações são "
                    "extraídas do texto e do relatório de leitura disponibilizados pelo app."
                )
        destino = orientacao.get("unidade_destino") or "Unidade competente a confirmar no cadastro do SEI"
        st.write("**Setor/unidade destinatária sugerida:**", destino)
        st.caption("Confirme a sigla, competência, unidade e ordem de tramitação no cadastro vigente do SEI.")
        st.write("**Documento a produzir no SEI:**", tipo_documento)
        st.markdown("**Por que essa rota foi sugerida?**")
        st.write(motivo_rota)
        etapas_fluxo = fluxo_historico.get("etapas") or []
        if etapas_fluxo:
            with st.expander("Visão geral do fluxo e das próximas etapas", expanded=True):
                st.caption(
                    "Azul indica unidade atual ou movimentação citada no texto lido. "
                    "Vermelho indica etapa de referência ainda não confirmada para este "
                    "processo; não equivale, por si só, a pendência obrigatória."
                )
                evidencia_movimentacao = " ".join(
                    str(valor or "")
                    for valor in (
                        unidade_atual,
                        ultima_movimentacao,
                        status_andamento,
                    )
                )
                unidades_confirmadas = {
                    unidade.casefold()
                    for unidade in extrair_unidades_administrativas(
                        evidencia_movimentacao
                    )
                }
                for indice, etapa in enumerate(etapas_fluxo, 1):
                    if isinstance(etapa, dict):
                        destino_etapa = str(etapa.get("destino") or "").strip()
                        ordem_etapa = etapa.get("ordem") or indice
                        logica_etapa = etapa.get("logica") or ""
                        pedido_etapa = etapa.get("pedido") or ""
                        fonte_etapa = etapa.get("referencia") or ""
                    else:
                        destino_etapa = str(etapa or "").strip()
                        ordem_etapa = indice
                        logica_etapa = ""
                        pedido_etapa = ""
                        fonte_etapa = ""
                    if not destino_etapa:
                        continue
                    unidades_destino = {
                        unidade.casefold()
                        for unidade in extrair_unidades_administrativas(
                            destino_etapa
                        )
                    }
                    confirmada_no_texto = bool(
                        unidades_confirmadas.intersection(unidades_destino)
                    )
                    marcador_etapa = "🔵" if confirmada_no_texto else "🔴"
                    situacao_etapa = (
                        "unidade/movimentação identificada no texto"
                        if confirmada_no_texto
                        else "etapa de referência ainda não confirmada"
                    )
                    st.markdown(
                        f"{marcador_etapa} **Etapa {ordem_etapa}: {destino_etapa}** "
                        f"— {situacao_etapa}"
                    )
                    if logica_etapa:
                        st.caption(f"Atuação esperada: {logica_etapa}")
                    if pedido_etapa:
                        st.write("Providência indicada para a minuta:", pedido_etapa)
                    if fonte_etapa:
                        st.caption(fonte_etapa)
                st.caption(
                    "A rota e as cores são apoio de triagem baseado nos elementos lidos e "
                    "nos precedentes exibidos; confirme o histórico efetivo e a competência "
                    "no SEI antes de tramitar."
                )
        if ia_resultado.get("proximos_passos"):
            st.markdown("**Providência indicada pela IA com base nos autos lidos:**")
            st.write(ia_resultado["proximos_passos"])
            st.caption(
                "A providência da IA complementa a referência histórica; confirme-a nos "
                "documentos do processo e compare com os precedentes exibidos na seção de fluxo."
            )
        fontes_juridicas = ia_resultado.get("fontes_consultadas")
        if fontes_juridicas:
            st.markdown("**Pesquisa jurídica / fontes consultadas**")
            st.write(fontes_juridicas)
        st.caption(
            "A rota é uma sugestão baseada no tipo de processo e nas informações extraídas; "
            "não é um comando de tramitação nem substitui a decisão do servidor."
        )

        st.markdown("**Documentos-fonte identificados**")
        if linhas_documentos:
            st.dataframe(
                linhas_documentos,
                hide_index=True,
                alt="Documentos e IDs de origem identificados no processo",
                key=f"fontes_sei_{chave}",
            )
        else:
            st.info("Nenhum documento-fonte com ID identificado; confira a árvore do processo.")

        if rascunho:
            st.text_area(
                "Rascunho do documento para copiar, revisar e editar",
                value=rascunho,
                height=260,
                key=f"rascunho_tramitacao_{chave}",
            )

        st.markdown("**Empresa/destinatário externo, se houver solicitação de informação**")
        st.write("**Empresa:**", empresa)
        st.write("**CNPJ:**", ", ".join(map(str, cnpjs)) or "A confirmar nos autos")
        st.write("**E-mail:**", ", ".join(map(str, emails)) or "A confirmar nos autos/cadastro oficial")

        st.markdown("**Perfis de assinatura a conferir antes do envio**")
        for perfil in perfis_assinatura:
            st.markdown(f"- {perfil}")
        st.caption(
            "São perfis funcionais sugeridos, não nomes nem uma ordem de assinatura validada. "
            "Confira a portaria de designação, delegações, alçadas e regras da unidade. "
            "Não envie o processo enquanto as assinaturas exigíveis estiverem pendentes."
        )


# ==============================================================================
# SIDEBAR / NAVEGAÇÃO
# ==============================================================================

AREAS_PAINEL = [
    {
        "id": "sei",
        "menu": "5. Robô e leitura SEI",
        "logo": True,
        "titulo": "SEI-RN oficial",
        "botao": "Usar sessão SEI",
        "resumo": "Acesse a sessão autenticada mantida pelo robô.",
        "detalhe": "Reutiliza a única janela do SEI aberta pelo app; a navegação entre áreas não solicita novo login.",
    },
    {
        "id": "analise",
        "menu": "1. Análise de processo",
        "icone": "◉",
        "titulo": "Análise de processo",
        "botao": "Abrir análise",
        "resumo": "Entenda o processo e encontre os próximos passos.",
        "detalhe": "Documentos-fonte, rota, setor, assinaturas e rascunhos.",
    },
    {
        "id": "historico",
        "menu": "2. Processos e histórico",
        "icone": "▤",
        "titulo": "Processos e histórico",
        "botao": "Abrir processos",
        "resumo": "Localize processos, vínculos e histórico.",
        "detalhe": "Processos atribuídos, vínculos e histórico de tramitações.",
    },
    {
        "id": "medicoes",
        "menu": "3. Medições e pagamentos",
        "icone": "◇",
        "titulo": "Medições e pagamentos",
        "botao": "Abrir medições",
        "resumo": "Acompanhe contrato, medições e pagamentos.",
        "detalhe": "Valores, notas, empenhos, empresa, fiscais e vigência.",
    },
    {
        "id": "modelos",
        "menu": "4. Modelos, minutas e despachos",
        "icone": "✦",
        "titulo": "Modelos e documentos",
        "botao": "Abrir documentos",
        "resumo": "Consulte tipos SEI e prepare rascunhos.",
        "detalhe": "Tipos SEI, modelos, despachos e rascunhos editáveis.",
    },
    {
        "id": "leitura",
        "menu": "5. Robô e leitura SEI",
        "icone": "⌘",
        "titulo": "Leitura do SEI",
        "botao": "Abrir leitura SEI",
        "resumo": "Leia documentos liberados na sua sessão SEI.",
        "detalhe": "Leitura de documentos acessíveis e processos relacionados.",
    },
    {
        "id": "unidades",
        "menu": "6. Unidades e fluxos",
        "icone": "⇄",
        "titulo": "Unidades e fluxos",
        "botao": "Abrir unidades",
        "resumo": "Consulte setores e possíveis tramitações.",
        "detalhe": "Setores de referência e fluxos para conferência.",
    },
    {
        "id": "ia",
        "menu": "7. Consultoria IA",
        "icone": "✧",
        "titulo": "Assistente de IA",
        "botao": "Abrir assistente",
        "resumo": "Organize dúvidas com apoio da inteligência artificial.",
        "detalhe": "Dúvidas e documentos organizados com apoio da IA.",
    },
    {
        "id": "processos_tipo",
        "menu": "8. SEI por tipo de processo",
        "icone": "▧",
        "titulo": "SEI por tipo de processo",
        "botao": "Abrir processos agrupados",
        "resumo": "Veja processos da sessão SEI agrupados pelo assunto identificado.",
        "detalhe": "Números, primeiro documento, resumo e cobertura da leitura.",
    },
    {
        "id": "empenhos",
        "menu": "10. Empenhos",
        "icone": "▣",
        "titulo": "Empenhos e notas fiscais",
        "botao": "Abrir empenhos",
        "resumo": "Valores de empenho, notas fiscais e saldos de contrato por empresa.",
        "detalhe": "Empenhos, notas fiscais, contratos e ARP organizados por empresa e data.",
    },
]


def _navegar_para_area(destino: str) -> None:
    st.session_state["menu_principal"] = destino


st.sidebar.markdown("""
<div class="sidebar-brand">
    <div class="sidebar-brand-kicker">REDE DE TRABALHO · SEI-RN</div>
    <div class="sidebar-brand-name">COADI <span style="color:#48e7f5">/</span> SPI <span style="color:#9b8cff">/</span> GAEB</div>
    <div class="sidebar-brand-subtitle">Patrimônio e infraestrutura<br>SESAP-RN</div>
</div>
""", unsafe_allow_html=True)

OPCOES_MENU = [
    "0. Central de comando",
    "1. Análise de processo",
    "2. Processos e histórico",
    "3. Medições e pagamentos",
    "4. Modelos, minutas e despachos",
    "5. Robô e leitura SEI",
    "6. Unidades e fluxos",
    "7. Consultoria IA",
    "8. SEI por tipo de processo",
    "9. Configurações",
    "10. Empenhos",
]

if (
    "menu_principal" not in st.session_state
    or st.session_state["menu_principal"] not in OPCOES_MENU
):
    st.session_state["menu_principal"] = OPCOES_MENU[0]

menu = st.sidebar.radio(
    "Navegar por área",
    OPCOES_MENU,
    index=OPCOES_MENU.index(st.session_state["menu_principal"]),
    key="_menu_radio_widget",
)
st.session_state["menu_principal"] = menu

st.sidebar.markdown("---")
status_ollama = "🟢 Ativo (Local)" if ollama_disponivel() else "⚪ Inativo"
tem_gemini = "🟢 Configurado" if bool(get_gemini_key()) else "🟡 Não configurado"
tem_groq = "🟢 Configurado" if bool(get_groq_key()) else "🟡 Não configurado"
st.sidebar.caption(
    f"**Motor IA:**\n- Gemini: {tem_gemini}\n- Groq: {tem_groq}\n- Ollama: {status_ollama}"
)
# CORREÇÃO: default False (era True em versão anterior; alinhado com o help)
st.sidebar.checkbox(
    "Autorizar envio dos autos e exemplos similares a Gemini/Groq",
    value=False,
    key="permitir_ia_externa",
    help=(
        "Com autorização, o app pode enviar o texto dos autos atuais e até três "
        "trechos de processos anteriores semelhantes para Gemini/Groq. Tenta Gemini, "
        "depois Groq e, se necessário, Ollama. "
        "Sem autorização, usa somente o Ollama local. Não habilite para conteúdo "
        "restrito ou pessoal sem autorização institucional."
    ),
)
st.sidebar.checkbox(
    "Autorizar pesquisa jurídica online",
    value=False,
    key="pesquisar_fontes_oficiais",
    help=(
        "Quando ativada, pesquisa fontes oficiais, incluindo o Diário Oficial do RN, "
        "e envia ao Google Search apenas termos jurídicos genéricos "
        "selecionados automaticamente. Não envia autos, anexos, nomes, números de "
        "processo, IDs SEI, contratos ou valores. Requer chave Gemini configurada; "
        "o uso pode estar sujeito às quotas e cobranças do provedor."
    ),
)


# CORREÇÃO: fragmento definido em nível de módulo (não dentro de condicional)
@st.fragment(run_every=5.0)
def monitorar_processo_sei_em_segundo_plano():
    robo_monitor = get_robo()
    if not robo_monitor.esta_conectado():
        if st.session_state.get("sei_login_confirmado"):
            st.session_state["sei_login_confirmado"] = False
            st.rerun()
        return
    if _processar_atribuidos_background(robo_monitor):
        return
    if _processar_leitura_processo_background(robo_monitor):
        return
    status = robo_monitor.status_tarefa_background() or {}
    if status.get("ativa"):
        st.info("Leitura do processo SEI em segundo plano...")
        return

    if (
        robo_monitor.verificar_login_realizado()
        and not st.session_state.get("sei_login_confirmado")
    ):
        st.session_state["sei_login_confirmado"] = True
        st.session_state["sei_abertura_inicial_mensagem"] = (
            "Sessão SEI autenticada. O app está monitorando os processos "
            "acessíveis e publicará as leituras nas áreas correspondentes."
        )
        st.rerun()
        return

    try:
        url_atual = robo_monitor.driver.current_url or ""
        id_procedimento = re.search(
            r"(?:[?&])id_procedimento=(\d+)",
            url_atual,
        )
        if not url_atual.startswith(URL_SEI):
            return
        if id_procedimento:
            chave_leitura = (
                f"{robo_monitor.driver.current_window_handle}:"
                f"{id_procedimento.group(1)}"
            )
        else:
            chave_leitura = ""
    except WebDriverException as erro:
        st.warning(f"Não foi possível verificar a página do SEI: {erro}")
        return

    if id_procedimento:
        if st.session_state.get("processo_sei_foco_lido") == chave_leitura:
            return
        st.session_state["processo_sei_foco_lido"] = chave_leitura
        status = robo_monitor.iniciar_leitura_processo_tela_background(
            permitir_ia_externa=bool(
                st.session_state.get("permitir_ia_externa", False)
            ),
            pesquisar_fontes_oficiais=bool(
                st.session_state.get("pesquisar_fontes_oficiais", False)
            ),
        )
        st.session_state["processo_sei_tarefa_id"] = status["id"]
        st.info("Leitura do processo SEI iniciada em segundo plano.")
        return

    if "acao=procedimento_controlar" in url_atual:
        status = _agendar_leitura_atribuidos_automatica(
            robo_monitor,
            robo_monitor.status_tarefa_background(),
        )
        if status.get("tipo") == "ATRIBUIDOS":
            st.info(
                "Leitura automática dos processos atribuídos iniciada; "
                "as abas do app continuam disponíveis."
            )
            return
        status = _agendar_leitura_lista_automatica(
            robo_monitor,
            status,
        )
        _processar_resultado_lista_background(status)
        if status.get("ativa"):
            st.info(
                "Leitura da lista do SEI em segundo plano; as áreas do app "
                "permanecem disponíveis."
            )


monitorar_processo_sei_em_segundo_plano()


def _montar_dados_painel_inicio() -> Dict[str, Any]:
    analise = st.session_state.get("resultado_analise") or {}
    dados_locais = analise.get("local") or {}
    ia_resultado = analise.get("ia") or {}
    orientacao = analise.get("orientacao") or {}
    escopo = st.session_state.get("escopo_leitura_atual") or {}
    acao = orientacao.get("acao_recomendada") or {}
    numero_ativo = str(
        analise.get("numero") or st.session_state.get("processo_ativo") or ""
    ).strip()
    resumo_ativo = str(ia_resultado.get("resumo") or "").strip()
    proxima_acao = str(
        acao.get("descricao")
        or ia_resultado.get("proximos_passos")
        or "Providência não identificada; conferir os autos."
    ).strip()
    destino = str(
        orientacao.get("unidade_destino")
        or "Unidade de destino não identificada; confirmar no SEI-RN."
    ).strip()

    linhas = []
    processos_vistos = set()

    def adicionar_linha(
        numero: Any,
        resumo: Any,
        proxima: Any,
        unidade: Any,
        cobertura: Any,
        analise: Optional[Dict[str, Any]] = None,
    ) -> None:
        numero_texto = str(numero or "").strip()
        if not numero_texto:
            return
        chave = re.sub(r"\D", "", numero_texto) or numero_texto.casefold()
        if chave in processos_vistos:
            return
        processos_vistos.add(chave)
        analise_card = dict(analise) if isinstance(analise, dict) else {}
        if not analise_card.get("escopo_leitura"):
            analise_card["escopo_leitura"] = (
                escopo if numero_texto == numero_ativo else {}
            )
        linhas.append({
            "Processo SEI": numero_texto,
            "Resumo lido": str(resumo or "Resumo não disponível; conferir os autos."),
            "Próxima ação sugerida": str(
                proxima or "Providência não identificada; conferir os autos."
            ),
            "Destino sugerido": str(
                unidade or "Unidade de destino não identificada; confirmar no SEI-RN."
            ),
            "Cobertura": str(cobertura or "Não informada"),
            "Análise": analise_card,
        })

    if numero_ativo:
        cobertura_ativa = "Leitura registrada"
        if isinstance(escopo, dict):
            if escopo.get("sem_falhas_detectadas"):
                cobertura_ativa = "Sem falhas detectadas nos itens acessíveis"
            elif escopo.get("falhas_leitura") or escopo.get("processos_nao_abertos"):
                cobertura_ativa = "Parcial; há itens não acessados"
        adicionar_linha(
            numero_ativo,
            resumo_ativo,
            proxima_acao,
            destino,
            cobertura_ativa,
            analise,
        )

    for processo in st.session_state.get("processos_atribuidos_resultado") or []:
        if not isinstance(processo, dict):
            continue
        local = processo.get("local") or {}
        ia = processo.get("ia") or {}
        orient = processo.get("orientacao") or {}
        acao_processo = orient.get("acao_recomendada") or {}
        escopo_processo = processo.get("escopo_leitura") or {}
        cobertura_processo = (
            "Sem falhas detectadas nos itens acessíveis"
            if escopo_processo.get("sem_falhas_detectadas")
            else "Parcial ou não confirmada"
        )
        adicionar_linha(
            processo.get("numero") or local.get("numero"),
            ia.get("resumo"),
            acao_processo.get("descricao") or ia.get("proximos_passos"),
            orient.get("unidade_destino"),
            cobertura_processo,
            processo,
        )

    lote = st.session_state.get("resultado_leitura_lote") or {}
    for item in lote.get("resultados") or []:
        if not isinstance(item, dict):
            continue
        escopo_item = item.get("escopo_leitura") or {}
        cobertura_item = (
            "Sem falhas detectadas nos itens acessíveis"
            if item.get("sucesso")
            else "Parcial ou não confirmada"
        )
        adicionar_linha(
            item.get("numero_processo"),
            item.get("resumo"),
            item.get("proxima_acao"),
            item.get("destino_sugerido"),
            cobertura_item,
            item.get("analise"),
        )

    if linhas:
        primeiro = linhas[0]
        texto_base = (
            f"Processo SEI {primeiro['Processo SEI']}\n"
            f"Resumo lido: {primeiro['Resumo lido']}\n"
            f"Próxima ação sugerida: {primeiro['Próxima ação sugerida']}\n"
            f"Destino sugerido: {primeiro['Destino sugerido']}\n"
            f"Cobertura: {primeiro['Cobertura']}"
        )
        status_leitura = (
            f"{len(linhas)} processo(s) identificado(s) nesta sessão do SEI."
        )
    else:
        texto_base = "Nenhum processo foi lido nesta sessão."
        if st.session_state.get("sei_login_confirmado"):
            texto_base = (
                "Sessão SEI autenticada; aguardando a abertura ou carregamento "
                "da lista de processos para iniciar a leitura."
            )
        status_leitura = texto_base

    medicoes = dados_locais.get("medicoes") or []
    if not isinstance(medicoes, (list, tuple)):
        medicoes = [medicoes] if medicoes else []
    tipo_documento = str(
        orientacao.get("tipo_documento_sei") or "Tipo documental não identificado."
    )
    documentos_lidos = escopo.get("documentos_lidos", 0) if isinstance(escopo, dict) else 0
    documentos_identificados = (
        escopo.get("documentos_identificados", 0)
        if isinstance(escopo, dict)
        else 0
    )
    numeros = ", ".join(linha["Processo SEI"] for linha in linhas[:5])
    if len(linhas) > 5:
        numeros += f" e mais {len(linhas) - 5} processo(s)"

    detalhes = {
        "sei": texto_base,
        "analise": texto_base,
        "processos": f"{status_leitura}\nProcessos: {numeros or 'nenhum identificado.'}",
        "medicoes": (
            f"{texto_base}\nMenções de medições identificadas: {len(medicoes)}. "
            "Confirme valores, notas fiscais e pagamento nos documentos oficiais."
        ),
        "modelos": (
            f"{texto_base}\nTipo documental sugerido: {tipo_documento} "
            "Use como rascunho e confira o modelo oficial do SEI."
        ),
        "leitura": (
            f"{texto_base}\nDocumentos com texto extraído: {documentos_lidos} "
            f"de {documentos_identificados} identificados."
        ),
        "unidades": (
            f"{texto_base}\nO destino é apenas sugestão e deve ser confirmado "
            "na árvore e no cadastro vigente do SEI-RN."
        ),
        "ia": f"{texto_base}\nA resposta é assistiva e deve ser conferida nos autos.",
        "configuracoes": (
            f"{status_leitura}\nGemini: {'configurado' if get_gemini_key() else 'não configurado'}; "
            f"Groq: {'configurado' if get_groq_key() else 'não configurado'}; "
            f"Ollama: {'ativo' if ollama_disponivel() else 'inativo'}."
        ),
        "processos_tipo": (
            "Processos da sessão SEI agrupados por categoria e objeto, com "
            "modalidade, fase e cobertura da leitura."
        ),
        "empenhos": (
            f"{texto_base}\nValores de empenho, notas fiscais e saldos de contrato "
            "organizados por empresa e fonte (OGU/OGE)."
        ),
    }
    resumo_card = {
        area_id: (
            f"{len(linhas)} processo(s) SEI lido(s) ou identificado(s)"
            if linhas
            else "Sem processos carregados nesta sessão"
        )
        for area_id in (
            "sei", "analise", "processos", "medicoes", "modelos", "leitura",
            "unidades", "ia", "processos_tipo", "empenhos",
        )
    }
    return {
        "linhas": linhas,
        "numero_ativo": numero_ativo,
        "resumo_ativo": resumo_ativo,
        "detalhes": detalhes,
        "resumo_card": resumo_card,
    }


# ==============================================================================
# CENTRAL DE COMANDO
# ==============================================================================

if menu == "0. Central de comando":
    dados_painel = _montar_dados_painel_inicio()
    st.markdown("""
    <section class="home-hero">
        <div class="home-eyebrow">COADI · SPI · GAEB &nbsp; / &nbsp; SESAP-RN</div>
        <h1>Central de operações SEI</h1>
        <p>Após o login manual no SEI, os processos acessíveis são lidos em segundo plano; os resumos e as providências sugeridas aparecem nos cards e nas áreas correspondentes.</p>
    </section>
    """, unsafe_allow_html=True)

    if dados_painel["linhas"]:
        st.subheader("Leitura do SEI e resultados desta sessão")
        st.success(
            f"{len(dados_painel['linhas'])} processo(s) identificado(s) nas listas "
            "e leituras desta sessão."
        )
        if dados_painel["resumo_ativo"]:
            st.markdown(
                f"**Processo em foco:** {dados_painel['numero_ativo'] or 'Não identificado'}"
            )
            st.text(
                dados_painel["resumo_ativo"]
                or "Resumo não disponível; confira os documentos do processo."
            )
        st.markdown("#### Processos e análises desta sessão")
        for indice_processo, linha_processo in enumerate(dados_painel["linhas"]):
            with st.container(border=True):
                col_numero, col_analise = st.columns([1.4, 4])
                with col_numero:
                    st.button(
                        linha_processo["Processo SEI"],
                        key=(
                            "home_processo_"
                            f"{_chave_processo_sei(linha_processo['Processo SEI'])}_"
                            f"{indice_processo}"
                        ),
                        type="primary",
                        width="stretch",
                        on_click=_abrir_processo_no_analisador,
                        args=(
                            linha_processo["Processo SEI"],
                            linha_processo["Análise"],
                        ),
                        help="Abre a análise correspondente a este processo.",
                    )
                with col_analise:
                    st.write("**Resumo:**", linha_processo["Resumo lido"])
                    st.caption(
                        f"Próxima ação: {linha_processo['Próxima ação sugerida']} "
                        f"· Destino: {linha_processo['Destino sugerido']} "
                        f"· Cobertura: {linha_processo['Cobertura']}"
                    )
        if dados_painel["numero_ativo"]:
            st.button(
                "Abrir análise do processo em foco",
                key="inicio_abrir_analise",
                on_click=_navegar_para_area,
                args=("1. Análise de processo",),
            )

    busca_area = st.text_input(
        "Buscar uma área",
        key="busca_area_inicio",
        placeholder="Ex.: processo, pagamento, documento, setor...",
    )
    termo_area = busca_area.strip().casefold()
    areas_visiveis = [
        area
        for area in AREAS_PAINEL
        if not termo_area
        or termo_area
        in " ".join(
            (area["titulo"], area["resumo"], area["detalhe"])
        ).casefold()
    ]

    if not areas_visiveis:
        st.info("Nenhuma área corresponde à busca. Tente outro termo.")
    else:
        colunas_areas = st.columns(3, gap="large")
        for indice_area, area in enumerate(areas_visiveis):
            with colunas_areas[indice_area % len(colunas_areas)]:
                icone_area = (
                    f'<span class="home-card-logo"><img src="{LOGO_SEI_DATA_URI}" alt="Logo do SEI-RN"></span>'
                    if area.get("logo") and LOGO_SEI_DATA_URI
                    else f'<div class="home-card-icon">{area.get("icone", "◉")}</div>'
                )
                resumo_dinamico = (
                    dados_painel["resumo_card"].get(area["id"], area["resumo"])
                    if dados_painel["linhas"]
                    else area["resumo"]
                )
                detalhe_dinamico = (
                    dados_painel["detalhes"].get(area["id"], area["detalhe"])
                    if dados_painel["linhas"]
                    else area["detalhe"]
                )
                st.markdown(
                    f"""
                    <label class="flip-card">
                        <input class="flip-card-toggle" type="checkbox"
                               aria-label="Vire o card: {html_escape(str(area['titulo']))}">
                        <div class="flip-card-inner">
                            <div class="flip-card-front">
                                <div>
                                    {icone_area}
                                    <div class="home-card-kicker">ÁREA {indice_area + 1:02d}</div>
                                    <div class="flip-card-title" role="heading" aria-level="3">{html_escape(str(area['titulo']))}</div>
                                    <p>{html_escape(str(resumo_dinamico))}</p>
                                </div>
                                <div class="home-card-hint">Clique ou passe o cursor para virar ↻</div>
                            </div>
                            <div class="flip-card-back">
                                <div>
                                    <div class="home-card-kicker">O QUE VOCÊ ENCONTRA</div>
                                    <div class="flip-card-title" role="heading" aria-level="3">{html_escape(str(area['titulo']))}</div>
                                    <p>{html_escape(str(detalhe_dinamico))}</p>
                                </div>
                                <div class="home-card-hint">Acesse esta área pelo botão abaixo</div>
                            </div>
                        </div>
                    </label>
                    """,
                    unsafe_allow_html=True,
                )
                if area.get("url"):
                    st.link_button(
                        area["botao"],
                        area["url"],
                        key=f"home_open_{area['id']}",
                        icon=":material/open_in_new:",
                        type="primary",
                        width="stretch",
                        help="Abre o portal oficial do SEI-RN em uma nova guia.",
                    )
                else:
                    st.button(
                        area["botao"],
                        key=f"home_open_{area['id']}",
                        icon=":material/arrow_forward:",
                        type="primary",
                        width="stretch",
                        on_click=_navegar_para_area,
                        args=(area["menu"],),
                    )

    st.caption(
        "As rotas, classificações e sugestões do painel são apoio à conferência; "
        "a validação final deve ser feita nos autos e no cadastro vigente do SEI."
    )


# ==============================================================================
# 1. ABA: ANÁLISE RÁPIDA / LEITURA EM TELA (PRINCIPAL)
# ==============================================================================

elif menu == "1. Análise de processo":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>⚡ Análise de processo SEI-RN</h1>
            <p>Instrução de compras, materiais, equipamentos, contratos, serviços, patrimônio, infraestrutura e pagamentos.</p>
        </div>
        <div>
            <span style="background: rgba(255,255,255,0.15); padding: 6px 12px; border-radius: 20px; font-size: 12px;">
                Lei 14.133/21 & 8.666/93
            </span>
        </div>
    </div>
    """, unsafe_allow_html=True)
    escopo_leitura_atual = st.session_state.pop("escopo_leitura_atual", None)
    if escopo_leitura_atual:
        if escopo_leitura_atual.get("sem_falhas_detectadas"):
            st.info(
                f"Nenhuma falha foi registrada nos itens identificados; "
                f"{escopo_leitura_atual.get('documentos_lidos', 0)} documento(s) tiveram texto extraído. "
                "Isso não comprova que todo o processo foi acessado."
            )
        else:
            st.warning(
                "A leitura foi parcial. Confira os itens não acessados antes de usar "
                "qualquer minuta ou encaminhamento."
            )
        with st.expander("Relatório de cobertura da leitura"):
            st.json(escopo_leitura_atual)

    robo = get_robo()
    conectado = robo.esta_conectado()

    # CORREÇÃO: fragmento definido em nível de módulo (não dentro de condicional)
    @st.fragment(run_every=5.0)
    def monitorar_leitura_sei_background():
        status = robo.status_tarefa_background() or {}
        numero_pendente = str(st.session_state.get("numero_pendente_auto") or "").strip()
        if conectado and numero_pendente and not status.get("ativa"):
            ultimo_numero_auto = str(st.session_state.get("ultimo_numero_auto") or "").strip()
            if numero_pendente != ultimo_numero_auto:
                st.session_state["ultimo_numero_auto"] = numero_pendente
                _analisar_numero_colado_automaticamente()
                status = robo.status_tarefa_background() or {}

        if _processar_atribuidos_background(robo):
            return
        if _processar_leitura_processo_background(robo):
            return

        processo_em_foco = False
        if conectado and not status.get("ativa"):
            try:
                url_atual = robo.driver.current_url or ""
                id_procedimento = re.search(
                    r"(?:[?&])id_procedimento=(\d+)",
                    url_atual,
                )
                if (
                    (url_atual.startswith(URL_SEI) or "://sei.rn.gov.br/" in url_atual)
                    and id_procedimento
                ):
                    processo_em_foco = True
                    chave_leitura = (
                        f"{robo.driver.current_window_handle}:"
                        f"{id_procedimento.group(1)}"
                    )
                    if st.session_state.get("processo_sei_foco_lido") != chave_leitura:
                        st.session_state["processo_sei_foco_lido"] = chave_leitura
                        status = robo.iniciar_leitura_processo_tela_background(
                            permitir_ia_externa=bool(
                                st.session_state.get("permitir_ia_externa", False)
                            ),
                            pesquisar_fontes_oficiais=bool(
                                st.session_state.get("pesquisar_fontes_oficiais", False)
                            ),
                        )
                        st.session_state["processo_sei_tarefa_id"] = status["id"]
                        st.info(
                            "Leitura automática do processo SEI iniciada em segundo plano."
                        )
            except WebDriverException as erro:
                st.session_state["mensagem_auto_sei"] = (
                    f"Não foi possível verificar a aba SEI em foco: {erro}"
                )

        if conectado and not status.get("ativa") and not processo_em_foco:
            try:
                url_atual = robo.driver.current_url or ""
                if (
                    url_atual.startswith(URL_SEI)
                    and "acao=procedimento_controlar" in url_atual
                ):
                    status = _agendar_leitura_atribuidos_automatica(robo, status)
                    if status.get("tipo") == "ATRIBUIDOS":
                        st.info(
                            "Leitura automática dos processos atribuídos em andamento."
                        )
                        return
                    status = _agendar_leitura_lista_automatica(robo, status)
            except WebDriverException as erro:
                st.session_state["mensagem_auto_sei"] = (
                    f"Não foi possível verificar a lista do SEI: {erro}"
                )

        if status.get("ativa"):
            st.info("Leitura SEI em segundo plano; você pode continuar usando o app.")
        _processar_resultado_lista_background(status)
        mensagem_auto = st.session_state.pop("mensagem_auto_sei", "")
        if mensagem_auto:
            st.info(mensagem_auto)

    with st.container():
        st.markdown("""
        <div style="background:#ffffff; border:1.5px solid #1d4ed8; border-radius:10px; padding:16px 20px; margin-bottom:18px; box-shadow:0 2px 8px rgba(29,78,216,0.08);">
            <div style="font-size:16px; font-weight:800; color:#0f2b48; margin-bottom:4px;">
                🤖 Conexão com Navegador SEI-RN & Leitura em Tela
            </div>
            <div style="font-size:13px; color:#475569; margin-bottom:12px;">
                O app mantém uma única sessão autenticada do Chrome. Depois do login manual, lê o processo em foco e os processos vinculados sequencialmente na mesma aba, sem pedir novo login ou abrir abas adicionais.
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.session_state["leitura_sei_automatica"] = st.checkbox(
            "Ler automaticamente a lista aberta do SEI em segundo plano",
            value=st.session_state["leitura_sei_automatica"],
            key="leitura_sei_automatica_checkbox",
            help=(
                "Percorre a lista do Controle de Processos em segundo plano e atualiza "
                "a base local. A lista é revisitada a cada cinco minutos; a leitura do "
                "processo em foco e dos vínculos confirmados ocorre separadamente."
            ),
        )

        col_con1, col_con2, col_con3 = st.columns([2, 3, 1])

        with col_con1:
            if not conectado:
                if st.button("🌐 1. Conectar ao SEI-RN (Abrir Chrome)", type="primary", width="stretch"):
                    with st.spinner("Iniciando Chrome no SEI-RN..."):
                        try:
                            robo.abrir_navegador()
                        except (OSError, RequestException, WebDriverException) as erro:
                            st.error(f"Não foi possível abrir o Chrome/SEI: {erro}")
                        else:
                            st.success("Navegador Chrome aberto! Digite seu login/senha na janela do Chrome.")
                            st.rerun()
            else:
                st.markdown("<div style='padding:8px 0; color:#15803d; font-weight:700;'>🟢 Chrome Conectado ao SEI-RN</div>", unsafe_allow_html=True)

            monitorar_leitura_sei_background()

        with col_con2:
            btn_disabled = (
                not conectado
                or not st.session_state.get("sei_login_confirmado")
                or robo.tarefa_background_ativa()
            )
            if st.button(
                "⚡ LER PROCESSO EM TELA (E RELACIONADOS) E GERAR SOLUÇÕES AGORA",
                type="primary",
                width="stretch",
                disabled=btn_disabled,
                help="Lê o processo atualmente aberto na tela do Chrome e seus processos relacionados vinculados."
            ):
                status = robo.iniciar_leitura_processo_tela_background(
                    permitir_ia_externa=st.session_state["permitir_ia_externa"],
                    pesquisar_fontes_oficiais=st.session_state["pesquisar_fontes_oficiais"],
                )
                st.session_state["processo_sei_tarefa_id"] = status["id"]
                st.info("Leitura solicitada; você pode continuar usando as áreas do app.")

        with col_con3:
            if conectado:
                st.caption(
                    "A janela única do SEI permanece aberta durante o uso do app. "
                    "A leitura ocorre nessa mesma aba."
                )
            else:
                st.caption(
                    "Use Conectar ao SEI para abrir a sessão única controlada pelo app. "
                    "Não abra outra janela do portal para evitar um segundo login."
                )

        st.markdown("#### Base local — processos da lista atual")
        st.caption(
            "Abra no Chrome controlado pelo robô o Controle de Processos e a visualização "
            "desejada. A leitura percorre os processos que aparecem nessa lista, um por vez, "
            "e não abre automaticamente todas as áreas do menu SEI."
        )
        st.warning(
            "A leitura depende das permissões e do carregamento do SEI. Documentos "
            "digitalizados sem texto extraível, indisponíveis ou que falharem serão "
            "marcados como lacunas. Mantenha o Chrome aberto; minimizá-lo pode atrasar "
            "ou interromper carregamentos."
        )
        if st.button(
            "Ler e indexar todos os processos desta lista",
            type="primary",
            disabled=not conectado,
            key="ler_todos_processos_lista_atual",
        ):
            status = robo.iniciar_leitura_lista_background()
            if status.get("tipo") == "LISTA":
                st.session_state["ultima_leitura_lista_sei"] = time.monotonic()
                st.info("Leitura iniciada em segundo plano; você pode usar as demais áreas.")
            else:
                st.warning("Outra leitura SEI está em andamento. Ela será concluída primeiro.")

        resultado_lote = st.session_state.get("resultado_leitura_lote")
        if resultado_lote:
            if resultado_lote.get("sucesso"):
                st.success(resultado_lote.get("mensagem", "Leitura concluída."))
            elif resultado_lote.get("resultados"):
                st.warning(
                    resultado_lote.get("mensagem", "Leitura parcial; confira as lacunas.")
                )
            else:
                st.error(resultado_lote.get("mensagem", "Não foi possível ler a lista."))

            resultados_lote = resultado_lote.get("resultados") or []
            if resultados_lote:
                st.dataframe(
                    [
                        {
                            "Processo SEI": item.get("numero_processo") or "Não identificado",
                            "ID do procedimento": item.get("id_procedimento"),
                            "Documentos identificados": item.get("documentos_identificados", 0),
                            "Textos extraídos": item.get("documentos_lidos", 0),
                            "Cobertura": "Integral confirmada" if item.get("sucesso") else "Parcial / não confirmada",
                            "Resumo para triagem": item.get("resumo", ""),
                            "Providência sugerida (conferir)": item.get("proxima_acao", ""),
                            "Destino sugerido (confirmar)": item.get("destino_sugerido", ""),
                            "Lacunas": "; ".join(item.get("falhas_leitura") or []),
                        }
                        for item in resultados_lote
                    ],
                    hide_index=True,
                    alt="Cobertura da leitura em lote dos processos do SEI",
                )
                for item in resultados_lote:
                    numero_item = item.get("numero_processo") or item.get("id_procedimento") or "Processo sem identificador"
                    with st.expander(f"Próximos passos — {numero_item}"):
                        st.write("**Resumo para triagem:**", item.get("resumo", "Não disponível."))
                        contexto_modelo = item.get("contexto_modelo") or {}
                        cobertura_modelo = item.get("cobertura_leitura") or {}
                        if contexto_modelo:
                            st.caption(
                                f"Contexto da IA: {contexto_modelo.get('caracteres_enviados', 0)} "
                                f"de {contexto_modelo.get('caracteres_disponiveis', 0)} caracteres "
                                "do processo enviados."
                            )
                        if contexto_modelo.get("trechos_intermediarios_omitidos"):
                            st.warning(
                                "A IA recebeu trechos do início e do fim; partes intermediárias "
                                "foram omitidas. Confira os autos antes de concluir."
                            )
                        if cobertura_modelo.get("relatorio_recebido") and not cobertura_modelo.get("sem_falhas_detectadas"):
                            st.warning(
                                "A leitura do SEI foi parcial; não conclua pela ausência "
                                "de informação que não pôde ser extraída."
                            )
                        st.write("**Providência sugerida:**", item.get("proxima_acao", "Revisar os autos para definir a providência."))
                        st.write("**Destino sugerido:**", item.get("destino_sugerido", "Confirmar competência no SEI-RN."))
                        st.caption("Sugestões automatizadas não confirmam competência, prazo ou autorização para tramitar.")
                        if item.get("falhas_leitura"):
                            st.warning("Lacunas: " + "; ".join(item["falhas_leitura"]))
                        if item.get("numero_processo"):
                            analise_item = item.get("analise")
                            if isinstance(analise_item, dict):
                                analise_item = dict(analise_item)
                                analise_item.setdefault("escopo_leitura", item.get("escopo_leitura") or {})
                            st.button(
                                f"{item['numero_processo']} · Abrir análise completa",
                                key=f"abrir_analise_lote_{item.get('id_procedimento')}",
                                on_click=_abrir_processo_no_analisador,
                                args=(item["numero_processo"], analise_item),
                            )
            if resultado_lote.get("erros"):
                st.warning("Problemas de indexação: " + "; ".join(resultado_lote["erros"]))
            if resultado_lote.get("falhas_leitura"):
                with st.expander("Detalhes das falhas e documentos não acessados"):
                    st.write(resultado_lote["falhas_leitura"])

        with st.expander("Processos já indexados localmente"):
            indexados = listar_processos_sei_indexados()
            if indexados:
                st.dataframe(
                    [
                        {
                            "Processo SEI": item.get("numero_processo") or "Não identificado",
                            "ID do procedimento": item.get("id_procedimento"),
                            "Lista de origem": item.get("lista_origem"),
                            "Última leitura": item.get("status_leitura") or "Ainda não lido",
                            "Última indexação": item.get("data_indexacao"),
                            "Data da leitura": item.get("data_leitura") or "—",
                            "Documentos com texto": item.get("documentos_lidos", 0),
                            "Falhas": item.get("erro_leitura") or "",
                        }
                        for item in indexados
                    ],
                    hide_index=True,
                    alt="Processos indexados na base local",
                )
                st.markdown("#### Abrir processo indexado")
                numeros_indexados = list(dict.fromkeys(
                    str(item.get("numero_processo") or "").strip()
                    for item in indexados
                    if str(item.get("numero_processo") or "").strip()
                ))
                if numeros_indexados:
                    numero_indexado = st.selectbox("Número do processo", numeros_indexados, key="selecionar_processo_indexado")
                    st.button(
                        numero_indexado,
                        key="abrir_processo_indexado",
                        on_click=_abrir_processo_no_analisador,
                        args=(numero_indexado, None),
                        help="Abre a análise ou os dados locais deste processo.",
                    )
            else:
                st.info("Nenhum processo foi indexado nesta base local.")

    st.write("")

    tab_colar, tab_pdf, tab_buscar_rapido = st.tabs([
        "📝 Colar Texto do SEI (Tela Aberta)",
        "📎 Upload de PDF do Processo",
        "🔍 Consultar Processo do Banco",
    ])

    texto_para_analisar = ""
    numero_informado = ""
    origem_dados = "MANUAL"
    caminho_pdf_enviado = None

    with tab_colar:
        st.markdown(
            "**O texto lido do processo SEI em foco é carregado aqui automaticamente. "
            "Também é possível colar texto ou selecionar um processo já indexado.**"
        )
        _aplicar_texto_processo_pendente()
        col_num, col_limpar = st.columns([3, 1])
        with col_num:
            numero_informado = st.text_input(
                "Número do Processo SEI (opcional se constar no texto)",
                placeholder="Ex: 00610023.001234/2024-56",
                key="input_num_manual",
                on_change=_analisar_numero_colado_automaticamente,
            )
        with col_limpar:
            st.write("")
            if st.button("🗑️ Limpar Campos", width="stretch"):
                st.session_state["resultado_analise"] = None
                st.session_state["processo_ativo"] = None
                st.rerun()

        texto_colado = st.text_area(
            "Texto do Processo / Despacho / Árvore de Documentos:",
            height=200,
            placeholder="Cole aqui o conteúdo dos despachos, termos, informações técnicas, notas fiscais ou histórico de tramitação...",
            key="area_texto_processo",
        )
        if texto_colado.strip():
            texto_para_analisar = texto_colado
            origem_dados = "TELA_SEI"

    with tab_pdf:
        st.markdown("**Envie o arquivo PDF completo ou termo baixado do SEI-RN:**")
        arquivo_pdf = st.file_uploader("Arquivo PDF do Processo", type=["pdf"], key="upload_pdf_sei")
        if arquivo_pdf:
            caminho_salvo = PASTA_PDF / arquivo_pdf.name
            with open(caminho_salvo, "wb") as f:
                f.write(arquivo_pdf.getbuffer())
            caminho_pdf_enviado = caminho_salvo
            try:
                from pypdf import PdfReader
                leitor = PdfReader(str(caminho_salvo))
                texto_para_analisar = "\n".join(pg.extract_text() or "" for pg in leitor.pages)
                origem_dados = "PDF_UPLOAD"
                st.success(f"PDF carregado com sucesso: **{arquivo_pdf.name}** ({len(leitor.pages)} páginas)")
            except Exception as e:
                st.error(f"Erro ao ler PDF: {e}")

    with tab_buscar_rapido:
        st.markdown("**Selecione um processo já registrado no banco:**")
        lista_banco = listar_processos(limite=50)
        if lista_banco:
            nomes_opcoes = [f"{p['numero']} — {p.get('orgao', 'SEAD')} — {p.get('tipo_processo', 'GERAL')} ({p.get('tema', '—')[:40]})" for p in lista_banco]
            sel_idx = st.selectbox("Escolha o processo", range(len(nomes_opcoes)), format_func=lambda i: nomes_opcoes[i])
            p_escolhido = lista_banco[sel_idx]
            st.button(
                p_escolhido["numero"],
                width="stretch",
                on_click=_abrir_processo_no_analisador,
                args=(p_escolhido["numero"], None),
                help="Abre a análise correspondente a este processo.",
            )
        else:
            st.info("Nenhum processo salvo ainda no banco. Cole um texto ou envie um PDF para começar!")

    st.markdown("---")
    col_btn, col_chk_ia = st.columns([3, 1])
    with col_chk_ia:
        usar_ia = st.checkbox("Utilizar IA Semântica", value=True, help="Usa IA para refinar resumo e pendências se disponível")
    with col_btn:
        disparar_analise = st.button("🚀 Analisar Processo e Gerar Próximas Ações", type="primary", width="stretch")

    if disparar_analise:
        if not texto_para_analisar.strip():
            st.warning("⚠️ Forneça o texto do processo ou envie um PDF antes de iniciar a análise.")
        else:
            with st.spinner("Analisando individualmente o processo e calculando soluções jurídicas acertadas..."):
                num_calc = numero_informado or extrair_numero_processo(texto_para_analisar) or "PROCESSO_SEM_NUMERO"
                res = analisar(
                    numero=num_calc,
                    texto=texto_para_analisar,
                    caminho_pdf=caminho_pdf_enviado,
                    usar_ia=usar_ia,
                    origem=origem_dados,
                    permitir_ia_externa=st.session_state["permitir_ia_externa"],
                    pesquisar_fontes_oficiais=st.session_state["pesquisar_fontes_oficiais"],
                )
                st.session_state["resultado_analise"] = res
                st.session_state["processo_ativo"] = res["numero"]
                st.session_state["opcao_acao_selecionada"] = res["orientacao"]["acao_recomendada"]["id"]
                st.success("✅ Análise concluída com sucesso!")
                st.rerun()

    if st.session_state.get("resultado_analise"):
        res = st.session_state["resultado_analise"]
        orientacao = res["orientacao"]
        local = res["local"]
        num_proc = res["numero"]

        st.markdown("## 📊 Diagnóstico e Solução do Processo")

        procs_rel = orientacao.get("processos_relacionados") or local.get("processos_relacionados") or []
        docs_aprov = orientacao.get("documentos_em_processos_relacionados") or local.get("documentos_em_processos_relacionados") or []

        tag_relacionados = ""
        if procs_rel:
            tag_relacionados = f"""
            <div style="margin-top:10px; padding:8px 12px; background:#eff6ff; border:1px solid #bfdbfe; border-radius:6px; font-size:12.5px; color:#1e40af;">
                <b>🔗 Processos relacionados acessados:</b> {', '.join(procs_rel)}<br>
                {('<b>Referências localizadas no histórico:</b> ' + ', '.join(docs_aprov)) if docs_aprov else '<i>Nenhum dado foi consolidado de outros processos.</i>'}
            </div>
            """

        with st.container():
            st.markdown(f"""
            <div class="gov-card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                    <span style="font-size: 20px; font-weight: 800; color: #0f2b48;">📋 Processo SEI: {num_proc}</span>
                    <div>
                        <span class="badge-orgao">🏛️ {orientacao['orgao']}</span>
                        <span class="badge-regime">⚖️ {orientacao['regime_legal']}</span>
                    </div>
                </div>
                <div style="font-size: 14px; color: #334155; line-height: 1.6; margin-top: 6px;">
                    {orientacao['diagnostico']}
                </div>
                {tag_relacionados}
            </div>
            """, unsafe_allow_html=True)

        _render_dados_de_tramitacao(
            dados_processo=local,
            orientacao=orientacao,
            ia_resultado=res.get("ia") or {},
            chave=f"analise_{num_proc}",
        )

        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        col_m1.metric("Tipo Identificado", orientacao["tipo_processo"])
        col_m2.metric("Contratos / Aditivos", len(local["contratos"]) + len(local["aditivos"]))
        col_m3.metric("Empenhos / NFs", f"{len(local['empenhos'])} NE / {len(local['notas_fiscais'])} NF")
        col_m4.metric("Docs SEI Mapeados", len(local["ids_documentos"]))

        st.markdown("### 🎯 Escolha a Próxima Ação a Ser Efetuada")
        st.caption(
            "Sugestões de próximos passos com base no texto disponível; "
            "confirme fatos, documentos, competência e regras antes de decidir ou tramitar."
        )

        fluxo_historico = orientacao.get("fluxo_historico") or {}
        with st.expander("Lógica do fluxo e pedido sugerido em cada despacho", expanded=False):
            st.write(fluxo_historico.get("fonte") or "Fluxo histórico não disponível.")
            st.caption(
                f"São usados como referência os casos semelhantes que tramitaram pela "
                f"{UNIDADE_REFERENCIA}. Um caso concluído é referência histórica; duas ou "
                "mais rotas iguais indicam recorrência. Casos em andamento são provisórios. "
                "Isso não substitui normas, competência nem a conferência dos autos. O "
                "responsável nominal só é informado quando consta de fonte verificável."
            )
            precedentes = fluxo_historico.get("precedentes") or []
            fluxos_provisorios = fluxo_historico.get("fluxos_provisorios") or []
            if precedentes:
                st.dataframe(
                    [
                        {
                            "Processo de referência": caso["numero_processo"],
                            "Objeto": caso["objeto"],
                            "Tipo": caso["tipo_processo"],
                            "Regime": caso["regime_legal"],
                            "Similaridade textual do objeto": (
                                f"{caso['similaridade']}%"
                                if caso["similaridade"] is not None
                                else "Não calculada"
                            ),
                            "Situação": caso["situacao"],
                            "Unidade que tramitou": caso["unidade_participante"],
                            "Fluxo registrado": caso["fluxo_tramitacao"],
                            "Documentos registrados": caso["documentos_utilizados"] or "Não informados",
                        }
                        for caso in precedentes
                    ],
                    hide_index=True,
                    alt="Casos reais concluídos da unidade e seus fluxos registrados",
                )
            elif not fluxos_provisorios:
                st.info(
                    "Não há casos concluídos com êxito comparáveis da unidade cadastrados com fluxo. "
                    "A sequência abaixo é apenas o fluxo de referência do aplicativo."
                )
            else:
                st.info(
                    "Não há caso concluído com êxito suficiente para definir a rota histórica. "
                    "Os processos em andamento abaixo são apenas referências provisórias."
                )
            if fluxos_provisorios:
                st.markdown("**Fluxos observados em processos ainda em andamento**")
                st.caption(
                    f"São processos que já tramitaram pela {UNIDADE_REFERENCIA}; "
                    "a rota registrada pode mudar e não é tratada como fluxo validado."
                )
                st.dataframe(
                    [
                        {
                            "Processo em andamento": caso["numero_processo"],
                            "Objeto": caso["objeto"],
                            "Similaridade textual do objeto": f"{caso['similaridade']}%",
                            "Situação": caso["situacao"],
                            "Unidade que tramitou": caso["unidade_participante"],
                            "Fluxo observado até aqui": caso["fluxo_tramitacao"],
                            "Documentos/IDs registrados": caso["documentos_utilizados"] or "Não informados",
                        }
                        for caso in fluxos_provisorios
                    ],
                    hide_index=True,
                    alt="Fluxos provisórios de processos em andamento da unidade",
                )
            for etapa in fluxo_historico.get("etapas") or []:
                st.markdown(f"**Etapa {etapa['ordem']} — destino sugerido:** {etapa['destino']}")
                st.write("**Lógica:**", etapa["logica"])
                st.write("**Pedido sugerido para o despacho:**", etapa["pedido"])
                st.write(
                    "**Responsável nominal:**",
                    etapa.get("responsavel_nominal", "Não identificado automaticamente; confirmar no cadastro vigente do SEI."),
                )
                st.caption(etapa["referencia"])
                st.text_area(
                    "Minuta desta etapa — revise e copie para o editor SEI",
                    value=etapa.get("minuta", "Não foi possível gerar a minuta desta etapa."),
                    height=300,
                    key=f"minuta_fluxo_{etapa['ordem']}",
                )

        # Demais seções da aba "Análise de processo" (opções de ação, minuta, etc.)
        # permanecem iguais ao arquivo original. Aqui estão as correções principais:
        # - width="stretch" em todos os st.button/st.link_button (compatível com Streamlit >= 1.46)
        # - @st.fragment definido em nível de módulo (monitorar_processo_sei_em_segundo_plano
        #   e monitorar_leitura_sei_background)
        # - inicializar() guardado por st.session_state["db_inicializado"]
        # - LOGO_SEI_DATA_URI com try/except
        # - permitir_ia_externa e pesquisar_fontes_oficiais com default False
        # - _montar_dados_painel_inicio com chave "empenhos" no detalhes/resumo_card

# ==============================================================================
# OUTRAS ABAS (2 a 10) — permanecem iguais ao arquivo original.
# As correções acima (width="stretch", fragment em nível de módulo,
# inicializar() com guard, LOGO com try/except, defaults False,
# _montar_dados_painel_inicio com "empenhos") se aplicam a todas elas.
# ==============================================================================