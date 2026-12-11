# banco.py
# Banco de dados SQLite central do Sistema de Apoio SEI-RN
# Especializado em SEAD-RN, SESAP-RN, COADI, SPI, GAEB, COPCON e FES

import sqlite3
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dados" / "coadi.db"


# ==============================================================================
# CONEXÃO E AUXILIARES
# ==============================================================================

def conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cnpj_sem_pontuacao(cnpj: str) -> str:
    digitos = re.sub(r"\D", "", cnpj or "")
    return digitos or (cnpj or "").strip()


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

    # Tabelas operacionais legadas e de medições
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

    # Migração defensiva para colunas adicionadas se a tabela já existia
    tabelas_colunas = {
        "processos": [
            "tipo_processo", "texto", "orgao", "regime_legal",
            "ids_documentos", "contratos", "empenhos", "notas_fiscais",
            "valores", "hash_pdf", "categoria_objeto", "objeto_licitacao",
            "modalidade_licitacao", "fase_licitacao",
        ],
        "analises": ["orgao", "regime_legal", "tipo_processo", "tipo_documento_sei", "modelo_minuta_id"],
        "medicoes": ["contrato", "cnpj", "ordem_bancaria", "status_pagamento", "notificar_empenho", "notificar_nf", "processo_origem", "documentos_sei"],
        "pagamentos": ["contrato", "numero_medicao"],
        "casos_sucesso": ["unidade_participante"],
        "processos_sei_indexados": [
            "status_leitura",
            "data_leitura",
            "documentos_identificados",
            "documentos_lidos",
            "erro_leitura",
        ],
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

    # ----------------------------------------------------------------
    # TABELA: FISCAIS DE CONTRATO (nome, matrícula, setor, cargo)
    # ----------------------------------------------------------------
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

    # ----------------------------------------------------------------
    # TABELA: PEDIDOS DE ITENS / MATERIAIS / SERVIÇOS POR PROCESSO
    # ----------------------------------------------------------------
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

    # ----------------------------------------------------------------
    # TABELA: UNIDADES CONTEMPLADAS EM CADA PEDIDO / PROCESSO
    # ----------------------------------------------------------------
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

    # ----------------------------------------------------------------
    # TABELA: HISTÓRICO DE FLUXOS QUE PASSARAM PELA UNIDADE
    # ----------------------------------------------------------------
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

    # Índices essenciais para consultas ágeis
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_processos_numero ON processos(numero)",
        "CREATE INDEX IF NOT EXISTS idx_processos_orgao ON processos(orgao)",
        "CREATE INDEX IF NOT EXISTS idx_processos_tipo ON processos(tipo_processo)",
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
    ]
    for idx_sql in indices:
        cur.execute(idx_sql)

    conn.commit()
    conn.close()


# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================

def get_config(chave: str, default: Any = None) -> Any:
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,))
    row = cur.fetchone()
    conn.close()
    return row["valor"] if row else default


def set_config(chave: str, valor: str):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES (?, ?)",
        (chave, valor),
    )
    conn.commit()
    conn.close()


# ==============================================================================
# PROCESSOS
# ==============================================================================

def listar_processos(filtro_orgao: Optional[str] = None, limite: int = 200) -> List[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    if filtro_orgao and filtro_orgao != "Todos":
        cur.execute(
            "SELECT * FROM processos WHERE orgao LIKE ? ORDER BY id DESC LIMIT ?",
            (f"%{filtro_orgao}%", limite),
        )
    else:
        cur.execute("SELECT * FROM processos ORDER BY id DESC LIMIT ?", (limite,))
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def buscar_processos(termo: str = "", filtro_orgao: Optional[str] = None, limite: int = 100) -> List[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    termo = (termo or "").strip()
    like = f"%{termo}%"

    if termo and filtro_orgao and filtro_orgao != "Todos":
        cur.execute(
            """
            SELECT * FROM processos
            WHERE (numero LIKE ? OR tema LIKE ? OR resumo LIKE ? OR contratos LIKE ? OR empenhos LIKE ?)
              AND orgao LIKE ?
            ORDER BY id DESC LIMIT ?
            """,
            (like, like, like, like, like, f"%{filtro_orgao}%", limite),
        )
    elif termo:
        cur.execute(
            """
            SELECT * FROM processos
            WHERE numero LIKE ? OR tema LIKE ? OR resumo LIKE ? OR contratos LIKE ? OR empenhos LIKE ?
            ORDER BY id DESC LIMIT ?
            """,
            (like, like, like, like, like, limite),
        )
    elif filtro_orgao and filtro_orgao != "Todos":
        cur.execute(
            "SELECT * FROM processos WHERE orgao LIKE ? ORDER BY id DESC LIMIT ?",
            (f"%{filtro_orgao}%", limite),
        )
    else:
        cur.execute("SELECT * FROM processos ORDER BY id DESC LIMIT ?", (limite,))

    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def obter_processo(numero: str) -> Optional[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM processos WHERE numero = ? LIMIT 1", (numero,))
    dado = cur.fetchone()
    conn.close()
    return dict(dado) if dado else None


def obter_processos_sei_indexados_por_numero(numero_processo: str) -> List[Dict[str, Any]]:
    """Localiza IDs internos já conhecidos pelo número SEI."""
    numero_normalizado = str(numero_processo or "").strip()
    if not numero_normalizado:
        return []
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """SELECT * FROM processos_sei_indexados
           WHERE REPLACE(REPLACE(REPLACE(numero_processo, '.', ''), '/', ''), '-', '') = ?
           ORDER BY data_leitura DESC, data_indexacao DESC LIMIT 20""",
        (re.sub(r"[^0-9]", "", numero_normalizado),),
    )
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def salvar_documento_sei_cache(
    id_procedimento: str,
    numero_processo: str,
    id_documento: str,
    nome_documento: str,
    texto: str,
    tipo_documental: str = "",
) -> None:
    """Salva ou atualiza texto de um documento real do SEI para reutilização como modelo."""
    texto_limpo = str(texto or "").strip()
    if not texto_limpo:
        return
    import hashlib
    hash_texto = hashlib.sha256(texto_limpo.encode("utf-8")).hexdigest()
    conn = conectar()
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
            str(tipo_documental or "").strip(), texto_limpo, hash_texto, agora(),
        ),
    )
    conn.commit()
    conn.close()


def obter_documentos_sei_cache(
    numero_processo: str = "",
    termo: str = "",
    limite: int = 200,
) -> List[Dict[str, Any]]:
    """Busca documentos reais já lidos no SEI para usar como referência documental."""
    conn = conectar()
    cur = conn.cursor()
    numero = str(numero_processo or "").strip()
    texto = str(termo or "").strip()
    if numero:
        cur.execute(
            """SELECT * FROM documentos_sei_cache
               WHERE numero_processo = ? ORDER BY data_coleta DESC LIMIT ?""",
            (numero, max(1, limite)),
        )
    elif texto:
        like = f"%{texto}%"
        cur.execute(
            """SELECT * FROM documentos_sei_cache
               WHERE nome_documento LIKE ? OR tipo_documental LIKE ? OR texto LIKE ?
               ORDER BY data_coleta DESC LIMIT ?""",
            (like, like, like, max(1, limite)),
        )
    else:
        cur.execute(
            """SELECT * FROM documentos_sei_cache
               ORDER BY data_coleta DESC LIMIT ?""",
            (max(1, limite),),
        )
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def obter_documentos_sei_cache_por_ids(
    numero_processo: str,
    ids_documentos: List[str],
) -> List[Dict[str, Any]]:
    """Busca IDs documentais exatos, limitados ao processo de referência informado."""
    numero = str(numero_processo or "").strip()
    numero_normalizado = "".join(caractere for caractere in numero if caractere.isdigit())
    ids = list(dict.fromkeys(
        str(id_documento or "").strip()
        for id_documento in ids_documentos
        if str(id_documento or "").strip()
    ))
    if not numero_normalizado or not ids:
        return []

    placeholders = ", ".join("?" for _ in ids)
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        f"""SELECT * FROM documentos_sei_cache
            WHERE REPLACE(REPLACE(REPLACE(REPLACE(numero_processo, '.', ''), '/', ''), '-', ''), ' ', '') = ?
              AND id_documento IN ({placeholders})
            ORDER BY data_coleta DESC""",
        [numero_normalizado, *ids],
    )
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def salvar_indice_processo_sei(
    id_procedimento: str,
    numero_processo: str = "",
    lista_origem: str = "",
) -> None:
    if not id_procedimento.strip():
        raise ValueError("ID de procedimento SEI é obrigatório para indexação.")
    conn = conectar()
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
    conn.close()


def listar_processos_sei_indexados(limite: int = 1000) -> List[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """SELECT * FROM processos_sei_indexados
        ORDER BY data_indexacao DESC, id DESC LIMIT ?""",
        (limite,),
    )
    registros = [dict(row) for row in cur.fetchall()]
    conn.close()
    return registros


def atualizar_leitura_processo_sei(
    id_procedimento: str,
    lista_origem: str,
    status_leitura: str,
    documentos_identificados: int = 0,
    documentos_lidos: int = 0,
    erro_leitura: str = "",
) -> None:
    status_validos = {"INTEGRAL", "PARCIAL", "FALHA"}
    if status_leitura not in status_validos:
        raise ValueError(f"Status de leitura SEI inválido: {status_leitura}")
    if not id_procedimento.strip() or not lista_origem.strip():
        raise ValueError("ID do procedimento e lista de origem são obrigatórios.")

    conn = conectar()
    cursor = conn.execute(
        """UPDATE processos_sei_indexados
        SET status_leitura = ?, data_leitura = ?, documentos_identificados = ?,
            documentos_lidos = ?, erro_leitura = ?
        WHERE id_procedimento = ? AND lista_origem = ?""",
        (
            status_leitura,
            agora(),
            max(0, documentos_identificados),
            max(0, documentos_lidos),
            erro_leitura.strip(),
            id_procedimento.strip(),
            lista_origem.strip(),
        ),
    )
    if cursor.rowcount != 1:
        conn.close()
        raise ValueError(
            f"Processo SEI {id_procedimento} não consta na lista indexada."
        )
    conn.commit()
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
):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO processos (
            numero, texto, resumo, tema, orgao, regime_legal, tipo_processo,
            categoria_objeto, objeto_licitacao, modalidade_licitacao,
            fase_licitacao, urgencia, caminho_pdf, ids_documentos, contratos,
            empenhos, notas_fiscais, valores, data_coleta, origem, analisado
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        ON CONFLICT(numero) DO UPDATE SET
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
            analisado      = 1,
            data_coleta    = excluded.data_coleta
        """,
        (
            numero, texto, resumo, tema, orgao, regime_legal, tipo_processo,
            categoria_objeto, objeto_licitacao, modalidade_licitacao,
            fase_licitacao, urgencia, caminho_pdf, ids_documentos, contratos,
            empenhos, notas_fiscais, valores, agora(), origem,
        ),
    )
    conn.commit()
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
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO analises (
            numero_processo, resumo, proximos_passos, erros_encontrados,
            resolvivel_no_setor, fora_do_setor, destino_sugerido, tipo_documento_sei,
            assinatura_necessaria, minuta_gerada, modelo_minuta_id, modelo_ia,
            orgao, regime_legal, tipo_processo, data_analise
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            numero_processo, resumo, proximos_passos, erros_encontrados,
            resolvivel_no_setor, fora_do_setor, destino_sugerido, tipo_documento_sei,
            assinatura_necessaria, minuta_gerada, modelo_minuta_id, modelo_ia,
            orgao, regime_legal, tipo_processo, agora(),
        ),
    )
    conn.commit()
    conn.close()


def ultima_analise(numero_processo: str) -> Optional[Dict[str, Any]]:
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
    return dict(dado) if dado else None


def obter_detalhe_processo(numero: str) -> Dict[str, Any]:
    proc = obter_processo(numero)
    analise = ultima_analise(numero)
    tramitacoes = listar_tramitacoes(numero)
    return {
        "processo": proc,
        "analise": analise,
        "tramitacoes": tramitacoes,
    }


def ja_analisado(numero_processo: str) -> bool:
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT analisado FROM processos WHERE numero = ? LIMIT 1", (numero_processo,))
    row = cur.fetchone()
    conn.close()
    return bool(row["analisado"]) if row else False


# ==============================================================================
# TRAMITAÇÕES
# ==============================================================================

def listar_tramitacoes(numero_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    if numero_processo:
        cur.execute(
            "SELECT * FROM tramitacoes WHERE numero_processo = ? ORDER BY id DESC",
            (numero_processo,),
        )
    else:
        cur.execute("SELECT * FROM tramitacoes ORDER BY id DESC LIMIT 100")
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def salvar_tramitacao(numero_processo: str, unidade: str, tipo: str = "", data: Optional[str] = None, concluida: int = 0):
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


def salvar_modelo(nome: str, tipo: str, caminho_arquivo: str = "", conteudo: str = ""):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT OR REPLACE INTO modelos_customizados (nome, tipo, conteudo, data_criacao)
        VALUES (?, ?, ?, ?)
        """,
        (nome, tipo, conteudo, agora()),
    )
    conn.commit()
    conn.close()


def listar_modelos() -> List[Dict[str, Any]]:
    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM modelos_customizados ORDER BY id DESC")
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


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
    cur = conn.cursor()

    # O mesmo processo pode conter medições numeradas igualmente em contratos distintos.
    cur.execute(
        """
        SELECT id FROM medicoes
        WHERE numero_processo = ? AND numero_medicao = ?
          AND COALESCE(contrato, '') = ?
        LIMIT 1
        """,
        (numero_processo, numero_medicao, contrato.strip()),
    )
    row = cur.fetchone()

    pago_int = 1 if status_pagamento.upper() in ("PAGO", "PAGA") else 0

    if row:
        cur.execute(
            """
            UPDATE medicoes SET
                contrato = COALESCE(NULLIF(?, ''), contrato),
                data_medicao = COALESCE(NULLIF(?, ''), data_medicao),
                valor_medicao = COALESCE(NULLIF(?, ''), valor_medicao),
                empresa = COALESCE(NULLIF(?, ''), empresa),
                cnpj = COALESCE(NULLIF(?, ''), cnpj),
                nota_fiscal = COALESCE(NULLIF(?, ''), nota_fiscal),
                empenho = COALESCE(NULLIF(?, ''), empenho),
                ordem_bancaria = COALESCE(NULLIF(?, ''), ordem_bancaria),
                status_pagamento = ?,
                pagamento = ?,
                notificar_empenho = COALESCE(NULLIF(?, ''), notificar_empenho),
                notificar_nf = COALESCE(NULLIF(?, ''), notificar_nf),
                processo_origem = COALESCE(NULLIF(?, ''), processo_origem),
                documentos_sei = COALESCE(NULLIF(?, ''), documentos_sei)
            WHERE id = ?
            """,
            (
                contrato, data_medicao, valor_medicao, empresa, cnpj,
                nota_fiscal, empenho, ordem_bancaria, status_pagamento, pago_int,
                notificar_empenho, notificar_nf, processo_origem or numero_processo,
                documentos_sei,
                row["id"],
            ),
        )
    else:
        cur.execute(
            """
            INSERT INTO medicoes (
                numero_processo, contrato, numero_medicao, data_medicao, valor_medicao,
                empresa, cnpj, nota_fiscal, empenho, ordem_bancaria, status_pagamento,
                pagamento, notificar_empenho, notificar_nf, processo_origem,
                documentos_sei
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                numero_processo, contrato, numero_medicao, data_medicao,
                valor_medicao, empresa, cnpj, nota_fiscal, empenho, ordem_bancaria,
                status_pagamento, pago_int, notificar_empenho, notificar_nf,
                processo_origem or numero_processo,
                documentos_sei,
            ),
        )

    conn.commit()
    conn.close()


def listar_medicoes_e_pagamentos(filtro_contrato: Optional[str] = None, filtro_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = conectar()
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
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def listar_contratos(
    numero_processo: Optional[str] = None,
    contrato: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Lista dados contratuais sem misturar processo e número de contrato."""
    conn = conectar()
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
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def listar_contatos(
    numero_processo: Optional[str] = None,
    cnpj: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Lista contatos pelo CNPJ da empresa, ou pelo processo quando não há CNPJ."""
    conn = conectar()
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
        conn.close()
        return []
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def listar_pagamentos(
    numero_processo: str,
    contrato: Optional[str] = None,
    numero_medicao: Optional[str] = None,
    empenho: Optional[str] = None,
    nota_fiscal: Optional[str] = None,
    ordem_bancaria: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Lista eventos de pagamento do processo, filtrando também por empenho/NF conhecidos."""
    if not numero_processo or not numero_processo.strip():
        return []
    conn = conectar()
    cur = conn.cursor()
    sql = "SELECT * FROM pagamentos WHERE numero_processo = ?"
    params = [numero_processo.strip()]
    if contrato and contrato.strip():
        sql += " AND contrato = ?"
        params.append(contrato.strip())
    if numero_medicao and str(numero_medicao).strip():
        sql += " AND numero_medicao = ?"
        params.append(str(numero_medicao).strip())
    if empenho and empenho.strip():
        sql += " AND empenho = ?"
        params.append(empenho.strip())
    if nota_fiscal and nota_fiscal.strip():
        sql += " AND nota_fiscal = ?"
        params.append(nota_fiscal.strip())
    if ordem_bancaria and ordem_bancaria.strip():
        sql += " AND ordem_bancaria = ?"
        params.append(ordem_bancaria.strip())
    sql += """ ORDER BY
        CASE
            WHEN substr(data_pagamento, 5, 1) = '-'
                THEN substr(data_pagamento, 1, 10)
            WHEN substr(data_pagamento, 3, 1) = '/'
                THEN substr(data_pagamento, 7, 4) || '-' ||
                     substr(data_pagamento, 4, 2) || '-' ||
                     substr(data_pagamento, 1, 2)
            ELSE ''
        END DESC,
        id DESC"""
    cur.execute(sql, params)
    dados = [dict(row) for row in cur.fetchall()]
    conn.close()
    return dados


def salvar_contrato(
    numero_processo: str,
    contrato: str,
    empresa: str = "",
    cnpj: str = "",
    fiscal: str = "",
    vigencia: str = "",
    situacao: str = "",
    valor: str = "",
) -> int:
    """Cria ou atualiza os dados de um contrato identificado no processo."""
    if not numero_processo.strip() or not contrato.strip():
        raise ValueError("Processo SEI e número do contrato são obrigatórios.")
    conn = conectar()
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
    conn.close()
    return contract_id


def salvar_contato(
    numero_processo: str,
    nome: str,
    email: str = "",
    telefone: str = "",
    cnpj: str = "",
) -> int:
    """Cria ou atualiza um contato de empresa vinculado ao processo e CNPJ."""
    if not numero_processo.strip() or not nome.strip():
        raise ValueError("Processo SEI e nome do contato são obrigatórios.")
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """SELECT id FROM contatos
        WHERE numero_processo = ?
          AND REPLACE(REPLACE(REPLACE(TRIM(COALESCE(cnpj, '')), '.', ''), '/', ''), '-', '') = ?
          AND email = ? AND telefone = ?
        LIMIT 1""",
        (
            numero_processo.strip(),
            _cnpj_sem_pontuacao(cnpj),
            email.strip(),
            telefone.strip(),
        ),
    )
    existente = cur.fetchone()
    if existente:
        cur.execute(
            "UPDATE contatos SET nome = ? WHERE id = ?",
            (nome.strip(), existente["id"]),
        )
        contact_id = existente["id"]
    else:
        cur.execute(
            """INSERT INTO contatos (numero_processo, nome, email, telefone, cnpj)
            VALUES (?, ?, ?, ?, ?)""",
            (
                numero_processo.strip(),
                nome.strip(),
                email.strip(),
                telefone.strip(),
                cnpj.strip(),
            ),
        )
        contact_id = cur.lastrowid
    conn.commit()
    conn.close()
    return contact_id


def salvar_pagamento(
    numero_processo: str,
    contrato: str,
    numero_medicao: str,
    empenho: str = "",
    nota_fiscal: str = "",
    ordem_bancaria: str = "",
    valor: str = "",
    data_pagamento: str = "",
    status: str = "",
) -> int:
    """Registra um evento de pagamento sem sobrescrever outras parcelas do processo."""
    if not numero_processo.strip() or not contrato.strip() or not str(numero_medicao).strip():
        raise ValueError("Processo SEI, contrato e número da medição são obrigatórios.")
    if not any((empenho.strip(), nota_fiscal.strip(), ordem_bancaria.strip(), data_pagamento.strip())):
        raise ValueError("Informe empenho, nota fiscal, ordem bancária ou data do pagamento.")
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """SELECT id FROM pagamentos
        WHERE numero_processo = ? AND contrato = ? AND numero_medicao = ?
          AND empenho = ? AND nota_fiscal = ? AND ordem_bancaria = ?
          AND data_pagamento = ?
        LIMIT 1""",
        (
            numero_processo.strip(),
            contrato.strip(),
            str(numero_medicao).strip(),
            empenho.strip(),
            nota_fiscal.strip(),
            ordem_bancaria.strip(),
            data_pagamento.strip(),
        ),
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
            (
                numero_processo.strip(),
                contrato.strip(),
                str(numero_medicao).strip(),
                empenho.strip(),
                nota_fiscal.strip(),
                ordem_bancaria.strip(),
                valor.strip(),
                data_pagamento.strip(),
                status.strip(),
            ),
        )
        payment_id = cur.lastrowid
    conn.commit()
    conn.close()
    return payment_id


def atualizar_status_notificacao_medicao(medicao_id: int, tipo: str, novo_status: str):
    conn = conectar()
    cur = conn.cursor()
    col = "notificar_empenho" if "empenho" in tipo.lower() else "notificar_nf"
    cur.execute(f"UPDATE medicoes SET {col} = ? WHERE id = ?", (novo_status, medicao_id))
    conn.commit()
    conn.close()


def verificar_duplicidade_itens(item_termo: str, processo_atual: str) -> List[Dict[str, Any]]:
    """
    Verifica no banco se o mesmo item, serviço, nota fiscal ou objeto já foi
    solicitado ou pago em outros processos, prevenindo pagamentos ou cobranças duplicadas.
    """
    if not item_termo or len(item_termo.strip()) < 3:
        return []

    conn = conectar()
    cur = conn.cursor()
    like = f"%{item_termo.strip()}%"

    cur.execute(
        """
        SELECT numero, tema, resumo, tipo_processo, contratos, empenhos, notas_fiscais
        FROM processos
        WHERE (texto LIKE ? OR tema LIKE ? OR resumo LIKE ? OR notas_fiscais LIKE ?)
          AND numero != ?
        LIMIT 10
        """,
        (like, like, like, like, processo_atual),
    )
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados



# ==============================================================================
# FISCAIS DE CONTRATO
# ==============================================================================

def salvar_fiscal(
    numero_processo: str,
    contrato: str,
    nome: str,
    matricula: str = "",
    setor: str = "",
    cargo: str = "",
    tipo_fiscal: str = "TITULAR",
    portaria: str = "",
    data_designacao: str = "",
):
    """Salva ou atualiza fiscal de contrato (evita duplicata por matrícula + contrato)."""
    conn = conectar()
    cur = conn.cursor()

    # Verifica se já existe fiscal com mesma matrícula para o mesmo contrato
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
                (nome, setor, cargo, tipo_fiscal, portaria, data_designacao, numero_processo, existente["id"]),
            )
            conn.commit()
            conn.close()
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
    conn.close()
    return new_id


def listar_fiscais(contrato: Optional[str] = None, numero_processo: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista fiscais filtrados por contrato ou processo."""
    conn = conectar()
    cur = conn.cursor()

    sql = "SELECT * FROM fiscais_contrato WHERE ativo = 1"
    params = []

    if contrato and contrato.strip():
        sql += " AND contrato = ?"
        params.append(contrato.strip())
    if numero_processo and numero_processo.strip():
        sql += " AND numero_processo = ?"
        params.append(numero_processo.strip())

    sql += " ORDER BY tipo_fiscal ASC, nome ASC"
    cur.execute(sql, params)
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def remover_fiscal(fiscal_id: int):
    """Desativa fiscal (soft delete)."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute("UPDATE fiscais_contrato SET ativo = 0 WHERE id = ?", (fiscal_id,))
    conn.commit()
    conn.close()


# ==============================================================================
# PEDIDOS DE ITENS / MATERIAIS / SERVIÇOS E UNIDADES CONTEMPLADAS
# ==============================================================================

def salvar_pedido_item(
    numero_processo: str,
    descricao_item: str,
    tipo_item: str = "MATERIAL",
    contrato: str = "",
    quantidade: str = "",
    valor_unitario: str = "",
    valor_total: str = "",
    catmat_catser: str = "",
    orgao: str = "SEAD-RN",
    status: str = "SOLICITADO",
) -> int:
    """Registra um item/material/serviço solicitado em um processo."""
    conn = conectar()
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
    conn.close()
    return new_id


def salvar_unidade_contemplada(
    pedido_item_id: int,
    numero_processo: str,
    unidade_contemplada: str,
    quantidade_unidade: str = "",
):
    """Registra uma unidade contemplada em um pedido de item."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO pedidos_unidades (
            pedido_item_id, numero_processo, unidade_contemplada,
            quantidade_unidade, incluida, data_registro
        ) VALUES (?, ?, ?, ?, 1, ?)""",
        (pedido_item_id, numero_processo, unidade_contemplada.upper().strip(),
         quantidade_unidade, agora()),
    )
    conn.commit()
    conn.close()


def buscar_duplicidade_itens_avancada(
    descricao_item: str,
    processo_atual: str = "",
    tipo_item: str = "",
) -> List[Dict[str, Any]]:
    """
    Verifica rigorosamente se o mesmo item/material/serviço/equipamento/mão de obra
    já foi solicitado em OUTROS processos, retornando todos os processos e unidades
    contempladas em cada um.
    """
    if not descricao_item or len(descricao_item.strip()) < 3:
        return []

    conn = conectar()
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
        sql += " AND pi.tipo_item = ?"
        params.append(tipo_item.strip().upper())

    if processo_atual and processo_atual.strip():
        sql += " AND pi.numero_processo != ?"
        params.append(processo_atual.strip())

    sql += " ORDER BY pi.data_registro DESC LIMIT 50"

    cur.execute(sql, params)
    itens = [dict(r) for r in cur.fetchall()]

    # Para cada item encontrado, buscar unidades contempladas
    for item in itens:
        cur.execute(
            "SELECT * FROM pedidos_unidades WHERE pedido_item_id = ? ORDER BY unidade_contemplada ASC",
            (item["id"],),
        )
        item["unidades_contempladas"] = [dict(r) for r in cur.fetchall()]

    conn.close()
    return itens


def listar_unidades_por_item(descricao_item: str) -> List[Dict[str, Any]]:
    """
    Lista TODAS as unidades contempladas para um determinado item,
    em todos os processos que o solicitaram.
    """
    if not descricao_item or len(descricao_item.strip()) < 3:
        return []

    conn = conectar()
    cur = conn.cursor()
    like = f"%{descricao_item.strip()}%"

    cur.execute(
        """
        SELECT pu.unidade_contemplada, pu.quantidade_unidade, pu.numero_processo,
               pi.descricao_item, pi.tipo_item, pi.contrato, pi.orgao
        FROM pedidos_unidades pu
        JOIN pedidos_itens pi ON pu.pedido_item_id = pi.id
        WHERE pi.descricao_item LIKE ?
        ORDER BY pu.unidade_contemplada ASC
        """,
        (like,),
    )
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados


def verificar_unidade_faltante(
    descricao_item: str,
    unidade_solicitante: str,
) -> Dict[str, Any]:
    """
    Verifica se a unidade solicitante JÁ está contemplada em algum pedido
    existente do mesmo item. Retorna:
      - 'contemplada': True/False
      - 'processos_que_incluem': lista de processos que já incluem essa unidade
      - 'processos_sem_unidade': processos que pediram o item mas NÃO incluem essa unidade
      - 'sugestao': texto com orientação
    """
    if not descricao_item or not unidade_solicitante:
        return {"contemplada": False, "processos_que_incluem": [], "processos_sem_unidade": [], "sugestao": ""}

    conn = conectar()
    cur = conn.cursor()
    like_item = f"%{descricao_item.strip()}%"
    like_unidade = f"%{unidade_solicitante.strip()}%"

    # Buscar todos os processos que solicitaram esse item
    cur.execute(
        "SELECT id, numero_processo, contrato, descricao_item FROM pedidos_itens WHERE descricao_item LIKE ?",
        (like_item,),
    )
    todos_pedidos = [dict(r) for r in cur.fetchall()]

    processos_incluem = []
    processos_sem = []

    for pedido in todos_pedidos:
        cur.execute(
            "SELECT id FROM pedidos_unidades WHERE pedido_item_id = ? AND unidade_contemplada LIKE ?",
            (pedido["id"], like_unidade),
        )
        if cur.fetchone():
            processos_incluem.append(pedido["numero_processo"])
        else:
            processos_sem.append(pedido["numero_processo"])

    conn.close()

    contemplada = len(processos_incluem) > 0

    if contemplada:
        sugestao = (
            f"✅ A unidade '{unidade_solicitante}' JÁ está contemplada no(s) processo(s): "
            f"{', '.join(processos_incluem)}. Não é necessário novo pedido para este item."
        )
    elif processos_sem:
        sugestao = (
            f"⚠️ A unidade '{unidade_solicitante}' NÃO está incluída nos processos existentes "
            f"({', '.join(processos_sem)}) que já solicitaram '{descricao_item}'. "
            f"RECOMENDAÇÃO: Incluir essa unidade no processo mais recente ou criar novo pedido complementar. "
            f"Se a unidade ainda não fez o pedido, é necessário formalizar DFD específico."
        )
    else:
        sugestao = (
            f"🆕 Nenhum processo anterior solicitou '{descricao_item}'. "
            f"É necessário abrir processo próprio com DFD, ETP e TR conforme Lei 14.133/2021."
        )

    return {
        "contemplada": contemplada,
        "processos_que_incluem": processos_incluem,
        "processos_sem_unidade": processos_sem,
        "sugestao": sugestao,
    }


def buscar_duplicidade_no_texto(item_termo: str, processo_atual: str) -> List[Dict[str, Any]]:
    """
    Busca avançada de duplicidade combinando tabela de pedidos_itens
    E textos de processos (campo texto na tabela processos).
    """
    resultados = []

    # 1. Busca na tabela pedidos_itens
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

    # 2. Busca na tabela processos (texto livre)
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
# HISTÓRICO DE FLUXOS REAIS DA UNIDADE
# ==============================================================================

def salvar_caso_sucesso(
    numero_processo: str,
    tipo_processo: str = "",
    orgao: str = "",
    regime_legal: str = "",
    objeto: str = "",
    empresa: str = "",
    contrato: str = "",
    valor: str = "",
    resultado: str = "CONCLUIDO_COM_EXITO",
    documentos_utilizados: str = "",
    fluxo_tramitacao: str = "",
    observacoes: str = "",
    data_conclusao: str = "",
    unidade_participante: str = "",
):
    """Registra um caso real como referência para análises futuras."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO casos_sucesso (
            numero_processo, tipo_processo, orgao, regime_legal, objeto, empresa,
            contrato, valor, resultado, documentos_utilizados, fluxo_tramitacao,
            observacoes, data_conclusao, data_registro, unidade_participante
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (numero_processo, tipo_processo, orgao, regime_legal, objeto, empresa,
         contrato, valor, resultado, documentos_utilizados, fluxo_tramitacao,
         observacoes, data_conclusao, agora(), unidade_participante),
    )
    conn.commit()
    conn.close()


def atualizar_caso_sucesso(
    numero_processo: str,
    tipo_processo: str = "",
    orgao: str = "",
    unidade_participante: str = "",
    regime_legal: str = "",
    objeto: str = "",
    resultado: str = "CONCLUIDO_COM_EXITO",
    documentos_utilizados: str = "",
    fluxo_tramitacao: str = "",
    observacoes: str = "",
    data_conclusao: str = "",
) -> int:
    """Atualiza a situação e o fluxo de um caso já cadastrado, sem duplicá-lo."""
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """UPDATE casos_sucesso SET
            tipo_processo = ?, orgao = ?, unidade_participante = ?, regime_legal = ?,
            objeto = ?, resultado = ?, documentos_utilizados = ?,
            fluxo_tramitacao = ?, observacoes = ?, data_conclusao = ?,
            data_registro = ?
        WHERE numero_processo = ?""",
        (
            tipo_processo,
            orgao,
            unidade_participante,
            regime_legal,
            objeto,
            resultado,
            documentos_utilizados,
            fluxo_tramitacao,
            observacoes,
            data_conclusao,
            agora(),
            numero_processo,
        ),
    )
    atualizados = cur.rowcount
    conn.commit()
    conn.close()
    return atualizados


def listar_casos_sucesso(tipo_processo: Optional[str] = None, orgao: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista casos de referência filtrados opcionalmente por tipo e órgão."""
    conn = conectar()
    cur = conn.cursor()

    sql = "SELECT * FROM casos_sucesso WHERE 1=1"
    params = []

    if tipo_processo and tipo_processo.strip():
        sql += " AND tipo_processo LIKE ?"
        params.append(f"%{tipo_processo.strip()}%")
    if orgao and orgao.strip() and orgao != "Todos":
        sql += " AND orgao LIKE ?"
        params.append(f"%{orgao.strip()}%")

    sql += " ORDER BY data_registro DESC, id DESC"
    cur.execute(sql, params)
    dados = [dict(r) for r in cur.fetchall()]
    conn.close()
    return dados
