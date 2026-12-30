# aplicar_correcoes.py
# Aplica as correções (Blocos A-G) no app.py do commit 160e07f.
# Uso: python aplicar_correcoes.py
# O script faz backup, aplica as correções, valida a sintaxe e avisa.

import shutil
import subprocess
import sys
from pathlib import Path

APP_PY = Path(__file__).resolve().parent / "app.py"
BACKUP = Path(__file__).resolve().parent / "app.py.antes_das_correcoes"

# ==============================================================================
# BLOCOS DE CORREÇÃO
# ==============================================================================

BLOCO_A_ANCORA = '''if "sei_login_confirmado" not in st.session_state:
    st.session_state["sei_login_confirmado"] = False
'''

BLOCO_A_NOVO = '''if "sei_login_confirmado" not in st.session_state:
    st.session_state["sei_login_confirmado"] = False
if "lote_abas" not in st.session_state:
    st.session_state["lote_abas"] = {
        "solicitacoes": [],
        "resultados": {},
        "progresso": "0/0",
        "status": "idle",
        "tarefa_id": "",
        "erro": "",
    }
'''

BLOCO_B_ANCORA = '''    return not erro


def _aplicar_texto_processo_pendente() -> None:
'''

BLOCO_B_NOVO = '''    return not erro


def _chave_aba_solicitacao(registro: Dict[str, Any]) -> str:
    id_proc = str(registro.get("id_procedimento") or "").strip()
    if id_proc:
        return f"proc_{id_proc}"
    numero = str(registro.get("numero_processo") or "").strip()
    return f"num_{_chave_processo_sei(numero) or numero.casefold()}"


def _publicar_resultado_aba(chave: str, resultado: Dict[str, Any]) -> None:
    lote = st.session_state.get("lote_abas") or {}
    resultados = lote.setdefault("resultados", {})
    resultados[chave] = resultado or {}
    if not st.session_state.get("resultado_analise"):
        analise = (resultado or {}).get("analise")
        if isinstance(analise, dict):
            _publicar_analise_automatica(
                analise,
                (resultado or {}).get("escopo_leitura"),
                (resultado or {}).get("mensagem_leitura", ""),
            )


def _aplicar_texto_processo_pendente() -> None:
'''

BLOCO_C_ANCORA = '''monitorar_processo_sei_em_segundo_plano()


def _montar_dados_painel_inicio() -> Dict[str, Any]:
'''

BLOCO_C_NOVO = '''monitorar_processo_sei_em_segundo_plano()


@st.fragment(run_every=1.0)
def monitorar_lote_abas():
    lote = st.session_state.get("lote_abas") or {}
    if lote.get("status") != "rodando":
        return
    robo_monitor = get_robo()
    status = robo_monitor.status_tarefa_background() or {}
    if status.get("id") != lote.get("tarefa_id"):
        return
    por_chave = robo_monitor.resultados_por_chave()
    resultados = lote.setdefault("resultados", {})
    for chave, res in por_chave.items():
        if res is not None and chave not in resultados:
            resultados[chave] = res
            _publicar_resultado_aba(chave, res)
    prog = status.get("progresso") or {}
    if prog.get("percentual") is not None:
        lote["progresso"] = f"{int(prog['percentual'] * 100)}%"
    if status.get("ativa"):
        st.progress(
            float(prog.get("percentual") or 0.0),
            text=prog.get("mensagem", "Lendo solicitações..."),
        )
        return
    if status.get("status") == "CONCLUIDA":
        lote["status"] = "concluido"
        lote["progresso"] = "100%"
        st.rerun(scope="app")
    elif status.get("status") == "FALHA":
        lote["status"] = "falha"
        lote["erro"] = status.get("erro") or "Falha na leitura do lote."
        st.error(lote["erro"])
        st.rerun(scope="app")


monitorar_lote_abas()


def _montar_dados_painel_inicio() -> Dict[str, Any]:
'''

BLOCO_D_ANCORA = '''        if st.button(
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
'''

BLOCO_D_NOVO = '''        if st.button(
            "Ler todas as solicitações e preencher as abas",
            type="primary",
            disabled=not conectado or robo.tarefa_background_ativa(),
            key="ler_todas_solicitacoes_abas",
            help="Lê cada solicitação da lista atual do SEI e preenche a aba correspondente.",
        ):
            indexados = listar_processos_sei_indexados() or []
            solicitacoes, chaves_por_id = [], {}
            for item in indexados:
                id_proc = str(item.get("id_procedimento") or "").strip()
                if not id_proc:
                    continue
                chave = _chave_aba_solicitacao(item)
                titulo = str(item.get("numero_processo") or "").strip() or f"Processo {id_proc}"
                solicitacoes.append({
                    "chave": chave,
                    "titulo": titulo,
                    "id_procedimento": id_proc,
                    "numero_processo": str(item.get("numero_processo") or ""),
                })
                chaves_por_id[id_proc] = chave
            if not solicitacoes:
                st.warning("Nenhum processo indexado para ler. Abra a lista no SEI primeiro.")
            else:
                st.session_state["lote_abas"] = {
                    "solicitacoes": solicitacoes,
                    "resultados": {},
                    "progresso": f"0/{len(solicitacoes)}",
                    "status": "rodando",
                    "tarefa_id": "",
                    "erro": "",
                }
                status = robo.iniciar_leitura_lista_por_chaves_background(chaves_por_id)
                st.session_state["lote_abas"]["tarefa_id"] = status.get("id", "")
                st.session_state["ultima_leitura_lista_sei"] = time.monotonic()
                st.rerun()
'''

BLOCO_E_ANCORA_INICIO = '''        resultado_lote = st.session_state.get("resultado_leitura_lote")
        if resultado_lote:
'''

BLOCO_E_ANCORA_FIM = '''            if resultado_lote.get("falhas_leitura"):
                with st.expander("Detalhes das falhas e documentos não acessados"):
                    st.write(resultado_lote["falhas_leitura"])
'''

BLOCO_E_NOVO = '''        lote_abas = st.session_state.get("lote_abas") or {}
        solicitacoes = lote_abas.get("solicitacoes") or []
        if solicitacoes:
            st.markdown("#### Solicitações da lista — cada aba já carrega o resultado da sua leitura")
            st.caption(
                f"Progresso: {lote_abas.get('progresso', '0/0')} · "
                f"Status: {lote_abas.get('status', 'idle')}"
            )
            tabs = st.tabs([s["titulo"] for s in solicitacoes])
            for tab, sol in zip(tabs, solicitacoes):
                with tab:
                    res = (lote_abas.get("resultados") or {}).get(sol["chave"])
                    if res is None:
                        st.info(
                            "Aguardando leitura desta solicitação. O conteúdo aparece "
                            "automaticamente assim que o robô terminar esta aba."
                        )
                        continue
                    _render_resultado_solicitacao(sol, res)
            if lote_abas.get("erro"):
                st.error(lote_abas["erro"])
'''

BLOCO_F_ANCORA = '''        st.caption(
            "São perfis funcionais sugeridos, não nomes nem uma ordem de assinatura validada. "
            "Confira a portaria de designação, delegações, alçadas e regras da unidade. "
            "Não envie o processo enquanto as assinaturas exigíveis estiverem pendentes."
        )


# ==============================================================================
# SIDEBAR / NAVEGAÇÃO
# ==============================================================================
'''

BLOCO_F_NOVO = '''        st.caption(
            "São perfis funcionais sugeridos, não nomes nem uma ordem de assinatura validada. "
            "Confira a portaria de designação, delegações, alçadas e regras da unidade. "
            "Não envie o processo enquanto as assinaturas exigíveis estiverem pendentes."
        )


def _render_resultado_solicitacao(sol: Dict[str, Any], res: Dict[str, Any]) -> None:
    numero = str(res.get("numero_processo") or sol.get("numero_processo") or "").strip()
    if res.get("sucesso"):
        st.success(res.get("mensagem") or f"Processo {numero} lido.")
    else:
        st.warning(
            res.get("mensagem")
            or "; ".join(res.get("falhas_leitura") or [])
            or "Leitura parcial; confira as lacunas."
        )
    if res.get("resumo"):
        st.write("**Resumo para triagem:**", res["resumo"])
    if res.get("proxima_acao"):
        st.write("**Providência sugerida:**", res["proxima_acao"])
    if res.get("destino_sugerido"):
        st.write("**Destino sugerido:**", res["destino_sugerido"])
    contexto = res.get("contexto_modelo") or {}
    if contexto:
        st.caption(
            f"Contexto da IA: {contexto.get('caracteres_enviados', 0)} "
            f"de {contexto.get('caracteres_disponiveis', 0)} caracteres enviados."
        )
    cobertura = res.get("cobertura_leitura") or {}
    if cobertura.get("relatorio_recebido") and not cobertura.get("sem_falhas_detectadas"):
        st.warning(
            "A leitura foi parcial; não conclua pela ausência de informação que não pôde ser extraída."
        )
    if res.get("falhas_leitura"):
        with st.expander("Lacunas desta leitura"):
            for falha in res["falhas_leitura"]:
                st.markdown(f"- {falha}")
    analise_item = res.get("analise")
    if isinstance(analise_item, dict):
        analise_item = dict(analise_item)
        analise_item.setdefault("escopo_leitura", res.get("escopo_leitura") or {})
    st.button(
        f"Abrir análise completa — {numero or sol['chave']}",
        key=f"abrir_analise_aba_{sol['chave']}",
        on_click=_abrir_processo_no_analisador,
        args=(numero, analise_item),
    )


# ==============================================================================
# SIDEBAR / NAVEGAÇÃO
# ==============================================================================
'''

BLOCO_G1_ANCORA = '''    if "sei_login_confirmado" not in st.session_state:
        pass
'''

# Correções G (pontuais) — lista de (âncora, substituto)
BLOCO_G_CORRECOES = [
    # G1: st.rerun(scope="app") no monitorar_processo_sei_em_segundo_plano
    (
        '''        st.session_state["sei_login_confirmado"] = True
        st.session_state["sei_abertura_inicial_mensagem"] = (
            "Sessão SEI autenticada. O app está monitorando os processos "
            "acessíveis e publicará as leituras nas áreas correspondentes."
        )
        st.rerun()
        return''',
        '''        st.session_state["sei_login_confirmado"] = True
        st.session_state["sei_abertura_inicial_mensagem"] = (
            "Sessão SEI autenticada. O app está monitorando os processos "
            "acessíveis e publicará as leituras nas áreas correspondentes."
        )
        st.rerun(scope="app")
        return''',
    ),
    # G2: status = status or {} no _processar_atribuidos_background
    (
        '''def _processar_atribuidos_background(robo: Any) -> bool:
    status = robo.status_tarefa_background()
    tarefa_id = str(st.session_state.get("processos_atribuidos_tarefa_id") or "")''',
        '''def _processar_atribuidos_background(robo: Any) -> bool:
    status = robo.status_tarefa_background() or {}
    tarefa_id = str(st.session_state.get("processos_atribuidos_tarefa_id") or "")''',
    ),
    # G3: escopo_leitura_atual or {} no _abrir_processo_no_analisador
    (
        '''    st.session_state["processo_ativo"] = numero_processo
    st.session_state["resultado_analise"] = resultado
    st.session_state["escopo_leitura_atual"] = resultado.get("escopo_leitura")''',
        '''    st.session_state["processo_ativo"] = numero_processo
    st.session_state["resultado_analise"] = resultado
    st.session_state["escopo_leitura_atual"] = resultado.get("escopo_leitura") or {}''',
    ),
    # G4: pop("sei_navegador_abertura_tentada") no _garantir_sessao_sei_aberta (sucesso)
    (
        '''    st.session_state.pop("sei_navegador_erro", None)
    st.session_state["sei_navegador_ja_conectado"] = True
    return True


def _agendar_leitura_lista_automatica''',
        '''    st.session_state.pop("sei_navegador_erro", None)
    st.session_state.pop("sei_navegador_abertura_tentada", None)
    st.session_state["sei_navegador_ja_conectado"] = True
    return True


def _agendar_leitura_lista_automatica''',
    ),
    # G5: key= no st.button do tab_buscar_rapido
    (
        '''            st.button(
                p_escolhido["numero"],
                width="stretch",
                on_click=_abrir_processo_no_analisador,
                args=(p_escolhido["numero"], None),
                help="Abre a análise correspondente a este processo.",
            )''',
        '''            st.button(
                p_escolhido["numero"],
                width="stretch",
                key=f"abrir_banco_{p_escolhido['numero']}",
                on_click=_abrir_processo_no_analisador,
                args=(p_escolhido["numero"], None),
                help="Abre a análise correspondente a este processo.",
            )''',
    ),
]


# ==============================================================================
# APLICAÇÃO
# ==============================================================================

def aplicar_substituicao(texto: str, ancora: str, novo: str, nome: str) -> str:
    if ancora not in texto:
        raise RuntimeError(
            f"[{nome}] Âncora não encontrada. O app.py pode ter sido editado "
            f"ou o trecho é diferente do esperado. Âncora:\n{ancora[:200]}..."
        )
    if texto.count(ancora) > 1:
        raise RuntimeError(
            f"[{nome}] Âncora encontrada mais de uma vez ({texto.count(ancora)}x). "
            "Não é seguro substituir — pode afetar trecho errado."
        )
    return texto.replace(ancora, novo, 1)


def main():
    if not APP_PY.exists():
        print(f"ERRO: {APP_PY} não encontrado.")
        sys.exit(1)

    print(f"Lendo {APP_PY}...")
    texto = APP_PY.read_text(encoding="utf-8")
    original = texto

    # Backup
    shutil.copy2(APP_PY, BACKUP)
    print(f"Backup criado: {BACKUP}")

    try:
        # Bloco A
        texto = aplicar_substituicao(texto, BLOCO_A_ANCORA, BLOCO_A_NOVO, "A")
        print("  [A] estado lote_abas — OK")

        # Bloco B
        texto = aplicar_substituicao(texto, BLOCO_B_ANCORA, BLOCO_B_NOVO, "B")
        print("  [B] helpers _chave_aba_solicitacao/_publicar_resultado_aba — OK")

        # Bloco C
        texto = aplicar_substituicao(texto, BLOCO_C_ANCORA, BLOCO_C_NOVO, "C")
        print("  [C] monitorar_lote_abas — OK")

        # Bloco D
        texto = aplicar_substituicao(texto, BLOCO_D_ANCORA, BLOCO_D_NOVO, "D")
        print("  [D] botão 'Ler todas as solicitações' — OK")

        # Bloco E (substitui o bloco resultado_lote inteiro)
        # Localiza o início e o fim do bloco antigo
        idx_inicio = texto.find(BLOCO_E_ANCORA_INICIO)
        if idx_inicio == -1:
            raise RuntimeError("[E] Início do bloco resultado_lote não encontrado.")
        idx_fim = texto.find(BLOCO_E_ANCORA_FIM, idx_inicio)
        if idx_fim == -1:
            raise RuntimeError("[E] Fim do bloco resultado_lote não encontrado.")
        idx_fim += len(BLOCO_E_ANCORA_FIM)
        texto = texto[:idx_inicio] + BLOCO_E_NOVO + texto[idx_fim:]
        print("  [E] abas por solicitação (substitui resultado_lote) — OK")

        # Bloco F
        texto = aplicar_substituicao(texto, BLOCO_F_ANCORA, BLOCO_F_NOVO, "F")
        print("  [F] _render_resultado_solicitacao — OK")

        # Bloco G (pontuais)
        for i, (ancora, novo) in enumerate(BLOCO_G_CORRECOES, 1):
            texto = aplicar_substituicao(texto, ancora, novo, f"G{i}")
            print(f"  [G{i}] correção pontual — OK")

    except RuntimeError as erro:
        print(f"\nERRO: {erro}")
        print("\nO app.py NÃO foi modificado. Corrija a âncora e rode de novo.")
        sys.exit(1)

    # Escreve o app.py corrigido
    APP_PY.write_text(texto, encoding="utf-8")
    print(f"\napp.py corrigido escrito em {APP_PY}")

    # Valida sintaxe
    print("Validando sintaxe com py_compile...")
    resultado = subprocess.run(
        [sys.executable, "-m", "py_compile", str(APP_PY)],
        capture_output=True,
        text=True,
    )
    if resultado.returncode != 0:
        print("ERRO DE SINTAXE no app.py corrigido:")
        print(resultado.stderr)
        print("\nRestaurando backup...")
        shutil.copy2(BACKUP, APP_PY)
        print(f"app.py restaurado de {BACKUP}")
        sys.exit(1)

    print("Sintaxe OK.")
    print("\n" + "=" * 60)
    print("CORREÇÕES APLICADAS COM SUCESSO")
    print("=" * 60)
    print(f"Backup do original: {BACKUP}")
    print(f"app.py corrigido: {APP_PY}")
    print("\nAgora rode: streamlit run app.py")
    print("\nSe der erro, restaure o backup:")
    print(f"  cp {BACKUP.name} app.py")


if __name__ == "__main__":
    main()