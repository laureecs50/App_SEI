# banco.py — SQLite unificado em C:\App_SEI\dados\coadi.db
import sqlite3
from pathlib import Path
from utils import agora

# CAMINHO FIXO — fora do OneDrive
BASE_DIR = Path(r"C:\App_SEI")
DB = BASE_DIR / "dados" / "coadi.db"

# Proteção: se 'dados' existir como ARQUIVO residual, remove antes de criar a pasta
if DB.parent.exists() and not DB.parent.is_dir():
    DB.parent.unlink()
DB.parent.mkdir(parents=True, exist_ok=True)


def conectar():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def inicializar():
    with conectar() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS processos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero TEXT UNIQUE,
            data_coleta TEXT,
            texto TEXT,
            resumo TEXT,
            tema TEXT,
            urgencia TEXT,
            status TEXT DEFAULT 'coletado',
            atribuido_cpf INTEGER DEFAULT 1,
            caminho_pdf TEXT,
            hash_pdf TEXT
        );

        CREATE TABLE IF NOT EXISTS tramitacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_processo TEXT,
            unidade TEXT,
            data TEXT,
            tipo TEXT,
            concluida INTEGER DEFAULT 0,
            FOREIGN KEY(numero_processo) REFERENCES processos(numero)
        );

        CREATE TABLE IF NOT EXISTS analises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_processo TEXT,
            proximos_passos TEXT,
            erros_encontrados TEXT,
            resolvivel_no_setor TEXT,
            fora_do_setor TEXT,
            minuta_gerada TEXT,
            destino_sugerido TEXT,
            assinatura_necessaria TEXT,
            data_analise TEXT
        );

        CREATE TABLE IF NOT EXISTS modelos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT,
            tipo TEXT,
            caminho TEXT,
            conteudo TEXT,
            data_importacao TEXT
        );
        """)


def salvar_processo(numero, texto, resumo, tema, urgencia, caminho_pdf, hash_pdf, atribuido=True):
    with conectar() as c:
        c.execute("""INSERT INTO processos
            (numero, data_coleta, texto, resumo, tema, urgencia, caminho_pdf, hash_pdf, atribuido_cpf)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(numero) DO UPDATE SET
              texto=excluded.texto, resumo=excluded.resumo,
              tema=excluded.tema, urgencia=excluded.urgencia,
              caminho_pdf=excluded.caminho_pdf, hash_pdf=excluded.hash_pdf
        """, (numero, agora(), texto, resumo, tema, urgencia, str(caminho_pdf), hash_pdf, 1 if atribuido else 0))


def ja_analisado(numero):
    with conectar() as c:
        r = c.execute("SELECT status FROM processos WHERE numero=?", (numero,)).fetchone()
        return r and r["status"] == "analisado"


def marcar_analisado(numero: str):
    """Marca o processo como analisado para o robô pular nas próximas execuções."""
    with conectar() as c:
        c.execute("UPDATE processos SET status='analisado' WHERE numero=?", (numero,))


def listar_processos(atribuido: bool | None = None):
    sql = "SELECT * FROM processos"
    args = ()
    if atribuido is not None:
        sql += " WHERE atribuido_cpf=?"
        args = (1 if atribuido else 0,)
    sql += " ORDER BY data_coleta DESC"
    with conectar() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def salvar_tramitacao(numero, unidade, data, tipo, concluida=0):
    with conectar() as c:
        c.execute(
            "INSERT INTO tramitacoes (numero_processo, unidade, data, tipo, concluida) VALUES (?,?,?,?,?)",
            (numero, unidade, data, tipo, concluida),
        )


def listar_tramitacoes(numero):
    with conectar() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM tramitacoes WHERE numero_processo=? ORDER BY id", (numero,)
        ).fetchall()]


def salvar_analise(numero, **kw):
    with conectar() as c:
        c.execute("""INSERT INTO analises
            (numero_processo, proximos_passos, erros_encontrados, resolvivel_no_setor,
             fora_do_setor, minuta_gerada, destino_sugerido, assinatura_necessaria, data_analise)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (numero, kw.get("proximos_passos"), kw.get("erros_encontrados"),
             kw.get("resolvivel_no_setor"), kw.get("fora_do_setor"),
             kw.get("minuta_gerada"), kw.get("destino_sugerido"),
             kw.get("assinatura_necessaria"), agora()))


def ultima_analise(numero):
    with conectar() as c:
        r = c.execute(
            "SELECT * FROM analises WHERE numero_processo=? ORDER BY id DESC LIMIT 1",
            (numero,),
        ).fetchone()
        return dict(r) if r else None


def salvar_modelo(nome, tipo, caminho, conteudo):
    with conectar() as c:
        c.execute(
            "INSERT INTO modelos (nome, tipo, caminho, conteudo, data_importacao) VALUES (?,?,?,?,?)",
            (nome, tipo, caminho, conteudo, agora()),
        )


def listar_modelos(tipo=None):
    sql = "SELECT * FROM modelos"
    args = ()
    if tipo:
        sql += " WHERE tipo=?"
        args = (tipo,)
    with conectar() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]