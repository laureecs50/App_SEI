#!/usr/bin/env python3
"""
Aplica as 6 correções críticas no app.py do projeto COADI-SPI-GAEB.

Uso:
    python aplicar_correcoes.py

O script:
  1. Faz backup de app.py em app.py.backup_YYYYMMDD_HHMMSS
  2. Para cada correção, verifica se o bloco-alvo existe EXATAMENTE 1 vez
     (se não existir ou existir mais de uma, aborta sem alterar nada)
  3. Aplica a substituição
  4. No final, valida a sintaxe com py_compile
  5. Se a validação falhar, restaura o backup automaticamente
"""

from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

ARQUIVO = Path("app.py")


# ==============================================================================
# DEFINIÇÃO DAS CORREÇÕES
# ==============================================================================
# Cada correção é uma tupla: (id, descrição, texto_antigo, texto_novo)
# O texto_antigo deve aparecer EXATAMENTE 1 vez no arquivo.
# ==============================================================================

CORRECOES = [
    # -------------------------------------------------------------------------
    # A) LOGO_SEI_DATA_URI — falta o try: e fallback seguro
    # -------------------------------------------------------------------------
    (
        "A",
        "LOGO_SEI_DATA_URI com try/except e fallback",
        """PASTA_PDF.mkdir(parents=True, exist_ok=True)
LOGO_SEI_DATA_URI = (
    "data:image/png;base64,"
    + base64.b64encode((BASE_DIR / "Imagens" / "logo_sei.png.png").read_bytes()).decode("ascii")
)
except FileNotFoundError:
    LOGO_SEI_DATA_URI = ""  # fallback: sem logo
st.set_page_config(""",
        """PASTA_PDF.mkdir(parents=True, exist_ok=True)

# O arquivo tem duplo ".png" no nome (logo_sei.png.png) por histórico.
# Se renomear no futuro, ajuste esta linha. O try/except evita que o app
# quebre em clones novos do GitHub (onde *.png é ignorado pelo .gitignore).
try:
    LOGO_SEI_DATA_URI = (
        "data:image/png;base64,"
        + base64.b64encode(
            (BASE_DIR / "Imagens" / "logo_sei.png.png").read_bytes()
        ).decode("ascii")
    )
except (FileNotFoundError, OSError):
    LOGO_SEI_DATA_URI = ""

st.set_page_config(""",
    ),
    # -------------------------------------------------------------------------
    # B) inicializar() com try/except
    # -------------------------------------------------------------------------
    (
        "B",
        "inicializar() com try/except e st.stop()",
        """# Inicializa banco de dados e migrações
inicializar()""",
        """# Inicializa banco de dados e migrações
try:
    inicializar()
except Exception as _erro_init:
    st.error(
        f"Não foi possível inicializar o banco de dados: {_erro_init}\\n\\n"
        "Verifique se a pasta `dados/` existe e é gravável, e se o arquivo "
        "`coadi.db` não está corrompido."
    )
    st.stop()""",
    ),
    # -------------------------------------------------------------------------
    # C) menu_principal desacoplado do widget radio
    # -------------------------------------------------------------------------
    (
        "C",
        "menu_principal desacoplado do widget radio",
        """if st.session_state.get("menu_principal") == "8. Configurações":
    st.session_state["menu_principal"] = "9. Configurações"

menu = st.sidebar.radio(
    "Navegar por área",
    [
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
    ],
    key="menu_principal",
)""",
        """OPCOES_MENU = [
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
]

# Garante que o estado nunca fique com valor inválido
# (evita StreamlitAPIException quando o menu é alterado por callback)
if (
    "menu_principal" not in st.session_state
    or st.session_state["menu_principal"] not in OPCOES_MENU
):
    st.session_state["menu_principal"] = OPCOES_MENU[0]

# O widget usa uma key própria; o estado real fica em "menu_principal",
# que pode ser mutado com segurança por callbacks como
# _navegar_para_area() e _abrir_processo_no_analisador().
menu = st.sidebar.radio(
    "Navegar por área",
    OPCOES_MENU,
    index=OPCOES_MENU.index(st.session_state["menu_principal"]),
    key="_menu_radio_widget",
)
st.session_state["menu_principal"] = menu""",
    ),
    # -------------------------------------------------------------------------
    # D1) Checkbox permitir_ia_externa: value=True -> value=False
    # -------------------------------------------------------------------------
    (
        "D1",
        "Checkbox permitir_ia_externa com value=False",
        """st.sidebar.checkbox(
    "Autorizar envio dos autos e exemplos similares a Gemini/Groq",
    value=True,
    key="permitir_ia_externa",""",
        """st.sidebar.checkbox(
    "Autorizar envio dos autos e exemplos similares a Gemini/Groq",
    value=False,
    key="permitir_ia_externa",""",
    ),
    # -------------------------------------------------------------------------
    # D2) Checkbox pesquisar_fontes_oficiais: value=True -> value=False
    # -------------------------------------------------------------------------
    (
        "D2",
        "Checkbox pesquisar_fontes_oficiais com value=False",
        """st.sidebar.checkbox(
    "Autorizar pesquisa jurídica online",
    value=True,
    key="pesquisar_fontes_oficiais",""",
        """st.sidebar.checkbox(
    "Autorizar pesquisa jurídica online",
    value=False,
    key="pesquisar_fontes_oficiais",""",
    ),
    # -------------------------------------------------------------------------
    # E) Remover st.rerun() do fragment (loop de rerun)
    # -------------------------------------------------------------------------
    (
        "E",
        "Remover st.rerun() do fragment monitorar_processo_sei_em_segundo_plano",
        """    if not robo_monitor.esta_conectado():
        if st.session_state.get("sei_login_confirmado"):
            st.session_state["sei_login_confirmado"] = False
            st.rerun()
        return
    if _processar_atribuidos_background(robo_monitor):""",
        """    if not robo_monitor.esta_conectado():
        if st.session_state.get("sei_login_confirmado"):
            st.session_state["sei_login_confirmado"] = False
            # NÃO chamar st.rerun() aqui: o fragment já reexecuta a cada 5s.
            # Chamar rerun dentro do fragment pode causar loop quando o robô
            # permanece desconectado por muito tempo.
        return
    if _processar_atribuidos_background(robo_monitor):""",
    ),
    # -------------------------------------------------------------------------
    # F) Fallback da logo no HTML quando LOGO_SEI_DATA_URI está vazio
    # -------------------------------------------------------------------------
    (
        "F",
        "Fallback do ícone quando logo está ausente no HTML",
        """                icone_area = (
                    f'<span class="home-card-logo"><img src="{LOGO_SEI_DATA_URI}" alt="Logo do SEI-RN"></span>'
                    if area.get("logo")
                    else f'<div class="home-card-icon">{area["icone"]}</div>'
                )""",
        """                icone_area = (
                    f'<span class="home-card-logo"><img src="{LOGO_SEI_DATA_URI}" alt="Logo do SEI-RN"></span>'
                    if area.get("logo") and LOGO_SEI_DATA_URI
                    else f'<div class="home-card-icon">{area.get("icone", "◉")}</div>'
                )""",
    ),
]


# ==============================================================================
# LÓGICA DE APLICAÇÃO
# ==============================================================================

def _backup(caminho: Path) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = caminho.with_name(f"app.py.backup_{ts}")
    shutil.copy2(caminho, destino)
    return destino


def _validar_sintaxe(caminho: Path) -> tuple[bool, str]:
    """Retorna (ok, mensagem). Usa py_compile para checar sintaxe."""
    import py_compile
    import tempfile
    try:
        with tempfile.NamedTemporaryFile(suffix=".pyc", delete=False) as tmp:
            tmp_path = tmp.name
        py_compile.compile(str(caminho), cfile=tmp_path, doraise=True)
        Path(tmp_path).unlink(missing_ok=True)
        return True, "sintaxe OK"
    except py_compile.PyCompileError as e:
        return False, f"PyCompileError: {e}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main() -> int:
    print("=" * 70)
    print("APLICADOR DE CORREÇÕES — app.py do COADI-SPI-GAEB")
    print("=" * 70)

    if not ARQUIVO.exists():
        print(f"[ERRO] Arquivo '{ARQUIVO}' não encontrado no diretório atual.")
        print(f"       Diretório atual: {Path.cwd()}")
        print("       Rode este script dentro da pasta do projeto (onde está o app.py).")
        return 1

    conteudo_original = ARQUIVO.read_text(encoding="utf-8")
    total_linhas = conteudo_original.count("\n") + 1
    print(f"\n[INFO] Arquivo encontrado: {ARQUIVO.resolve()}")
    print(f"[INFO] Linhas: {total_linhas}")
    print(f"[INFO] Tamanho: {len(conteudo_original):,} caracteres")

    # ---- Verificação prévia: cada bloco deve existir EXATAMENTE 1 vez ----
    print("\n[FASE 1] Verificando se cada bloco-alvo existe exatamente 1 vez...")
    erros = []
    for cid, descricao, antigo, novo in CORRECOES:
        ocorrencias = conteudo_original.count(antigo)
        if ocorrencias == 0:
            erros.append(
                f"  [X] Correção {cid}: bloco NÃO encontrado no arquivo.\n"
                f"      Descrição: {descricao}\n"
                f"      Primeiras 80 chars do alvo: {antigo[:80]!r}"
            )
        elif ocorrencias > 1:
            erros.append(
                f"  [!] Correção {cid}: bloco encontrado {ocorrencias} vezes (esperado 1).\n"
                f"      Descrição: {descricao}\n"
                f"      Abortando para evitar substituição ambígua."
            )
        else:
            print(f"  [OK] Correção {cid}: bloco encontrado 1 vez — {descricao}")

    if erros:
        print("\n" + "=" * 70)
        print("ERROS ENCONTRADOS — NENHUMA ALTERAÇÃO FOI FEITA")
        print("=" * 70)
        for e in erros:
            print(e)
        print("\nO arquivo app.py NÃO foi modificado.")
        print("Provavelmente o app.py já contém algumas correções aplicadas,")
        print("ou o texto do bloco está ligeiramente diferente (espaços, aspas, etc.).")
        return 2

    # ---- Backup ----
    print("\n[FASE 2] Criando backup...")
    backup = _backup(ARQUIVO)
    print(f"  [OK] Backup criado: {backup.name}")

    # ---- Aplicar correções ----
    print("\n[FASE 3] Aplicando correções...")
    conteudo_novo = conteudo_original
    for cid, descricao, antigo, novo in CORRECOES:
        if cid == "A":
            # Correção A não é substituição simples: é reparo de bloco quebrado.
            # Tratamento especial: substitui o bloco antigo (com except órfão)
            # pelo bloco correto com try:.
            pass
        ocorrencias_antes = conteudo_novo.count(antigo)
        if ocorrencias_antes != 1:
            print(f"  [ERRO] Correção {cid}: contagem mudou para {ocorrencias_antes}. Restaurando backup.")
            shutil.copy2(backup, ARQUIVO)
            return 3
        conteudo_novo = conteudo_novo.replace(antigo, novo, 1)
        print(f"  [OK] Correção {cid} aplicada — {descricao}")

    # ---- Gravar ----
    print("\n[FASE 4] Gravando app.py corrigido...")
    ARQUIVO.write_text(conteudo_novo, encoding="utf-8")
    print(f"  [OK] app.py gravado ({len(conteudo_novo):,} caracteres)")

    # ---- Validar sintaxe ----
    print("\n[FASE 5] Validando sintaxe com py_compile...")
    ok, msg = _validar_sintaxe(ARQUIVO)
    if not ok:
        print(f"  [FALHOU] {msg}")
        print("  Restaurando backup...")
        shutil.copy2(backup, ARQUIVO)
        print(f"  [OK] Backup restaurado. app.py voltou ao estado original.")
        return 4
    print(f"  [OK] {msg}")

    # ---- Relatório final ----
    print("\n" + "=" * 70)
    print("SUCESSO — TODAS AS 6 CORREÇÕES APLICADAS")
    print("=" * 70)
    print(f"  Backup: {backup.resolve()}")
    print(f"  Sintaxe validada: OK")
    print(f"\nPróximos passos:")
    print(f"  1. Rodar: streamlit run app.py")
    print(f"  2. Se tudo funcionar, commitar:")
    print(f"     git add app.py")
    print(f"     git commit -m 'Corrige logo, inicialização, menu, checkboxes IA e fragment'")
    print(f"     git push")
    print(f"  3. Se algo der errado, restaurar:")
    print(f"     copy {backup.name} app.py      (no Windows)")
    print(f"     cp {backup.name} app.py        (no Git Bash)")
    return 0


if __name__ == "__main__":
    sys.exit(main())