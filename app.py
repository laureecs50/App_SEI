# app.py — Painel COADI-SPI-GAEB · Interface Visual em Cards
import os
import shutil
from pathlib import Path
import streamlit as st

# Importações do seu projeto
from banco import (
    inicializar, listar_processos, listar_tramitacoes, ultima_analise,
    listar_modelos, salvar_modelo, salvar_processo, get_config, set_config
)
from analisador_sei import analisar, reanalisar
from utils import extrair_numero_processo

BASE_DIR = Path(r"C:\App_SEI")
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_TEMPLATES = BASE_DIR / "templates"

# Garante que as pastas existam
PASTA_PDF.mkdir(parents=True, exist_ok=True)
PASTA_TEMPLATES.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="COADI-SPI-GAEB · Painel", page_icon="🧭", layout="wide")
inicializar()

# ------------------------------------------------------------------
# CSS CUSTOMIZADO (ESTILO NETFLIX)
# ------------------------------------------------------------------
st.markdown("""
<style>
    .stApp { background-color: #141414; color: #fff; }
    h1, h2, h3 { color: #E50914 !important; }
    .card {
        background-color: #222;
        border-radius: 10px;
        padding: 20px;
        box-shadow: 0 4px 8px rgba(0,0,0,0.5);
        transition: transform 0.2s;
        cursor: pointer;
        text-align: center;
    }
    .card:hover { transform: scale(1.05); border: 2px solid #E50914; }
    .card-icon { font-size: 50px; margin-bottom: 10px; }
    .card-title { font-size: 20px; font-weight: bold; margin-bottom: 5px; }
    .card-desc { font-size: 14px; color: #bbb; }
    .card-obras { background-image: url('https://images.unsplash.com/photo-1541888946425-d81bb19240f5?q=80&w=400&auto=format&fit=crop'); background-size: cover; background-position: center; }
    .card-obras .card-content { background-color: rgba(0,0,0,0.7); padding: 10px; border-radius: 8px; }
</style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------
# NAVEGAÇÃO LATERAL
# ------------------------------------------------------------------
st.sidebar.title("COADI-SPI-GAEB")
st.sidebar.caption(f"📁 `{BASE_DIR}`")

menu = st.sidebar.radio("Menu", [
    "🏠 Início (Cards)", 
    "⚙️ Configurações",
    "📚 Modelos Oficiais"
])

# Variáveis de estado para navegação
if "aba_atual" not in st.session_state:
    st.session_state["aba_atual"] = "home"

# ==================================================================
# TELA INICIAL (CARDS ESTILO NETFLIX)
# ==================================================================
if menu == "🏠 Início (Cards)" and st.session_state["aba_atual"] == "home":
    st.title("O que vamos fazer hoje?")
    
    # Linha 1 de Cards
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.markdown("""
        <div class="card">
            <div class="card-icon">📊</div>
            <div class="card-title">Visão Geral</div>
            <div class="card-desc">Quantos processos temos? Alertas e urgentes.</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Acessar Visão Geral", key="btn_visao", use_container_width=True):
            st.session_state["aba_atual"] = "visao"
            st.rerun()

    with col2:
        st.markdown("""
        <div class="card">
            <div class="card-icon">📤</div>
            <div class="card-title">Upload de PDFs</div>
            <div class="card-desc">Análise manual para quando o robô falhar.</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Acessar Upload", key="btn_upload", use_container_width=True):
            st.session_state["aba_atual"] = "upload"
            st.rerun()

    with col3:
        st.markdown("""
        <div class="card">
            <div class="card-icon">➡️</div>
            <div class="card-title">Próximos Passos</div>
            <div class="card-desc">O que fazer, onde enviar, quem assinar.</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Acessar Ações", key="btn_acoes", use_container_width=True):
            st.session_state["aba_atual"] = "acoes"
            st.rerun()

    st.write("---")

    # Linha 2 de Cards
    col4, col5 = st.columns(2)
    
    with col4:
        st.markdown("""
        <div class="card card-obras">
            <div class="card-content">
                <div class="card-icon">🏗️</div>
                <div class="card-title">Obras Públicas</div>
                <div class="card-desc">Análise focada em processos de engenharia e obras.</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Acessar Obras", key="btn_obras", use_container_width=True):
            st.session_state["aba_atual"] = "obras"
            st.rerun()

    with col5:
        st.markdown("""
        <div class="card">
            <div class="card-icon">🔄</div>
            <div class="card-title">Fluxo de Tramitação</div>
            <div class="card-desc">Veja a árvore do processo e o histórico.</div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Acessar Fluxo", key="btn_fluxo", use_container_width=True):
            st.session_state["aba_atual"] = "fluxo"
            st.rerun()

# ==================================================================
# TELA: VISÃO GERAL
# ==================================================================
elif st.session_state["aba_atual"] == "visao":
    if st.button("⬅️ Voltar para os Cards"):
        st.session_state["aba_atual"] = "home"
        st.rerun()
        
    st.header("📊 Visão Geral dos Processos")
    procs = listar_processos()
    
    if not procs:
        st.info("Nenhum processo cadastrado. Rode o robô ou faça upload manual.")
    else:
        urgentes = [p for p in procs if (p.get("urgencia") or "").lower() == "alta"]
        
        c1, c2, c3 = st.columns(3)
        c1.metric("Total de Processos", len(procs))
        c2.metric("Urgentes (Alta)", len(urgentes), delta_color="inverse")
        c3.metric("Analisados pela IA", sum(1 for p in procs if p.get("analisado")))
        
        st.write("---")
        st.subheader("⚠️ Processos com Urgência Alta")
        if not urgentes:
            st.success("Nenhum processo urgente no momento.")
        else:
            for p in urgentes:
                st.warning(f"**{p['numero']}** — Tema: {p.get('tema', '—')}")

# ==================================================================
# TELA: UPLOAD MANUAL
# ==================================================================
elif st.session_state["aba_atual"] == "upload":
    if st.button("⬅️ Voltar para os Cards"):
        st.session_state["aba_atual"] = "home"
        st.rerun()
        
    st.header("📤 Upload Manual de PDF")
    st.caption("Use esta opção se o robô não conseguir baixar o PDF do SEI.")
    
    uploaded_file = st.file_uploader("Escolha um arquivo PDF", type="pdf")
    
    if uploaded_file is not None:
        if st.button("Processar e Analisar PDF"):
            with st.spinner("Salvando e analisando..."):
                # Salva o arquivo na pasta
                caminho_pdf = PASTA_PDF / uploaded_file.name
                with open(caminho_pdf, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                # Extrai texto
                from pypdf import PdfReader
                try:
                    leitor = PdfReader(str(caminho_pdf))
                    texto = "\n".join([pg.extract_text() or "" for pg in leitor.pages])
                    
                    # Tenta extrair o número do processo
                    numero = extrair_numero_processo(texto) or uploaded_file.name.replace('.pdf', '')
                    
                    # Chama a análise
                    analisar(numero, texto, caminho_pdf)
                    st.success(f"✅ Processo **{numero}** analisado com sucesso!")
                except Exception as e:
                    st.error(f"Erro ao processar: {e}")

# ==================================================================
# TELA: PRÓXIMOS PASSOS (AÇÕES)
# ==================================================================
elif st.session_state["aba_atual"] == "acoes":
    if st.button("⬅️ Voltar para os Cards"):
        st.session_state["aba_atual"] = "home"
        st.rerun()
        
    st.header("➡️ Próximos Passos e Ações")
    procs = listar_processos()
    
    if not procs:
        st.info("Nenhum processo para analisar.")
    else:
        num = st.selectbox("Selecione o Processo", [p["numero"] for p in procs])
        a = ultima_analise(num)
        
        if not a:
            st.warning("Este processo ainda não foi analisado pela IA. Vá em Upload ou rode o robô.")
        else:
            col1, col2 = st.columns(2)
            col1.info(f"**Destino Sugerido:**\n{a.get('destino_sugerido', '—')}")
            col2.warning(f"**Assinatura Necessária:**\n{a.get('assinatura_necessaria', '—')}")
            
            st.markdown("### 📋 Passo a Passo")
            st.write(a.get("proximos_passos", "—"))
            
            st.markdown("### 📄 Minuta Gerada")
            st.code(a.get("minuta_gerada", "—"), language="text")

# ==================================================================
# TELA: OBRAS
# ==================================================================
elif st.session_state["aba_atual"] == "obras":
    if st.button("⬅️ Voltar para os Cards"):
        st.session_state["aba_atual"] = "home"
        st.rerun()
        
    st.header("🏗️ Processos de Obras Públicas")
    procs = listar_processos()
    obras = [p for p in procs if "obra" in (p.get("tema") or "").lower()]
    
    if not obras:
        st.info("Nenhum processo de obra encontrado.")
    else:
        for p in obras:
            with st.expander(f"Obra: {p['numero']}"):
                st.write(f"**Resumo:** {p.get('resumo', '—')}")
                a = ultima_analise(p["numero"])
                if a:
                    st.write(f"**Próximos Passos:** {a.get('proximos_passos', '—')}")

# ==================================================================
# TELA: FLUXO DE TRAMITAÇÃO
# ==================================================================
elif st.session_state["aba_atual"] == "fluxo":
    if st.button("⬅️ Voltar para os Cards"):
        st.session_state["aba_atual"] = "home"
        st.rerun()
        
    st.header("🔄 Fluxo de Tramitação")
    procs = listar_processos()
    if procs:
        num = st.selectbox("Selecione o Processo", [p["numero"] for p in procs])
        trams = listar_tramitacoes(num)
        
        for t in trams:
            cor = "🟢" if t["concluida"] else "🔴"
            st.markdown(f"{cor} **{t['unidade']}** — {t['tipo']} ({t['data'] or 'Pendente'})")

# ==================================================================
# MENU LATERAL: CONFIGURAÇÕES
# ==================================================================
elif menu == "⚙️ Configurações":
    st.header("⚙️ Configurações do Sistema")
    
    st.subheader("🤖 Inteligência Artificial (Ollama)")
    st.code("Certifique-se de que o Ollama está rodando: `ollama serve`", language="bash")
    
    if st.button("Testar Ollama"):
        import requests
        try:
            r = requests.get("http://localhost:11434/api/tags", timeout=5)
            st.success(f"✅ Ollama conectado. Modelos: {[m['name'] for m in r.json()['models']]}")
        except Exception as e:
            st.error(f"❌ Ollama indisponível: {e}")

    st.subheader("🔑 Gemini (Fallback Opcional)")
    gemini_key = st.text_input("Chave API Gemini", value=get_config("gemini_api_key", ""), type="password")
    if st.button("Salvar Chave Gemini"):
        set_config("gemini_api_key", gemini_key)
        st.success("Chave salva!")

# ==================================================================
# MENU LATERAL: MODELOS
# ==================================================================
elif menu == "📚 Modelos Oficiais":
    st.header("📚 Modelos Oficiais")
    st.caption("Coloque os arquivos .docx na pasta `templates` e clique em Importar.")
    
    arquivos = sorted(PASTA_TEMPLATES.glob("*.docx"))
    if not arquivos:
        st.info("Nenhum arquivo .docx encontrado na pasta.")
    else:
        for f in arquivos:
            if st.button(f"Importar {f.name}"):
                try:
                    from docx import Document
                    txt = "\n".join(p.text for p in Document(str(f)).paragraphs)
                    tipo = "despacho" if "despacho" in f.name.lower() else "oficio"
                    salvar_modelo(f.stem, tipo, f, txt)
                    st.success(f"Modelo {f.name} importado!")
                except Exception as e:
                    st.error(f"Erro: {e}")