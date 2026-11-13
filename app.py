# app.py — Painel COADI-SPI-GAEB · Análise SEI
# Streamlit + SQLite + Ollama local. 100% offline (só o SEI precisa de internet).
# Local fixo: C:\App_SEI

import os
from pathlib import Path

import streamlit as st

# ------------------------------------------------------------------
# BASE DO PROJETO — FIXO EM C:\App_SEI
# ------------------------------------------------------------------
BASE_DIR = Path(r"C:\App_SEI")

from banco import (
    inicializar,
    listar_processos,
    listar_tramitacoes,
    ultima_analise,
    listar_modelos,
    salvar_modelo,
)

# ------------------------------------------------------------------
# CONFIGURAÇÃO DA PÁGINA
# ------------------------------------------------------------------
st.set_page_config(
    page_title="COADI-SPI-GAEB · Análise SEI",
    page_icon="🧭",
    layout="wide",
)

inicializar()  # garante as tabelas no SQLite

# ------------------------------------------------------------------
# MENU LATERAL
# ------------------------------------------------------------------
st.sidebar.title("COADI-SPI-GAEB")
st.sidebar.caption(f"📁 `{BASE_DIR}`")

aba = st.sidebar.radio(
    "Módulo",
    [
        "🔎 Processos (SEI)",
        "🧭 Fluxo de tramitação",
        "📝 Minuta / Despacho",
        "📚 Modelos oficiais",
        "⚙️ Configuração IA",
    ],
)

# ==================================================================
# ABA 1 — PROCESSOS
# ==================================================================
if aba == "🔎 Processos (SEI)":
    st.header("Processos analisados")

    filtro = st.radio(
        "Filtrar",
        ["Meus (CPF)", "Outros", "Todos"],
        horizontal=True,
    )
    atr = True if filtro == "Meus (CPF)" else False if filtro == "Outros" else None
    procs = listar_processos(atr)

    if not procs:
        st.info("Nenhum processo. Rode `python robo_sei.py` para coletar e analisar.")
    else:
        st.caption(f"{len(procs)} processo(s) encontrado(s).")
        for p in procs:
            with st.expander(f"{p['numero']} — {p['data_coleta']}"):
                c1, c2 = st.columns(2)
                c1.markdown(f"**Tema:** {p['tema'] or '—'}  \n**Urgência:** {p['urgencia'] or '—'}")
                c2.markdown(f"**Status:** {p['status'] or '—'}  \n**PDF:** `{p['caminho_pdf'] or '—'}`")

                st.markdown("### 📌 Resumo")
                st.info(p["resumo"] or "—")

                a = ultima_analise(p["numero"])
                if a:
                    st.markdown("### ➡️ Próximos passos")
                    st.success(a["proximos_passos"] or "—")

                    st.markdown("### ⚠️ Erros encontrados")
                    st.error(a["erros_encontrados"] or "—")

                    x, y = st.columns(2)
                    x.markdown("**✅ Resolvível no setor**")
                    x.write(a["resolvivel_no_setor"] or "—")
                    y.markdown("**🔗 Depende de outros setores**")
                    y.write(a["fora_do_setor"] or "—")

                    st.markdown("### 🎯 Destino sugerido / assinatura")
                    cA, cB = st.columns(2)
                    cA.markdown("**Próxima unidade:**")
                    cA.warning(a["destino_sugerido"] or "—")
                    cB.markdown("**Assinatura necessária:**")
                    cB.info(a["assinatura_necessaria"] or "—")

# ==================================================================
# ABA 2 — FLUXO DE TRAMITAÇÃO
# ==================================================================
elif aba == "🧭 Fluxo de tramitação":
    st.header("Árvore de tramitação")
    procs = listar_processos()

    if not procs:
        st.info("Sem processos. Rode `python robo_sei.py` primeiro.")
    else:
        num = st.selectbox("Processo", [p["numero"] for p in procs])
        trams = listar_tramitacoes(num)

        st.markdown("**🟢 Já tramitou · 🔴 Falta tramitar**")
        if not trams:
            st.warning("Nenhuma tramitação registrada para este processo.")
        else:
            for t in trams:
                cor = "🟢" if t["concluida"] else "🔴"
                data = t["data"] or "pendente"
                st.markdown(f"{cor} **{t['unidade']}** — {t['tipo']} — {data}")

        ult = ultima_analise(num)
        if ult:
            st.markdown("### ➡️ Próxima unidade a receber")
            st.warning(ult["destino_sugerido"] or "—")

            st.markdown("### ✍️ Assinatura necessária")
            st.info(ult["assinatura_necessaria"] or "—")

            st.markdown("### 📦 Envio")
            col_b, col_t = st.columns(2)
            col_b.markdown("**Precisa ir em bloco?**")
            col_b.write("Verificar manualmente / IA")
            col_t.markdown("**Destino principal**")
            col_t.write(ult["destino_sugerido"] or "—")

# ==================================================================
# ABA 3 — MINUTA / DESPACHO
# ==================================================================
elif aba == "📝 Minuta / Despacho":
    st.header("Minuta pronta para copiar/colar")
    procs = listar_processos()

    if not procs:
        st.info("Sem processos. Rode `python robo_sei.py` primeiro.")
    else:
        num = st.selectbox("Processo", [p["numero"] for p in procs])
        a = ultima_analise(num)

        if not a:
            st.warning("Processo ainda sem análise registrada.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.markdown("### 🎯 Destino sugerido")
            c1.warning(a["destino_sugerido"] or "—")
            c2.markdown("### ✍️ Quem precisa assinar")
            c2.info(a["assinatura_necessaria"] or "—")
            c3.markdown("### 📦 Precisa bloco?")
            c3.write("Verificar manualmente / IA")

            st.markdown("### 📄 Texto da minuta (copiar/colar no SEI)")
            st.code(a["minuta_gerada"] or "—", language="text")

            st.download_button(
                label="💾 Baixar minuta em .txt",
                data=(a["minuta_gerada"] or "").encode("utf-8"),
                file_name=f"minuta_{num.replace('/', '_')}.txt",
                mime="text/plain",
            )

# ==================================================================
# ABA 4 — MODELOS OFICIAIS
# ==================================================================
elif aba == "📚 Modelos oficiais":
    st.header("Modelos oficiais do SEI-RN")
    st.caption(
        "Coloque os .docx oficiais em `C:\\App_SEI\\templates\\` e clique em **Importar**. "
        "O tipo (despacho/ofício/minuta) é detectado pelo nome do arquivo."
    )

    pasta = BASE_DIR / "templates"
    if not pasta.exists():
        pasta.mkdir(parents=True, exist_ok=True)
        st.warning(f"Pasta criada vazia: `{pasta}`. Cole os .docx oficiais lá.")

    arquivos = sorted(pasta.glob("*.docx"))
    if not arquivos:
        st.info(f"Nenhum .docx encontrado em `{pasta}`.")
    else:
        for f in arquivos:
            col_a, col_b = st.columns([4, 1])
            col_a.write(f"📄 {f.name}")
            if col_b.button("Importar", key=f"imp_{f.name}"):
                try:
                    from docx import Document
                    txt = "\n".join(p.text for p in Document(str(f)).paragraphs)
                    nome_low = f.name.lower()
                    tipo = (
                        "despacho" if "despacho" in nome_low
                        else "oficio" if "oficio" in nome_low or "ofício" in nome_low
                        else "minuta"
                    )
                    salvar_modelo(f.stem, tipo, str(f), txt)
                    st.success(f"✅ `{f.stem}` importado como **{tipo}**.")
                except Exception as e:
                    st.error(f"Erro ao importar: {e}")

    st.markdown("### 📚 Modelos já importados")
    modelos = listar_modelos()
    if not modelos:
        st.info("Nenhum modelo importado ainda.")
    else:
        for m in modelos:
            st.markdown(f"- **{m['nome']}** ({m['tipo']}) — {m['data_importacao']}")

# ==================================================================
# ABA 5 — CONFIGURAÇÃO IA
# ==================================================================
else:
    st.header("Configuração da IA local (Ollama)")
    st.caption(
        "A IA roda 100% local via Ollama. Instale em https://ollama.com e rode "
        "`ollama pull llama3.1:8b`."
    )

    st.code(
        "OLLAMA_URL=http://localhost:11434\n"
        "OLLAMA_MODEL=llama3.1:8b",
        language="bash",
    )
    st.info(
        f"Crie o arquivo `.env` em `{BASE_DIR}\\.env` (copie de `.env.example`)."
    )

    st.markdown("### 🔌 Teste rápido da IA")
    if st.button("Ping no Ollama"):
        import requests
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / ".env")
        url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        try:
            r = requests.get(f"{url}/api/tags", timeout=5)
            r.raise_for_status()
            modelos_disp = [m["name"] for m in r.json().get("models", [])]
            st.success(f"✅ Ollama OK. Modelos disponíveis: {modelos_disp}")
        except Exception as e:
            st.error(f"❌ Ollama indisponível: {e}")

    st.markdown("### 🗄️ Banco de dados")
    db_path = BASE_DIR / "dados" / "coadi.db"
    st.write(f"Caminho: `{db_path}`")
    st.write(f"Existe: **{'Sim' if db_path.exists() else 'Não'}**")
    if db_path.exists():
        st.write(f"Tamanho: **{db_path.stat().st_size / 1024:.1f} KB**")

    st.markdown("### 📁 Pastas do projeto")
    for nome in ["templates", "pdfs_processos", "dados", ".streamlit"]:
        p = BASE_DIR / nome
        st.write(f"- `{p}` → **{'existe' if p.exists() else 'faltando'}**")