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
    buscar_processos, listar_atribuidos, listar_medicoes,
    obter_detalhe_processo,
)
from orientador import calcular_proximo_passo, calcular_alerta
from processos_relacionados import localizar_relacionados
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


@st.cache_data(ttl=30)
def _listar_processos_cached():
    return [dict(p) for p in listar_processos()]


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
for k, v in {"no_painel": False, "aba_atual": "home", "menu_anterior": None}.items():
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
        "Clique no botão abaixo para **abrir o SEI e iniciar o robô de varredura**."
    )

    st.markdown(
        '<a href="https://sei.rn.gov.br/sei/" target="_blank">'
        '<button style="width:100%; background-color:#004b8d; color:white; padding:12px 20px; '
        'border:none; border-radius:8px; font-size:16px; font-weight:bold; cursor:pointer; margin-bottom:10px;">'
        '🌐 Abrir SEI-RN (Começar a ler os processos)'
        '</button></a>',
        unsafe_allow_html=True,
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
# ==================================================================
# PAINEL
# ==================================================================
else:
    # ---------- SIDEBAR ----------
    st.sidebar.markdown(
        f"""
        <div style="padding:8px 4px 16px 4px;">
            <div style="font-size:11px; letter-spacing:2px;
                color:{PALETA['azul_medio']}; font-weight:800;">
                COADI · SPI · GAEB
            </div>
            <div style="font-size:20px; font-weight:800;
                color:{PALETA['azul_escuro']}; margin-top:2px;">
                Painel SEI-RN
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.sidebar.button("⬅️ Sair do Painel", use_container_width=True):
        st.session_state["no_painel"] = False
        st.rerun()

    st.sidebar.markdown("---")
    menu = st.sidebar.radio(
        "Navegação",
        [
            "🔍 Buscar Processo",
            "📥 Atribuídos a Mim",
            "🏗️ Medições",
            "📊 Visão Geral",
            "💬 Consulta Livre",
            "⚙️ Configurações",
            "📚 Modelos Oficiais",
        ],
        label_visibility="collapsed",
    )

    if st.session_state["menu_anterior"] != menu:
        st.session_state["menu_anterior"] = menu

    # ==============================================================
    # TELA: BUSCAR PROCESSO
    # ==============================================================
    if menu == "🔍 Buscar Processo":
        st.markdown("## 🔍 Buscar Processo")
        st.caption("Digite número, tema ou trecho do resumo. Máx. 50 resultados.")

        termo = st.text_input("Buscar", placeholder="Ex: 12345.123456/2024-01 ou 'medição'")

        resultados = buscar_processos(termo, limite=50)

        if not resultados:
            st.info("Nenhum processo encontrado. Rode o robô ou faça upload para popular o banco.")
        else:
            st.markdown(f"**{len(resultados)} processo(s)** encontrados:")
            for p in resultados:
                with st.container():
                    c1, c2, c3 = st.columns([3, 2, 1])
                    with c1:
                        st.markdown(f"**{p['numero']}**")
                        st.caption(p.get("tema") or "—")
                    with c2:
                        urg = (p.get("urgencia") or "—").upper()
                        st.caption(f"Urgência: {urg}")
                    with c3:
                        if st.button("Abrir →", key=f"abrir_{p['numero']}", use_container_width=True):
                            st.session_state["processo_selecionado"] = p["numero"]
                            st.session_state["menu_anterior"] = None  # força
                            st.rerun()
                    st.divider()

    # ==============================================================
    # TELA: ATRIBUÍDOS A MIM
    # ==============================================================
    elif menu == "📥 Atribuídos a Mim":
        st.markdown("## 📥 Atribuídos a Mim")
        st.caption("Processos com atribuido=1 no banco. Para atualizar, rode o robô.")

        procs = listar_atribuidos(limite=100)
        if not procs:
            st.info("Nenhum processo atribuído. Rode o robô para popular o banco.")
        else:
            st.markdown(f"**{len(procs)} processo(s) atribuído(s):**")
            for p in procs:
                c1, c2, c3 = st.columns([3, 2, 1])
                with c1:
                    st.markdown(f"**{p['numero']}**")
                    st.caption(p.get("tema") or "—")
                with c2:
                    urg = (p.get("urgencia") or "—").upper()
                    st.caption(f"Urgência: {urg}")
                with c3:
                    if st.button("Abrir →", key=f"atr_{p['numero']}", use_container_width=True):
                        st.session_state["processo_selecionado"] = p["numero"]
                        st.session_state["menu_anterior"] = None
                        st.rerun()
                st.divider()

    # ==============================================================
    # TELA: MEDIÇÕES
    # ==============================================================
    elif menu == "🏗️ Medições":
        st.markdown("## 🏗️ Processos com Medição")
        procs = listar_medicoes(limite=100)
        if not procs:
            st.info("Nenhum processo de medição identificado.")
        else:
            for p in procs:
                c1, c2, c3 = st.columns([3, 2, 1])
                with c1:
                    st.markdown(f"**{p['numero']}**")
                    st.caption(p.get("tema") or "—")
                with c2:
                    st.caption(f"Urgência: {(p.get('urgencia') or '—').upper()}")
                with c3:
                    if st.button("Abrir →", key=f"med_{p['numero']}", use_container_width=True):
                        st.session_state["processo_selecionado"] = p["numero"]
                        st.session_state["menu_anterior"] = None
                        st.rerun()
                st.divider()

    # ==============================================================
    # TELA: DETALHE DO PROCESSO (aberta ao clicar)
    # ==============================================================
    elif st.session_state.get("processo_selecionado"):
        numero = st.session_state["processo_selecionado"]

        if st.button("⬅️ Voltar à busca"):
            st.session_state["processo_selecionado"] = None
            st.rerun()

        detalhe = obter_detalhe_processo(numero)
        proc = detalhe.get("processo")
        analise = detalhe.get("analise")
        tramitacoes = detalhe.get("tramitacoes") or []

        if not proc:
            st.error(f"Processo {numero} não encontrado no banco.")
        else:
            # ---------- CABEÇALHO ----------
            st.markdown(f"## 📋 {numero}")
            c1, c2, c3 = st.columns(3)
            c1.metric("Tema", proc.get("tema") or "—")
            c2.metric("Urgência", (proc.get("urgencia") or "—").upper())
            c3.metric("Analisado", "Sim" if proc.get("analisado") else "Não")

            # ---------- PRÓXIMO PASSO (destaque) ----------
            orient = calcular_proximo_passo(detalhe)
            alerta = calcular_alerta(orient["urgencia"])

            st.markdown("### 🎯 Próximo Passo")
            st.markdown(
                f"""
                <div style="background:{PALETA['azul_gelo']};
                            border-left:6px solid {PALETA['azul_medio']};
                            border-radius:10px; padding:18px 22px;
                            margin-bottom:14px;">
                    <div style="font-size:20px; font-weight:800;
                                color:{PALETA['azul_escuro']}; margin-bottom:6px;">
                        {orient['passo']}
                    </div>
                    <div style="font-size:13px; color:{PALETA['cinza']};">
                        <b>Documento a produzir:</b> {orient['tipo_documento']} &nbsp;|&nbsp;
                        <b>Destino:</b> {orient['destino']} &nbsp;|&nbsp;
                        <b>Alerta:</b> {alerta['texto']}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("✅ Ações sugeridas", expanded=True):
                for a in orient["acoes"]:
                    st.markdown(f"- {a}")

            # ---------- RESUMO DA IA ----------
            st.markdown("### 📝 Resumo (IA)")
            st.write((analise or {}).get("resumo") or "—")

            # ---------- MINUTA PRONTA ----------
            st.markdown("### ✍️ Minuta Pronta (rascunho)")
            minuta = (analise or {}).get("minuta_gerada") or ""
            if not minuta:
                st.info("Nenhuma minuta gerada. Rode o robô com IA habilitada ou use a Consulta Livre.")
            else:
                st.text_area("Conteúdo da minuta", value=minuta, height=280, key=f"min_{numero}")

                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("📋 Copiar para área de transferência"):
                        # Streamlit não copia direto — mostramos texto puro abaixo
                        st.code(minuta, language="text")
                        st.caption("Selecione e copie (Ctrl+C).")
                with col_b:
                    st.download_button(
                        "💾 Baixar .txt",
                        data=minuta.encode("utf-8"),
                        file_name=f"{numero.replace('/','_').replace('.','_')}_minuta.txt",
                        mime="text/plain",
                        key=f"dl_{numero}",
                    )

            # ---------- TIMELINE ----------
            st.markdown("### 🔄 Tramitações")
            if not tramitacoes:
                st.caption("Nenhuma tramitação registrada.")
            else:
                for t in tramitacoes:
                    icone = "🟢" if t.get("concluida") else "🔴"
                    st.markdown(
                        f"{icone} **{t.get('unidade', '—')}** — "
                        f"{t.get('tipo', '—')} ({t.get('data', '—')})"
                    )

            # ---------- RELACIONADOS ----------
            st.markdown("### 🔗 Processos Relacionados")
            texto_proc = proc.get("texto") or ""
            if texto_proc:
                relacionados = localizar_relacionados(texto_proc, numero)
                if not relacionados:
                    st.caption("Nenhum processo relacionado identificado no texto.")
                else:
                    for r in relacionados[:20]:
                        st.markdown(f"- `{r}`")
            else:
                st.caption("Texto do processo não armazenado.")

            # ---------- PDF ----------
            st.markdown("### 📎 Documento do SEI")
            caminho_pdf = proc.get("caminho_pdf") or ""
            if caminho_pdf and Path(caminho_pdf).exists():
                with open(caminho_pdf, "rb") as f:
                    st.download_button(
                        "📥 Baixar PDF do processo",
                        data=f.read(),
                        file_name=Path(caminho_pdf).name,
                        mime="application/pdf",
                        key=f"pdf_{numero}",
                    )
            else:
                st.caption("PDF não encontrado no disco.")

    # ==============================================================
    # VISÃO GERAL
    # ==============================================================
    elif menu == "📊 Visão Geral":
        st.markdown("## 📊 Visão Geral")
        procs = _listar_processos_cached()
        if not procs:
            st.info("Banco vazio.")
        else:
            urgentes = [p for p in procs if (p.get("urgencia") or "").lower() == "alta"]
            c1, c2, c3 = st.columns(3)
            c1.metric("Total", len(procs))
            c2.metric("Urgentes", len(urgentes))
            c3.metric("Analisados", sum(1 for p in procs if p.get("analisado")))

    # ==============================================================
    # CONSULTA LIVRE (mantida)
    # ==============================================================
    elif menu == "💬 Consulta Livre":
        st.markdown("## 💬 Consulta Livre")
        pergunta = st.text_area("Sua dúvida", height=140)
        if st.button("Enviar", type="primary") and pergunta.strip():
            with st.spinner("Consultando IA..."):
                try:
                    resp = _chamar(pergunta)
                    st.markdown("### 📝 Resposta")
                    st.write(resp)
                    st.download_button(
                        "💾 Baixar .txt",
                        data=resp.encode("utf-8"),
                        file_name="resposta.txt",
                        mime="text/plain",
                    )
                except Exception as e:
                    st.error(f"Erro: {e}")

    # ==============================================================
    # CONFIGURAÇÕES
    # ==============================================================
    elif menu == "⚙️ Configurações":
        st.markdown("## ⚙️ Configurações")
        if st.button("Testar IA"):
            try:
                r = _chamar("Diga apenas OK", system="Assistente.")
                st.success(f"✅ {r[:200]}")
            except Exception as e:
                st.error(f"❌ {e}")

    # ==============================================================
    # MODELOS
    # ==============================================================
    elif menu == "📚 Modelos Oficiais":
        st.markdown("## 📚 Modelos Oficiais")
        st.caption("Em breve.")
    # --------------------------------------------------------------
    # CARDS
    # --------------------------------------------------------------
    if menu == "🏠 Início (Cards)" and st.session_state["aba_atual"] == "home":
        st.title("O que vamos fazer hoje?")

        def card(titulo, desc, img_nome, key, destino, botao="Acessar"):
            img_path = PASTA_IMAGENS / img_nome
            img_b64 = get_base64_image(img_path)
            bg = (
                f"background-image:url('data:image/png;base64,{img_b64}');"
                if img_b64 else "background-color:#004b8d;"
            )
            if not img_b64:
                st.caption(f"⚠️ Imagem `{img_nome}` não encontrada em `imagens/`.")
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
        if st.session_state["aba_atual"] == "duvidas" and menu != "💬 Consulta Livre / Dúvidas IA":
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
                                    st.info(f"A IA não lê texto de '{arq.name}' (imagem).")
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
        procs = _listar_processos_cached()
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
                try:
                    caminho_pdf = PASTA_PDF / uploaded_file.name
                    with open(caminho_pdf, "wb") as f:
                        f.write(uploaded_file.getbuffer())

                    from pypdf import PdfReader
                    texto = "\n".join(
                        pg.extract_text() or "" for pg in PdfReader(str(caminho_pdf)).pages
                    )
                    numero = extrair_numero_processo(texto) or uploaded_file.name.replace(".pdf", "")
                    resultado = analisar(numero, texto, caminho_pdf)
                    st.success(f"✅ Processo **{numero}** analisado!")
                    with st.expander("Ver detalhes"):
                        st.json({
                            "local": resultado["local"],
                            "ia": resultado["ia"],
                            "destino": resultado["destino"],
                        })
                    _listar_processos_cached.clear()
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
        procs = [p for p in _listar_processos_cached() if "obra" in (p.get("tema") or "").lower()]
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
        procs = _listar_processos_cached()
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