# app.py
# Painel de Gestão e Análise de Processos SEI-RN (SEAD-RN e SESAP-RN)
# Interface moderna, ágil, profissional e intuitiva

import os
import sys
import subprocess
from pathlib import Path
from typing import Dict, Any, List

import streamlit as st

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
)
from analisador_sei import analisar, extrair_dados_locais
from orientador import diagnosticar_e_orientar, calcular_alerta_visual
from modelos_sei import CATALOGO_MODELOS, gerar_minuta_customizada, listar_catalogo
from preenchedor_docx import gerar_docx_minuta
from utils import extrair_numero_processo, formatar_data_br, hoje_br
from ia_local import chamar_gemini, consultar_ia, ollama_disponivel, get_gemini_key, OLLAMA_MODEL
from robo_sei import get_robo
from medicoes import analisar_medicao
from workflow_engine import (
    DOCUMENTOS_SEI_REFERENCIA,
    UNIDADES_OUTROS,
    UNIDADES_SEAD,
    UNIDADES_SESAP,
)


# ==============================================================================
# CONFIGURAÇÃO GERAL DA PÁGINA
# ==============================================================================

BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_PDF.mkdir(parents=True, exist_ok=True)

st.set_page_config(
    page_title="COADI-SPI-GAEB · Patrimônio e Infraestrutura | SESAP-RN",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inicializa banco de dados e migrações
inicializar()


# ==============================================================================
# ESTILOS CSS PROFISSIONAIS E MODERNOS
# ==============================================================================

st.markdown("""
<style>
    /* Cores Institucionais e Tipografia */
    :root {
        --azul-marinho: #0f2b48;
        --azul-primario: #1d4ed8;
        --azul-hover: #1e40af;
        --azul-gelo: #f1f5f9;
        --fundo-cinza: #f8fafc;
        --borda-suave: #e2e8f0;
        --texto-escuro: #1e293b;
        --texto-mutado: #64748b;
    }

    .stApp {
        background-color: #f8fafc;
        color: #1e293b;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }

    /* Cabeçalho do App */
    .top-header {
        background: linear-gradient(135deg, #0f2b48 0%, #1e3a8a 100%);
        color: white;
        padding: 22px 28px;
        border-radius: 12px;
        margin-bottom: 24px;
        box-shadow: 0 4px 12px rgba(15, 43, 72, 0.12);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .top-header h1 {
        color: #ffffff;
        font-size: 24px;
        font-weight: 800;
        margin: 0;
        padding: 0;
        letter-spacing: -0.5px;
    }
    .top-header p {
        color: #cbd5e1;
        font-size: 13px;
        margin: 4px 0 0 0;
    }

    /* Cards Informativos */
    .gov-card {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 18px 22px;
        margin-bottom: 16px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.03);
    }
    .gov-card:hover {
        border-color: #cbd5e1;
    }

    /* Badges */
    .badge-regime {
        display: inline-block;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 700;
        border-radius: 6px;
        background-color: #dbeafe;
        color: #1e40af;
        border: 1px solid #bfdbfe;
        margin-right: 6px;
    }
    .badge-orgao {
        display: inline-block;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 700;
        border-radius: 6px;
        background-color: #f1f5f9;
        color: #334155;
        border: 1px solid #cbd5e1;
        margin-right: 6px;
    }
    .badge-alerta {
        display: inline-block;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 700;
        border-radius: 6px;
    }

    /* Card de Ação Sugerida */
    .action-card {
        border: 1.5px solid #e2e8f0;
        border-radius: 10px;
        padding: 16px;
        background: #ffffff;
        margin-bottom: 12px;
        transition: all 0.2s ease;
    }
    .action-card-selected {
        border: 2px solid #1d4ed8;
        background: #eff6ff;
    }

    /* Caixa de Destino e Tramitação */
    .box-tramitacao {
        background-color: #f8fafc;
        border-left: 5px solid #1d4ed8;
        border-radius: 6px;
        padding: 14px 18px;
        margin: 12px 0;
    }

    /* Botões */
    div.stButton > button:first-child {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s;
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


def _abrir_processo_no_analisador(numero_processo: str) -> None:
    detalhe = obter_detalhe_processo(numero_processo)
    processo = detalhe.get("processo") or {}
    dados_locais = extrair_dados_locais(
        processo.get("texto") or "",
        numero_processo,
    )
    orientacao = diagnosticar_e_orientar(dados_locais)
    st.session_state["processo_ativo"] = numero_processo
    st.session_state["resultado_analise"] = {
        "numero": numero_processo,
        "local": dados_locais,
        "ia": {"resumo": processo.get("resumo") or ""},
        "orientacao": orientacao,
    }
    st.session_state["opcao_acao_selecionada"] = orientacao["acao_recomendada"]["id"]
    st.session_state["menu_principal"] = "1. Análise de processo"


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
    motivo_rota = (
        ia_resultado.get("proximos_passos")
        or acao_recomendada.get("descricao")
        or "Não foi possível gerar uma justificativa específica; revisar o fluxo manualmente."
    )
    with st.container(border=True):
        st.subheader("Documentos, destino e assinaturas")
        destino = orientacao.get("unidade_destino") or "Unidade competente a confirmar no cadastro do SEI"
        st.write("**Setor/unidade destinatária sugerida:**", destino)
        st.caption("Confirme a sigla, competência, unidade e ordem de tramitação no cadastro vigente do SEI.")
        st.write("**Documento a produzir no SEI:**", tipo_documento)
        st.markdown("**Por que essa rota foi sugerida?**")
        st.write(motivo_rota)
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

st.sidebar.markdown("""
<div style="padding: 10px 0 16px 0; border-bottom: 1px solid #e2e8f0; margin-bottom: 16px;">
    <div style="font-size: 11px; font-weight: 800; color: #1d4ed8; letter-spacing: 1.5px;">ESTADO DO RN</div>
    <div style="font-size: 18px; font-weight: 800; color: #0f2b48;">COADI-SPI-GAEB</div>
    <div style="font-size: 12px; color: #64748b;">Subcoordenadoria de Patrimônio e Infraestrutura · SESAP-RN</div>
</div>
""", unsafe_allow_html=True)

menu = st.sidebar.radio(
    "Áreas do sistema",
    [
        "1. Análise de processo",
        "2. Processos e histórico",
        "3. Medições e pagamentos",
        "4. Modelos, minutas e despachos",
        "5. Robô e leitura SEI",
        "6. Unidades e fluxos",
        "7. Consultoria IA",
        "8. Configurações",
    ],
    key="menu_principal",
)

# Status rápido da IA no rodapé da Sidebar
st.sidebar.markdown("---")
status_ollama = "🟢 Ativo (Local)" if ollama_disponivel() else "⚪ Inativo"
tem_gemini = "🟢 Configurado" if bool(get_gemini_key()) else "🟡 Não configurado"
st.sidebar.caption(f"**Motor IA:**\n- Ollama: {status_ollama}\n- Gemini: {tem_gemini}")
st.sidebar.checkbox(
    "Autorizar envio do texto ao Gemini",
    value=False,
    key="permitir_ia_externa",
    help=(
        "Se o Ollama local não estiver disponível, permite enviar o texto do processo "
        "à API externa do Google Gemini. Não habilite para conteúdo restrito ou pessoal "
        "sem autorização institucional."
    ),
)


# ==============================================================================
# 1. ABA: ANÁLISE RÁPIDA / LEITURA EM TELA (PRINCIPAL)
# ==============================================================================

if menu == "1. Análise de processo":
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

    # PAINEL DE CONEXÃO DIRETA COM O NAVEGADOR DO SEI-RN (SEM CMD PRETO, SEM DUPLICATAS)
    robo = get_robo()
    conectado = robo.esta_conectado()

    with st.container():
        st.markdown("""
        <div style="background:#ffffff; border:1.5px solid #1d4ed8; border-radius:10px; padding:16px 20px; margin-bottom:18px; box-shadow:0 2px 8px rgba(29,78,216,0.08);">
            <div style="font-size:16px; font-weight:800; color:#0f2b48; margin-bottom:4px;">
                🤖 Conexão com Navegador SEI-RN & Leitura em Tela
            </div>
            <div style="font-size:13px; color:#475569; margin-bottom:12px;">
                Conecte ao Chrome, faça seu login com senha e abra o processo no SEI. Ao clicar no botão abaixo, o robô lerá a tela atual e os <b>processos relacionados</b>, preenchendo automaticamente toda a página de soluções com diagnóstico, próximas ações, local de tramitação e minuta pronta!
            </div>
        </div>
        """, unsafe_allow_html=True)

        col_con1, col_con2, col_con3 = st.columns([2, 3, 1])

        with col_con1:
            if not conectado:
                if st.button("🌐 1. Conectar ao SEI-RN (Abrir Chrome)", type="primary", width="stretch"):
                    with st.spinner("Iniciando Chrome no SEI-RN..."):
                        robo.abrir_navegador()
                        st.success("Navegador Chrome aberto! Digite seu login/senha na janela do Chrome.")
                        st.rerun()
            else:
                st.markdown("<div style='padding:8px 0; color:#15803d; font-weight:700;'>🟢 Chrome Conectado ao SEI-RN</div>", unsafe_allow_html=True)

        with col_con2:
            btn_disabled = not conectado
            if st.button(
                "⚡ LER PROCESSO EM TELA (E RELACIONADOS) E GERAR SOLUÇÕES AGORA",
                type="primary",
                width="stretch",
                disabled=btn_disabled,
                help="Lê o processo atualmente aberto na tela do Chrome e seus processos relacionados vinculados."
            ):
                with st.spinner("Lendo processo na tela do Chrome e analisando processos relacionados..."):
                    res = robo.capturar_processo_tela_atual(
                        permitir_ia_externa=st.session_state["permitir_ia_externa"]
                    )
                    if res.get("sucesso"):
                        st.session_state["resultado_analise"] = res["analise"]
                        st.session_state["processo_ativo"] = res["processo"]
                        st.session_state["opcao_acao_selecionada"] = res["analise"]["orientacao"]["acao_recomendada"]["id"]
                        st.session_state["escopo_leitura_atual"] = res.get("escopo_leitura")
                        st.session_state["menu_principal"] = "1. Análise de processo"
                        st.rerun()
                    else:
                        st.warning(f"⚠️ {res.get('mensagem')}")

        with col_con3:
            if conectado:
                if st.button("❌ Fechar Chrome", width="stretch"):
                    robo.fechar_navegador()
                    st.rerun()
            else:
                st.markdown(
                    '<a href="https://sei.rn.gov.br/sei/" target="_blank">'
                    '<button style="width:100%; background:#f1f5f9; color:#334155; border:1px solid #cbd5e1; padding:8px 10px; border-radius:8px; font-size:12px; font-weight:600; cursor:pointer;">'
                    'Abrir SEI Externo'
                    '</button></a>',
                    unsafe_allow_html=True,
                )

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
        st.markdown("**Copie o texto do processo ou despacho aberto no SEI e cole abaixo:**")
        col_num, col_limpar = st.columns([3, 1])
        with col_num:
            numero_informado = st.text_input(
                "Número do Processo SEI (opcional se constar no texto)",
                placeholder="Ex: 00610023.001234/2024-56",
                key="input_num_manual",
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
            if st.button("Carregar Dados do Processo", width="stretch"):
                p_escolhido = lista_banco[sel_idx]
                st.session_state["processo_ativo"] = p_escolhido["numero"]
                det = obter_detalhe_processo(p_escolhido["numero"])
                texto_para_analisar = (det["processo"] or {}).get("texto") or ""
                numero_informado = p_escolhido["numero"]
        else:
            st.info("Nenhum processo salvo ainda no banco. Cole um texto ou envie um PDF para começar!")

    # Botão de Execução de Análise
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
                )
                st.session_state["resultado_analise"] = res
                st.session_state["processo_ativo"] = res["numero"]
                st.session_state["opcao_acao_selecionada"] = res["orientacao"]["acao_recomendada"]["id"]
                st.success("✅ Análise concluída com sucesso!")
                st.rerun()

    # ==============================================================================
    # RESULTADO DA ANÁLISE E PAINEL DE AÇÕES
    # ==============================================================================
    if st.session_state.get("resultado_analise"):
        res = st.session_state["resultado_analise"]
        orientacao = res["orientacao"]
        local = res["local"]
        num_proc = res["numero"]

        st.markdown("## 📊 Diagnóstico e Solução do Processo")

        # 1. Card de Identificação e Metadados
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

        # 2. Métricas Rápidas
        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        col_m1.metric("Tipo Identificado", orientacao["tipo_processo"])
        col_m2.metric("Contratos / Aditivos", len(local["contratos"]) + len(local["aditivos"]))
        col_m3.metric("Empenhos / NFs", f"{len(local['empenhos'])} NE / {len(local['notas_fiscais'])} NF")
        col_m4.metric("Docs SEI Mapeados", len(local["ids_documentos"]))

        # 3. Sugestões de próximos passos
        st.markdown("### 🎯 Escolha a Próxima Ação a Ser Efetuada")
        st.caption(
            "Sugestões de próximos passos com base no texto disponível; "
            "confirme fatos, documentos, competência e regras antes de decidir ou tramitar."
        )

        opcoes = orientacao["opcoes_acoes"]
        nomes_opcoes = [f"{o['titulo']} ({o['urgencia']})" for o in opcoes]

        # Mapeia índice da opção selecionada
        idx_selecionado = 0
        if st.session_state.get("opcao_acao_selecionada"):
            for i, o in enumerate(opcoes):
                if o["id"] == st.session_state["opcao_acao_selecionada"]:
                    idx_selecionado = i
                    break

        escolha_idx = st.selectbox(
            "Ação a ser executada pelo servidor:",
            range(len(opcoes)),
            index=idx_selecionado,
            format_func=lambda i: nomes_opcoes[i],
            key="sel_acao_proxima",
        )

        acao_atual = opcoes[escolha_idx]
        st.session_state["opcao_acao_selecionada"] = acao_atual["id"]

        # Card de Detalhes da Ação Escolhida
        alerta = calcular_alerta_visual(acao_atual["urgencia"])
        st.markdown(f"""
        <div class="box-tramitacao">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                <span style="font-weight: 700; font-size: 16px; color: #0f2b48;">📍 Local e Detalhes da Tramitação:</span>
                <span style="background: {alerta['cor_bg']}; color: {alerta['cor_texto']}; border: 1px solid {alerta['cor_borda']}; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 11px;">
                    {alerta['icone']} {alerta['texto']}
                </span>
            </div>
            <div style="font-size: 13.5px; color: #334155; line-height: 1.5;">
                • <b>Unidade de Destino no SEI:</b> <span style="color: #1d4ed8; font-weight: 700;">{acao_atual['unidade_destino']}</span><br>
                • <b>Tipo de Documento a Gerar no SEI:</b> <span style="font-weight: 600;">{acao_atual['documento_sei']}</span><br>
                • <b>Fundamento da Ação:</b> {acao_atual['descricao']}
            </div>
        </div>
        """, unsafe_allow_html=True)

        # 4. Minuta Adaptada Pronta para Copiar e Colar
        st.markdown("### ✍️ Minuta Pronta para o SEI-RN")
        st.caption("Texto sucinto, com todos os requisitos legais essenciais e identificação dos IDs para colar diretamente no editor do SEI:")

        # Gera o texto da minuta com os dados do processo
        minuta_dict = gerar_minuta_customizada(
            id_modelo=acao_atual["modelo_id"],
            dados_processo=local,
        )
        texto_minuta = minuta_dict["texto_minuta"]

        # Editor de visualização da minuta
        texto_editado = st.text_area(
            "Conteúdo da Minuta (adaptável):",
            value=texto_minuta,
            height=320,
            key=f"area_minuta_{acao_atual['id']}",
        )

        col_copia, col_txt, col_docx = st.columns([2, 1, 1])

        with col_copia:
            with st.expander("📋 Ver Texto Formatado para Copiar (Ctrl+C)", expanded=False):
                st.code(texto_editado, language="text")
                st.caption("Dica: Clique no ícone de cópia no canto superior direito do bloco acima para copiar direto para o SEI!")

        with col_txt:
            st.download_button(
                "💾 Baixar .txt",
                data=texto_editado.encode("utf-8"),
                file_name=f"{num_proc.replace('/', '_').replace('.', '_')}_minuta.txt",
                mime="text/plain",
                width="stretch",
            )

        with col_docx:
            bytes_docx = gerar_docx_minuta(
                titulo=minuta_dict["titulo"],
                texto_minuta=texto_editado,
                dados_processo=local,
                orgao=orientacao["orgao"],
            )
            st.download_button(
                "📄 Baixar rascunho .docx",
                data=bytes_docx,
                file_name=f"{num_proc.replace('/', '_').replace('.', '_')}_minuta.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                width="stretch",
            )

        # 5. Checklist de Normas SEI e Leis 14.133 / 8.666
        with st.expander("Pontos para conferência da instrução", expanded=False):
            st.caption(
                f"Regime identificado: {orientacao['regime_legal']}. "
                "Os itens abaixo são condicionais, não confirmam obrigatoriedade nem regularidade; "
                "marque apenas após conferir os autos e as regras aplicáveis."
            )
            for idx, item in enumerate(local.get("checklist", [])):
                st.checkbox(
                    item["item"],
                    value=False,
                    key=f"chk_{num_proc}_{idx}",
                )


# ==============================================================================
# 2. ABA: PROCESSOS & HISTÓRICO
# ==============================================================================

elif menu == "2. Processos e histórico":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>Processos por acompanhar</h1>
            <p>Consulte os processos atribuídos a você no SEI e os resumos já analisados.</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    aba_atribuidos, aba_historico = st.tabs(
        ["Atribuídos a mim (SEI)", "Histórico de análises"]
    )

    with aba_atribuidos:
        st.caption(
            "A leitura usa a sessão autenticada do robô no SEI. Os resumos e despachos "
            "são rascunhos assistivos; confirme o processo e as fontes antes de usar."
        )
        robo_processos = get_robo()
        conectado_processos = robo_processos.esta_conectado()
        col_status, col_limite, col_acao = st.columns([2, 1, 2])
        with col_status:
            if conectado_processos:
                st.success("Navegador conectado ao SEI")
            else:
                st.info("Conecte o navegador e entre no SEI pela aba “Robô e leitura SEI”.")
        with col_limite:
            limite_atribuidos = st.number_input(
                "Máximo de processos",
                min_value=1,
                max_value=100,
                value=15,
                step=1,
                key="limite_processos_atribuidos",
            )
        with col_acao:
            if st.button(
                "Ler processos atribuídos",
                type="primary",
                width="stretch",
                disabled=not conectado_processos,
                key="ler_processos_atribuidos",
            ):
                try:
                    with st.spinner("Lendo processos atribuídos no SEI..."):
                        st.session_state["processos_atribuidos_resultado"] = (
                            robo_processos.varrer_processos_atribuidos(
                                limite=int(limite_atribuidos),
                                permitir_ia_externa=st.session_state["permitir_ia_externa"],
                            )
                        )
                    if st.session_state["processos_atribuidos_resultado"]:
                        st.success(
                            f"{len(st.session_state['processos_atribuidos_resultado'])} "
                            "processo(s) lido(s)."
                        )
                    else:
                        st.warning(
                            "A leitura não retornou processos. Confira o login, a lista "
                            "“Atribuídos a mim” e as permissões no SEI."
                        )
                except Exception as erro:
                    st.error(f"Falha ao ler os processos atribuídos: {erro}")

        processos_atribuidos = st.session_state["processos_atribuidos_resultado"]
        if processos_atribuidos:
            tipos_atribuidos = [
                str(
                    (processo.get("orientacao") or {}).get("tipo_processo")
                    or (processo.get("local") or {}).get("tipo_processo")
                    or "GERAL"
                ).upper()
                for processo in processos_atribuidos
            ]
            urgencias_atribuidas = [
                str(
                    (processo.get("orientacao") or {}).get("urgencia")
                    or (processo.get("ia") or {}).get("urgencia")
                    or "NÃO INFORMADA"
                ).upper()
                for processo in processos_atribuidos
            ]
            total_urgentes = sum(
                urgencia in {"ALTA", "URGENTE", "CRÍTICA", "CRITICA"}
                for urgencia in urgencias_atribuidas
            )
            total_medicoes_obras = sum(
                tipo in {"MEDICAO", "OBRA", "PAGAMENTO"}
                for tipo in tipos_atribuidos
            )
            metrica_processos, metrica_urgentes, metrica_medicoes = st.columns(3)
            metrica_processos.metric(
                "Processos lidos nesta sessão",
                len(processos_atribuidos),
                border=True,
            )
            metrica_urgentes.metric(
                "Urgência alta indicada",
                total_urgentes,
                border=True,
            )
            metrica_medicoes.metric(
                "Processos de obras, medições ou pagamentos",
                total_medicoes_obras,
                border=True,
            )
            linhas_atribuidos = []
            for processo in processos_atribuidos:
                orientacao_processo = processo.get("orientacao") or {}
                dados_processo = processo.get("local") or {}
                ia_processo = processo.get("ia") or {}
                urgencia_processo = str(
                    orientacao_processo.get("urgencia")
                    or ia_processo.get("urgencia")
                    or "Não informada"
                ).upper()
                linhas_atribuidos.append({
                    "Processo SEI": processo.get("numero") or "Não identificado",
                    "Assunto": ia_processo.get("tema") or dados_processo.get("tema") or "Não identificado",
                    "Tipo": orientacao_processo.get("tipo_processo") or dados_processo.get("tipo_processo") or "GERAL",
                    "Urgência indicada": urgencia_processo,
                    "Pendência sinalizada": ia_processo.get("pendencias") or "Não identificada automaticamente",
                    "Documento sugerido": orientacao_processo.get("tipo_documento_sei") or "A confirmar",
                    "Destino sugerido": orientacao_processo.get("unidade_destino") or "A confirmar no SEI",
                })
            st.dataframe(
                linhas_atribuidos,
                hide_index=True,
                alt="Resumo dos processos atribuídos lidos nesta sessão",
            )

            for indice, processo in enumerate(processos_atribuidos):
                numero_atribuido = processo.get("numero") or f"processo_{indice}"
                dados_processo = processo.get("local") or {}
                orientacao_processo = processo.get("orientacao") or {}
                ia_processo = processo.get("ia") or {}
                acao_recomendada = orientacao_processo.get("acao_recomendada") or {}
                resumo_processo = ia_processo.get("resumo") or "Resumo não disponível."
                urgencia_processo = str(
                    orientacao_processo.get("urgencia")
                    or ia_processo.get("urgencia")
                    or "Não informada"
                ).upper()
                solucao_ia = ia_processo.get("proximos_passos") or ""
                pendencias_ia = ia_processo.get("pendencias") or ""
                riscos_ia = ia_processo.get("riscos") or ""
                minuta_processo = (
                    orientacao_processo.get("minuta_padrao")
                    or processo.get("minuta_gerada")
                    or ""
                )

                with st.expander(
                    f"{numero_atribuido} · "
                    f"{orientacao_processo.get('tipo_processo') or 'GERAL'} · "
                    f"Urgência: {urgencia_processo}"
                ):
                    if urgencia_processo in {"ALTA", "URGENTE", "CRÍTICA", "CRITICA"}:
                        st.warning("Urgência alta indicada automaticamente; confirme prazos e fatos nos autos.")
                    elif urgencia_processo == "MÉDIA" or urgencia_processo == "MEDIA":
                        st.info("Urgência média indicada automaticamente; confirme os prazos nos autos.")
                    st.markdown("**Resumo para triagem**")
                    st.text(resumo_processo)
                    st.markdown("**Solução sugerida pela IA**")
                    st.text(
                        solucao_ia
                        or acao_recomendada.get("descricao")
                        or "A IA não gerou uma sugestão; confira os autos manualmente."
                    )
                    if pendencias_ia:
                        st.write("**Pendências apontadas pela IA:**", pendencias_ia)
                        st.warning(f"Pendência para conferência: {pendencias_ia}")
                    if riscos_ia:
                        st.write("**Riscos para conferência:**", riscos_ia)
                    st.write(
                        "**Ação sugerida pelo orientador local:**",
                        acao_recomendada.get("titulo") or "Revisar as peças e identificar a providência cabível.",
                    )
                    st.caption(
                        "A resposta da IA é apoio à triagem, não decisão administrativa nem parecer jurídico."
                    )
                    st.write(
                        "**Documento:**",
                        orientacao_processo.get("tipo_documento_sei") or "A confirmar",
                        "| **Destino:**",
                        orientacao_processo.get("unidade_destino") or "A confirmar no SEI",
                    )
                    st.markdown("**Referências extraídas para conferência**")
                    st.caption(
                        "A presença de um número ou valor no texto não confirma medição, "
                        "recebimento, liquidação ou pagamento."
                    )
                    st.table({
                        "Contrato(s)": ", ".join(dados_processo.get("contratos") or []) or "Não identificado",
                        "Medição(ões)": ", ".join(dados_processo.get("medicoes") or []) or "Não identificada",
                        "Valor(es)": ", ".join(dados_processo.get("valores") or []) or "Não identificado",
                        "Nota(s) fiscal(is)": ", ".join(dados_processo.get("notas_fiscais") or []) or "Não identificada",
                        "Empenho(s)": ", ".join(dados_processo.get("empenhos") or []) or "Não identificado",
                        "Ordem(ns) bancária(s)": ", ".join(dados_processo.get("ordens_bancarias") or []) or "Não identificada",
                    }, border="horizontal", width="stretch")
                    _render_dados_de_tramitacao(
                        dados_processo=dados_processo,
                        orientacao=orientacao_processo,
                        ia_resultado=ia_processo,
                        chave=f"atribuido_{indice}_{numero_atribuido}",
                        rascunho=minuta_processo,
                    )
                    st.button(
                        "Abrir análise completa",
                        key=f"abrir_atribuido_{indice}_{numero_atribuido}",
                        on_click=_abrir_processo_no_analisador,
                        args=(numero_atribuido,),
                    )
        else:
            st.info(
                "Ainda não há resultados nesta sessão. Conecte-se ao SEI e selecione "
                "“Ler processos atribuídos” para gerar resumos e rascunhos."
            )

    with aba_historico:
        c_busca, c_filtro_org = st.columns([3, 1])
        with c_busca:
            termo_busca = st.text_input(
                "Buscar por número, assunto, contrato ou empenho",
                placeholder="Ex.: processo, material hospitalar, contrato...",
                key="busca_historico_processos",
            )
        with c_filtro_org:
            filtro_org = st.selectbox(
                "Órgão",
                ["Todos", "SEAD-RN", "SESAP-RN"],
                key="filtro_orgao_historico",
            )

        processos_encontrados = buscar_processos(
            termo=termo_busca,
            filtro_orgao=filtro_org,
            limite=100,
        )

        if not processos_encontrados:
            st.info(
                "Nenhum processo localizado. Analise um processo ou consulte os "
                "atribuídos a você na primeira aba."
            )
        else:
            st.caption(f"{len(processos_encontrados)} processo(s) no histórico")
            for p in processos_encontrados:
                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns([3, 2, 2, 1])
                    with c1:
                        st.markdown(f"**{p['numero']}**")
                        st.caption(f"Assunto: {p.get('tema') or 'Não identificado'}")
                    with c2:
                        st.write(p.get("orgao") or "Órgão não identificado")
                        st.caption(f"Regime: {p.get('regime_legal') or 'Não identificado'}")
                    with c3:
                        st.write(f"Tipo: {p.get('tipo_processo') or 'GERAL'}")
                        st.caption(f"Prioridade registrada: {(p.get('urgencia') or 'Não informada').upper()}")
                    with c4:
                        st.button(
                            "Abrir",
                            key=f"btn_abrir_{p['numero']}",
                            width="stretch",
                            on_click=_abrir_processo_no_analisador,
                            args=(p["numero"],),
                        )


# ==============================================================================
# 3. ABA: MEDIÇÕES E PAGAMENTOS
# ==============================================================================

elif menu == "3. Medições e pagamentos":
    st.title("Medições e pagamentos")
    st.caption(
        "Ficha por medição e contrato: registre valores, documentos fiscais, pagamento, "
        "vigência, fiscais e contatos. Dados não localizados permanecem como não informados."
    )
    st.caption(
        "O status cadastrado é informativo; confirme liquidação e quitação nos documentos "
        "oficiais do processo e no sistema financeiro."
    )

    with st.expander("Cadastrar ou atualizar dados", expanded=False):
        cadastros_medicao = st.tabs(
            ["Medição", "Pagamento", "Contrato", "Fiscal", "Contato da empresa"]
        )
        with cadastros_medicao[0]:
            with st.form("form_cadastro_medicao"):
                st.subheader("Dados da medição")
                processo_novo = st.text_input("Processo SEI", key="cad_med_processo")
                contrato_novo = st.text_input("Número do contrato", key="cad_med_contrato")
                medida_col1, medida_col2 = st.columns(2)
                numero_medicao_novo = medida_col1.number_input(
                    "Número da medição", min_value=1, step=1, value=1
                )
                data_medicao_nova = medida_col2.text_input(
                    "Data da medição (DD/MM/AAAA)"
                )
                valor_col1, valor_col2 = st.columns(2)
                valor_medicao_novo = valor_col1.text_input("Valor da medição")
                empresa_nova = valor_col2.text_input("Empresa")
                empresa_col1, empresa_col2 = st.columns(2)
                cnpj_novo = empresa_col1.text_input("CNPJ")
                status_medicao_novo = empresa_col2.selectbox(
                    "Status do pagamento",
                    ["PENDENTE", "LIQUIDADO", "PAGO", "NÃO INFORMADO"],
                )
                docs_col1, docs_col2, docs_col3 = st.columns(3)
                nf_nova = docs_col1.text_input("Nota fiscal")
                empenho_novo = docs_col2.text_input("Empenho")
                ordem_bancaria_nova = docs_col3.text_input("Ordem bancária")
                salvar_medicao = st.form_submit_button("Salvar medição")
                if salvar_medicao:
                    if not processo_novo.strip() or not contrato_novo.strip():
                        st.error("Informe o processo SEI e o número do contrato.")
                    else:
                        salvar_medicao_completa(
                            numero_processo=processo_novo.strip(),
                            contrato=contrato_novo.strip(),
                            numero_medicao=int(numero_medicao_novo),
                            data_medicao=data_medicao_nova.strip(),
                            valor_medicao=valor_medicao_novo.strip(),
                            empresa=empresa_nova.strip(),
                            cnpj=cnpj_novo.strip(),
                            nota_fiscal=nf_nova.strip(),
                            empenho=empenho_novo.strip(),
                            ordem_bancaria=ordem_bancaria_nova.strip(),
                            status_pagamento=status_medicao_novo,
                        )
                        st.success("Medição registrada/atualizada.")
        with cadastros_medicao[1]:
            with st.form("form_cadastro_pagamento"):
                st.subheader("Evento de pagamento")
                pg_processo = st.text_input("Processo SEI", key="cad_pg_processo")
                pg_col_contrato, pg_col_medicao = st.columns(2)
                pg_contrato = pg_col_contrato.text_input(
                    "Número do contrato", key="cad_pg_contrato"
                )
                pg_medicao = pg_col_medicao.text_input(
                    "Número da medição", key="cad_pg_medicao"
                )
                pg_col1, pg_col2 = st.columns(2)
                pg_empenho = pg_col1.text_input("Empenho", key="cad_pg_empenho")
                pg_nf = pg_col2.text_input("Nota fiscal", key="cad_pg_nf")
                pg_col3, pg_col4 = st.columns(2)
                pg_ob = pg_col3.text_input("Ordem bancária", key="cad_pg_ob")
                pg_data = pg_col4.text_input("Data do pagamento (DD/MM/AAAA)")
                pg_col5, pg_col6 = st.columns(2)
                pg_valor = pg_col5.text_input("Valor pago/liquidado")
                pg_status = pg_col6.selectbox(
                    "Situação", ["PENDENTE", "LIQUIDADO", "PAGO"]
                )
                salvar_evento_pagamento = st.form_submit_button("Salvar evento")
                if salvar_evento_pagamento:
                    if not all(
                        (pg_processo.strip(), pg_contrato.strip(), pg_medicao.strip())
                    ):
                        st.error("Informe processo, contrato e número da medição.")
                    elif not any(
                        (pg_empenho.strip(), pg_nf.strip(), pg_ob.strip(), pg_data.strip())
                    ):
                        st.error("Informe empenho, nota fiscal, ordem bancária ou data.")
                    else:
                        salvar_pagamento(
                            numero_processo=pg_processo.strip(),
                            contrato=pg_contrato.strip(),
                            numero_medicao=pg_medicao.strip(),
                            empenho=pg_empenho.strip(),
                            nota_fiscal=pg_nf.strip(),
                            ordem_bancaria=pg_ob.strip(),
                            valor=pg_valor.strip(),
                            data_pagamento=pg_data.strip(),
                            status=pg_status,
                        )
                        st.success("Evento de pagamento registrado/atualizado.")
        with cadastros_medicao[2]:
            with st.form("form_cadastro_contrato"):
                st.subheader("Dados do contrato")
                contrato_processo = st.text_input("Processo SEI", key="cad_ct_processo")
                contrato_numero = st.text_input("Número do contrato", key="cad_ct_numero")
                ct_col1, ct_col2 = st.columns(2)
                contrato_empresa = ct_col1.text_input("Empresa contratada")
                contrato_cnpj = ct_col2.text_input("CNPJ", key="cad_ct_cnpj")
                ct_col3, ct_col4 = st.columns(2)
                contrato_vigencia = ct_col3.text_input("Vigência (início e fim)")
                contrato_situacao = ct_col4.text_input("Situação do contrato")
                contrato_valor = st.text_input("Valor global do contrato")
                salvar_dados_contrato = st.form_submit_button("Salvar contrato")
                if salvar_dados_contrato:
                    if not contrato_processo.strip() or not contrato_numero.strip():
                        st.error("Informe o processo SEI e o número do contrato.")
                    else:
                        salvar_contrato(
                            numero_processo=contrato_processo.strip(),
                            contrato=contrato_numero.strip(),
                            empresa=contrato_empresa.strip(),
                            cnpj=contrato_cnpj.strip(),
                            vigencia=contrato_vigencia.strip(),
                            situacao=contrato_situacao.strip(),
                            valor=contrato_valor.strip(),
                        )
                        st.success("Dados do contrato registrados/atualizados.")
        with cadastros_medicao[3]:
            with st.form("form_cadastro_fiscal"):
                st.subheader("Fiscal ou gestor do contrato")
                fiscal_processo = st.text_input("Processo SEI", key="cad_fiscal_processo")
                fiscal_contrato = st.text_input("Número do contrato", key="cad_fiscal_contrato")
                fiscal_nome = st.text_input("Nome do fiscal")
                fisc_col1, fisc_col2 = st.columns(2)
                fiscal_matricula = fisc_col1.text_input("Matrícula")
                fiscal_setor = fisc_col2.text_input("Setor")
                fisc_col3, fisc_col4 = st.columns(2)
                fiscal_cargo = fisc_col3.text_input("Cargo/função")
                fiscal_tipo = fisc_col4.selectbox("Designação", ["TITULAR", "SUBSTITUTO"])
                fiscal_portaria = st.text_input("Portaria/designação")
                fiscal_data = st.text_input("Data da designação (DD/MM/AAAA)")
                salvar_dados_fiscal = st.form_submit_button("Salvar fiscal")
                if salvar_dados_fiscal:
                    if not all(
                        (fiscal_processo.strip(), fiscal_contrato.strip(), fiscal_nome.strip())
                    ):
                        st.error("Informe processo, contrato e nome do fiscal.")
                    else:
                        salvar_fiscal(
                            numero_processo=fiscal_processo.strip(),
                            contrato=fiscal_contrato.strip(),
                            nome=fiscal_nome.strip(),
                            matricula=fiscal_matricula.strip(),
                            setor=fiscal_setor.strip(),
                            cargo=fiscal_cargo.strip(),
                            tipo_fiscal=fiscal_tipo,
                            portaria=fiscal_portaria.strip(),
                            data_designacao=fiscal_data.strip(),
                        )
                        salvar_contrato(
                            numero_processo=fiscal_processo.strip(),
                            contrato=fiscal_contrato.strip(),
                            fiscal=fiscal_nome.strip(),
                        )
                        st.success("Fiscal registrado para o contrato.")
        with cadastros_medicao[4]:
            with st.form("form_cadastro_contato_empresa"):
                st.subheader("Contato da empresa")
                contato_processo = st.text_input("Processo SEI", key="cad_cont_processo")
                contato_cnpj = st.text_input("CNPJ da empresa", key="cad_cont_cnpj")
                contato_nome = st.text_input("Nome do contato")
                contato_col1, contato_col2 = st.columns(2)
                contato_email = contato_col1.text_input("E-mail")
                contato_telefone = contato_col2.text_input("Telefone")
                salvar_dados_contato = st.form_submit_button("Salvar contato")
                if salvar_dados_contato:
                    if not all(
                        (contato_processo.strip(), contato_nome.strip(), contato_cnpj.strip())
                    ):
                        st.error("Informe processo, CNPJ e nome do contato.")
                    else:
                        salvar_contato(
                            numero_processo=contato_processo.strip(),
                            nome=contato_nome.strip(),
                            email=contato_email.strip(),
                            telefone=contato_telefone.strip(),
                            cnpj=contato_cnpj.strip(),
                        )
                        st.success("Contato da empresa registrado/atualizado.")

    filtro_col1, filtro_col2 = st.columns(2)
    with filtro_col1:
        filtro_processo_medicao = st.text_input("Filtrar por processo SEI")
    with filtro_col2:
        filtro_contrato_medicao = st.text_input("Filtrar por contrato")

    registros_medicao = listar_medicoes_e_pagamentos(
        filtro_contrato=filtro_contrato_medicao,
        filtro_processo=filtro_processo_medicao,
    )
    if not registros_medicao:
        st.info("Nenhuma medição registrada para esses filtros. Analise um processo com documentos de medição para alimentar esta consulta.")
    else:
        st.write(f"**{len(registros_medicao)} registro(s)**")
        linhas_medicao = [
            {
                "Processo SEI": registro.get("numero_processo") or "—",
                "Contrato": registro.get("contrato") or "—",
                "Medição": registro.get("numero_medicao") or "—",
                "Data": registro.get("data_medicao") or "—",
                "Empresa": registro.get("empresa") or "—",
                "Valor": registro.get("valor_medicao") or "—",
                "Nota fiscal": registro.get("nota_fiscal") or "—",
                "Empenho": registro.get("empenho") or "—",
                "Ordem bancária": registro.get("ordem_bancaria") or "—",
                "Status": registro.get("status_pagamento") or "NÃO INFORMADO",
            }
            for registro in registros_medicao
        ]
        st.dataframe(
            linhas_medicao,
            hide_index=True,
            alt="Medições, contratos e dados de pagamento registrados",
        )

        opcoes_registros = list(range(len(registros_medicao)))
        registro_idx = st.selectbox(
            "Abrir detalhes da medição",
            opcoes_registros,
            format_func=lambda idx: (
                f"{registros_medicao[idx].get('numero_processo') or 'Processo não informado'}"
                f" · Medição {registros_medicao[idx].get('numero_medicao') or '—'}"
                f" · {registros_medicao[idx].get('empresa') or 'Empresa não identificada'}"
            ),
        )
        registro = registros_medicao[registro_idx]

        with st.container(border=True):
            st.subheader(
                f"Processo {registro.get('numero_processo') or 'não informado'}"
            )
            st.write(
                f"**Medição:** {registro.get('numero_medicao') or 'Não identificada'}"
                f" · **Contrato:** {registro.get('contrato') or 'Não identificado'}"
            )
            c_med1, c_med2, c_med3 = st.columns(3)
            c_med1.metric("Valor registrado", registro.get("valor_medicao") or "Não identificado")
            c_med2.metric("Status do pagamento", registro.get("status_pagamento") or "Não informado")
            c_med3.metric("Empresa", registro.get("empresa") or "Não identificada")
            st.write(
                "**Nota fiscal:**", registro.get("nota_fiscal") or "Não identificada",
                "| **Empenho:**", registro.get("empenho") or "Não identificado",
                "| **Ordem bancária:**", registro.get("ordem_bancaria") or "Não identificada",
            )

        numero_processo_medicao = registro.get("numero_processo") or ""
        numero_contrato_medicao = registro.get("contrato") or ""
        cnpj_medicao = registro.get("cnpj") or ""
        dados_contratos = listar_contratos(
            numero_processo=numero_processo_medicao or None,
            contrato=numero_contrato_medicao or None,
        )
        contrato_confirmado = bool(numero_contrato_medicao and len(dados_contratos) == 1)
        if not numero_contrato_medicao and len(dados_contratos) > 1:
            st.warning(
                "Há mais de um contrato neste processo e a medição não informa qual deles; "
                "não é seguro atribuir vigência ou fiscais a esta medição."
            )
            st.dataframe(
                [
                    {
                        "Contrato": item.get("contrato") or "Não identificado",
                        "Empresa": item.get("empresa") or "Não informada",
                        "Vigência": item.get("vigencia") or "Não informada",
                        "Situação": item.get("situacao") or "Não informada",
                    }
                    for item in dados_contratos
                ],
                hide_index=True,
                alt="Contratos encontrados no processo sem vínculo confirmado com esta medição",
            )
        elif not numero_contrato_medicao and len(dados_contratos) == 1:
            st.info(
                "Há um contrato cadastrado neste processo, mas a medição não informa seu número; "
                "os dados abaixo não serão atribuídos automaticamente a ela."
            )
        elif numero_contrato_medicao and len(dados_contratos) > 1:
            st.warning(
                "Existem cadastros duplicados para este processo/contrato; "
                "confirme os dados antes de utilizá-los."
            )
        elif numero_contrato_medicao and not dados_contratos:
            st.info("Não há cadastro de vigência/situação para este contrato.")

        with st.container(border=True):
            st.subheader("Contrato, fiscais e contatos")
            if contrato_confirmado:
                dados_contrato = dados_contratos[0]
                if not cnpj_medicao:
                    cnpj_medicao = dados_contrato.get("cnpj") or ""
                st.table(
                    {
                        "Empresa contratada": dados_contrato.get("empresa") or "Não informada",
                        "CNPJ": dados_contrato.get("cnpj") or "Não informado",
                        "Vigência": dados_contrato.get("vigencia") or "Não informada",
                        "Situação": dados_contrato.get("situacao") or "Não informada",
                        "Valor global": dados_contrato.get("valor") or "Não informado",
                    },
                    border="horizontal",
                    width="stretch",
                )
                if dados_contrato.get("fiscal"):
                    st.caption(
                        "Fiscal informado no cadastro do contrato: "
                        f"{dados_contrato['fiscal']}"
                    )
            elif len(dados_contratos) == 1:
                contrato_possivel = dados_contratos[0]
                st.table(
                    {
                        "Contrato localizado (não associado)": contrato_possivel.get("contrato") or "Não identificado",
                        "Empresa": contrato_possivel.get("empresa") or "Não informada",
                        "CNPJ": contrato_possivel.get("cnpj") or "Não informado",
                        "Vigência": contrato_possivel.get("vigencia") or "Não informada",
                    },
                    border="horizontal",
                    width="stretch",
                )
            elif not dados_contratos:
                st.info("Contrato e vigência não identificados no cadastro local.")

            fiscais_medicao = listar_fiscais(
                contrato=numero_contrato_medicao or None,
                numero_processo=numero_processo_medicao or None,
            )
            if fiscais_medicao:
                st.markdown(
                    "**Fiscais cadastrados**"
                    if numero_contrato_medicao
                    else "**Fiscais do processo (vínculo com esta medição não confirmado)**"
                )
                st.dataframe(
                    [
                        {
                            "Contrato": fiscal.get("contrato") or "Não identificado",
                            "Nome": fiscal.get("nome") or "Não informado",
                            "Tipo": fiscal.get("tipo_fiscal") or "Não informado",
                            "Matrícula": fiscal.get("matricula") or "Não informada",
                            "Setor": fiscal.get("setor") or "Não informado",
                            "Portaria": fiscal.get("portaria") or "Não informada",
                            "Designação": fiscal.get("data_designacao") or "Não informada",
                        }
                        for fiscal in fiscais_medicao
                    ],
                    hide_index=True,
                    alt="Fiscais cadastrados no contrato ou no processo",
                )
            else:
                st.caption("Nenhum fiscal cadastrado para a combinação de processo/contrato.")

            contatos_medicao = listar_contatos(
                numero_processo=numero_processo_medicao or None,
                cnpj=cnpj_medicao or None,
            )
            if contatos_medicao:
                st.markdown("**Contatos da empresa**" if cnpj_medicao else "**Contatos cadastrados no processo (empresa não confirmada)**")
                st.dataframe(
                    [
                        {
                            "Nome": contato.get("nome") or "Não informado",
                            "E-mail": contato.get("email") or "Não informado",
                            "Telefone": contato.get("telefone") or "Não informado",
                            "CNPJ": contato.get("cnpj") or "Não informado",
                        }
                        for contato in contatos_medicao
                    ],
                    hide_index=True,
                    alt="Contatos cadastrados da empresa ou do processo",
                )
            else:
                st.caption("Nenhum contato identificado para a empresa/processo.")

        empenho_medicao = registro.get("empenho") or ""
        nf_medicao = registro.get("nota_fiscal") or ""
        ob_medicao = registro.get("ordem_bancaria") or ""
        if empenho_medicao or nf_medicao or ob_medicao:
            vinculo_pagamento_confirmado = bool(
                numero_contrato_medicao and registro.get("numero_medicao")
            )
            pagamentos_medicao = listar_pagamentos(
                numero_processo_medicao,
                contrato=numero_contrato_medicao or None,
                numero_medicao=str(registro.get("numero_medicao") or "") or None,
                empenho=empenho_medicao or None,
                nota_fiscal=nf_medicao or None,
                ordem_bancaria=ob_medicao or None,
            )
            eventos_candidatos = []
            if vinculo_pagamento_confirmado and not pagamentos_medicao:
                eventos_candidatos = listar_pagamentos(
                    numero_processo_medicao,
                    empenho=empenho_medicao or None,
                    nota_fiscal=nf_medicao or None,
                    ordem_bancaria=ob_medicao or None,
                )
            st.subheader(
                "Histórico de liquidação/pagamento"
                if vinculo_pagamento_confirmado
                else "Eventos financeiros coincidentes no processo"
            )
            if eventos_candidatos:
                st.warning(
                    "Há eventos com os mesmos identificadores financeiros, mas sem vínculo "
                    "confirmado com o contrato e a medição selecionados."
                )
            elif not vinculo_pagamento_confirmado:
                st.warning(
                    "A medição não tem contrato/número identificados; qualquer evento "
                    "exibido abaixo coincide apenas pelos identificadores disponíveis e "
                    "não está vinculado com segurança a esta medição."
                )
            eventos_exibidos = pagamentos_medicao or eventos_candidatos
            if eventos_exibidos:
                st.dataframe(
                    [
                        {
                            "Contrato": pg.get("contrato") or "Não informado",
                            "Medição": pg.get("numero_medicao") or "Não informada",
                            "Data do pagamento": pg.get("data_pagamento") or "Não informada",
                            "Valor": pg.get("valor") or "Não informado",
                            "Status": pg.get("status") or "Não informado",
                            "Empenho": pg.get("empenho") or "Não informado",
                            "Nota fiscal": pg.get("nota_fiscal") or "Não informada",
                            "Ordem bancária": pg.get("ordem_bancaria") or "Não informada",
                        }
                        for pg in eventos_exibidos
                    ],
                    hide_index=True,
                    alt="Eventos financeiros relacionados ou coincidentes com a medição",
                )
            else:
                st.info("Não há evento de pagamento correspondente aos identificadores desta medição.")
        else:
            st.info(
                "Não é possível vincular um evento de pagamento a esta medição sem empenho, "
                "nota fiscal ou ordem bancária registrados."
            )

        with st.expander("Dados completos do registro"):
            st.json(registro)
        if numero_processo_medicao:
            st.button(
                "Abrir processo na análise",
                key=f"abrir_processo_medicao_{registro.get('id')}",
                on_click=_abrir_processo_no_analisador,
                args=(numero_processo_medicao,),
            )

        detalhe_medicao = obter_detalhe_processo(numero_processo_medicao) if numero_processo_medicao else {}
        processo_medicao = detalhe_medicao.get("processo") or {}
        texto_processo_medicao = processo_medicao.get("texto") or ""
        if texto_processo_medicao:
            with st.expander("Texto do processo que originou o registro"):
                st.text_area(
                    "Conteúdo analisado",
                    value=texto_processo_medicao,
                    height=300,
                    disabled=True,
                    key=f"texto_medicao_{registro.get('id')}",
                )
                diagnostico_medicao = analisar_medicao(
                    texto_processo_medicao,
                    numero_processo_medicao or "",
                )
                st.json(diagnostico_medicao)
            dados_locais_medicao = extrair_dados_locais(
                texto_processo_medicao,
                numero_processo_medicao or "",
            )
            orientacao_medicao = diagnosticar_e_orientar(dados_locais_medicao)
            _render_dados_de_tramitacao(
                dados_processo=dados_locais_medicao,
                orientacao=orientacao_medicao,
                ia_resultado={
                    "proximos_passos": (
                        orientacao_medicao.get("acao_recomendada") or {}
                    ).get("descricao", "")
                },
                chave=f"medicao_{registro.get('id')}",
                rascunho=orientacao_medicao.get("minuta_padrao", ""),
            )


# ==============================================================================
# 4. ABA: MODELOS, MINUTAS E DESPACHOS
# ==============================================================================

elif menu == "4. Modelos, minutas e despachos":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>🏛️ Banco de Modelos e Casos de Sucesso do SEI-RN</h1>
            <p>Rascunhos para revisão, com dados e referências que precisam ser conferidos nos autos.</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    catalogo = listar_catalogo()
    opcoes_modelos = [f"{m['titulo']} ({m['orgao']})" for m in catalogo]

    escolha_mod_idx = st.selectbox(
        "Selecione o Modelo de Documento Desejado:",
        range(len(catalogo)),
        format_func=lambda i: opcoes_modelos[i],
    )
    mod_selecionado = catalogo[escolha_mod_idx]
    modelo_completo = CATALOGO_MODELOS[mod_selecionado["id"]]

    st.markdown(f"**Descrição do Modelo:** {mod_selecionado['descricao']}")
    st.info(f"📍 **Unidade Padrão de Tramitação sugerida:** `{modelo_completo['unidade_destino_sugerida']}` | **Tipo no SEI:** `{modelo_completo['tipo_documento_sei']}`")
    st.warning(
        "Use o conteúdo como rascunho. Se houver tipo documental nativo, crie e assine o documento "
        "no editor do SEI; não substitua o documento interno por um Word/PDF externo. "
        "Confira também o nível de acesso e a hipótese legal nos autos."
    )

    # Opção de preencher com dados de um processo ativo
    usar_dados_ativo = st.checkbox("Preencher automaticamente com dados do último processo analisado", value=bool(st.session_state.get("resultado_analise")))

    dados_base = {}
    if usar_dados_ativo and st.session_state.get("resultado_analise"):
        dados_base = st.session_state["resultado_analise"]["local"]
    else:
        dados_base = {
            "numero": "[NÚMERO DO PROCESSO SEI]",
            "orgao": "SESAP-RN",
            "regime_legal": {"regime": "Não identificado — confirmar no edital e no contrato"},
            "contratos": [],
            "empresa": "[IDENTIFICAR NOS AUTOS]",
            "cnpjs": [],
            "valores": [],
            "empenhos": [],
            "notas_fiscais": [],
            "medicoes": [],
            "ids_documentos": [],
            "documentos_sei": [],
            "tema": "[OBJETO CONFORME DOCUMENTO DE ORIGEM]",
        }

    # Gera minuta
    minuta_mod = gerar_minuta_customizada(
        id_modelo=mod_selecionado["id"],
        dados_processo=dados_base,
    )

    texto_editavel_mod = st.text_area("Texto da Minuta para Cópia no SEI:", value=minuta_mod["texto_minuta"], height=350)

    resultado_ativo = st.session_state.get("resultado_analise") or {}
    if usar_dados_ativo and resultado_ativo:
        _render_dados_de_tramitacao(
            dados_processo=dados_base,
            orientacao=resultado_ativo.get("orientacao") or {},
            ia_resultado=resultado_ativo.get("ia") or {},
            chave=f"modelo_{resultado_ativo.get('numero') or 'processo'}",
        )

    c_cop, c_txt, c_doc = st.columns([2, 1, 1])
    with c_cop:
        with st.expander("📋 Ver Bloco Formatado (Ctrl+C)", expanded=False):
            st.code(texto_editavel_mod, language="text")
    with c_txt:
        st.download_button("💾 Baixar .txt", data=texto_editavel_mod.encode("utf-8"), file_name=f"{mod_selecionado['id']}.txt", mime="text/plain", width="stretch")
    with c_doc:
        bytes_docx_mod = gerar_docx_minuta(titulo=mod_selecionado["titulo"], texto_minuta=texto_editavel_mod, dados_processo=dados_base)
        st.download_button("📄 Baixar rascunho .docx", data=bytes_docx_mod, file_name=f"{mod_selecionado['id']}.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", width="stretch")


# ==============================================================================
# 4. ABA: ROBÔ AUTOMÁTICO SEI (SELENIUM)
# ==============================================================================

elif menu == "5. Robô e leitura SEI":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>🤖 Robô Automático SEI-RN (Selenium)</h1>
            <p>Leitura assistida dos documentos acessíveis e dos processos relacionados vinculados no SEI.</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    ### Como funciona a leitura assistida:
    1. Clique no botão abaixo para **iniciar o Robô Selenium em uma nova janela**.
    2. O navegador Google Chrome se abrirá na tela de login do **SEI-RN**.
    3. Efetue seu login com CPF e senha normalmente.
    4. O robô inventaria a árvore, tenta ler cada documento e percorre processos relacionados acessíveis.
    5. A interface informa itens não acessados; a análise não substitui conferência humana dos autos.
    """)

    c_robo1, c_robo2 = st.columns(2)
    with c_robo1:
        if st.button("🚀 Iniciar Robô SEI-RN (Nova Janela)", type="primary", width="stretch"):
            try:
                python_exe = sys.executable
                flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
                subprocess.Popen(
                    [python_exe, str(BASE_DIR / "robo_sei.py")],
                    cwd=str(BASE_DIR),
                    creationflags=flags,
                )
                st.success("✅ Robô iniciado em nova janela! Faça seu login no navegador Chrome.")
            except Exception as e:
                st.error(f"Erro ao iniciar robô: {e}")

    with c_robo2:
        st.markdown(
            '<a href="https://sei.rn.gov.br/sei/" target="_blank">'
            '<button style="width:100%; background-color:#0f2b48; color:white; padding:10px 16px; '
            'border:none; border-radius:8px; font-weight:600; cursor:pointer;">'
            '🌐 Abrir SEI-RN no Navegador Padrão'
            '</button></a>',
            unsafe_allow_html=True,
        )


# ==============================================================================
# 5. ABA: CONSULTORIA JURÍDICA / IA
# ==============================================================================

elif menu == "6. Unidades e fluxos":
    st.title("Unidades e fluxos de referência")
    st.warning(
        "A sigla e a unidade de destino devem ser confirmadas na árvore e no cadastro vigente do SEI-RN. "
        "A lista orienta a triagem; não confirma competência nem autorização de tramitação."
    )
    aba_sesap, aba_sead, aba_outros, aba_documentos = st.tabs(
        ["SESAP-RN", "SEAD-RN", "Outros órgãos", "Tipos documentais"]
    )
    with aba_sesap:
        for grupo, unidades in UNIDADES_SESAP.items():
            with st.expander(grupo, expanded=True):
                for sigla, descricao in unidades:
                    st.markdown(f"- **{sigla}** — {descricao}")
    with aba_sead:
        for grupo, unidades in UNIDADES_SEAD.items():
            with st.expander(grupo):
                for sigla, descricao in unidades:
                    st.markdown(f"- **{sigla}** — {descricao}")
    with aba_outros:
        for grupo, unidades in UNIDADES_OUTROS.items():
            with st.expander(grupo):
                for sigla, descricao in unidades:
                    st.markdown(f"- **{sigla}** — {descricao}")
    with aba_documentos:
        for documento in DOCUMENTOS_SEI_REFERENCIA:
            with st.container(border=True):
                st.markdown(f"**{documento['tipo']}** · {documento['origem']}")
                st.write(documento["uso"])
                st.caption(documento["condicao"])


elif menu == "7. Consultoria IA":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>💬 Assistente informativo para processos SEI</h1>
            <p>Respostas assistivas para triagem; confirme prazos, fundamentos e fluxos com a unidade competente.</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    pergunta_usuario = st.text_area(
        "Digite sua dúvida administrativa ou sobre o SEI:",
        height=140,
        placeholder="Ex: Qual o prazo legal para a contratada apresentar defesa prévia no caso de atraso de cronograma segundo a Lei 14.133/2021? Como instruir um reajuste por apostilamento?",
    )

    anexos = st.file_uploader("Anexar documentos ou notas (opcional):", type=["pdf", "txt"], accept_multiple_files=True)

    if st.button("Enviar Consulta à IA", type="primary"):
        if not pergunta_usuario.strip():
            st.warning("Digite uma pergunta antes de enviar.")
        else:
            with st.spinner("Consultando base jurídica e formulando resposta técnica e sucinta..."):
                texto_anexos = ""
                if anexos:
                    for a in anexos:
                        if a.type == "application/pdf":
                            try:
                                from pypdf import PdfReader
                                leitor = PdfReader(a)
                                texto_anexos += "\n".join(pg.extract_text() or "" for pg in leitor.pages)
                            except Exception:
                                pass
                        else:
                            texto_anexos += a.read().decode("utf-8", errors="ignore")

                try:
                    resposta = consultar_ia(
                        pergunta_usuario,
                        texto_anexos,
                        permitir_ia_externa=st.session_state["permitir_ia_externa"],
                    )
                    st.markdown("### Resposta assistiva da IA (não constitui parecer):")
                    st.markdown(resposta)
                    st.download_button(
                        "💾 Baixar Resposta em .txt",
                        data=resposta.encode("utf-8"),
                        file_name="consulta_juridica_sei.txt",
                        mime="text/plain",
                    )
                except Exception as e:
                    st.error(f"Erro ao consultar a IA: {e}")


# ==============================================================================
# 6. ABA: CONFIGURAÇÕES
# ==============================================================================

elif menu == "8. Configurações":
    st.markdown("""
    <div class="top-header">
        <div>
            <h1>⚙️ Configurações do Sistema</h1>
            <p>Gerencie motores de IA, chave de API Gemini e status do ambiente.</p>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### 🤖 Status dos Motores de IA")
    col_c1, col_c2 = st.columns(2)

    with col_c1:
        st.markdown(f"**Ollama Local:** {'🟢 Online' if ollama_disponivel() else '🔴 Offline'}")
        st.caption(f"Modelo configurado: `{OLLAMA_MODEL}`")
        if st.button("Testar Conexão Ollama"):
            if ollama_disponivel():
                st.success("✅ Ollama está rodando e pronto para uso local!")
            else:
                st.warning("⚠️ Ollama não respondeu em http://localhost:11434.")

    with col_c2:
        chave_atual = get_gemini_key()
        st.markdown(f"**Google Gemini API:** {'🟢 Configurado' if chave_atual else '🟡 Chave ausente'}")
        if st.button("Testar Conexão Gemini"):
            try:
                r = chamar_gemini(
                    "Responda apenas 'Conexão OK com o Gemini.'",
                    system="Assistente.",
                )
                st.success(f"✅ {r}")
            except Exception as e:
                st.error(f"❌ Erro no Gemini: {e}")

    st.markdown("---")
    st.markdown("### 🔑 Configurar Chave Gemini API (Nuvem)")
    st.info(
        "Por segurança, configure GEMINI_API_KEY no arquivo `.env` do projeto "
        "ou em Streamlit secrets. A chave não é armazenada no banco SQLite."
    )
