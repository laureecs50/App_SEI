# app.py — Painel COADI-SPI-GAEB (Portátil + Login + Consulta Livre IA)
import os
import base64
from pathlib import Path
import streamlit as st

# ==================================================================
# BLOCO DE AUTENTICAÇÃO (SENHA SIMPLES VIA SECRETS)
# ==================================================================
senha_correta = st.secrets.get("SENHA_APP", "coadi2026") # Padrão se não achar no secrets

if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.title("Acesso Restrito")
    senha = st.text_input("Digite a senha de acesso:", type="password")
    if st.button("Entrar"):
        if senha == senha_correta:
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error("Senha incorreta.")
    st.stop()
# ==================================================================
# # Importações do projeto
from banco import 

# ==================================================================
# ==================================================================
# BLOCO DE AUTENTICAÇÃO (MODO SEGURO - À PROVA DE FALHAS)
# ==================================================================
try:
    # Tenta ler o status do usuário
    logged_in = st.user.is_logged_in
except (KeyError, AttributeError):
    # Se der erro, significa que o secrets.toml não foi lido corretamente
    logged_in = False

if not logged_in:
    st.title("Acesso Restrito")
    st.warning("⚠️ O sistema de login não está configurado corretamente nos Secrets do Streamlit Cloud.")
    st.write("Verifique a aba 'Settings' > 'Secrets' no painel do Streamlit e reinicie o app.")
    
    if st.button("Tentar Login com Google"):
        try:
            st.login()
        except Exception as e:
            st.error(f"Erro ao tentar login: {e}")
    
    st.stop()  # Interrompe o carregamento do app
# ==================================================================

# Importações do projeto
from banco import (
    inicializar, listar_processos, listar_tramitacoes, ultima_analise,
    listar_modelos, salvar_modelo, salvar_processo, get_config, set_config
)
from analisador_sei import analisar, reanalisar
from utils import extrair_numero_processo
from ia_local import _chamar  # Importando a função de chat livre

BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_TEMPLATES = BASE_DIR / "templates"
PASTA_IMAGENS = BASE_DIR / "imagens"

PASTA_PDF.mkdir(parents=True, exist_ok=True)
PASTA_TEMPLATES.mkdir(parents=True, exist_ok=True)
PASTA_IMAGENS.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="COADI-SPI-GAEB · Painel", page_icon="🧭", layout="wide")
inicializar()

# Função para carregar imagens locais
def get_base64_image(image_path):
    try:
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    except FileNotFoundError:
        return ""

img_sei = get_base64_image(PASTA_IMAGENS / "sei.png")
img_duvidas = get_base64_image(PASTA_IMAGENS / "duvidas.png")

# CSS Customizado
st.markdown("""
<style>
    .stApp { background-color: #141414; color: #fff; }
    h1, h2, h3 { color: #E50914 !important; }
    .card { 
        background-color: #222; border-radius: 10px; padding: 20px; 
        box-shadow: 0 4px 8px rgba(0,0,0,0.5); transition: transform 0.2s; 
        text-align: center; height: 200px; display: flex; 
        flex-direction: column; justify-content: flex-end; 
        text-shadow: 1px 1px 3px black; background-size: cover; background-position: center;
    }
    .card:hover { transform: scale(1.05); border: 2px solid #E50914; }
    .card-title { font-size: 22px; font-weight: bold; margin-bottom: 5px; }
    .card-desc { font-size: 14px; color: #ddd; }
</style>
""", unsafe_allow_html=True)

# Barra Lateral
st.sidebar.write(f"Logado como: **{st.user.email}**")
if st.sidebar.button("Sair"):
    st.logout()

st.sidebar.title("COADI-SPI-GAEB")
st.sidebar.caption(f"📁 `{BASE_DIR.name}`")
menu = st.sidebar.radio("Menu", ["🏠 Início (Cards)", "⚙️ Configurações", "📚 Modelos Oficiais"])

if "aba_atual" not in st.session_state: st.session_state["aba_atual"] = "home"

# ==================================================================
# TELA INICIAL (CARDS)
# ==================================================================
if menu == "🏠 Início (Cards)" and st.session_state["aba_atual"] == "home":
    st.title("O que vamos fazer hoje?")
    
    col1, col2 = st.columns(2)
    with col1:
        bg_sei = f"background-image: url('data:image/png;base64,{img_sei}');" if img_sei else "background-color: #333;"
        st.markdown(f'<div class="card" style="{bg_sei}"><div class="card-title">Análise de Processos (SEI)</div><div class="card-desc">Visão geral e ações.</div></div>', unsafe_allow_html=True)
        if st.button("Acessar SEI", key="btn_sei", use_container_width=True): st.session_state["aba_atual"] = "visao"; st.rerun()

    with col2:
        bg_duvidas = f"background-image: url('data:image/png;base64,{img_duvidas}');" if img_duvidas else "background-color: #333;"
        st.markdown(f'<div class="card" style="{bg_duvidas}"><div class="card-title">Consulta Livre / Dúvidas IA</div><div class="card-desc">Tire dúvidas, anexe PDFs e imagens.</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Dúvidas IA", key="btn_duvidas", use_container_width=True): st.session_state["aba_atual"] = "duvidas"; st.rerun()

    st.write("---")
    col3, col4, col5 = st.columns(3)
    with col3:
        st.markdown('<div class="card"><div class="card-title">Upload de PDFs</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Upload", key="btn_upload", use_container_width=True): st.session_state["aba_atual"] = "upload"; st.rerun()
    with col4:
        st.markdown('<div class="card"><div class="card-title">Obras Públicas</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Obras", key="btn_obras", use_container_width=True): st.session_state["aba_atual"] = "obras"; st.rerun()
    with col5:
        st.markdown('<div class="card"><div class="card-title">Fluxo de Tramitação</div></div>', unsafe_allow_html=True)
        if st.button("Acessar Fluxo", key="btn_fluxo", use_container_width=True): st.session_state["aba_atual"] = "fluxo"; st.rerun()

# ==================================================================
# NOVA TELA: CONSULTA LIVRE / DÚVIDAS IA
# ==================================================================
elif st.session_state["aba_atual"] == "duvidas":
    if st.button("⬅️ Voltar"): st.session_state["aba_atual"] = "home"; st.rerun()
    st.header("💬 Consulta Livre / Dúvidas IA")
    st.write("Tire dúvidas sobre licitações (Lei 14.133/21), normas do SEI-RN, ou peça para gerar pareceres, TFDs, TRs e relatórios. Você pode anexar imagens e PDFs.")
    
    pergunta = st.text_area("Digite sua dúvida ou comando:", height=150, placeholder="Ex: Analise este anexo e faça um parecer jurídico sobre a dispensa de licitação...")
    anexos = st.file_uploader("Anexe prints, PDFs ou documentos (opcional)", type=["pdf", "png", "jpg", "jpeg", "txt"], accept_multiple_files=True)
    
    if st.button("Enviar para a IA", type="primary"):
        if not pergunta.strip() and not anexos:
            st.warning("Por favor, digite uma dúvida ou anexe um arquivo.")
        else:
            with st.spinner("Analisando documentos e consultando a base de conhecimento..."):
                texto_contexto = ""
                if anexos:
                    st.write("📎 **Anexos processados:**")
                    for arq in anexos:
                        st.write(f"- {arq.name}")
                        if arq.type == "application/pdf":
                            from pypdf import PdfReader
                            leitor = PdfReader(arq)
                            texto_contexto += "\n".join([pg.extract_text() or "" for pg in leitor.pages]) + "\n"
                        elif arq.type in ["text/plain"]:
                            texto_contexto += arq.read().decode("utf-8") + "\n"
                        else:
                            st.info(f"A IA não consegue ler o texto de '{arq.name}' (é uma imagem), mas ela pode responder com base na sua dúvida escrita.")
                
                prompt_final = f"""
                Você é um especialista em licitações públicas (Lei 14.133/21), contratos administrativos e no sistema SEI-RN.
                O usuário da COADI-SPI-GAEB precisa de ajuda com o seguinte:
                
                DÚVIDA/COMANDO: {pergunta}
                
                CONTEXTO EXTRAÍDO DE ANEXOS (se houver): 
                {texto_contexto[:20000]}
                
                Responda de forma técnica, formal e prática. Se for para gerar um documento (parecer, TFD, TR, relatório de preços), formate-o adequadamente para cópia.
                """
                
                try:
                    resposta = _chamar(prompt_final, system="Você é um assistente jurídico e administrativo sênior.")
                    st.markdown("### 📝 Resposta da IA")
                    st.write(resposta)
                    
                    st.download_button(
                        label="💾 Baixar Resposta em .txt",
                        data=resposta.encode('utf-8'),
                        file_name="resposta_ia.txt",
                        mime="text/plain"
                    )
                except Exception as e:
                    st.error(f"❌ Erro ao consultar a IA: {e}")

# ==================================================================
# OUTRAS TELAS (MANTIDAS)
# ==================================================================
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

# ==================================================================
# MENUS LATERAIS
# ==================================================================
elif menu == "⚙️ Configurações":
    st.header("⚙️ Configurações")
    st.subheader("Teste de IA")
    if st.button("Testar IA (Ollama ou Gemini)"):
        try: st.success(f"✅ IA respondeu: {_chamar('Diga OK', 'Você é um assistente')}")
        except Exception as e: st.error(f"❌ Erro: {e}")

elif menu == "📚 Modelos Oficiais":
    st.header("📚 Modelos Oficiais")
    arquivos = sorted(PASTA_TEMPLATES.glob("*.docx"))
    for f in arquivos:
        if st.button(f"Importar {f.name}"):
            from docx import Document
            txt = "\n".join(p.text for p in Document(str(f)).paragraphs)
            salvar_modelo(f.stem, "despacho" if "despacho" in f.name.lower() else "oficio", f, txt)
            st.success(f"Importado: {f.name}")