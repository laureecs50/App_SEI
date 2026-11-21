# banco.py
# Banco central do Projeto SEI COADI/SPI/GAEB

import sqlite3
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dados" / "coadi.db"


# =====================================================
# CONEXÃO
# =====================================================

def conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =====================================================
# INICIALIZAÇÃO
# =====================================================

def inicializar():
    conn = conectar()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS processos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero TEXT UNIQUE,
        id_procedimento TEXT,
        texto TEXT,
        resumo TEXT,
        tema TEXT,
        tipo_processo TEXT,
        urgencia TEXT,
        status TEXT,
        caminho_pdf TEXT,
        hash_pdf TEXT,
        atribuido INTEGER DEFAULT 1,
        analisado INTEGER DEFAULT 0,
        data_coleta TEXT,
        origem TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS analises (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        resumo TEXT,
        proximos_passos TEXT,
        erros_encontrados TEXT,
        resolvivel_no_setor TEXT,
        fora_do_setor TEXT,
        destino_sugerido TEXT,
        assinatura_necessaria TEXT,
        minuta_gerada TEXT,
        modelo_ia TEXT,
        data_analise TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tramitacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        unidade TEXT,
        tipo TEXT,
        data TEXT,
        concluida INTEGER DEFAULT 0
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS obras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        nome_obra TEXT,
        empresa TEXT,
        contrato TEXT,
        fiscal TEXT,
        engenheiro TEXT,
        status TEXT,
        valor_global TEXT,
        observacoes TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS medicoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        obra_id INTEGER,
        numero_medicao INTEGER,
        data_medicao TEXT,
        valor_medicao TEXT,
        empresa TEXT,
        fiscal TEXT,
        engenheiro TEXT,
        nota_fiscal TEXT,
        empenho TEXT,
        pagamento INTEGER DEFAULT 0,
        FOREIGN KEY (obra_id) REFERENCES obras(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS contratos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        contrato TEXT,
        empresa TEXT,
        cnpj TEXT,
        fiscal TEXT,
        vigencia TEXT,
        situacao TEXT,
        valor TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS empenhos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        numero_empenho TEXT,
        valor TEXT,
        liquidado INTEGER DEFAULT 0,
        pago INTEGER DEFAULT 0,
        ordem_bancaria TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS pagamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        empenho TEXT,
        nota_fiscal TEXT,
        ordem_bancaria TEXT,
        valor TEXT,
        data_pagamento TEXT,
        status TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS processos_relacionados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_principal TEXT,
        processo_relacionado TEXT,
        tipo_relacao TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS contatos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        nome TEXT,
        email TEXT,
        telefone TEXT,
        cnpj TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS workflow (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        tipo_processo TEXT,
        unidade_atual TEXT,
        proxima_unidade TEXT,
        status TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS modelos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT UNIQUE,
        tipo TEXT,
        caminho_arquivo TEXT,
        conteudo TEXT,
        data_importacao TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS configuracoes (
        chave TEXT PRIMARY KEY,
        valor TEXT
    )
    """)

    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_processos_numero ON processos(numero)",
        "CREATE INDEX IF NOT EXISTS idx_analises_numero ON analises(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_tramitacoes_numero ON tramitacoes(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_medicoes_numero ON medicoes(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_empenhos_numero ON empenhos(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_pagamentos_numero ON pagamentos(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_analises_data ON analises(numero_processo, data_analise)",
    ]:
        cur.execute(idx_sql)

    conn.commit()
    conn.close()


# =====================================================
# CONFIGURAÇÕES
# =====================================================

def get_config(chave, default=None):
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,))
    row = cur.fetchone()
    conn.close()
    return row["valor"] if row else default


def set_config(chave, valor):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES (?, ?)",
        (chave, valor),
    )
    conn.commit()
    conn.close()


# =====================================================
# PROCESSOS
# =====================================================

def listar_processos():
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM processos ORDER BY id DESC")
    dados = cur.fetchall()
    conn.close()
    return dados


def obter_processo(numero):
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM processos WHERE numero = ? LIMIT 1", (numero,))
    dado = cur.fetchone()
    conn.close()
    return dado


def salvar_processo(numero, texto="", resumo="", tema=""):
    """
    UPSERT PARCIAL: só atualiza texto/resumo/tema/data_coleta.
    NÃO zera urgencia, analisado, caminho_pdf, tipo_processo.
    """
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO processos (numero, texto, resumo, tema, data_coleta)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(numero) DO UPDATE SET
            texto       = COALESCE(NULLIF(excluded.texto, ''), processos.texto),
            resumo      = COALESCE(NULLIF(excluded.resumo, ''), processos.resumo),
            tema        = COALESCE(NULLIF(excluded.tema, ''), processos.tema),
            data_coleta = excluded.data_coleta
        """,
        (numero, texto, resumo, tema, agora()),
    )
    conn.commit()
    conn.close()


def ja_analisado(numero_processo):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT analisado FROM processos WHERE numero = ? LIMIT 1",
        (numero_processo,),
    )
    row = cur.fetchone()
    conn.close()
    return bool(row["analisado"]) if row else False


def marcar_analisado(numero_processo):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "UPDATE processos SET analisado = 1 WHERE numero = ?",
        (numero_processo,),
    )
    conn.commit()
    conn.close()


# =====================================================
# ANÁLISES
# =====================================================

def ultima_analise(numero_processo):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM analises
        WHERE numero_processo = ?
        ORDER BY id DESC LIMIT 1
        """,
        (numero_processo,),
    )
    dado = cur.fetchone()
    conn.close()
    return dado


def salvar_analise(
    numero_processo,
    resumo="",
    proximos_passos="",
    erros_encontrados="",
    resolvivel_no_setor="",
    fora_do_setor="",
    destino_sugerido="",
    assinatura_necessaria="",
    minuta_gerada="",
    modelo_ia="",
):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO analises (
            numero_processo, resumo, proximos_passos, erros_encontrados,
            resolvivel_no_setor, fora_do_setor, destino_sugerido,
            assinatura_necessaria, minuta_gerada, modelo_ia, data_analise
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            numero_processo, resumo, proximos_passos, erros_encontrados,
            resolvivel_no_setor, fora_do_setor, destino_sugerido,
            assinatura_necessaria, minuta_gerada, modelo_ia, agora(),
        ),
    )
    conn.commit()
    conn.close()


# =====================================================
# TRAMITAÇÕES
# =====================================================

def listar_tramitacoes(numero_processo=None):
    conn = conectar()
    cur = conn.cursor()
    if numero_processo:
        cur.execute(
            "SELECT * FROM tramitacoes WHERE numero_processo = ? ORDER BY id DESC",
            (numero_processo,),
        )
    else:
        cur.execute("SELECT * FROM tramitacoes ORDER BY id DESC")
    dados = cur.fetchall()
    conn.close()
    return dados


def salvar_tramitacao(numero_processo, unidade, tipo="", data=None, concluida=0):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO tramitacoes (numero_processo, unidade, tipo, data, concluida)
        VALUES (?, ?, ?, ?, ?)
        """,
        (numero_processo, unidade, tipo, data or agora(), concluida),
    )
    conn.commit()
    conn.close()


# =====================================================
# MODELOS
# =====================================================

def listar_modelos():
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM modelos ORDER BY nome")
    dados = cur.fetchall()
    conn.close()
    return dados


def salvar_modelo(nome, tipo, caminho_arquivo="", conteudo=""):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT OR REPLACE INTO modelos
        (nome, tipo, caminho_arquivo, conteudo, data_importacao)
        VALUES (?, ?, ?, ?, ?)
        """,
        (nome, tipo, caminho_arquivo, conteudo, agora()),
    )
    conn.commit()
    conn.close()
# =====================================================
# BUSCA E DETALHE (Fase 1)
# =====================================================

def buscar_processos(termo: str = "", limite: int = 50):
    """
    Busca processos por número, tema ou resumo.
    Retorna lista de dicts.
    """
    conn = conectar()
    cur = conn.cursor()

    if termo and termo.strip():
        like = f"%{termo.strip()}%"
        cur.execute(
            """
            SELECT * FROM processos
            WHERE numero LIKE ?
               OR tema LIKE ?
               OR resumo LIKE ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (like, like, like, limite),
        )
    else:
        cur.execute(
            "SELECT * FROM processos ORDER BY id DESC LIMIT ?",
            (limite,),
        )

    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def listar_atribuidos(limite: int = 100):
    """Processos atribuídos a mim (atribuido=1)."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM processos
        WHERE atribuido = 1
        ORDER BY id DESC
        LIMIT ?
        """,
        (limite,),
    )
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def listar_medicoes(limite: int = 100):
    """Processos com 'medição' no tema ou resumo."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT * FROM processos
        WHERE LOWER(tema) LIKE '%medi%'
           OR LOWER(resumo) LIKE '%medi%'
        ORDER BY id DESC
        LIMIT ?
        """,
        (limite,),
    )
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def obter_detalhe_processo(numero: str):
    """
    Retorna dict consolidado com tudo de um processo:
    processo + última análise + tramitações.
    """
    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM processos WHERE numero = ? LIMIT 1", (numero,))
    proc = cur.fetchone()

    cur.execute(
        "SELECT * FROM analises WHERE numero_processo = ? ORDER BY id DESC LIMIT 1",
        (numero,),
    )
    analise = cur.fetchone()

    cur.execute(
        "SELECT * FROM tramitacoes WHERE numero_processo = ? ORDER BY id DESC",
        (numero,),
    )
    tramitacoes = cur.fetchall()

    conn.close()

    return {
        "processo": dict(proc) if proc else None,
        "analise": dict(analise) if analise else None,
        "tramitacoes": [dict(t) for t in tramitacoes],
    }    