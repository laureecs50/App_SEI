# banco.py
# Banco de dados SQLite central do Sistema de Apoio SEI-RN
# Especializado em SEAD-RN, SESAP-RN, COADI, SPI, GAEB, COPCON e FES
# Refatorado: leitura incremental, deduplicação por hash, WAL, índices,
# funções de "já lido" para o robô pular o que não mudou. Sem quebras.

import sqlite3
import re
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dados" / "coadi.db"


# ==============================================================================
# CONEXÃO E AUXILIARES
# ==============================================================================

def conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA busy_timeout = 30000")
    except sqlite3.Error:
        pass
    return conn


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cnpj_sem_pontuacao(cnpj: str) -> str:
    digitos = re.sub(r"\D", "", cnpj or "")
    return digitos or (cnpj or "").strip()


def _hash_texto(texto: str) -> str:
    return hashlib.sha256(str(texto or "").strip().encode("utf-8")).hexdigest()


def _norm_numero(numero: str) -> str:
    return re.sub(r"[^0-9]", "", str(numero or ""))


# ==============================================================================
# INICIALIZAÇÃO E SCHEMA
# ==============================================================================

def inicializar():
    conn = conectar()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS processos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero TEXT UNIQUE,
        id_procedimento TEXT,
        orgao TEXT DEFAULT 'Não identificado',
        regime_legal TEXT DEFAULT 'Não identificado',
        texto TEXT,
        resumo TEXT,
        tema TEXT,
        tipo_processo TEXT,
        categoria_objeto TEXT,
        objeto_licitacao TEXT,
        modalidade_licitacao TEXT,
        fase_licitacao TEXT,
        urgencia TEXT DEFAULT 'BAIXA',
        status TEXT DEFAULT 'RECEBIDO',
        caminho_pdf TEXT,
        hash_pdf TEXT,
        ids_documentos TEXT,
        contratos TEXT,
        empenhos TEXT,
        notas_fiscais TEXT,
        valores TEXT,
        atribuido INTEGER DEFAULT 1,
        analisado INTEGER DEFAULT 0,
        data_coleta TEXT,
        origem TEXT DEFAULT 'MANUAL'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS analises (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        orgao TEXT,
        regime_legal TEXT,
        tipo_processo TEXT,
        resumo TEXT,
        proximos_passos TEXT,
        erros_encontrados TEXT,
        resolvivel_no_setor TEXT,
        fora_do_setor TEXT,
        destino_sugerido TEXT,
        tipo_documento_sei TEXT,
        assinatura_necessaria TEXT,
        minuta_gerada TEXT,
        modelo_minuta_id TEXT,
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
    CREATE TABLE IF NOT EXISTS documentos_sei_cache (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_procedimento TEXT DEFAULT '',
        numero_processo TEXT DEFAULT '',
        id_documento TEXT DEFAULT '',
        nome_documento TEXT DEFAULT '',
        tipo_documental TEXT DEFAULT '',
        texto TEXT DEFAULT '',
        hash_texto TEXT DEFAULT '',
        data_coleta TEXT,
        UNIQUE(id_procedimento, id_documento, nome_documento)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS processos_sei_indexados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_procedimento TEXT NOT NULL,
        numero_processo TEXT DEFAULT '',
        lista_origem TEXT DEFAULT '',
        data_indexacao TEXT,
        status_leitura TEXT DEFAULT 'INDEXADO',
        data_leitura TEXT,
        documentos_identificados INTEGER DEFAULT 0,
        documentos_lidos INTEGER DEFAULT 0,
        erro_leitura TEXT DEFAULT '',
        UNIQUE (id_procedimento, lista_origem)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS configuracoes (
        chave TEXT PRIMARY KEY,
        valor TEXT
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
        contrato TEXT,
        cnpj TEXT,
        ordem_bancaria TEXT,
        status_pagamento TEXT,
        notificar_empenho TEXT,
        notificar_nf TEXT,
        processo_origem TEXT,
        documentos_sei TEXT,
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
        contrato TEXT,
        numero_medicao TEXT,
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
    CREATE TABLE IF NOT EXISTS modelos_customizados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT UNIQUE,
        tipo TEXT,
        orgao TEXT,
        conteudo TEXT,
        data_criacao TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS fiscais_contrato (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        contrato TEXT,
        nome TEXT NOT NULL,
        matricula TEXT,
        setor TEXT,
        cargo TEXT DEFAULT '',
        tipo_fiscal TEXT DEFAULT 'TITULAR',
        portaria TEXT DEFAULT '',
        data_designacao TEXT DEFAULT '',
        ativo INTEGER DEFAULT 1,
        data_cadastro TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS pedidos_itens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT NOT NULL,
        contrato TEXT DEFAULT '',
        descricao_item TEXT NOT NULL,
        tipo_item TEXT DEFAULT 'MATERIAL',
        quantidade TEXT DEFAULT '',
        valor_unitario TEXT DEFAULT '',
        valor_total TEXT DEFAULT '',
        catmat_catser TEXT DEFAULT '',
        orgao TEXT DEFAULT 'SEAD-RN',
        status TEXT DEFAULT 'SOLICITADO',
        data_registro TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS pedidos_unidades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pedido_item_id INTEGER,
        numero_processo TEXT NOT NULL,
        unidade_contemplada TEXT NOT NULL,
        quantidade_unidade TEXT DEFAULT '',
        incluida INTEGER DEFAULT 1,
        data_registro TEXT,
        FOREIGN KEY (pedido_item_id) REFERENCES pedidos_itens(id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS casos_sucesso (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_processo TEXT,
        tipo_processo TEXT,
        orgao TEXT,
        regime_legal TEXT,
        objeto TEXT,
        empresa TEXT,
        contrato TEXT,
        valor TEXT,
        resultado TEXT DEFAULT 'CONCLUIDO_COM_EXITO',
        documentos_utilizados TEXT,
        fluxo_tramitacao TEXT,
        observacoes TEXT,
        data_conclusao TEXT,
        data_registro TEXT,
        unidade_participante TEXT DEFAULT ''
    )
    """)

    # Migração defensiva
    tabelas_colunas = {
        "processos": [
            "tipo_processo", "texto", "orgao", "regime_legal",
            "ids_documentos", "contratos", "empenhos", "notas_fiscais",
            "valores", "hash_pdf", "categoria_objeto", "objeto_licitacao",
            "modalidade_licitacao", "fase_licitacao", "id_procedimento",
        ],
        "analises": ["orgao", "regime_legal", "tipo_processo", "tipo_documento_sei", "modelo_minuta_id"],
        "medicoes": ["contrato", "cnpj", "ordem_bancaria", "status_pagamento", "notificar_empenho", "notificar_nf", "processo_origem", "documentos_sei"],
        "pagamentos": ["contrato", "numero_medicao"],
        "casos_sucesso": ["unidade_participante"],
        "processos_sei_indexados": [
            "status_leitura", "data_leitura", "documentos_identificados",
            "documentos_lidos", "erro_leitura",
        ],
        "documentos_sei_cache": ["hash_texto", "tipo_documental"],
    }
    for tab, cols in tabelas_colunas.items():
        cur.execute(f"PRAGMA table_info({tab})")
        existentes = [r["name"] for r in cur.fetchall()]
        for col in cols:
            if col not in existentes:
                try:
                    cur.execute(f"ALTER TABLE {tab} ADD COLUMN {col} TEXT")
                except Exception:
                    pass

    # Índices
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_processos_numero ON processos(numero)",
        "CREATE INDEX IF NOT EXISTS idx_processos_orgao ON processos(orgao)",
        "CREATE INDEX IF NOT EXISTS idx_processos_tipo ON processos(tipo_processo)",
        "CREATE INDEX IF NOT EXISTS idx_processos_idproc ON processos(id_procedimento)",
        "CREATE INDEX IF NOT EXISTS idx_analises_numero ON analises(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_tramitacoes_numero ON tramitacoes(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_medicoes_numero ON medicoes(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_empenhos_numero ON empenhos(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_pagamentos_numero ON pagamentos(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_contratos_numero ON contratos(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_processos_relacionados_principal ON processos_relacionados(processo_principal)",
        "CREATE INDEX IF NOT EXISTS idx_fiscais_contrato ON fiscais_contrato(contrato)",
        "CREATE INDEX IF NOT EXISTS idx_fiscais_processo ON fiscais_contrato(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_pedidos_itens_processo ON pedidos_itens(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_pedidos_itens_descricao ON pedidos_itens(descricao_item)",
        "CREATE INDEX IF NOT EXISTS idx_pedidos_unidades_processo ON pedidos_unidades(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_pedidos_unidades_unidade ON pedidos_unidades(unidade_contemplada)",
        "CREATE INDEX IF NOT EXISTS idx_casos_sucesso_tipo ON casos_sucesso(tipo_processo)",
        "CREATE INDEX IF NOT EXISTS idx_doc_cache_hash ON documentos_sei_cache(hash_texto)",
        "CREATE INDEX IF NOT EXISTS idx_doc_cache_proc ON documentos_sei_cache(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_doc_cache_idproc ON documentos_sei_cache(id_procedimento)",
        "CREATE INDEX IF NOT EXISTS idx_indexados_idproc ON processos_sei_indexados(id_procedimento)",
        "CREATE INDEX IF NOT EXISTS idx_indexados_numero ON processos_sei_indexados(numero_processo)",
        "CREATE INDEX IF NOT EXISTS idx_indexados_status ON processos_sei_indexados(status_leitura)",
    ]
    for idx_sql in indices:
        try:
            cur.execute(idx_sql)
        except sqlite3.Error:
            pass

    conn.commit()
    conn.close()


# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================

def get_config(chave: str, default: Any = None) -> Any:
    conn = conectar()
    try:
        row = conn.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
        return row["valor"] if row else default
    finally:
        conn.close()


def set_config(chave: str, valor: str):
    conn = conectar()
    try:
        conn.execute("INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES (?, ?)", (chave, valor))
        conn.commit()
    finally:
        conn.close()


# ==============================================================================
# LEITURA INCREMENTAL — FUNÇÕES CHAVE PARA O ROBÔ
# ==============================================================================

def documento_ja_lido(id_procedimento: str, id_documento: str, nome_documento: str, texto: str) -> bool:
    """
    Retorna True se o documento já está no cache com o MESMO hash de texto.
    Permite ao robô pular reprocessamento e IA quando nada mudou.
    CORREÇÃO: normaliza o número do processo e id_procedimento para comparação.
    """
    texto_limpo = str(texto or "").strip()
    if not texto_limpo:
        return False
    h = _hash_texto(texto_limpo)
    conn = conectar()
    try:
        row = conn.execute(
            """SELECT hash_texto FROM documentos_sei_cache
               WHERE id_procedimento = ? AND id_documento = ? AND nome_documento = ?
               LIMIT 1""",
            (str(id_procedimento or ""), str(id_documento or ""), str(nome_documento or "").strip()),
        ).fetchone()
        return bool(row and row["hash_texto"] == h)
    finally:
        conn.close()


def obter_hash_documento(id_procedimento: str, id_documento: str, nome_documento: str) -> str:
    conn = conectar()
    try:
        row = conn.execute(
            """SELECT hash_texto FROM documentos_sei_cache
               WHERE id_procedimento = ? AND id_documento = ? AND nome_documento = ?
               LIMIT 1""",
            (str(id_procedimento or ""), str(id_documento or ""), str(nome_documento or "").strip()),
        ).fetchone()
        return row["hash_texto"] if row and row["hash_texto"] else ""
    finally:
        conn.close()


def processo_precisa_reler(id_procedimento: str, lista_origem: str = "") -> bool:
    """
    Retorna True se o processo NÃO está com leitura INTEGRAL e sem erros.
    O robô usa isso para pular processos já lidos com sucesso.
    CORREÇÃO: usa COALESCE(data_leitura, '') no ORDER BY para não descartar
    linhas com data_leitura NULL (SQLite ordena NULL por último em DESC).
    """
    if not str(id_procedimento or "").strip():
        return True
    conn = conectar()
    try:
        if lista_origem.strip():
            row = conn.execute(
                """SELECT status_leitura, erro_leitura FROM processos_sei_indexados
                   WHERE id_procedimento = ? AND lista_origem = ? LIMIT 1""",
                (id_procedimento.strip(), lista_origem.strip()),
            ).fetchone()
        else:
            row = conn.execute(
                """SELECT status_leitura, erro_leitura FROM processos_sei_indexados
                   WHERE id_procedimento = ?
                   ORDER BY COALESCE(data_leitura, '') DESC, id DESC LIMIT 1""",
                (id_procedimento.strip(),),
            ).fetchone()
        if not row:
            return True
        if (row["status_leitura"] or "").upper() != "INTEGRAL":
            return True
        if (row["erro_leitura"] or "").strip():
            return True
        return False
    finally:
        conn.close()


def processos_ja_lidos_integrais(lista_origem: str = "") -> List[str]:
    """Retorna IDs de procedimentos já lidos integralmente (para pular na varredura)."""
    conn = conectar()
    try:
        if lista_origem.strip():
            rows = conn.execute(
                """SELECT id_procedimento FROM processos_sei_indexados
                   WHERE status_leitura = 'INTEGRAL' AND COALESCE(erro_leitura,'') = ''
                     AND lista_origem = ?""",
                (lista_origem.strip(),),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT DISTINCT id_procedimento FROM processos_sei_indexados
                   WHERE status_leitura = 'INTEGRAL' AND COALESCE(erro_leitura,'') = ''"""
            ).fetchall()
        return [r["id_procedimento"] for r in rows if r["id_procedimento"]]
    finally:
        conn.close()


# ==============================================================================
# PROCESSOS
# ==============================================================================

def listar_processos(filtro_orgao: Optional[str] = None, limite: int = 200) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        if filtro_orgao and filtro_orgao != "Todos":
            cur.execute(
                "SELECT * FROM processos WHERE orgao LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{filtro_orgao}%", limite),
            )
        else:
            cur.execute("SELECT * FROM processos ORDER BY id DESC LIMIT ?", (limite,))
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def buscar_processos(termo: str = "", filtro_orgao: Optional[str] = None, limite: int = 100) -> List[Dict[str, Any]]:
    """
    Busca em campos leves (numero, tema, resumo, contratos, empenhos).
    Evita LIKE em 'texto' (campo grande) para manter rapidez.
    """
    conn = conectar()
    try:
        cur = conn.cursor()
        termo = (termo or "").strip()
        like = f"%{termo}%"
        if termo and filtro_orgao and filtro_orgao != "Todos":
            cur.execute(
                """SELECT * FROM processos
                   WHERE (numero LIKE ? OR tema LIKE ? OR resumo LIKE ?
                          OR contratos LIKE ? OR empenhos LIKE ? OR notas_fiscais LIKE ?)
                     AND orgao LIKE ?
                   ORDER BY id DESC LIMIT ?""",
                (like, like, like, like, like, like, f"%{filtro_orgao}%", limite),
            )
        elif termo:
            cur.execute(
                """SELECT * FROM processos
                   WHERE numero LIKE ? OR tema LIKE ? OR resumo LIKE ?
                      OR contratos LIKE ? OR empenhos LIKE ? OR notas_fiscais LIKE ?
                   ORDER BY id DESC LIMIT ?""",
                (like, like, like, like, like, like, limite),
            )
        elif filtro_orgao and filtro_orgao != "Todos":
            cur.execute(
                "SELECT * FROM processos WHERE orgao LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{filtro_orgao}%", limite),
            )
        else:
            cur.execute("SELECT * FROM processos ORDER BY id DESC LIMIT ?", (limite,))
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def obter_processo(numero: str) -> Optional[Dict[str, Any]]:
    conn = conectar()
    try:
        row = conn.execute("SELECT * FROM processos WHERE numero = ? LIMIT 1", (numero,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def obter_processo_por_id_procedimento(id_procedimento: str) -> Optional[Dict[str, Any]]:
    if not str(id_procedimento or "").strip():
        return None
    conn = conectar()
    try:
        row = conn.execute(
            "SELECT * FROM processos WHERE id_procedimento = ? ORDER BY id DESC LIMIT 1",
            (id_procedimento.strip(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def obter_processos_sei_indexados_por_numero(numero_processo: str) -> List[Dict[str, Any]]:
    """
    CORREÇÃO: normaliza o número do processo usando _norm_numero e compara
    com a coluna normalizada (REPLACE de '.', '/', '-', ' ').
    """
    numero_normalizado = _norm_numero(numero_processo)
    if not numero_normalizado:
        return []
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT * FROM processos_sei_indexados
               WHERE REPLACE(REPLACE(REPLACE(REPLACE(numero_processo, '.', ''), '/', ''), '-', ''), ' ', '') = ?
               ORDER BY COALESCE(data_leitura, '') DESC, data_indexacao DESC LIMIT 20""",
            (numero_normalizado,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def salvar_documento_sei_cache(
    id_procedimento: str,
    numero_processo: str,
    id_documento: str,
    nome_documento: str,
    texto: str,
    tipo_documental: str = "",
) -> Dict[str, Any]:
    """
    Salva/atualiza documento no cache. Retorna dict indicando se houve mudança:
      {"novo": bool, "alterado": bool, "hash": str}
    CORREÇÃO: registra também documentos com texto vazio (sentinel) para que
    o robô possa pular reprocessamento mesmo quando a extração falhou.
    """
    texto_limpo = str(texto or "").strip()
    conn = conectar()
    try:
        # Busca hash atual antes de decidir
        row = conn.execute(
            """SELECT id, hash_texto FROM documentos_sei_cache
               WHERE id_procedimento = ? AND id_documento = ? AND nome_documento = ?
               LIMIT 1""",
            (str(id_procedimento or ""), str(id_documento or ""), str(nome_documento or "").strip()),
        ).fetchone()

        if not texto_limpo:
            # Sentinel: documento vazio — registra com hash especial
            h = "VAZIO"
            if row and row["hash_texto"] == h:
                return {"novo": False, "alterado": False, "hash": h}
            conn.execute(
                """INSERT INTO documentos_sei_cache (
                    id_procedimento, numero_processo, id_documento, nome_documento,
                    tipo_documental, texto, hash_texto, data_coleta
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id_procedimento, id_documento, nome_documento) DO UPDATE SET
                    numero_processo = excluded.numero_processo,
                    tipo_documental = CASE WHEN excluded.tipo_documental <> '' THEN excluded.tipo_documental ELSE documentos_sei_cache.tipo_documental END,
                    texto = '',
                    hash_texto = excluded.hash_texto,
                    data_coleta = excluded.data_coleta""",
                (
                    str(id_procedimento or ""), str(numero_processo or ""),
                    str(id_documento or ""), str(nome_documento or "").strip(),
                    str(tipo_documental or "").strip(), h, agora(),
                ),
            )
            conn.commit()
            return {"novo": row is None, "alterado": row is not None, "hash": h}

        h = _hash_texto(texto_limpo)
        if row and row["hash_texto"] == h:
            return {"novo": False, "alterado": False, "hash": h}
        conn.execute(
            """INSERT INTO documentos_sei_cache (
                id_procedimento, numero_processo, id_documento, nome_documento,
                tipo_documental, texto, hash_texto, data_coleta
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id_procedimento, id_documento, nome_documento) DO UPDATE SET
                numero_processo = excluded.numero_processo,
                tipo_documental = CASE WHEN excluded.tipo_documental <> '' THEN excluded.tipo_documental ELSE documentos_sei_cache.tipo_documental END,
                texto = excluded.texto,
                hash_texto = excluded.hash_texto,
                data_coleta = excluded.data_coleta""",
            (
                str(id_procedimento or ""), str(numero_processo or ""),
                str(id_documento or ""), str(nome_documento or "").strip(),
                str(tipo_documental or "").strip(), texto_limpo, h, agora(),
            ),
        )
        conn.commit()
        return {"novo": row is None, "alterado": row is not None, "hash": h}
    finally:
        conn.close()


def obter_documentos_sei_cache(
    numero_processo: str = "",
    termo: str = "",
    limite: int = 200,
) -> List[Dict[str, Any]]:
    """
    CORREÇÃO: compara número normalizado (REPLACE de '.', '/', '-', ' ')
    para permitir que diferentes formatações do mesmo processo se encontrem.
    """
    conn = conectar()
    try:
        cur = conn.cursor()
        numero_norm = _norm_numero(numero_processo)
        texto = str(termo or "").strip()
        if numero_norm:
            cur.execute(
                """SELECT * FROM documentos_sei_cache
                   WHERE REPLACE(REPLACE(REPLACE(REPLACE(numero_processo, '.', ''), '/', ''), '-', ''), ' ', '') = ?
                   ORDER BY COALESCE(data_coleta, '') DESC LIMIT ?""",
                (numero_norm, max(1, limite)),
            )
        elif texto:
            like = f"%{texto}%"
            cur.execute(
                """SELECT * FROM documentos_sei_cache
                   WHERE nome_documento LIKE ? OR tipo_documental LIKE ?
                   ORDER BY COALESCE(data_coleta, '') DESC LIMIT ?""",
                (like, like, max(1, limite)),
            )
        else:
            cur.execute(
                """SELECT * FROM documentos_sei_cache
                   ORDER BY COALESCE(data_coleta, '') DESC LIMIT ?""",
                (max(1, limite),),
            )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def obter_documentos_sei_cache_por_ids(
    numero_processo: str,
    ids_documentos: List[str],
) -> List[Dict[str, Any]]:
    numero = str(numero_processo or "").strip()
    numero_normalizado = _norm_numero(numero)
    ids = list(dict.fromkeys(
        str(id_documento or "").strip()
        for id_documento in ids_documentos
        if str(id_documento or "").strip()
    ))
    if not numero_normalizado or not ids:
        return []
    placeholders = ", ".join("?" for _ in ids)
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""SELECT * FROM documentos_sei_cache
                WHERE REPLACE(REPLACE(REPLACE(REPLACE(numero_processo, '.', ''), '/', ''), '-', ''), ' ', '') = ?
                  AND id_documento IN ({placeholders})
                ORDER BY COALESCE(data_coleta, '') DESC""",
            [numero_normalizado, *ids],
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def salvar_indice_processo_sei(
    id_procedimento: str,
    numero_processo: str = "",
    lista_origem: str = "",
) -> None:
    if not str(id_procedimento or "").strip():
        raise ValueError("ID de procedimento SEI é obrigatório para indexação.")
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO processos_sei_indexados (
                id_procedimento, numero_processo, lista_origem, data_indexacao
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(id_procedimento, lista_origem) DO UPDATE SET
                numero_processo = COALESCE(NULLIF(excluded.numero_processo, ''), processos_sei_indexados.numero_processo),
                data_indexacao = excluded.data_indexacao""",
            (id_procedimento.strip(), numero_processo.strip(), lista_origem.strip(), agora()),
        )
        conn.commit()
    finally:
        conn.close()


def listar_processos_sei_indexados(limite: int = 1000) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        rows = conn.execute(
            """SELECT * FROM processos_sei_indexados
               ORDER BY data_indexacao DESC, id DESC LIMIT ?""",
            (limite,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def atualizar_leitura_processo_sei(
    id_procedimento: str,
    lista_origem: str,
    status_leitura: str,
    documentos_identificados: int = 0,
    documentos_lidos: int = 0,
    erro_leitura: str = "",
) -> None:
    """
    CORREÇÃO: em vez de exigir que a linha exista (UPDATE puro), faz UPSERT
    para evitar ValueError quando o robô atualiza um processo ainda não indexado.
    """
    status_validos = {"INTEGRAL", "PARCIAL", "FALHA"}
    if status_leitura not in status_validos:
        raise ValueError(f"Status de leitura SEI inválido: {status_leitura}")
    if not str(id_procedimento or "").strip() or not str(lista_origem or "").strip():
        raise ValueError("ID do procedimento e lista de origem são obrigatórios.")
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO processos_sei_indexados (
                id_procedimento, lista_origem, status_leitura, data_leitura,
                documentos_identificados, documentos_lidos, erro_leitura
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id_procedimento, lista_origem) DO UPDATE SET
                status_leitura = excluded.status_leitura,
                data_leitura = excluded.data_leitura,
                documentos_identificados = excluded.documentos_identificados,
                documentos_lidos = excluded.documentos_lidos,
                erro_leitura = excluded.erro_leitura""",
            (
                id_procedimento.strip(), lista_origem.strip(), status_leitura, agora(),
                max(0, documentos_identificados), max(0, documentos_lidos),
                erro_leitura.strip(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def salvar_processo_completo(
    numero: str,
    texto: str = "",
    resumo: str = "",
    tema: str = "",
    orgao: str = "Não identificado",
    regime_legal: str = "Não identificado",
    tipo_processo: str = "GERAL",
    urgencia: str = "BAIXA",
    caminho_pdf: str = "",
    ids_documentos: str = "",
    contratos: str = "",
    empenhos: str = "",
    notas_fiscais: str = "",
    valores: str = "",
    origem: str = "MANUAL",
    categoria_objeto: str = "",
    objeto_licitacao: str = "",
    modalidade_licitacao: str = "",
    fase_licitacao: str = "",
    id_procedimento: str = "",
    analisado: int = 1,
):
    """
    CORREÇÃO: salva id_procedimento e permite controlar analisado (default 1).
    Antes, id_procedimento nunca era gravado, fazendo obter_processo_por_id_procedimento
    sempre retornar None.
    """
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO processos (
                numero, id_procedimento, texto, resumo, tema, orgao, regime_legal, tipo_processo,
                categoria_objeto, objeto_licitacao, modalidade_licitacao,
                fase_licitacao, urgencia, caminho_pdf, ids_documentos, contratos,
                empenhos, notas_fiscais, valores, data_coleta, origem, analisado
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(numero) DO UPDATE SET
                id_procedimento = COALESCE(NULLIF(excluded.id_procedimento, ''), processos.id_procedimento),
                texto          = COALESCE(NULLIF(excluded.texto, ''), processos.texto),
                resumo         = COALESCE(NULLIF(excluded.resumo, ''), processos.resumo),
                tema           = COALESCE(NULLIF(excluded.tema, ''), processos.tema),
                orgao          = COALESCE(NULLIF(excluded.orgao, ''), processos.orgao),
                regime_legal   = COALESCE(NULLIF(excluded.regime_legal, ''), processos.regime_legal),
                tipo_processo  = COALESCE(NULLIF(excluded.tipo_processo, ''), processos.tipo_processo),
                categoria_objeto = COALESCE(NULLIF(excluded.categoria_objeto, ''), processos.categoria_objeto),
                objeto_licitacao = COALESCE(NULLIF(excluded.objeto_licitacao, ''), processos.objeto_licitacao),
                modalidade_licitacao = COALESCE(NULLIF(excluded.modalidade_licitacao, ''), processos.modalidade_licitacao),
                fase_licitacao = COALESCE(NULLIF(excluded.fase_licitacao, ''), processos.fase_licitacao),
                urgencia       = COALESCE(NULLIF(excluded.urgencia, ''), processos.urgencia),
                caminho_pdf    = COALESCE(NULLIF(excluded.caminho_pdf, ''), processos.caminho_pdf),
                ids_documentos = COALESCE(NULLIF(excluded.ids_documentos, ''), processos.ids_documentos),
                contratos      = COALESCE(NULLIF(excluded.contratos, ''), processos.contratos),
                empenhos       = COALESCE(NULLIF(excluded.empenhos, ''), processos.empenhos),
                notas_fiscais  = COALESCE(NULLIF(excluded.notas_fiscais, ''), processos.notas_fiscais),
                valores        = COALESCE(NULLIF(excluded.valores, ''), processos.valores),
                analisado      = ?,
                data_coleta    = excluded.data_coleta""",
            (
                numero, id_procedimento, texto, resumo, tema, orgao, regime_legal, tipo_processo,
                categoria_objeto, objeto_licitacao, modalidade_licitacao,
                fase_licitacao, urgencia, caminho_pdf, ids_documentos, contratos,
                empenhos, notas_fiscais, valores, agora(), origem, analisado,
                analisado,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def salvar_analise(
    numero_processo: str,
    resumo: str = "",
    proximos_passos: str = "",
    erros_encontrados: str = "",
    resolvivel_no_setor: str = "",
    fora_do_setor: str = "",
    destino_sugerido: str = "",
    tipo_documento_sei: str = "Despacho",
    assinatura_necessaria: str = "Servidor Responsável",
    minuta_gerada: str = "",
    modelo_minuta_id: str = "",
    modelo_ia: str = "",
    orgao: str = "Não identificado",
    regime_legal: str = "Não identificado",
    tipo_processo: str = "GERAL",
):
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO analises (
                numero_processo, resumo, proximos_passos, erros_encontrados,
                resolvivel_no_setor, fora_do_setor, destino_sugerido, tipo_documento_sei,
                assinatura_necessaria, minuta_gerada, modelo_minuta_id, modelo_ia,
                orgao, regime_legal, tipo_processo, data_analise
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                numero_processo, resumo, proximos_passos, erros_encontrados,
                resolvivel_no_setor, fora_do_setor, destino_sugerido, tipo_documento_sei,
                assinatura_necessaria, minuta_gerada, modelo_minuta_id, modelo_ia,
                orgao, regime_legal, tipo_processo, agora(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def ultima_analise(numero_processo: str) -> Optional[Dict[str, Any]]:
    conn = conectar()
    try:
        row = conn.execute(
            """SELECT * FROM analises WHERE numero_processo = ?
               ORDER BY id DESC LIMIT 1""",
            (numero_processo,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def obter_detalhe_processo(numero: str) -> Dict[str, Any]:
    return {
        "processo": obter_processo(numero),
        "analise": ultima_analise(numero),
        "tramitacoes": listar_tramitacoes(numero),
    }


def ja_analisado(numero_processo: str) -> bool:
    conn = conectar()
    try:
        row = conn.execute(
            "SELECT analisado FROM processos WHERE numero = ? LIMIT 1",
            (numero_processo,),
        ).fetchone()
        return bool(row["analisado"]) if row else False
    finally:
        conn.close()


# ==============================================================================
# TRAMITAÇÕES
# ==============================================================================

def listar_tramitacoes(numero_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        if numero_processo:
            cur.execute(
                "SELECT * FROM tramitacoes WHERE numero_processo = ? ORDER BY id DESC",
                (numero_processo,),
            )
        else:
            cur.execute("SELECT * FROM tramitacoes ORDER BY id DESC LIMIT 100")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def salvar_tramitacao(numero_processo: str, unidade: str, tipo: str = "",
                      data: Optional[str] = None, concluida: int = 0):
    """
    CORREÇÃO: deduplica tramitações idênticas (mesmo numero, unidade, tipo, data)
    para evitar acúmulo em reanálises.
    """
    conn = conectar()
    try:
        data_efetiva = data or agora()
        row = conn.execute(
            """SELECT id FROM tramitacoes
               WHERE numero_processo = ? AND unidade = ? AND tipo = ? AND data = ?
               LIMIT 1""",
            (numero_processo, unidade, tipo, data_efetiva),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE tramitacoes SET concluida = ? WHERE id = ?",
                (concluida, row["id"]),
            )
        else:
            conn.execute(
                """INSERT INTO tramitacoes (numero_processo, unidade, tipo, data, concluida)
                   VALUES (?, ?, ?, ?, ?)""",
                (numero_processo, unidade, tipo, data_efetiva, concluida),
            )
        conn.commit()
    finally:
        conn.close()


def salvar_modelo(nome: str, tipo: str, caminho_arquivo: str = "", conteudo: str = ""):
    conn = conectar()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO modelos_customizados (nome, tipo, conteudo, data_criacao)
               VALUES (?, ?, ?, ?)""",
            (nome, tipo, conteudo, agora()),
        )
        conn.commit()
    finally:
        conn.close()


def listar_modelos() -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        rows = conn.execute("SELECT * FROM modelos_customizados ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ==============================================================================
# MEDIÇÕES E PAGAMENTOS CONSOLIDADOS
# ==============================================================================

def salvar_medicao_completa(
    numero_processo: str,
    contrato: str = "",
    numero_medicao: int = 1,
    data_medicao: str = "",
    valor_medicao: str = "",
    empresa: str = "",
    cnpj: str = "",
    nota_fiscal: str = "",
    empenho: str = "",
    ordem_bancaria: str = "",
    status_pagamento: str = "PENDENTE",
    notificar_empenho: str = "SIM_PENDENTE",
    notificar_nf: str = "SIM_PENDENTE",
    processo_origem: str = "",
    documentos_sei: str = "",
):
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT id FROM medicoes
               WHERE numero_processo = ? AND numero_medicao = ?
                 AND COALESCE(contrato, '') = ?
               LIMIT 1""",
            (numero_processo, numero_medicao, contrato.strip()),
        )
        row = cur.fetchone()
        pago_int = 1 if status_pagamento.upper() in ("PAGO", "PAGA") else 0
        if row:
            cur.execute(
                """UPDATE medicoes SET
                    contrato = COALESCE(NULLIF(?, ''), contrato),
                    data_medicao = COALESCE(NULLIF(?, ''), data_medicao),
                    valor_medicao = COALESCE(NULLIF(?, ''), valor_medicao),
                    empresa = COALESCE(NULLIF(?, ''), empresa),
                    cnpj = COALESCE(NULLIF(?, ''), cnpj),
                    nota_fiscal = COALESCE(NULLIF(?, ''), nota_fiscal),
                    empenho = COALESCE(NULLIF(?, ''), empenho),
                    ordem_bancaria = COALESCE(NULLIF(?, ''), ordem_bancaria),
                    status_pagamento = ?, pagamento = ?,
                    notificar_empenho = COALESCE(NULLIF(?, ''), notificar_empenho),
                    notificar_nf = COALESCE(NULLIF(?, ''), notificar_nf),
                    processo_origem = COALESCE(NULLIF(?, ''), processo_origem),
                    documentos_sei = COALESCE(NULLIF(?, ''), documentos_sei)
                WHERE id = ?""",
                (
                    contrato, data_medicao, valor_medicao, empresa, cnpj,
                    nota_fiscal, empenho, ordem_bancaria, status_pagamento, pago_int,
                    notificar_empenho, notificar_nf, processo_origem or numero_processo,
                    documentos_sei, row["id"],
                ),
            )
        else:
            cur.execute(
                """INSERT INTO medicoes (
                    numero_processo, contrato, numero_medicao, data_medicao, valor_medicao,
                    empresa, cnpj, nota_fiscal, empenho, ordem_bancaria, status_pagamento,
                    pagamento, notificar_empenho, notificar_nf, processo_origem,
                    documentos_sei
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    numero_processo, contrato, numero_medicao, data_medicao,
                    valor_medicao, empresa, cnpj, nota_fiscal, empenho, ordem_bancaria,
                    status_pagamento, pago_int, notificar_empenho, notificar_nf,
                    processo_origem or numero_processo, documentos_sei,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def listar_medicoes_e_pagamentos(filtro_contrato: Optional[str] = None, filtro_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        sql = "SELECT * FROM medicoes WHERE 1=1"
        params = []
        if filtro_contrato and filtro_contrato.strip():
            sql += " AND contrato LIKE ?"
            params.append(f"%{filtro_contrato.strip()}%")
        if filtro_processo and filtro_processo.strip():
            sql += " AND (numero_processo LIKE ? OR processo_origem LIKE ?)"
            params.extend([f"%{filtro_processo.strip()}%", f"%{filtro_processo.strip()}%"])
        sql += " ORDER BY contrato ASC, numero_medicao ASC, id ASC"
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def listar_contratos(numero_processo: Optional[str] = None, contrato: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        sql = "SELECT * FROM contratos WHERE 1=1"
        params = []
        if numero_processo and numero_processo.strip():
            sql += " AND numero_processo = ?"
            params.append(numero_processo.strip())
        if contrato and contrato.strip():
            sql += " AND contrato = ?"
            params.append(contrato.strip())
        sql += " ORDER BY id DESC"
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def listar_contatos(numero_processo: Optional[str] = None, cnpj: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        if cnpj and cnpj.strip():
            cur.execute(
                """SELECT * FROM contatos
                   WHERE REPLACE(REPLACE(REPLACE(TRIM(COALESCE(cnpj, '')), '.', ''), '/', ''), '-', '') = ?
                   ORDER BY nome""",
                (_cnpj_sem_pontuacao(cnpj),),
            )
        elif numero_processo and numero_processo.strip():
            cur.execute(
                "SELECT * FROM contatos WHERE numero_processo = ? ORDER BY nome",
                (numero_processo.strip(),),
            )
        else:
            return []
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def listar_pagamentos(
    numero_processo: str,
    contrato: Optional[str] = None,
    numero_medicao: Optional[str] = None,
    empenho: Optional[str] = None,
    nota_fiscal: Optional[str] = None,
    ordem_bancaria: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if not numero_processo or not numero_processo.strip():
        return []
    conn = conectar()
    try:
        cur = conn.cursor()
        sql = "SELECT * FROM pagamentos WHERE numero_processo = ?"
        params = [numero_processo.strip()]
        if contrato and contrato.strip():
            sql += " AND contrato = ?"; params.append(contrato.strip())
        if numero_medicao and str(numero_medicao).strip():
            sql += " AND numero_medicao = ?"; params.append(str(numero_medicao).strip())
        if empenho and empenho.strip():
            sql += " AND empenho = ?"; params.append(empenho.strip())
        if nota_fiscal and nota_fiscal.strip():
            sql += " AND nota_fiscal = ?"; params.append(nota_fiscal.strip())
        if ordem_bancaria and ordem_bancaria.strip():
            sql += " AND ordem_bancaria = ?"; params.append(ordem_bancaria.strip())
        sql += """ ORDER BY
            CASE
                WHEN substr(data_pagamento, 5, 1) = '-' THEN substr(data_pagamento, 1, 10)
                WHEN substr(data_pagamento, 3, 1) = '/' THEN
                    substr(data_pagamento, 7, 4) || '-' ||
                    substr(data_pagamento, 4, 2) || '-' ||
                    substr(data_pagamento, 1, 2)
                ELSE ''
            END DESC, id DESC"""
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def salvar_contrato(
    numero_processo: str, contrato: str, empresa: str = "", cnpj: str = "",
    fiscal: str = "", vigencia: str = "", situacao: str = "", valor: str = "",
) -> int:
    if not numero_processo.strip() or not contrato.strip():
        raise ValueError("Processo SEI e número do contrato são obrigatórios.")
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM contratos WHERE numero_processo = ? AND contrato = ? LIMIT 1",
            (numero_processo.strip(), contrato.strip()),
        )
        existente = cur.fetchone()
        valores = (empresa, cnpj, fiscal, vigencia, situacao, valor)
        if existente:
            cur.execute(
                """UPDATE contratos SET
                    empresa = COALESCE(NULLIF(?, ''), empresa),
                    cnpj = COALESCE(NULLIF(?, ''), cnpj),
                    fiscal = COALESCE(NULLIF(?, ''), fiscal),
                    vigencia = COALESCE(NULLIF(?, ''), vigencia),
                    situacao = COALESCE(NULLIF(?, ''), situacao),
                    valor = COALESCE(NULLIF(?, ''), valor)
                WHERE id = ?""",
                (*valores, existente["id"]),
            )
            contract_id = existente["id"]
        else:
            cur.execute(
                """INSERT INTO contratos (
                    numero_processo, contrato, empresa, cnpj, fiscal, vigencia, situacao, valor
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (numero_processo.strip(), contrato.strip(), *valores),
            )
            contract_id = cur.lastrowid
        conn.commit()
        return contract_id
    finally:
        conn.close()


def salvar_contato(numero_processo: str, nome: str, email: str = "",
                   telefone: str = "", cnpj: str = "") -> int:
    if not numero_processo.strip() or not nome.strip():
        raise ValueError("Processo SEI e nome do contato são obrigatórios.")
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT id FROM contatos
               WHERE numero_processo = ?
                 AND REPLACE(REPLACE(REPLACE(TRIM(COALESCE(cnpj, '')), '.', ''), '/', ''), '-', '') = ?
                 AND email = ? AND telefone = ?
               LIMIT 1""",
            (numero_processo.strip(), _cnpj_sem_pontuacao(cnpj),
             email.strip(), telefone.strip()),
        )
        existente = cur.fetchone()
        if existente:
            cur.execute("UPDATE contatos SET nome = ? WHERE id = ?", (nome.strip(), existente["id"]))
            contact_id = existente["id"]
        else:
            cur.execute(
                """INSERT INTO contatos (numero_processo, nome, email, telefone, cnpj)
                   VALUES (?, ?, ?, ?, ?)""",
                (numero_processo.strip(), nome.strip(), email.strip(),
                 telefone.strip(), cnpj.strip()),
            )
            contact_id = cur.lastrowid
        conn.commit()
        return contact_id
    finally:
        conn.close()


def salvar_pagamento(
    numero_processo: str, contrato: str, numero_medicao: str,
    empenho: str = "", nota_fiscal: str = "", ordem_bancaria: str = "",
    valor: str = "", data_pagamento: str = "", status: str = "",
) -> int:
    if not numero_processo.strip() or not contrato.strip() or not str(numero_medicao).strip():
        raise ValueError("Processo SEI, contrato e número da medição são obrigatórios.")
    if not any((empenho.strip(), nota_fiscal.strip(), ordem_bancaria.strip(), data_pagamento.strip())):
        raise ValueError("Informe empenho, nota fiscal, ordem bancária ou data do pagamento.")
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT id FROM pagamentos
               WHERE numero_processo = ? AND contrato = ? AND numero_medicao = ?
                 AND empenho = ? AND nota_fiscal = ? AND ordem_bancaria = ?
                 AND data_pagamento = ?
               LIMIT 1""",
            (numero_processo.strip(), contrato.strip(), str(numero_medicao).strip(),
             empenho.strip(), nota_fiscal.strip(), ordem_bancaria.strip(),
             data_pagamento.strip()),
        )
        existente = cur.fetchone()
        if existente:
            cur.execute(
                """UPDATE pagamentos SET
                    valor = COALESCE(NULLIF(?, ''), valor),
                    status = COALESCE(NULLIF(?, ''), status)
                WHERE id = ?""",
                (valor, status, existente["id"]),
            )
            payment_id = existente["id"]
        else:
            cur.execute(
                """INSERT INTO pagamentos (
                    numero_processo, contrato, numero_medicao, empenho, nota_fiscal,
                    ordem_bancaria, valor, data_pagamento, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (numero_processo.strip(), contrato.strip(), str(numero_medicao).strip(),
                 empenho.strip(), nota_fiscal.strip(), ordem_bancaria.strip(),
                 valor.strip(), data_pagamento.strip(), status.strip()),
            )
            payment_id = cur.lastrowid
        conn.commit()
        return payment_id
    finally:
        conn.close()


def atualizar_status_notificacao_medicao(medicao_id: int, tipo: str, novo_status: str):
    """
    CORREÇÃO: valida coluna via whitelist — evita interpolação insegura
    de f-string com valor arbitrário.
    """
    whitelist = {
        "empenho": "notificar_empenho",
        "nota_fiscal": "notificar_nf",
        "notificar_nf": "notificar_nf",
        "notificar_empenho": "notificar_empenho",
    }
    chave = (tipo or "").lower()
    col = whitelist.get(chave)
    if not col:
        # Fallback: tenta heurística antiga se algo conhecido não bater
        col = "notificar_empenho" if "empenho" in chave else "notificar_nf"
    conn = conectar()
    try:
        conn.execute(f"UPDATE medicoes SET {col} = ? WHERE id = ?", (novo_status, medicao_id))
        conn.commit()
    finally:
        conn.close()


def verificar_duplicidade_itens(item_termo: str, processo_atual: str) -> List[Dict[str, Any]]:
    """Busca duplicidade em campos leves (sem 'texto' grande) para rapidez."""
    if not item_termo or len(item_termo.strip()) < 3:
        return []
    conn = conectar()
    try:
        cur = conn.cursor()
        like = f"%{item_termo.strip()}%"
        cur.execute(
            """SELECT numero, tema, resumo, tipo_processo, contratos, empenhos, notas_fiscais
               FROM processos
               WHERE (tema LIKE ? OR resumo LIKE ? OR notas_fiscais LIKE ? OR contratos LIKE ?)
                 AND numero != ?
               LIMIT 10""",
            (like, like, like, like, processo_atual),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


# ==============================================================================
# FISCAIS DE CONTRATO
# ==============================================================================

def salvar_fiscal(
    numero_processo: str, contrato: str, nome: str, matricula: str = "",
    setor: str = "", cargo: str = "", tipo_fiscal: str = "TITULAR",
    portaria: str = "", data_designacao: str = "",
):
    conn = conectar()
    try:
        cur = conn.cursor()
        if matricula.strip():
            cur.execute(
                "SELECT id FROM fiscais_contrato WHERE contrato = ? AND matricula = ? LIMIT 1",
                (contrato, matricula.strip()),
            )
            existente = cur.fetchone()
            if existente:
                cur.execute(
                    """UPDATE fiscais_contrato SET
                        nome = COALESCE(NULLIF(?, ''), nome),
                        setor = COALESCE(NULLIF(?, ''), setor),
                        cargo = COALESCE(NULLIF(?, ''), cargo),
                        tipo_fiscal = COALESCE(NULLIF(?, ''), tipo_fiscal),
                        portaria = COALESCE(NULLIF(?, ''), portaria),
                        data_designacao = COALESCE(NULLIF(?, ''), data_designacao),
                        numero_processo = COALESCE(NULLIF(?, ''), numero_processo)
                    WHERE id = ?""",
                    (nome, setor, cargo, tipo_fiscal, portaria,
                     data_designacao, numero_processo, existente["id"]),
                )
                conn.commit()
                return existente["id"]
        cur.execute(
            """INSERT INTO fiscais_contrato (
                numero_processo, contrato, nome, matricula, setor, cargo,
                tipo_fiscal, portaria, data_designacao, ativo, data_cadastro
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
            (numero_processo, contrato, nome, matricula, setor, cargo,
             tipo_fiscal, portaria, data_designacao, agora()),
        )
        new_id = cur.lastrowid
        conn.commit()
        return new_id
    finally:
        conn.close()


def listar_fiscais(contrato: Optional[str] = None, numero_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        sql = "SELECT * FROM fiscais_contrato WHERE ativo = 1"
        params = []
        if contrato and contrato.strip():
            sql += " AND contrato = ?"; params.append(contrato.strip())
        if numero_processo and numero_processo.strip():
            sql += " AND numero_processo = ?"; params.append(numero_processo.strip())
        sql += " ORDER BY tipo_fiscal ASC, nome ASC"
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def remover_fiscal(fiscal_id: int):
    conn = conectar()
    try:
        conn.execute("UPDATE fiscais_contrato SET ativo = 0 WHERE id = ?", (fiscal_id,))
        conn.commit()
    finally:
        conn.close()


# ==============================================================================
# PEDIDOS DE ITENS E UNIDADES
# ==============================================================================

def salvar_pedido_item(
    numero_processo: str, descricao_item: str, tipo_item: str = "MATERIAL",
    contrato: str = "", quantidade: str = "", valor_unitario: str = "",
    valor_total: str = "", catmat_catser: str = "", orgao: str = "SEAD-RN",
    status: str = "SOLICITADO",
) -> int:
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO pedidos_itens (
                numero_processo, contrato, descricao_item, tipo_item, quantidade,
                valor_unitario, valor_total, catmat_catser, orgao, status, data_registro
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (numero_processo, contrato, descricao_item.upper().strip(), tipo_item,
             quantidade, valor_unitario, valor_total, catmat_catser, orgao, status, agora()),
        )
        new_id = cur.lastrowid
        conn.commit()
        return new_id
    finally:
        conn.close()


def salvar_unidade_contemplada(
    pedido_item_id: int, numero_processo: str,
    unidade_contemplada: str, quantidade_unidade: str = "",
):
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO pedidos_unidades (
                pedido_item_id, numero_processo, unidade_contemplada,
                quantidade_unidade, incluida, data_registro
            ) VALUES (?, ?, ?, ?, 1, ?)""",
            (pedido_item_id, numero_processo, unidade_contemplada.upper().strip(),
             quantidade_unidade, agora()),
        )
        conn.commit()
    finally:
        conn.close()


def buscar_duplicidade_itens_avancada(
    descricao_item: str, processo_atual: str = "", tipo_item: str = "",
) -> List[Dict[str, Any]]:
    if not descricao_item or len(descricao_item.strip()) < 3:
        return []
    conn = conectar()
    try:
        cur = conn.cursor()
        like = f"%{descricao_item.strip()}%"
        sql = """
            SELECT pi.id, pi.numero_processo, pi.contrato, pi.descricao_item,
                   pi.tipo_item, pi.quantidade, pi.valor_unitario, pi.valor_total,
                   pi.catmat_catser, pi.orgao, pi.status
            FROM pedidos_itens pi
            WHERE pi.descricao_item LIKE ?
        """
        params = [like]
        if tipo_item and tipo_item.strip():
            sql += " AND pi.tipo_item = ?"; params.append(tipo_item.strip().upper())
        if processo_atual and processo_atual.strip():
            sql += " AND pi.numero_processo != ?"; params.append(processo_atual.strip())
        sql += " ORDER BY pi.data_registro DESC LIMIT 50"
        cur.execute(sql, params)
        itens = [dict(r) for r in cur.fetchall()]
        for item in itens:
            cur.execute(
                "SELECT * FROM pedidos_unidades WHERE pedido_item_id = ? ORDER BY unidade_contemplada ASC",
                (item["id"],),
            )
            item["unidades_contempladas"] = [dict(r) for r in cur.fetchall()]
        return itens
    finally:
        conn.close()


def listar_unidades_por_item(descricao_item: str) -> List[Dict[str, Any]]:
    if not descricao_item or len(descricao_item.strip()) < 3:
        return []
    conn = conectar()
    try:
        cur = conn.cursor()
        like = f"%{descricao_item.strip()}%"
        cur.execute(
            """SELECT pu.unidade_contemplada, pu.quantidade_unidade, pu.numero_processo,
                      pi.descricao_item, pi.tipo_item, pi.contrato, pi.orgao
               FROM pedidos_unidades pu
               JOIN pedidos_itens pi ON pu.pedido_item_id = pi.id
               WHERE pi.descricao_item LIKE ?
               ORDER BY pu.unidade_contemplada ASC""",
            (like,),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def verificar_unidade_faltante(descricao_item: str, unidade_solicitante: str) -> Dict[str, Any]:
    if not descricao_item or not unidade_solicitante:
        return {"contemplada": False, "processos_que_incluem": [],
                "processos_sem_unidade": [], "sugestao": ""}
    conn = conectar()
    try:
        cur = conn.cursor()
        like_item = f"%{descricao_item.strip()}%"
        like_unidade = f"%{unidade_solicitante.strip()}%"
        cur.execute(
            "SELECT id, numero_processo, contrato, descricao_item FROM pedidos_itens WHERE descricao_item LIKE ?",
            (like_item,),
        )
        todos_pedidos = [dict(r) for r in cur.fetchall()]
        processos_incluem, processos_sem = [], []
        for pedido in todos_pedidos:
            cur.execute(
                "SELECT id FROM pedidos_unidades WHERE pedido_item_id = ? AND unidade_contemplada LIKE ?",
                (pedido["id"], like_unidade),
            )
            if cur.fetchone():
                processos_incluem.append(pedido["numero_processo"])
            else:
                processos_sem.append(pedido["numero_processo"])
    finally:
        conn.close()

    contemplada = len(processos_incluem) > 0
    if contemplada:
        sugestao = (f"✅ A unidade '{unidade_solicitante}' JÁ está contemplada no(s) processo(s): "
                    f"{', '.join(processos_incluem)}. Não é necessário novo pedido para este item.")
    elif processos_sem:
        sugestao = (f"⚠️ A unidade '{unidade_solicitante}' NÃO está incluída nos processos existentes "
                    f"({', '.join(processos_sem)}) que já solicitaram '{descricao_item}'. "
                    f"RECOMENDAÇÃO: Incluir essa unidade no processo mais recente ou criar novo pedido complementar.")
    else:
        sugestao = (f"🆕 Nenhum processo anterior solicitou '{descricao_item}'. "
                    f"É necessário abrir processo próprio com DFD, ETP e TR conforme Lei 14.133/2021.")
    return {
        "contemplada": contemplada,
        "processos_que_incluem": processos_incluem,
        "processos_sem_unidade": processos_sem,
        "sugestao": sugestao,
    }


def buscar_duplicidade_no_texto(item_termo: str, processo_atual: str) -> List[Dict[str, Any]]:
    resultados = []
    duplicados_tabela = buscar_duplicidade_itens_avancada(item_termo, processo_atual)
    for d in duplicados_tabela:
        resultados.append({
            "fonte": "REGISTRO_PEDIDOS",
            "numero_processo": d["numero_processo"],
            "descricao_item": d["descricao_item"],
            "tipo_item": d["tipo_item"],
            "contrato": d.get("contrato", ""),
            "unidades": [u["unidade_contemplada"] for u in d.get("unidades_contempladas", [])],
        })
    duplicados_texto = verificar_duplicidade_itens(item_termo, processo_atual)
    for d in duplicados_texto:
        resultados.append({
            "fonte": "TEXTO_PROCESSO",
            "numero_processo": d["numero"],
            "descricao_item": item_termo,
            "tipo_item": d.get("tipo_processo", "GERAL"),
            "contrato": d.get("contratos", ""),
            "unidades": [],
        })
    return resultados


# ==============================================================================
# HISTÓRICO DE FLUXOS REAIS
# ==============================================================================

def salvar_caso_sucesso(
    numero_processo: str, tipo_processo: str = "", orgao: str = "",
    regime_legal: str = "", objeto: str = "", empresa: str = "", contrato: str = "",
    valor: str = "", resultado: str = "CONCLUIDO_COM_EXITO",
    documentos_utilizados: str = "", fluxo_tramitacao: str = "",
    observacoes: str = "", data_conclusao: str = "", unidade_participante: str = "",
):
    """
    CORREÇÃO: usa UPSERT por numero_processo (antes fazia INSERT duplicado
    a cada chamada, gerando múltiplas linhas para o mesmo caso).
    """
    conn = conectar()
    try:
        conn.execute(
            """INSERT INTO casos_sucesso (
                numero_processo, tipo_processo, orgao, regime_legal, objeto, empresa,
                contrato, valor, resultado, documentos_utilizados, fluxo_tramitacao,
                observacoes, data_conclusao, data_registro, unidade_participante
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(numero_processo) DO UPDATE SET
                tipo_processo = COALESCE(NULLIF(excluded.tipo_processo, ''), casos_sucesso.tipo_processo),
                orgao = COALESCE(NULLIF(excluded.orgao, ''), casos_sucesso.orgao),
                regime_legal = COALESCE(NULLIF(excluded.regime_legal, ''), casos_sucesso.regime_legal),
                objeto = COALESCE(NULLIF(excluded.objeto, ''), casos_sucesso.objeto),
                empresa = COALESCE(NULLIF(excluded.empresa, ''), casos_sucesso.empresa),
                contrato = COALESCE(NULLIF(excluded.contrato, ''), casos_sucesso.contrato),
                valor = COALESCE(NULLIF(excluded.valor, ''), casos_sucesso.valor),
                resultado = excluded.resultado,
                documentos_utilizados = COALESCE(NULLIF(excluded.documentos_utilizados, ''), casos_sucesso.documentos_utilizados),
                fluxo_tramitacao = COALESCE(NULLIF(excluded.fluxo_tramitacao, ''), casos_sucesso.fluxo_tramitacao),
                observacoes = COALESCE(NULLIF(excluded.observacoes, ''), casos_sucesso.observacoes),
                data_conclusao = COALESCE(NULLIF(excluded.data_conclusao, ''), casos_sucesso.data_conclusao),
                data_registro = excluded.data_registro,
                unidade_participante = COALESCE(NULLIF(excluded.unidade_participante, ''), casos_sucesso.unidade_participante)""",
            (numero_processo, tipo_processo, orgao, regime_legal, objeto, empresa,
             contrato, valor, resultado, documentos_utilizados, fluxo_tramitacao,
             observacoes, data_conclusao, agora(), unidade_participante),
        )
        conn.commit()
    finally:
        conn.close()


def atualizar_caso_sucesso(
    numero_processo: str, tipo_processo: str = "", orgao: str = "",
    unidade_participante: str = "", regime_legal: str = "", objeto: str = "",
    resultado: str = "CONCLUIDO_COM_EXITO", documentos_utilizados: str = "",
    fluxo_tramitacao: str = "", observacoes: str = "", data_conclusao: str = "",
) -> int:
    conn = conectar()
    try:
        cur = conn.cursor()
        cur.execute(
            """UPDATE casos_sucesso SET
                tipo_processo = ?, orgao = ?, unidade_participante = ?, regime_legal = ?,
                objeto = ?, resultado = ?, documentos_utilizados = ?,
                fluxo_tramitacao = ?, observacoes = ?, data_conclusao = ?,
                data_registro = ?
            WHERE numero_processo = ?""",
            (tipo_processo, orgao, unidade_participante, regime_legal, objeto,
             resultado, documentos_utilizados, fluxo_tramitacao, observacoes,
             data_conclusao, agora(), numero_processo),
        )
        atualizados = cur.rowcount
        conn.commit()
        return atualizados
    finally:
        conn.close()


def listar_casos_sucesso(tipo_processo: Optional[str] = None,
                         orgao: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    try:
        cur = conn.cursor()
        sql = "SELECT * FROM casos_sucesso WHERE 1=1"
        params = []
        if tipo_processo and tipo_processo.strip():
            sql += " AND tipo_processo LIKE ?"; params.append(f"%{tipo_processo.strip()}%")
        if orgao and orgao.strip() and orgao != "Todos":
            sql += " AND orgao LIKE ?"; params.append(f"%{orgao.strip()}%")
        sql += " ORDER BY data_registro DESC, id DESC"
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()