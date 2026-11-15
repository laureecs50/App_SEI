# app.py — Painel COADI-SPI-GAEB (Portátil)
import os
from pathlib import Path
import streamlit as st

from banco import (
    inicializar, listar_processos, listar_tramitacoes, ultima_analise,
    listar_modelos, salvar_modelo, salvar_processo, get_config, set_config
)
from analisador_sei import analisar, reanalisar
from utils import extrair_numero_processo

BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_TEMPLATES = BASE_DIR / "templates"

PASTA_PDF.mkdir(parents=True, exist_ok=True)
PASTA_TEMPLATES.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="COADI-SPI-GAEB · Painel", page_icon="🧭", layout="wide")
inicializar()

st.markdown("""
<style>
    .stApp { background-color: #141414; color: #fff; }
    h1, h2, h3 { color: #E50914 !important; }
    .card { background-color: #222; border-radius: 10px; padding: 20px; box-shadow: 0 4px 8px rgba(0,0,0,0.5); transition: transform 0.2s; text-align: center; }
    .card:hover { transform: scale(1.05); border: 2px solid #E50914; }
    .card-icon { font-size: 50px; margin-bottom: 10px; }
    .card-title { font-size: 20px; font-weight: bold; }
    .card-obras { background-image: url('https://images.unsplash.com/photo-1541888946425-d81bb19240f5?q=80&w=400'); background-size: cover; }
</style>
""", unsafe_allow_html=True)

st.sidebar.title("COADI-SPI-GAEB")
st.sidebar.caption(f"📁 `{BASE_DIR.name}`")
menu = st.sidebar.radio("Menu", ["🏠 Início (Cards)", "⚙️ Configurações", "📚 Modelos Oficiais"])

if "aba_atual" not in st.session_state: st.session_state["aba_atual"] = "home"

if menu == "🏠 Início (Cards)" and st.session_state["aba_atual"] == "home":
    st.title("O que vamos fazer hoje?")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown('<div class="card"><div class="card-icon">📊</div><div class="card-title">Visão Geral</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Visão Geral", key="btn_visao", use_container_width=True): st.session_state["aba_atual"] = "visao"; st.rerun()
    with col2:
        st.markdown('<div class="card"><div class="card-icon">📤</div><div class="card-title">Upload de PDFs</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Upload", key="btn_upload", use_container_width=True): st.session_state["aba_atual"] = "upload"; st.rerun()
    with col3:
        st.markdown('<div class="card"><div class="card-icon">➡️</div><div class="card-title">Próximos Passos</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Ações", key="btn_acoes", use_container_width=True): st.session_state["aba_atual"] = "acoes"; st.rerun()
    st.write("---")
    col4, col5 = st.columns(2)
    with col4:
        st.markdown('<div class="card card-obras"><div class="card-icon">🏗️</div><div class="card-title">Obras Públicas</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Obras", key="btn_obras", use_container_width=True): st.session_state["aba_atual"] = "obras"; st.rerun()
    with col5:
        st.markdown('<div class="card"><div class="card-icon">🔄</div><div class="card-title">Fluxo de Tramitação</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Fluxo", key="btn_fluxo", use_container_width=True): st.session_state["aba_atual"] = "fluxo"; st.rerun()

elif st.session_state["aba_atual"] == "visao":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("📊 Visão Geral")
    procs = listar_processos()
    if not procs: st.info("Nenhum processo.")
    else:
        urgentes = [p for p in procs if (p.get("urgencia") or "").lower() == "alta"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Total", len(procs)); c2.metric("Urgentes", len(urgentes)); c3.metric("Analisados", sum(1 for p in procs if p.get("analisado")))
        if urgentes:
            for p in urgentes: st.warning(f"**{p['numero']}** — {p.get('tema', '—')}")

elif st.session_state["aba_atual"] == "upload":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("📤 Upload Manual de PDF")
    uploaded_file = st.file_uploader("Escolha um PDF", type="pdf")
    if uploaded_file and st.button("Analisar PDF"):
        with st.spinner("Analisando..."):
            caminho_pdf = PASTA_PDF / uploaded_file.name
            with open(caminho_pdf, "wb") as f: f.write(uploaded_file.getbuffer())
            from pypdf import PdfReader
            try:
                texto = "\n".join([pg.extract_text() or "" for pg in PdfReader(str(caminho_pdf)).pages])
                numero = extrair_numero_processo(texto) or uploaded_file.name.replace('.pdf', '')
                analisar(numero, texto, caminho_pdf)
                st.success(f"✅ Processo **{numero}** analisado!")
            except Exception as e: st.error(f"Erro: {e}")

elif st.session_state["aba_atual"] == "acoes":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("➡️ Ações")
    procs = listar_processos()
    if procs:
        num = st.selectbox("Processo", [p["numero"] for p in procs])
        a = ultima_analise(num)
        if a:
            col1, col2 = st.columns(2)
            col1.info(f"**Destino:** {a.get('destino_sugerido', '—')}")
            col2.warning(f"**Assinatura:** {a.get('assinatura_necessaria', '—')}")
            st.markdown("### Passo a Passo"); st.write(a.get("proximos_passos", "—"))
            st.markdown("### Minuta"); st.code(a.get("minuta_gerada", "—"), language="text")
        else: st.warning("Processo sem análise.")

elif st.session_state["aba_atual"] == "obras":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("🏗️ Obras Públicas")
    procs = [p for p in listar_processos() if "obra" in (p.get("tema") or "").lower()]
    for p in procs:
        with st.expander(f"Obra: {p['numero']}"):
            st.write(f"**Resumo:** {p.get('resumo', '—')}")
            a = ultima_analise(p["numero"])
            if a: st.write(f"**Passos:** {a.get('proximos_passos', '—')}")

elif st.session_state["aba_atual"] == "fluxo":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("🔄 Fluxo")
    procs = listar_processos()
    if procs:
        num = st.selectbox("Processo", [p["numero"] for p in procs])
        for t in listar_tramitacoes(num):
            st.markdown(f"{'🟢' if t['concluida'] else '🔴'} **{t['unidade']}** — {t['tipo']} ({t['data'] or 'Pendente'})")

elif menu == "⚙️ Configurações":
    st.header("⚙️ Configurações")
    st.subheader("Teste de IA")
    if st.button("Testar IA (Ollama ou Gemini)"):
        from ia_local import _chamar
        try: st.success(f"✅ IA respondeu: {_chamar('Diga OK', 'Você é um assistente')}")
        except Exception as e: st.error(f"❌ Erro: {e}")
    st.subheader("Gemini API Key (Opcional - Nuvem)")
    key = st.text_input("Chave Gemini", value=get_config("gemini_api_key", ""), type="password")
    if st.button("Salvar Chave"): set_config("gemini_api_key", key); st.success("Salvo!")

elif menu == "📚 Modelos Oficiais":
    st.header("📚 Modelos Oficiais")
    arquivos = sorted(PASTA_TEMPLATES.glob("*.docx"))
    for f in arquivos:
        if st.button(f"Importar {f.name}"):
            from docx import Document
            txt = "\n".join(p.text for p in Document(str(f)).paragraphs)
            salvar_modelo(f.stem, "despacho" if "despacho" in f.name.lower() else "oficio", f, txt)
            st.success(f"Importado: {f.name}")