# banco.py — Camada de dados do App_SEI (Portátil e Unificada)
import sqlite3
from pathlib import Path
from datetime import datetime

# ------------------------------------------------------------------
# CAMINHO PORTÁTIL: sempre relativo à pasta do projeto
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dados" / "coadi.db"


def _conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def inicializar():
    conn = _conectar()
    cur = conn.cursor()

    # 1. Cria a tabela base caso não exista
    cur.execute("""
        CREATE TABLE IF NOT EXISTS processos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, numero TEXT UNIQUE NOT NULL,
            id_procedimento TEXT, texto TEXT, resumo TEXT, tema TEXT, urgencia TEXT,
            status TEXT, caminho_pdf TEXT, hash_pdf TEXT, atribuido INTEGER DEFAULT 1,
            data_coleta TEXT, origem TEXT DEFAULT 'robo'
        )
    """)

    # 2. Garante com segurança que a coluna 'analisado' existe (evita erro de migration)
    cur.execute("PRAGMA table_info(processos)")
    colunas = [col["name"] for col in cur.fetchall()]
    if "analisado" not in colunas:
        cur.execute("ALTER TABLE processos ADD COLUMN analisado INTEGER DEFAULT 0")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS analises (
            id INTEGER PRIMARY KEY AUTOINCREMENT, numero_processo TEXT NOT NULL,
            resumo TEXT, proximos_passos TEXT, erros_encontrados TEXT,
            resolvivel_no_setor TEXT, fora_do_setor TEXT, destino_sugerido TEXT,
            assinatura_necessaria TEXT, minuta_gerada TEXT, modelo_ia TEXT, data_analise TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS tramitacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, numero_processo TEXT NOT NULL,
            unidade TEXT, tipo TEXT, data TEXT, concluida INTEGER DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS modelos (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE NOT NULL,
            tipo TEXT, caminho_arquivo TEXT, conteudo TEXT, data_importacao TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS configuracoes (
            chave TEXT PRIMARY KEY, valor TEXT
        )
    """)

    # Índices (criados APÓS a confirmação de que as colunas existem)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_analises_num ON analises(numero_processo)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_tramitacoes_num ON tramitacoes(numero_processo)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_processos_analisado ON processos(analisado)")

    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# PROCESSOS
# ------------------------------------------------------------------
def salvar_processo(numero, texto=None, resumo=None, tema=None, urgencia=None,
                    caminho_pdf=None, hash_pdf=None, atribuido=True,
                    id_procedimento=None, status=None, origem="robo"):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO processos
            (numero, id_procedimento, texto, resumo, tema, urgencia, status,
             caminho_pdf, hash_pdf, atribuido, data_coleta, origem)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(numero) DO UPDATE SET
            texto=excluded.texto, resumo=excluded.resumo, tema=excluded.tema,
            urgencia=excluded.urgencia, status=excluded.status,
            caminho_pdf=excluded.caminho_pdf, hash_pdf=excluded.hash_pdf,
            atribuido=excluded.atribuido, data_coleta=excluded.data_coleta,
            origem=excluded.origem
    """, (numero, id_procedimento, texto, resumo, tema, urgencia, status,
          str(caminho_pdf) if caminho_pdf else None, hash_pdf,
          1 if atribuido else 0, datetime.now().isoformat(), origem))
    conn.commit()
    conn.close()


def listar_processos(atribuido=None):
    conn = _conectar()
    cur = conn.cursor()
    if atribuido is None:
        cur.execute("SELECT * FROM processos ORDER BY data_coleta DESC")
    else:
        cur.execute(
            "SELECT * FROM processos WHERE atribuido = ? ORDER BY data_coleta DESC",
            (1 if atribuido else 0,),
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


def marcar_analisado(numero):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("UPDATE processos SET analisado = 1 WHERE numero = ?", (numero,))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# ANÁLISES
# ------------------------------------------------------------------
def salvar_analise(numero, proximos_passos=None, erros_encontrados=None,
                   resolvivel_no_setor=None, fora_do_setor=None,
                   minuta_gerada=None, destino_sugerido=None,
                   assinatura_necessaria=None, resumo=None, modelo_ia="ollama"):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO analises
            (numero_processo, resumo, proximos_passos, erros_encontrados,
             resolvivel_no_setor, fora_do_setor, destino_sugerido,
             assinatura_necessaria, minuta_gerada, modelo_ia, data_analise)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (numero, resumo, proximos_passos, erros_encontrados,
          resolvivel_no_setor, fora_do_setor, destino_sugerido,
          assinatura_necessaria, minuta_gerada, modelo_ia,
          datetime.now().isoformat()))
    conn.commit()
    conn.close()


def ultima_analise(numero):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM analises WHERE numero_processo = ? ORDER BY data_analise DESC LIMIT 1",
        (numero,),
    )
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


# ------------------------------------------------------------------
# TRAMITAÇÕES
# ------------------------------------------------------------------
def salvar_tramitacao(numero, unidade, data=None, tipo="passada", concluida=0):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tramitacoes (numero_processo, unidade, tipo, data, concluida)
        VALUES (?, ?, ?, ?, ?)
    """, (numero, unidade, tipo, data or datetime.now().isoformat(),
          1 if concluida else 0))
    conn.commit()
    conn.close()


def listar_tramitacoes(numero):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM tramitacoes WHERE numero_processo = ? ORDER BY data ASC",
        (numero,),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ------------------------------------------------------------------
# MODELOS E CONFIGURAÇÕES
# ------------------------------------------------------------------
def salvar_modelo(nome, tipo, caminho_arquivo=None, conteudo=None):
    conn = _conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO modelos (nome, tipo, caminho_arquivo, conteudo, data_importacao)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(nome) DO UPDATE SET
            tipo=excluded.tipo, caminho_arquivo=excluded.caminho_arquivo,
            conteudo=excluded.conteudo, data_importacao=excluded.data_importacao
    """, (nome, tipo, str(caminho_arquivo) if caminho_arquivo else None,
          conteudo, datetime.now().isoformat()))
    conn.commit()
    conn.close()


def listar_modelos(tipo=None):
    conn = _conectar()
    cur = conn.cursor()
    if tipo:
        cur.execute("SELECT * FROM modelos WHERE tipo = ? ORDER BY data_importacao DESC", (tipo,))
    else:
        cur.execute("SELECT * FROM modelos ORDER BY data_importacao DESC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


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
    cur.execute("INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES (?, ?)", (chave, valor))
    conn.commit()
    conn.close()