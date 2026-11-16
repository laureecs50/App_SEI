# banco.py — Camada de dados do App_SEI
# SQLite local. Suporta processos, análises, modelos, fluxos e uploads.

import sqlite3
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(r"C:\App_SEI")
DB_PATH = BASE_DIR / "dados" / "coadi.db"


def _conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def inicializar():
    """Cria todas as tabelas necessárias."""
    conn = _conectar()
    cur = conn.cursor()

    # --- Processos (dados brutos coletados do SEI) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS processos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT UNIQUE NOT NULL,
            id_procedimento TEXT,
            tema TEXT,
            urgencia TEXT,
            status TEXT,
            resumo TEXT,
            caminho_pdf TEXT,
            data_coleta TEXT,
            atribuido_cpf BOOLEAN DEFAULT 0,
            origem TEXT DEFAULT 'robo'  -- 'robo' ou 'upload'
        )
    """)

    # --- Análises (resultado da IA) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS analises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_processo TEXT NOT NULL,
            resumo TEXT,
            proximos_passos TEXT,
            erros_encontrados TEXT,
            resolvivel_no_setor TEXT,
            fora_do_setor TEXT,
            destino_sugerido TEXT,
            assinatura_necessaria TEXT,
            minuta_gerada TEXT,
            modelo_ia TEXT,
            data_analise TEXT,
            FOREIGN KEY (numero_processo) REFERENCES processos(numero)
        )
    """)

    # --- Tramitações (para o card de fluxo) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tramitacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_processo TEXT NOT NULL,
            unidade TEXT,
            tipo TEXT,
            data TEXT,
            concluida BOOLEAN DEFAULT 0,
            FOREIGN KEY (numero_processo) REFERENCES processos(numero)
        )
    """)

    # --- Modelos de documentos (despachos, ofícios, etc.) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS modelos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            tipo TEXT,  -- 'despacho', 'oficio', 'minuta', 'obra'
            caminho_arquivo TEXT,
            texto TEXT,
            data_importacao TEXT
        )
    """)

    # --- Regras de fluxo (SESAP/SEAD/COADI) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS regras_fluxo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo_processo TEXT,  -- 'licitacao', 'obra', 'contrato'
            tema_palavra_chave TEXT,
            unidade_destino TEXT,
            unidade_origem TEXT,
            requer_assinatura TEXT,
            observacao TEXT
        )
    """)

    # --- Configurações (chaves de API, etc.) ---
    cur.execute("""
        CREATE TABLE IF NOT EXISTS configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Banco de dados inicializado.")


# ------------------------------------------------------------------
# PROCESSOS
# ------------------------------------------------------------------
def salvar_processo(numero, id_procedimento=None, tema=None, urgencia=None,
                    status=None, resumo=None, caminho_pdf=None,
                    atribuido_cpf=False, origem="robo"):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT OR REPLACE INTO processos
        (numero, id_procedimento, tema, urgencia, status, resumo,
         caminho_pdf, data_coleta, atribuido_cpf, origem)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (numero, id_procedimento, tema, urgencia, status, resumo,
          caminho_pdf, datetime.now().isoformat(), atribuido_cpf, origem))
    conn.commit()
    conn.close()


def listar_processos(atribuido=None):
    conn = _conectar()
    cur = conn.cursor()
    if atribuido is None:
        cur.execute("SELECT * FROM processos ORDER BY data_coleta DESC")
    else:
        cur.execute(
            "SELECT * FROM processos WHERE atribuido_cpf = ? ORDER BY data_coleta DESC",
            (1 if atribuido else 0,)
        )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def ja_analisado(numero):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM analises WHERE numero_processo = ? LIMIT 1", (numero,))
    existe = cur.fetchone() is not None
    conn.close()
    return existe


# ------------------------------------------------------------------
# ANÁLISES
# ------------------------------------------------------------------
def salvar_analise(numero_processo, resumo, proximos_passos, erros_encontrados,
                   resolvivel_no_setor, fora_do_setor, destino_sugerido,
                   assinatura_necessaria, minuta_gerada, modelo_ia="ollama"):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO analises
        (numero_processo, resumo, proximos_passos, erros_encontrados,
         resolvivel_no_setor, fora_do_setor, destino_sugerido,
         assinatura_necessaria, minuta_gerada, modelo_ia, data_analise)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (numero_processo, resumo, proximos_passos, erros_encontrados,
          resolvivel_no_setor, fora_do_setor, destino_sugerido,
          assinatura_necessaria, minuta_gerada, modelo_ia,
          datetime.now().isoformat()))
    conn.commit()
    conn.close()


def ultima_analise(numero_processo):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM analises
        WHERE numero_processo = ?
        ORDER BY data_analise DESC LIMIT 1
    """, (numero_processo,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ------------------------------------------------------------------
# TRAMITAÇÕES
# ------------------------------------------------------------------
def salvar_tramitacao(numero_processo, unidade, tipo, data=None, concluida=False):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tramitacoes (numero_processo, unidade, tipo, data, concluida)
        VALUES (?, ?, ?, ?, ?)
    """, (numero_processo, unidade, tipo, data or datetime.now().isoformat(), concluida))
    conn.commit()
    conn.close()


def listar_tramitacoes(numero_processo):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM tramitacoes
        WHERE numero_processo = ?
        ORDER BY data ASC
    """, (numero_processo,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ------------------------------------------------------------------
# MODELOS
# ------------------------------------------------------------------
def salvar_modelo(nome, tipo, caminho_arquivo, texto):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT OR REPLACE INTO modelos
        (nome, tipo, caminho_arquivo, texto, data_importacao)
        VALUES (?, ?, ?, ?, ?)
    """, (nome, tipo, caminho_arquivo, texto, datetime.now().isoformat()))
    conn.commit()
    conn.close()


def listar_modelos():
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM modelos ORDER BY data_importacao DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ------------------------------------------------------------------
# REGRAS DE FLUXO
# ------------------------------------------------------------------
def salvar_regra_fluxo(tipo_processo, tema_palavra_chave, unidade_destino,
                       unidade_origem=None, requer_assinatura=None, observacao=None):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO regras_fluxo
        (tipo_processo, tema_palavra_chave, unidade_destino,
         unidade_origem, requer_assinatura, observacao)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (tipo_processo, tema_palavra_chave, unidade_destino,
          unidade_origem, requer_assinatura, observacao))
    conn.commit()
    conn.close()


def buscar_regra_fluxo(tema):
    """Busca a primeira regra cujo tema contenha a palavra-chave."""
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM regras_fluxo")
    regras = [dict(r) for r in cur.fetchall()]
    conn.close()
    for r in regras:
        if r["tema_palavra_chave"] and r["tema_palavra_chave"].lower() in (tema or "").lower():
            return r
    return None


# ------------------------------------------------------------------
# CONFIGURAÇÕES
# ------------------------------------------------------------------
def get_config(chave, default=None):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,))
    row = cur.fetchone()
    conn.close()
    return row["valor"] if row else default


def set_config(chave, valor):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES (?, ?)
    """, (chave, valor))
    conn.commit()
    conn.close()


# Execução direta para testar
if __name__ == "__main__":
    inicializar()
def marcar_analisado(numero):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("UPDATE processos SET analisado = 1 WHERE numero = ?", (numero,))
    conn.commit()
    conn.close()
