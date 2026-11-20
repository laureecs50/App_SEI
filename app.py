# app.py — Painel COADI-SPI-GAEB (Cards estilo Netflix + Robô integrado)
import os
import base64
import subprocess
import sys
from pathlib import Path
import streamlit as st

from banco import (
    inicializar, listar_processos, listar_tramitacoes, ultima_analise,
    listar_modelos, salvar_modelo, get_config, set_config,
)
from analisador_sei import analisar
from utils import extrair_numero_processo
from ia_local import _chamar

BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_TEMPLATES = BASE_DIR / "templates"
PASTA_IMAGENS = BASE_DIR / "imagens"

for p in (PASTA_PDF, PASTA_TEMPLATES, PASTA_IMAGENS):
    p.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title="COADI-SPI-GAEB · Painel", page_icon="🧭", layout="wide")
inicializar()


# ------------------------------------------------------------------
# UTILITÁRIOS
# ------------------------------------------------------------------
def get_base64_image(image_path: Path) -> str:
    try:
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except FileNotFoundError:
        return ""


def disparar_robo_sei():
    """Abre o robô Selenium em processo separado (não bloqueia o Streamlit)."""
    try:
        python_exe = sys.executable
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        subprocess.Popen(
            [python_exe, str(BASE_DIR / "robo_sei.py")],
            cwd=str(BASE_DIR),
            creationflags=flags,
        )
        return True, "Robô iniciado em nova janela. Faça o login no Chrome que abriu."
    except Exception as e:
        return False, f"Erro ao iniciar o robô: {e}"


# ------------------------------------------------------------------
# CSS
# ------------------------------------------------------------------
st.markdown("""
<style>
    .stApp { background-color: #ffffff; color: #000000; }
    h1, h2, h3 { color: #004b8d; }

    .card-netflix {
        position: relative;
        border-radius: 14px;
        padding: 22px;
        min-height: 180px;
        color: #ffffff;
        background-size: cover;
        background-position: center;
        box-shadow: 0 4px 14px rgba(0,0,0,0.25);
        transition: transform .2s ease, box-shadow .2s ease;
        display: flex;
        flex-direction: column;
        justify-content: flex-end;
    }
    .card-netflix:hover {
        transform: scale(1.03);
        box-shadow: 0 8px 22px rgba(0,0,0,0.4);
    }
    .card-overlay {
        position: absolute; inset: 0;
        border-radius: 14px;
        background: linear-gradient(180deg, rgba(0,0,0,0.1) 0%, rgba(0,0,0,0.75) 100%);
    }
    .card-content { position: relative; z-index: 2; }
    .card-title { font-size: 20px; font-weight: 700; margin-bottom: 4px; }
    .card-desc  { font-size: 13px; opacity: 0.9; }
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------
# SESSÃO
# ------------------------------------------------------------------
for k, v in {"no_painel": False, "aba_atual": "home"}.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ==================================================================
# TELA INICIAL
# ==================================================================
if not st.session_state["no_painel"]:
    st.title("Bem-vindo ao Painel COADI-SPI-GAEB")
    st.write("Sistema de apoio à análise de processos do SEI-RN.")

    st.markdown("---")
    st.subheader("1. Acessar o SEI + Iniciar Robô")
    st.write(
        "Clique no botão abaixo para **abrir o SEI e iniciar o robô de varredura** ou acesse diretamente "
        "para começar a ler os processos de lá."
    )
    
    # Botão principal que abre o SEI-RN em uma nova aba do navegador instantaneamente
    st.markdown(
        '<a href="https://sei.rn.gov.br/sei/" target="_blank">'
        '<button style="width:100%; background-color:#004b8d; color:white; padding:12px 20px; '
        'border:none; border-radius:8px; font-size:16px; font-weight:bold; cursor:pointer; margin-bottom:10px;">'
        '🌐 Abrir SEI-RN (Começar a ler os processos)'
        '</button></a>',
        unsafe_allow_html=True
    )

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("🚀 Iniciar Robô Local (Selenium)", type="secondary", use_container_width=True):
            ok, msg = disparar_robo_sei()
            (st.success if ok else st.error)(msg)
    with col_b:
        if st.button("Entrar no Painel de Análise", type="primary", use_container_width=True):
            st.session_state["no_painel"] = True
            st.rerun()

# ==================================================================
# PAINEL
# ==================================================================
else:
    st.sidebar.title("COADI-SPI-GAEB")
    if st.sidebar.button("⬅️ Voltar para a Página Inicial"):
        st.session_state["no_painel"] = False
        st.rerun()

    menu = st.sidebar.radio("Menu", [
        "🏠 Início (Cards)",
        "💬 Consulta Livre / Dúvidas IA",
        "⚙️ Configurações",
        "📚 Modelos Oficiais",
    ])

    # --------------------------------------------------------------
    # CARDS
    # --------------------------------------------------------------
    if menu == "🏠 Início (Cards)" and st.session_state["aba_atual"] == "home":
        st.title("O que vamos fazer hoje?")

        def card(titulo, desc, img_nome, key, destino, botao="Acessar"):
            img_b64 = get_base64_image(PASTA_IMAGENS / img_nome)
            bg = (f"background-image:url('data:image/png;base64,{img_b64}');"
                  if img_b64 else "background-color:#004b8d;")
            st.markdown(
                f'<div class="card-netflix" style="{bg}">'
                f'  <div class="card-overlay"></div>'
                f'  <div class="card-content">'
                f'    <div class="card-title">{titulo}</div>'
                f'    <div class="card-desc">{desc}</div>'
                f'  </div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button(botao, key=key, use_container_width=True):
                st.session_state["aba_atual"] = destino
                st.rerun()

        c1, c2 = st.columns(2)
        with c1:
            card("Análise de Processos (SEI)",
                 "Visão geral, alertas e próximos passos.",
                 "sei.png", "btn_sei", "visao")
        with c2:
            card("Consulta Livre / Dúvidas IA",
                 "Tire dúvidas, anexe PDFs e imagens.",
                 "duvidas.png", "btn_duvidas", "duvidas")

        st.write("---")
        c3, c4, c5 = st.columns(3)
        with c3:
            card("Upload de PDFs", "Envie manuais para análise offline.",
                 "upload.png", "btn_upload", "upload")
        with c4:
            card("Obras Públicas", "Processos de obras e ações específicas.",
                 "obras.png", "btn_obras", "obras")
        with c5:
            card("Fluxo de Tramitação", "Caminho do processo entre unidades.",
                 "fluxo.png", "btn_fluxo", "fluxo")

        st.write("---")
        st.subheader("🤖 IA Híbrida")
        st.caption("Ollama local primeiro; se indisponível, Gemini API.")

    # --------------------------------------------------------------
    # DÚVIDAS
    # --------------------------------------------------------------
    elif menu == "💬 Consulta Livre / Dúvidas IA" or st.session_state["aba_atual"] == "duvidas":
        if st.button("⬅️ Voltar"):
            st.session_state["aba_atual"] = "home"
            st.rerun()
        st.header("💬 Consulta Livre / Dúvidas IA")
        st.write("Dúvidas sobre Lei 14.133/21, normas do SEI-RN, pareceres, TFDs, TRs, relatórios.")

        pergunta = st.text_area(
            "Digite sua dúvida ou comando:", height=150,
            placeholder="Ex: Analise este anexo e faça um parecer jurídico sobre a dispensa de licitação...",
        )
        anexos = st.file_uploader(
            "Anexe prints, PDFs ou documentos (opcional)",
            type=["pdf", "png", "jpg", "jpeg", "txt"],
            accept_multiple_files=True,
        )

        if st.button("Enviar para a IA", type="primary"):
            if not pergunta.strip() and not anexos:
                st.warning("Digite uma dúvida ou anexe um arquivo.")
            else:
                with st.spinner("Analisando documentos e consultando a IA..."):
                    texto_contexto = ""
                    if anexos:
                        st.write("📎 **Anexos processados:**")
                        for arq in anexos:
                            st.write(f"- {arq.name}")
                            try:
                                if arq.type == "application/pdf":
                                    from pypdf import PdfReader
                                    leitor = PdfReader(arq)
                                    texto_contexto += "\n".join(
                                        pg.extract_text() or "" for pg in leitor.pages
                                    ) + "\n"
                                elif arq.type == "text/plain":
                                    texto_contexto += arq.read().decode("utf-8", errors="ignore") + "\n"
                                else:
                                    st.info(f"A IA não lê o texto de '{arq.name}' (imagem), mas pode responder pela sua dúvida escrita.")
                            except Exception as e:
                                st.warning(f"Erro ao ler {arq.name}: {e}")

                    prompt_final = f"""
Você é um especialista em licitações públicas (Lei 14.133/21), contratos administrativos e no sistema SEI-RN.
O usuário da COADI-SPI-GAEB precisa de ajuda com o seguinte:

DÚVIDA/COMANDO: {pergunta}

CONTEXTO EXTRAÍDO DE ANEXOS (se houver):
{texto_contexto[:20000]}

Responda de forma técnica, formal e prática. Se for para gerar um documento
(parecer, TFD, TR, relatório de preços), formate-o adequadamente para cópia.
"""
                    try:
                        resposta = _chamar(
                            prompt_final,
                            system="Você é um assistente jurídico e administrativo sênior.",
                        )
                        st.markdown("### 📝 Resposta da IA")
                        st.write(resposta)
                        st.download_button(
                            "💾 Baixar Resposta em .txt",
                            data=resposta.encode("utf-8"),
                            file_name="resposta_ia.txt",
                            mime="text/plain",
                        )
                    except Exception as e:
                        st.error(f"❌ Erro ao consultar a IA: {e}")

    # --------------------------------------------------------------
    # VISÃO
    # --------------------------------------------------------------
    elif st.session_state["aba_atual"] == "visao":
        if st.button("⬅️ Voltar"):
            st.session_state["aba_atual"] = "home"
            st.rerun()
        st.header("📊 Visão Geral")
        procs = listar_processos()
        if not procs:
            st.info("Nenhum processo analisado ainda.")
        else:
            urgentes = [p for p in procs if (p.get("urgencia") or "").lower() == "alta"]
            c1, c2, c3 = st.columns(3)
            c1.metric("Total", len(procs))
            c2.metric("Urgentes", len(urgentes))
            c3.metric("Analisados", sum(1 for p in procs if p.get("analisado")))
            if urgentes:
                st.subheader("⚠️ Alertas de alta urgência")
                for p in urgentes:
                    st.warning(f"**{p['numero']}** — {p.get('tema', '—')}")

    # --------------------------------------------------------------
    # UPLOAD
    # --------------------------------------------------------------
    elif st.session_state["aba_atual"] == "upload":
        if st.button("⬅️ Voltar"):
            st.session_state["aba_atual"] = "home"
            st.rerun()
        st.header("📤 Upload Manual de PDF")
        uploaded_file = st.file_uploader("Escolha um PDF", type="pdf")
        if uploaded_file and st.button("Analisar PDF"):
            with st.spinner("Analisando..."):
                caminho_pdf = PASTA_PDF / uploaded_file.name
                with open(caminho_pdf, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                from pypdf import PdfReader
                try:
                    texto = "\n".join(
                        pg.extract_text() or "" for pg in PdfReader(str(caminho_pdf)).pages
                    )
                    numero = extrair_numero_processo(texto) or uploaded_file.name.replace(".pdf", "")
                    analisar(numero, texto, caminho_pdf)
                    st.success(f"✅ Processo **{numero}** analisado!")
                except Exception as e:
                    st.error(f"Erro: {e}")

    # --------------------------------------------------------------
    # OBRAS
    # --------------------------------------------------------------
    elif st.session_state["aba_atual"] == "obras":
        if st.button("⬅️ Voltar"):
            st.session_state["aba_atual"] = "home"
            st.rerun()
        st.header("🏗️ Obras Públicas")
        procs = [p for p in listar_processos() if "obra" in (p.get("tema") or "").lower()]
        if not procs:
            st.info("Nenhum processo de obra identificado.")
        for p in procs:
            with st.expander(f"Obra: {p['numero']}"):
                st.write(f"**Resumo:** {p.get('resumo', '—')}")
                a = ultima_analise(p["numero"])
                if a:
                    st.write(f"**Próximos passos:** {a.get('proximos_passos', '—')}")

    # --------------------------------------------------------------
    # FLUXO
    # --------------------------------------------------------------
    elif st.session_state["aba_atual"] == "fluxo":
        if st.button("⬅️ Voltar"):
            st.session_state["aba_atual"] = "home"
            st.rerun()
        st.header("🔄 Fluxo de Tramitação")
        procs = listar_processos()
        if procs:
            num = st.selectbox("Processo", [p["numero"] for p in procs])
            for t in listar_tramitacoes(num):
                st.markdown(
                    f"{'🟢' if t['concluida'] else '🔴'} "
                    f"**{t['unidade']}** — {t['tipo']} ({t['data'] or 'Pendente'})"
                )
        else:
            st.info("Nenhum processo para exibir.")

    # --------------------------------------------------------------
    # CONFIG
    # --------------------------------------------------------------
    elif menu == "⚙️ Configurações":
        st.header("⚙️ Configurações")
        st.subheader("Teste de IA (Ollama → Gemini fallback)")
        if st.button("Testar IA"):
            try:
                r = _chamar("Diga apenas OK", system="Você é um assistente.")
                st.success(f"✅ IA respondeu: {r[:200]}")
            except Exception as e:
                st.error(f"❌ Erro: {e}")

        st.subheader("Chave Gemini (opcional)")
        st.caption(
            "Também pode ser definida em `.streamlit/secrets.toml` como "
            "`GEMINI_API_KEY = '...'`."
        )
        atual = st.text_input(
            "GEMINI_API_KEY",
            value=get_config("gemini_api_key", "") or "",
            type="password",
        )
        if st.button("Salvar chave"):
            set_config("gemini_api_key", atual)
            st.success("Chave salva no banco.")

    # --------------------------------------------------------------
    # MODELOS
    # --------------------------------------------------------------
    elif menu == "📚 Modelos Oficiais":
        st.header("📚 Modelos Oficiais")
        arquivos = sorted(PASTA_TEMPLATES.glob("*.docx"))
        if not arquivos:
            st.info("Nenhum .docx na pasta templates/.")
        for f in arquivos:
            if st.button(f"Importar {f.name}"):
                try:
                    from docx import Document
                    txt = "\n".join(p.text for p in Document(str(f)).paragraphs)
                    tipo = "despacho" if "despacho" in f.name.lower() else "oficio"
                    salvar_modelo(f.stem, tipo, str(f), txt)
                    st.success(f"Importado: {f.name}")
                except Exception as e:
                    st.error(f"Erro ao importar {f.name}: {e}")