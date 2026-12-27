# robo_sei.py — Gerenciador e Robô Selenium do SEI-RN
# Especializado em SEAD-RN e SESAP-RN (Leitura em Tela Direta + Varredura)
# Integrado a: ia_local (IA obrigatória), banco (cache incremental),
# analisador_sei (analisar_somente_se_novo), obras (exemplos Transferegov/SEI).
# Leitura e busca em segundo plano sem interferir na interface do app.
# Toda função pública retorna dict; nunca lança exceção para o chamador.

import re
import time
import uuid
import logging
import os
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from urllib.parse import parse_qs, urljoin, urlparse
from pathlib import Path
from threading import RLock
from typing import Dict, Any, Optional, List, Callable, Tuple
import unicodedata

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchWindowException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.service import Service

from contratos import avaliar_vigencia

try:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
except ImportError:
    from PyPDF2 import PdfReader
    from PyPDF2.errors import PdfReadError

from banco import (
    atualizar_leitura_processo_sei,
    inicializar,
    ja_analisado,
    obter_documentos_sei_cache,
    obter_processo,
    salvar_indice_processo_sei,
    salvar_documento_sei_cache,
    documento_ja_lido,
    processo_precisa_reler,
    processos_ja_lidos_integrais,
    obter_hash_documento,
)

# CORREÇÃO: import defensivo — se analisar_somente_se_novo/resumo_local não existirem,
# usa fallback para analisar/extrair_dados_locais.
from analisador_sei import analisar, extrair_dados_locais

try:
    from analisador_sei import analisar_somente_se_novo, resumo_local
except ImportError:
    def analisar_somente_se_novo(**kwargs):
        """Fallback: executa análise normal."""
        return analisar(**kwargs)

    def resumo_local(texto: str, numero: str = "") -> Dict[str, Any]:
        """Fallback: retorna resumo básico."""
        return {"resumo": f"Processo {numero} analisado localmente.", "numero": numero}

from utils import extrair_numero_processo, normalizar_processo
from processos_relacionados import localizar_relacionados

# IA obrigatória
from ia_local import (
    perguntar_ia,
    enriquecer_analise_com_ia,
    analisar_com_ia,
    gerar_minuta_com_ia,
    SYSTEM_ANALISTA_SEI,
)

LOGGER = logging.getLogger(__name__)

# ------------------------------------------------------------------
# CONFIGURAÇÕES
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_PDF.mkdir(parents=True, exist_ok=True)

URL_SEI = "https://sei.rn.gov.br/sei/"
URL_SEI_CONTROLE_PROCESSOS = (
    f"{URL_SEI}controlador.php?acao=procedimento_controlar"
    "&infra_sistema=100000100&infra_unidade_atual=110001319"
)

# CORREÇÃO: perfil do Chrome EXCLUSIVO do robô (nunca compartilhado com o Chrome do usuário)
PASTA_PERFIL_SEI = BASE_DIR / "dados" / "perfil_chrome_sei_robo"
ARQUIVO_PORTA_DEBUGGER_SEI = BASE_DIR / "dados" / "sei_chrome_debugger_port.txt"
ARQUIVO_ULTIMA_PAGINA_SEI = BASE_DIR / "dados" / "ultima_pagina_sei.txt"

# CORREÇÃO: porta de depuração remota fixa (permite reconexão e leitura estável)
PORTA_DEBUGGER_SEI = 9222

LIMITE_TEXTO_IA = 6000
LIMITE_EXEMPLOS = 3
TIMEOUT_NAVEGACAO = 15
TIMEOUT_LEITURA_DOC = 30


def _definir_pasta_referencias_pdf() -> Path:
    configurada = os.getenv("SEI_EXEMPLOS_PDF_DIR")
    if configurada and configurada.strip():
        return Path(configurada).expanduser()
    if os.name == "nt":
        return Path(r"N:\LAUREE\Todo_processo_SEI_Policlinica_canguaretama")
    return BASE_DIR / "referencias_sei"


PASTA_REFERENCIAS_PDF = _definir_pasta_referencias_pdf()


def _assinatura_referencias_pdf() -> tuple:
    if not PASTA_REFERENCIAS_PDF.is_dir():
        return ()
    por_processo = {}
    for caminho in PASTA_REFERENCIAS_PDF.glob("*.pdf"):
        identificador = re.search(
            r"SEI_(\d{8}\.\d{6})_(\d{4})_(\d{2})",
            caminho.name,
            re.IGNORECASE,
        )
        if not identificador:
            continue
        try:
            estat = caminho.stat()
        except OSError as erro:
            LOGGER.warning("Não foi possível consultar o PDF de referência %s: %s", caminho, erro)
            continue
        numero = (
            f"{identificador.group(1)}/"
            f"{identificador.group(2)}-{identificador.group(3)}"
        )
        duplicata = bool(re.search(r"\s\(\d+\)\.pdf$", caminho.name, re.IGNORECASE))
        candidato = (str(caminho), numero, estat.st_mtime_ns, estat.st_size, duplicata)
        anterior = por_processo.get(numero)
        if anterior is None or (duplicata, -estat.st_mtime_ns) < (anterior[4], -anterior[2]):
            por_processo[numero] = candidato
    return tuple(
        (caminho, numero, alterado, tamanho)
        for caminho, numero, alterado, tamanho, _ in sorted(por_processo.values(), key=lambda item: item[1])
    )


@lru_cache(maxsize=2)
def _carregar_referencias_pdf_cacheadas(assinatura: tuple) -> tuple:
    referencias = []
    for caminho, numero, alterado, _tamanho in assinatura:
        try:
            leitor = PdfReader(caminho, strict=False)
            quantidade_paginas = len(leitor.pages)
            indices = sorted(
                set(
                    list(range(min(6, quantidade_paginas)))
                    + list(range(max(6, quantidade_paginas - 10), quantidade_paginas))
                )
            )
            paginas = []
            for indice in indices:
                texto = leitor.pages[indice].extract_text() or ""
                if texto.strip():
                    paginas.append({"pagina": indice + 1, "texto": texto[:5000]})
        except (OSError, PdfReadError, ValueError) as erro:
            LOGGER.warning("Não foi possível ler o PDF de referência %s: %s", caminho, erro)
            continue
        if not paginas:
            LOGGER.warning("O PDF de referência %s não possui texto extraível.", caminho)
            continue
        texto_indice = "\n\n".join(pagina["texto"] for pagina in paginas)
        metadados = extrair_dados_locais(texto_indice, numero)
        referencias.append({
            "numero_processo": numero,
            "nome_documento": "Processo completo - referência Policlínica de Canguaretama",
            "tipo_documental": "PROCESSO COMPLETO",
            "data_coleta": time.strftime("%Y-%m-%d", time.localtime(alterado / 1e9)),
            "texto": texto_indice,
            "_caminho_pdf_referencia": caminho,
            "_paginas_pdf_referencia": tuple(paginas),
            "_metadados_pdf_referencia": metadados,
        })
    return tuple(referencias)


def _obter_referencias_pdf() -> List[Dict[str, Any]]:
    assinatura = _assinatura_referencias_pdf()
    if not assinatura:
        return []
    return list(_carregar_referencias_pdf_cacheadas(assinatura))


def _url_sei_valida(url: str) -> bool:
    pagina = urlparse(str(url or ""))
    origem = urlparse(URL_SEI)
    return (
        pagina.scheme == origem.scheme
        and pagina.netloc.casefold() == origem.netloc.casefold()
        and not pagina.username
        and not pagina.password
    )


def _ultima_pagina_sei() -> str:
    if not ARQUIVO_ULTIMA_PAGINA_SEI.exists():
        return URL_SEI_CONTROLE_PROCESSOS
    url = ARQUIVO_ULTIMA_PAGINA_SEI.read_text(encoding="utf-8").strip()
    if not _url_sei_valida(url):
        raise ValueError("A última página salva não pertence ao portal oficial do SEI-RN.")
    return url


def _salvar_ultima_pagina_sei(url: str) -> None:
    if not _url_sei_valida(url):
        return
    if (
        ARQUIVO_ULTIMA_PAGINA_SEI.exists()
        and ARQUIVO_ULTIMA_PAGINA_SEI.read_text(encoding="utf-8").strip() == url
    ):
        return
    ARQUIVO_ULTIMA_PAGINA_SEI.parent.mkdir(parents=True, exist_ok=True)
    temporario = ARQUIVO_ULTIMA_PAGINA_SEI.with_suffix(".tmp")
    temporario.write_text(url, encoding="utf-8")
    temporario.replace(ARQUIVO_ULTIMA_PAGINA_SEI)


def _endereco_debugger_chrome() -> str:
    """
    Verifica se já existe um Chrome do robô rodando com a porta de depuração.
    CORREÇÃO: usa porta fixa (PORTA_DEBUGGER_SEI) — mais estável que ler
    DevToolsActivePort de perfil que pode estar travado.
    """
    try:
        with socket.create_connection(("127.0.0.1", PORTA_DEBUGGER_SEI), timeout=0.25):
            return f"127.0.0.1:{PORTA_DEBUGGER_SEI}"
    except OSError:
        return ""


def _salvar_porta_debugger_chrome(driver: webdriver.Chrome) -> None:
    """Salva a porta de depuração usada (para referência)."""
    ARQUIVO_PORTA_DEBUGGER_SEI.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_PORTA_DEBUGGER_SEI.write_text(str(PORTA_DEBUGGER_SEI), encoding="utf-8")


def _id_procedimento_url(url: str) -> str:
    match = re.search(r"[?&]id_procedimento=(\d+)", url or "")
    return match.group(1) if match else ""


def _normalizar_rotulo_sei(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii").casefold().strip()


def _limitar_texto(texto: Any, max_chars: int = LIMITE_TEXTO_IA) -> str:
    s = str(texto or "")
    return s if len(s) <= max_chars else s[:max_chars] + "\n[...truncado...]"


# ==============================================================================
# SELEÇÃO DE DOCUMENTOS-MODELO (SEI + Transferegov + PDFs)
# ==============================================================================

def _selecionar_documentos_modelo(
    documentos_atuais: List[Dict[str, Any]],
    processos_atuais: List[str],
    limite: int = LIMITE_EXEMPLOS,
    contexto_atual: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    palavras_ignoradas = {
        "para", "com", "dos", "das", "uma", "por", "seus", "suas",
        "sobre", "este", "esta", "processo", "documento", "documentos",
        "sei", "informacao", "unidade", "administrativo",
    }

    def termos(texto: Any) -> set:
        normalizado = unicodedata.normalize("NFKD", str(texto or "").casefold())
        normalizado = "".join(c for c in normalizado if not unicodedata.combining(c))
        return {t for t in re.findall(r"[^\W_]{4,}", normalizado) if t not in palavras_ignoradas}

    def valor_metadado(dados: Dict[str, Any], campo: str) -> str:
        valor = dados.get(campo)
        if isinstance(valor, dict):
            valor = valor.get("regime")
        resultado = re.sub(r"\s+", " ", str(valor or "").strip()).casefold()
        if resultado in {"", "geral", "não identificado", "nao identificado",
                         "não identificada", "nao identificada"}:
            return ""
        return resultado

    campos_semelhanca = (
        "tipo_processo", "categoria_objeto", "objeto_licitacao",
        "modalidade_licitacao", "fase_licitacao", "regime_legal",
    )
    metadados_atuais = {campo: valor_metadado(contexto_atual or {}, campo) for campo in campos_semelhanca}
    termos_titulos_atuais = set()
    termos_conteudo_atual = set()
    for documento in documentos_atuais:
        termos_titulos_atuais.update(termos(documento.get("nome") or documento.get("nome_documento")))
        termos_conteudo_atual.update(termos(str(documento.get("texto") or "")[:2500]))
    termos_atuais = termos_titulos_atuais | termos_conteudo_atual | termos(" ".join(metadados_atuais.values()))
    if not termos_atuais or limite < 1:
        return []

    processos_excluidos = {re.sub(r"\D", "", p) for p in processos_atuais if re.sub(r"\D", "", p)}
    candidatos = []
    metadados_por_processo = {}
    try:
        registros_referencia = [*obter_documentos_sei_cache(limite=500), *_obter_referencias_pdf()]
    except Exception:
        registros_referencia = _obter_referencias_pdf()
    for registro in registros_referencia:
        processo = str(registro.get("numero_processo") or "").strip()
        processo_normalizado = re.sub(r"\D", "", processo)
        if not processo_normalizado or processo_normalizado in processos_excluidos:
            continue
        nome = str(registro.get("nome_documento") or "").strip()
        texto = str(registro.get("texto") or "").strip()
        if not texto:
            continue
        if processo_normalizado not in metadados_por_processo:
            metadados_por_processo[processo_normalizado] = dict(registro.get("_metadados_pdf_referencia") or {})
            try:
                # CORREÇÃO: normaliza o número do processo antes de consultar o banco
                processo_norm_bd = normalizar_processo(processo) if processo else ""
                metadados_por_processo[processo_normalizado].update(
                    obter_processo(processo_norm_bd) or {}
                )
            except Exception:
                pass
        processo_referencia = metadados_por_processo[processo_normalizado]
        metadados_referencia = {campo: valor_metadado(processo_referencia, campo) for campo in campos_semelhanca}
        iguais = {campo for campo in campos_semelhanca
                  if metadados_atuais[campo] and metadados_atuais[campo] == metadados_referencia[campo]}
        if (metadados_atuais["regime_legal"] and metadados_referencia["regime_legal"]
                and metadados_atuais["regime_legal"] != metadados_referencia["regime_legal"]):
            continue
        termos_texto_referencia = termos(texto)
        titulo_compartilhado = termos_titulos_atuais.intersection(
            termos(nome) | termos(str(registro.get("tipo_documental") or ""))
        )
        conteudo_compartilhado = termos_conteudo_atual.intersection(termos_texto_referencia)
        correspondencia_semantica = bool(
            iguais.intersection({"tipo_processo", "categoria_objeto", "objeto_licitacao", "regime_legal"})
            or len(conteudo_compartilhado) >= 3
        )
        if any(metadados_atuais.values()) and not correspondencia_semantica:
            continue
        if not any(metadados_atuais.values()) and not titulo_compartilhado:
            continue

        paginas_pdf = registro.get("_paginas_pdf_referencia") or ()
        if paginas_pdf:
            paginas_ranqueadas = sorted(
                ((len(termos_atuais.intersection(termos(p["texto"]))), p["pagina"], p["texto"])
                 for p in paginas_pdf if p.get("texto")),
                key=lambda p: (p[0], p[1]),
                reverse=True,
            )
            partes_trecho, caracteres_trecho = [], 0
            for _pontuacao, pagina_numero, texto_pagina in paginas_ranqueadas:
                restante = 2500 - caracteres_trecho
                if restante <= 0:
                    break
                parte = f"[Página {pagina_numero}]\n{texto_pagina[:restante]}"
                partes_trecho.append(parte)
                caracteres_trecho += len(parte)
            trecho_modelo = "\n\n".join(partes_trecho)
        else:
            trecho_modelo = texto[:2500]

        modelo = {
            "processo": processo,
            "nome": nome or "Documento SEI",
            "id_documento": str(registro.get("id_documento") or ""),
            "data_coleta": str(registro.get("data_coleta") or ""),
            "texto": trecho_modelo,
            "origem": "transferegov" if "transferegov" in texto.lower() or "siconv" in texto.lower() else "sei",
        }
        for campo in ("categoria_objeto", "objeto_licitacao", "modalidade_licitacao",
                      "fase_licitacao", "tipo_processo", "regime_legal"):
            modelo[campo] = str(processo_referencia.get(campo) or "")
        pontuacao = (
            4 * ("tipo_processo" in iguais)
            + 3 * ("categoria_objeto" in iguais)
            + 3 * ("objeto_licitacao" in iguais)
            + 2 * ("regime_legal" in iguais)
            + 2 * ("modalidade_licitacao" in iguais)
            + ("fase_licitacao" in iguais)
            + min(len(titulo_compartilhado), 3)
            + min(len(conteudo_compartilhado), 5)
            + 2 * bool(registro.get("_caminho_pdf_referencia"))
        )
        candidatos.append((pontuacao, modelo, processo_normalizado))

    candidatos.sort(key=lambda c: c[0], reverse=True)
    modelos, processos_incluidos = [], set()
    for _, modelo, processo_normalizado in candidatos:
        if processo_normalizado in processos_incluidos:
            continue
        modelos.append(modelo)
        processos_incluidos.add(processo_normalizado)
        if len(modelos) >= limite:
            break
    return modelos


def selecionar_documentos_modelo(
    documentos_atuais: List[Dict[str, Any]],
    processos_atuais: List[str],
    limite: int = LIMITE_EXEMPLOS,
    contexto_atual: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    try:
        return _selecionar_documentos_modelo(
            documentos_atuais=documentos_atuais,
            processos_atuais=processos_atuais,
            limite=limite,
            contexto_atual=contexto_atual,
        )
    except Exception as erro:
        LOGGER.warning("Falha ao selecionar documentos-modelo: %s", erro)
        return []


# ==============================================================================
# CLASSE GERENCIADORA SINGLETON
# ==============================================================================

class GerenciadorSEI:
    _instancia = None
    _instancia_lock = RLock()

    def __init__(self):
        self.driver: Optional[webdriver.Chrome] = None
        self.ultimo_processo_lido: Optional[Dict[str, Any]] = None
        self.status: str = "DESCONECTADO"
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sei-browser")
        self._ia_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sei-ia")
        self._navegador_lock = RLock()
        self._tarefa_lock = RLock()
        self._tarefa_future = None
        self._tarefa_id = ""
        self._tarefa_tipo = ""
        self._tarefa_status = "OCIOSO"
        self._tarefa_resultado = None
        self._tarefa_erro = ""
        self._tarefa_progresso: Dict[str, Any] = {}

    @classmethod
    def obter_instancia(cls):
        with cls._instancia_lock:
            if cls._instancia is None:
                cls._instancia = GerenciadorSEI()
            return cls._instancia

    # ------------------------------------------------------------------
    # CONEXÃO
    # ------------------------------------------------------------------
    def esta_conectado(self) -> bool:
        if self.driver is None:
            return False
        with self._tarefa_lock:
            if self._tarefa_future and not self._tarefa_future.done():
                return True
        try:
            url_atual = self.driver.current_url
        except WebDriverException as erro:
            LOGGER.warning("A sessão Selenium do SEI não está respondendo: %s", erro)
            self.driver = None
            self.status = "DESCONECTADO"
            return False
        _salvar_ultima_pagina_sei(url_atual)
        return True

    def abrir_navegador(self) -> webdriver.Chrome:
        """
        Abre o Chrome do robô com perfil EXCLUSIVO e porta de depuração fixa.
        CORREÇÃO: nunca compartilha perfil com o Chrome do usuário; usa
        --remote-debugging-port para permitir reconexão e leitura estável.
        """
        with self._navegador_lock:
            if self.esta_conectado():
                self.status = "CONECTADO"
                return self.driver

            inicializar()

            # 1. Tenta conectar a um Chrome do robô já em execução (porta fixa)
            endereco_debugger = _endereco_debugger_chrome()
            if endereco_debugger:
                try:
                    opts = webdriver.ChromeOptions()
                    opts.add_experimental_option("debuggerAddress", endereco_debugger)
                    # CORREÇÃO: detach=True mantém o navegador aberto mesmo se o driver desconectar
                    opts.add_experimental_option("detach", True)
                    service = Service()
                    self.driver = webdriver.Chrome(service=service, options=opts)
                    self.status = "CONECTADO"
                    _salvar_porta_debugger_chrome(self.driver)
                    _salvar_ultima_pagina_sei(self.driver.current_url)
                    return self.driver
                except WebDriverException as erro:
                    LOGGER.warning("Falha ao reconectar ao Chrome existente: %s", erro)
                    # Prossegue para abrir um novo Chrome

            # 2. Abre um novo Chrome com perfil EXCLUSIVO
            opts = webdriver.ChromeOptions()

            # Perfil exclusivo do robô (nunca o mesmo do Chrome do usuário)
            PASTA_PERFIL_SEI.mkdir(parents=True, exist_ok=True)
            opts.add_argument(f"--user-data-dir={PASTA_PERFIL_SEI.resolve()}")

            # Porta de depuração fixa (permite reconexão e leitura estável)
            opts.add_argument(f"--remote-debugging-port={PORTA_DEBUGGER_SEI}")

            # Flags de estabilidade e anti-detecção
            opts.add_argument("--start-maximized")
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_argument("--disable-background-timer-throttling")
            opts.add_argument("--disable-renderer-backgrounding")
            opts.add_argument("--disable-backgrounding-occluded-windows")
            opts.add_argument("--no-first-run")
            opts.add_argument("--no-default-browser-check")

            prefs = {
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
                "download.default_directory": str(PASTA_PDF.absolute()),
                "download.prompt_for_download": False,
                "plugins.always_open_pdf_externally": True,
            }
            opts.add_experimental_option("prefs", prefs)
            opts.add_experimental_option("excludeSwitches", ["enable-automation"])

            # CORREÇÃO: detach=True mantém o navegador aberto mesmo se o
            # processo Python/Selenium for encerrado ou desconectar.
            opts.add_experimental_option("detach", True)

            service = Service()
            self.driver = webdriver.Chrome(service=service, options=opts)
            _salvar_porta_debugger_chrome(self.driver)
            self.driver.get(_ultima_pagina_sei())
            self.status = "AGUARDANDO_LOGIN"
            return self.driver

    def fechar_navegador(self):
        """
        CORREÇÃO: com detach=True, o Chrome permanece aberto mesmo após
        driver.quit(). Para fechar de verdade, é necessário encerrar o
        processo Chrome ou usar driver.close() + matar o processo.
        """
        if self.driver:
            try:
                # Com detach=True, driver.quit() NÃO fecha o Chrome.
                # Apenas desconecta o driver.
                self.driver.quit()
            except Exception:
                pass
        self.driver = None
        self.status = "DESCONECTADO"

    def verificar_login_realizado(self) -> bool:
        if not self.esta_conectado():
            return False
        try:
            url = self.driver.current_url or ""
            pagina = urlparse(url)
            if (
                pagina.scheme != "https"
                or pagina.hostname != "sei.rn.gov.br"
                or pagina.path.casefold().endswith("/login.php")
                or "acao=login" in pagina.query.casefold()
            ):
                return False
            fonte = self.driver.page_source or ""
        except WebDriverException as erro:
            LOGGER.warning("Não foi possível verificar a autenticação no SEI: %s", erro)
            return False
        if any(t in fonte for t in ("Controle de Processos", "Iniciar Processo", "divUsuario")):
            self.status = "CONECTADO"
            return True
        return False

    # ------------------------------------------------------------------
    # TAREFAS EM SEGUNDO PLANO
    # ------------------------------------------------------------------
    def _executar_tarefa_background(self, tarefa_id, funcao, args, kwargs):
        with self._tarefa_lock:
            if self._tarefa_id == tarefa_id:
                self._tarefa_status = "EM_EXECUCAO"
        try:
            with self._navegador_lock:
                resultado = funcao(*args, **kwargs)
        except Exception as erro:
            with self._tarefa_lock:
                if self._tarefa_id == tarefa_id:
                    self._tarefa_erro = str(erro)
                    self._tarefa_status = "FALHA"
                    if isinstance(erro, (InvalidSessionIdException, NoSuchWindowException)):
                        self.driver = None
                        self.status = "DESCONECTADO"
            return {
                "sucesso": False,
                "mensagem": f"Falha na tarefa: {erro}",
                "erro": str(erro),
                "apoio_ia": {
                    "modulo": "robo_sei", "sucesso": False, "provedor": "fallback",
                    "modelo": "", "resumo_ia": "", "alertas_ia": [],
                    "proximos_passos_ia": [], "texto_bruto": "", "erro": str(erro),
                },
                "fonte_ia": "fallback",
            }
        with self._tarefa_lock:
            if self._tarefa_id == tarefa_id:
                self._tarefa_resultado = resultado
                self._tarefa_status = "CONCLUIDA"
                if isinstance(resultado, dict):
                    mensagem = resultado.get("mensagem", "Leitura concluída.")
                elif isinstance(resultado, list):
                    mensagem = f"Leitura concluída para {len(resultado)} processo(s)."
                else:
                    mensagem = "Leitura concluída."
                self._tarefa_progresso = {"percentual": 1.0, "mensagem": mensagem}
        return resultado

    def _iniciar_tarefa_background(self, tipo, funcao, args=(), kwargs=None):
        with self._tarefa_lock:
            if self.tarefa_background_ativa():
                return self.status_tarefa_background()
            self._tarefa_id = str(uuid.uuid4())
            tarefa_id = self._tarefa_id
            self._tarefa_tipo = tipo
            self._tarefa_status = "AGENDADA"
            self._tarefa_erro = ""
            self._tarefa_resultado = None
            self._tarefa_progresso = {}
            self._tarefa_future = self._executor.submit(
                self._executar_tarefa_background, tarefa_id, funcao, args, kwargs or {}
            )
        return self.status_tarefa_background()

    def status_tarefa_background(self) -> Dict[str, Any]:
        with self._tarefa_lock:
            ativa = bool(self._tarefa_future and not self._tarefa_future.done())
            futuro = self._tarefa_future
            status = {
                "id": self._tarefa_id,
                "tipo": self._tarefa_tipo,
                "ativa": ativa,
                "status": self._tarefa_status,
                "erro": self._tarefa_erro,
                "progresso": dict(self._tarefa_progresso),
                "resultado": self._tarefa_resultado if not ativa else None,
            }
        if futuro is not None and futuro.done() and futuro.cancelled():
            status["status"] = "CANCELADA"
        return status

    def tarefa_background_ativa(self) -> bool:
        with self._tarefa_lock:
            return bool(self._tarefa_future and not self._tarefa_future.done())

    def _atualizar_progresso(self, mensagem: str, percentual: Optional[float] = None):
        with self._tarefa_lock:
            prog = {"mensagem": mensagem}
            if percentual is not None:
                prog["percentual"] = max(0.0, min(1.0, percentual))
            self._tarefa_progresso = prog

    # ------------------------------------------------------------------
    # INICIADORES DE TAREFA
    # ------------------------------------------------------------------
    def iniciar_leitura_lista_background(self, progresso=None):
        return self._iniciar_tarefa_background("LISTA", self.ler_processos_lista_atual,
                                               kwargs={"progresso": progresso})

    def iniciar_leitura_processo_tela_background(self, permitir_ia_externa=False,
                                                 pesquisar_fontes_oficiais=False):
        return self._iniciar_tarefa_background(
            "PROCESSO_TELA", self.capturar_processo_tela_atual,
            kwargs={"permitir_ia_externa": permitir_ia_externa,
                    "pesquisar_fontes_oficiais": pesquisar_fontes_oficiais},
        )

    def iniciar_leitura_processo_id_background(self, id_procedimento,
                                               permitir_ia_externa=False,
                                               pesquisar_fontes_oficiais=False):
        return self._iniciar_tarefa_background(
            "PROCESSO_ID", self._abrir_e_capturar_processo, args=(id_procedimento,),
            kwargs={"permitir_ia_externa": permitir_ia_externa,
                    "pesquisar_fontes_oficiais": pesquisar_fontes_oficiais},
        )

    def iniciar_leitura_atribuidos_background(self, limite=None,
                                              permitir_ia_externa=False,
                                              pesquisar_fontes_oficiais=False):
        return self._iniciar_tarefa_background(
            "ATRIBUIDOS", self.varrer_processos_atribuidos,
            kwargs={"limite": limite,
                    "permitir_ia_externa": permitir_ia_externa,
                    "pesquisar_fontes_oficiais": pesquisar_fontes_oficiais},
        )

    def iniciar_busca_contratos_background(self, termo: str):
        return self._iniciar_tarefa_background("BUSCA_CONTRATOS",
                                               self.buscar_contratos_vigentes_sei,
                                               args=(termo,))

    # ------------------------------------------------------------------
    # BUSCA NO SEI
    # ------------------------------------------------------------------
    def _url_pesquisa_sei(self) -> str:
        for link in self.driver.find_elements(By.XPATH, "//a[contains(@href, 'acao=protocolo_pesquisar')]"):
            href = link.get_attribute("href") or ""
            url = urljoin(self.driver.current_url, href)
            pagina = urlparse(url)
            if pagina.scheme == "https" and pagina.hostname == "sei.rn.gov.br" and "acao=protocolo_pesquisar" in pagina.query:
                return url
        return ""

    def _campo_pesquisa_livre_sei(self):
        candidatos = []
        for formulario in self.driver.find_elements(By.TAG_NAME, "form"):
            campos = formulario.find_elements(
                By.XPATH,
                ".//input[not(@type='hidden') and (@type='text' or @type='search' or not(@type))] | .//textarea",
            )
            for campo in campos:
                atributos = " ".join(str(campo.get_attribute(n) or "") for n in
                                     ("id", "name", "placeholder", "aria-label"))
                rotulo = _normalizar_rotulo_sei(atributos)
                if "menu" in rotulo:
                    continue
                pontuacao = 0
                if rotulo.strip() == "txtpesquisa":
                    pontuacao = 100
                elif "txtpesquisa" in rotulo:
                    pontuacao = 90
                elif "pesquisa" in rotulo or "termo" in rotulo:
                    pontuacao = 70
                elif "palavra" in rotulo or "texto" in rotulo:
                    pontuacao = 50
                if pontuacao:
                    candidatos.append((pontuacao, campo))
        if not candidatos:
            return None, None
        maior = max(p for p, _ in candidatos)
        melhores = [c for p, c in candidatos if p == maior]
        if len(melhores) != 1:
            return None, None
        campo = melhores[0]
        formulario = campo.find_element(By.XPATH, "./ancestor::form[1]")
        return campo, formulario

    def _indexar_resultados_pesquisa_sei(self) -> List[Dict[str, str]]:
        encontrados = {}
        for elemento in self.driver.find_elements(By.XPATH, "//a[@href or @onclick]"):
            href = elemento.get_attribute("href") or ""
            onclick = elemento.get_attribute("onclick") or ""
            url = urljoin(self.driver.current_url, href) if href else ""
            pagina = urlparse(url)
            if pagina.hostname and pagina.hostname != "sei.rn.gov.br":
                continue
            id_procedimento = _id_procedimento_url(url)
            if not id_procedimento:
                identificador = re.search(r"id_procedimento[^0-9]{0,20}(\d+)", onclick, re.IGNORECASE)
                id_procedimento = identificador.group(1) if identificador else ""
            if not id_procedimento:
                continue
            texto = elemento.text or ""
            try:
                linhas = elemento.find_elements(By.XPATH, "./ancestor::tr[1]")
                if linhas and linhas[0].text:
                    texto = linhas[0].text
            except WebDriverException as erro:
                LOGGER.warning("Não foi possível ler a linha de resultado %s: %s", id_procedimento, erro)
            encontrados.setdefault(id_procedimento, {
                "id_procedimento": id_procedimento,
                "numero_processo": extrair_numero_processo(texto) or "",
                "texto_resultado": texto.strip(),
                "url": f"{URL_SEI}controlador.php?acao=procedimento_trabalhar&id_procedimento={id_procedimento}",
            })
        return list(encontrados.values())

    def _proxima_pagina_pesquisa_sei(self):
        for elemento in self.driver.find_elements(By.XPATH,
                                                  "//a | //button | //input[@type='button' or @type='submit']"):
            rotulo = " ".join(str(elemento.get_attribute(n) or "") for n in ("title", "aria-label", "value"))
            try:
                rotulo += " " + str(elemento.text or "")
            except WebDriverException:
                pass
            rotulo_norm = _normalizar_rotulo_sei(rotulo)
            if "proxima" in rotulo_norm or "proximo" in rotulo_norm or rotulo_norm.strip() == "next":
                return elemento
        return None

    def buscar_contratos_vigentes_sei(self, termo: str) -> Dict[str, Any]:
        termo = str(termo or "").strip()
        if len(termo) < 2:
            return {"sucesso": False, "mensagem": "Informe ao menos dois caracteres para pesquisar.",
                    "processos": [], "erros": []}
        if not self.esta_conectado():
            return {"sucesso": False, "mensagem": "Conecte-se ao SEI pelo Chrome controlado pelo robô.",
                    "processos": [], "erros": []}
        if not self.verificar_login_realizado():
            return {"sucesso": False, "mensagem": "Autentique-se no SEI pela janela do Chrome do app.",
                    "processos": [], "erros": []}

        driver = self.driver
        url_origem = driver.current_url or ""
        resultados, erros = {}, []
        pesquisa_concluida = False
        try:
            url_pesquisa = self._url_pesquisa_sei()
            if not url_pesquisa:
                return {"sucesso": False,
                        "mensagem": "O menu oficial 'Pesquisa' do SEI não foi encontrado na sessão atual.",
                        "processos": [], "erros": []}
            driver.get(url_pesquisa)
            WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                EC.presence_of_element_located((By.TAG_NAME, "body")))
            campo, formulario = self._campo_pesquisa_livre_sei()
            if campo is None or formulario is None:
                return {"sucesso": False,
                        "mensagem": "A tela oficial de Pesquisa do SEI abriu, mas o campo de pesquisa livre não pôde ser identificado com segurança.",
                        "processos": [], "erros": []}
            campo.clear()
            campo.send_keys(termo)
            botoes = formulario.find_elements(By.XPATH, ".//button | .//input[@type='submit' or @type='button']")
            botao_pesquisar = None
            for botao in botoes:
                rotulo = _normalizar_rotulo_sei(str(botao.get_attribute("value") or "") + " " + str(botao.text or ""))
                if rotulo.strip() in ("pesquisar", "buscar"):
                    botao_pesquisar = botao
                    break
            if botao_pesquisar is not None:
                botao_pesquisar.click()
            else:
                formulario.submit()
            WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                EC.presence_of_element_located((By.TAG_NAME, "body")))

            url_resultados = driver.current_url
            paginas_visitadas = set()
            while True:
                corpo = driver.find_element(By.TAG_NAME, "body").text or ""
                assinatura_pagina = (driver.current_url, corpo[:1000])
                if assinatura_pagina in paginas_visitadas:
                    erros.append("A paginação do SEI repetiu uma página; a busca pode estar incompleta.")
                    break
                paginas_visitadas.add(assinatura_pagina)
                for processo in self._indexar_resultados_pesquisa_sei():
                    resultados.setdefault(processo["id_procedimento"], processo)
                proxima = self._proxima_pagina_pesquisa_sei()
                if proxima is None:
                    marcadores = ("nenhum registro", "nenhum resultado", "não foram encontrados",
                                  "nao foram encontrados", "nenhum processo encontrado")
                    if not resultados and not any(m in _normalizar_rotulo_sei(corpo) for m in marcadores):
                        erros.append("A busca foi enviada, mas o SEI não apresentou resultados processuais reconhecíveis.")
                    pesquisa_concluida = True
                    break
                pagina_anterior = (driver.current_url, corpo[:1000])
                proxima.click()
                WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body")))
                time.sleep(0.5)
                corpo_novo = driver.find_element(By.TAG_NAME, "body").text or ""
                if (driver.current_url, corpo_novo[:1000]) == pagina_anterior:
                    erros.append("Não foi possível avançar para a próxima página de resultados.")
                    pesquisa_concluida = True
                    break
                self._atualizar_progresso(f"Pesquisa do SEI: {len(resultados)} processo(s) localizado(s).")

            lista_resultados = list(resultados.values())
            processos_analisados = []
            if lista_resultados:
                driver.get(url_resultados)
                WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body")))

            for indice, registro in enumerate(lista_resultados, 1):
                identificacao = registro["numero_processo"] or registro["id_procedimento"]
                self._atualizar_progresso(
                    f"Lendo processo {indice} de {len(lista_resultados)}: {identificacao}",
                    indice / max(1, len(lista_resultados)))
                resultado_processo = {
                    **registro, "sucesso_leitura": False, "situacao_vigencia": "NAO_CONFIRMADA",
                    "fim_vigencia": "", "evidencia_vigencia": "O conteúdo documental não foi confirmado.",
                    "contratos": [], "documentos_lidos": 0, "erro": "",
                }
                try:
                    driver.get(registro["url"])
                    WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body")))
                    leitura = self.capturar_processo_tela_atual(permitir_ia_externa=False,
                                                               pesquisar_fontes_oficiais=False)
                    if leitura.get("sucesso"):
                        resultado_processo["sucesso_leitura"] = True
                        resultado_processo["numero_processo"] = (
                            leitura.get("processo") or resultado_processo["numero_processo"])
                        escopo = leitura.get("escopo_leitura") or {}
                        numeros_lidos = escopo.get("processos_lidos") or [resultado_processo["numero_processo"]]
                        documentos = []
                        for numero_lido in numeros_lidos:
                            documentos.extend(obter_documentos_sei_cache(numero_processo=numero_lido,
                                                                        limite=1000))
                        textos = [str(d.get("texto") or "") for d in documentos
                                  if str(d.get("texto") or "").strip()]
                        texto_completo = "\n\n".join(textos)
                        vigencia = avaliar_vigencia(texto_completo)
                        resultado_processo.update({
                            "situacao_vigencia": vigencia["status"],
                            "fim_vigencia": vigencia["fim_vigencia"],
                            "evidencia_vigencia": vigencia["evidencia"],
                            "documentos_lidos": len(textos),
                            "contratos": (leitura.get("analise") or {}).get("local", {}).get("contratos", []),
                        })
                        resultado_processo["apoio_ia"] = (leitura.get("analise") or {}).get("apoio_ia") or {}
                        resultado_processo["fonte_ia"] = resultado_processo["apoio_ia"].get("provedor", "fallback")
                    else:
                        resultado_processo["erro"] = leitura.get("mensagem") or "Não foi possível ler os documentos do processo."
                except WebDriverException as erro:
                    resultado_processo["erro"] = str(erro)
                except (OSError, ValueError) as erro:
                    resultado_processo["erro"] = str(erro)

                processos_analisados.append(resultado_processo)
                try:
                    driver.get(url_resultados)
                    WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body")))
                except WebDriverException as erro:
                    resultado_processo["erro"] = (
                        f"{resultado_processo['erro']} Falha ao retornar aos resultados: {erro}").strip()
                    erros.append(f"Falha ao retornar à pesquisa do SEI após {identificacao}: {erro}")
                    break

            pesquisa_concluida = pesquisa_concluida or not erros
            return {
                "sucesso": pesquisa_concluida,
                "completo": pesquisa_concluida and not erros,
                "termo": termo,
                "quantidade_resultados": len(lista_resultados),
                "processos": processos_analisados,
                "erros": erros,
                "mensagem": (
                    f"{len(processos_analisados)} processo(s) localizado(s) e verificado(s) na busca do SEI."
                    if processos_analisados
                    else (f"Nenhum processo correspondente a '{termo}' foi encontrado."
                          if pesquisa_concluida and not erros
                          else "A busca no SEI não pôde ser concluída.")
                ),
            }
        finally:
            try:
                if driver.current_url != url_origem:
                    driver.get(url_origem)
                    WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body")))
            except WebDriverException as erro:
                LOGGER.error("Não foi possível restaurar a página original do SEI após a busca: %s", erro)

    def _abrir_e_capturar_processo(self, id_procedimento, permitir_ia_externa=False,
                                   pesquisar_fontes_oficiais=False):
        if not self.esta_conectado():
            return {"sucesso": False, "mensagem": "Conecte-se ao SEI pelo Chrome controlado pelo robô."}
        self.driver.get(f"{URL_SEI}controlador.php?acao=procedimento_trabalhar&id_procedimento={id_procedimento}")
        return self.capturar_processo_tela_atual(permitir_ia_externa=permitir_ia_externa,
                                                 pesquisar_fontes_oficiais=pesquisar_fontes_oficiais)

    # ------------------------------------------------------------------
    # INDEXAÇÃO E LEITURA DA LISTA (com leitura incremental)
    # ------------------------------------------------------------------
    def indexar_processos_lista_atual(self) -> Dict[str, Any]:
        if not self.esta_conectado():
            return {"sucesso": False, "mensagem": "Conecte-se ao SEI pelo Chrome controlado pelo robô."}
        driver = self.driver
        url_lista = driver.current_url or ""
        parametros = parse_qs(urlparse(url_lista).query)
        if (urlparse(url_lista).hostname or "").lower() != "sei.rn.gov.br":
            return {"sucesso": False, "mensagem": "Abra a lista do SEI-RN no Chrome controlado pelo robô."}
        texto_tela = ""
        for tentativa in range(2):
            try:
                texto_tela = driver.find_element(By.TAG_NAME, "body").text or ""
                break
            except WebDriverException as erro:
                if tentativa:
                    return {"sucesso": False,
                            "mensagem": f"Não foi possível estabilizar a tela da lista do SEI após duas tentativas: {erro}",
                            "processos": [], "quantidade": 0, "erros": [str(erro)]}
                time.sleep(0.5)
        acao = (parametros.get("acao") or [""])[0]
        eh_controle = acao == "procedimento_controlar" or (
            "Processos recebidos" in texto_tela and "Processos gerados" in texto_tela)
        if not eh_controle:
            return {"sucesso": False,
                    "mensagem": "A tela do Chrome controlado pelo robô não parece ser a lista Controle de Processos. Abra essa lista no Chrome do robô."}
        marcadores = ("Processos recebidos", "Processos gerados", "Atribuídos a mim",
                      "Visualização detalhada", "Ver por marcadores", "Ver por tipo", "Ver por prioridade")
        secoes = [m for m in marcadores if m in texto_tela]
        titulo = driver.title or "Controle de Processos"
        unidade = (parametros.get("infra_unidade_atual") or [""])[0]
        lista_origem = f"controle:{acao or 'procedimento_controlar'}|unidade:{unidade or '?'}|{'; '.join(secoes)}"
        encontrados, erros = {}, []
        for tentativa in range(2):
            falhas_tentativa = []
            try:
                elementos = driver.find_elements(By.TAG_NAME, "a")
            except WebDriverException as erro:
                falhas_tentativa.append(f"Não foi possível atualizar os links da lista: {erro}")
                elementos = []
            for elemento in elementos:
                id_procedimento = ""
                try:
                    href = elemento.get_attribute("href") or ""
                    url_processo = urljoin(url_lista, href) if href else ""
                    id_procedimento = _id_procedimento_url(url_processo)
                    onclick = elemento.get_attribute("onclick") or ""
                    if not id_procedimento:
                        match_id = re.search(r"id_procedimento[^0-9]{0,20}(\d+)", onclick, re.IGNORECASE)
                        id_procedimento = match_id.group(1) if match_id else ""
                    if not id_procedimento:
                        continue
                    host = (urlparse(url_processo).hostname or "").lower()
                    if host and host != "sei.rn.gov.br":
                        continue
                    if not host:
                        url_processo = f"{URL_SEI}controlador.php?acao=procedimento_trabalhar&id_procedimento={id_procedimento}"
                    texto_linha = elemento.text or ""
                    try:
                        linhas = elemento.find_elements(By.XPATH, "./ancestor::tr[1]")
                        if linhas and linhas[0].text:
                            texto_linha = linhas[0].text
                    except WebDriverException as erro:
                        falhas_tentativa.append(
                            f"Não foi possível ler a linha do procedimento {id_procedimento}: {erro}")
                    numero = extrair_numero_processo(texto_linha) or ""
                    encontrados.setdefault(id_procedimento, {
                        "id_procedimento": id_procedimento,
                        "numero_processo": numero,
                        "url": url_processo,
                    })
                except WebDriverException as erro:
                    identificador = id_procedimento or "sem identificador"
                    falhas_tentativa.append(
                        f"Link do procedimento {identificador} ficou desatualizado: {erro}")
            if not falhas_tentativa:
                break
            if tentativa == 0:
                time.sleep(0.5)
            else:
                erros.extend(falhas_tentativa)
        registros = list(encontrados.values())
        for registro in registros:
            salvar_indice_processo_sei(
                id_procedimento=registro["id_procedimento"],
                numero_processo=registro["numero_processo"],
                lista_origem=lista_origem,
            )
        return {
            "sucesso": True, "lista_origem": lista_origem, "processos": registros,
            "quantidade": len(registros),
            "sem_numero": sum(not r["numero_processo"] for r in registros),
            "erros": erros,
        }

    def ler_processos_lista_atual(self, progresso=None) -> Dict[str, Any]:
        inventario = self.indexar_processos_lista_atual()
        if not inventario.get("sucesso"):
            return inventario
        registros = inventario["processos"]
        if not registros:
            return {**inventario, "sucesso": False,
                    "mensagem": "Nenhum link de processo foi encontrado na lista carregada.",
                    "resultados": []}
        driver = self.driver
        url_lista = driver.current_url
        resultados, falhas = [], []
        try:
            for indice, registro in enumerate(registros, 1):
                url_processo = registro["url"]
                resultado = {
                    "numero_processo": registro["numero_processo"],
                    "id_procedimento": registro["id_procedimento"],
                    "sucesso": False, "mensagem": "", "documentos_lidos": 0,
                    "documentos_identificados": 0, "falhas_leitura": [],
                }
                try:
                    driver.get(url_processo)
                    WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body")))
                    leitura = self.capturar_processo_tela_atual(permitir_ia_externa=False,
                                                               pesquisar_fontes_oficiais=False)
                    escopo = leitura.get("escopo_leitura") or {}
                    analise = leitura.get("analise") or {}
                    resultado["analise"] = analise
                    resultado["escopo_leitura"] = escopo
                    resultado["mensagem_leitura"] = leitura.get("mensagem", "")
                    orientacao = analise.get("orientacao") or {}
                    ia_resultado = analise.get("ia") or {}
                    acao = orientacao.get("acao_recomendada") or {}
                    resultado["documentos_lidos"] = escopo.get("documentos_lidos", 0)
                    resultado["documentos_identificados"] = escopo.get("documentos_identificados", 0)
                    resultado["falhas_leitura"] = escopo.get("falhas_leitura") or leitura.get("falhas_leitura") or []
                    resultado["sucesso"] = bool(leitura.get("sucesso") and escopo.get("sem_falhas_detectadas"))
                    resultado["mensagem"] = leitura.get("mensagem", "")
                    resultado["numero_processo"] = leitura.get("processo") or resultado["numero_processo"]
                    resultado["resumo"] = ia_resultado.get("resumo") or "A análise não gerou resumo; confira os documentos do processo."
                    resultado["contexto_modelo"] = ia_resultado.get("contexto_modelo", {})
                    resultado["cobertura_leitura"] = ia_resultado.get("cobertura_leitura", {})
                    resultado["proxima_acao"] = acao.get("descricao") or ia_resultado.get("proximos_passos") or "Providência não identificada automaticamente; revisar os autos."
                    resultado["destino_sugerido"] = orientacao.get("unidade_destino") or analise.get("unidade_destino") or "Destino não identificado; confirmar competência no SEI-RN."
                    resultado["apoio_ia"] = analise.get("apoio_ia") or {}
                    resultado["fonte_ia"] = resultado["apoio_ia"].get("provedor", "fallback")
                    resultado["alertas_ia"] = resultado["apoio_ia"].get("alertas_ia", [])
                    resultado["proximos_passos_ia"] = resultado["apoio_ia"].get("proximos_passos_ia", [])
                    if not resultado["sucesso"]:
                        if not resultado["falhas_leitura"]:
                            resultado["falhas_leitura"] = [resultado["mensagem"] or "Leitura integral não confirmada."]
                        falhas.append(f"{registro['numero_processo'] or registro['id_procedimento']}: {'; '.join(resultado['falhas_leitura'])}")
                except WebDriverException as erro:
                    resultado["mensagem"] = f"Falha de navegação/leitura: {erro}"
                    resultado["falhas_leitura"] = [resultado["mensagem"]]
                    falhas.append(f"{registro['numero_processo'] or registro['id_procedimento']}: {resultado['mensagem']}")
                try:
                    driver.get(url_lista)
                    WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body")))
                except WebDriverException as erro:
                    resultado["sucesso"] = False
                    resultado["mensagem"] = f"{resultado['mensagem']} Falha ao retornar à lista: {erro}".strip()
                    resultado["falhas_leitura"].append(f"Não foi possível restaurar a lista: {erro}")
                    falhas.append(f"Não foi possível restaurar a lista do Controle de Processos: {erro}")
                    resultados.append(resultado)
                    atualizar_leitura_processo_sei(
                        id_procedimento=registro["id_procedimento"],
                        lista_origem=inventario["lista_origem"],
                        status_leitura="PARCIAL",
                        documentos_identificados=resultado["documentos_identificados"],
                        documentos_lidos=resultado["documentos_lidos"],
                        erro_leitura="; ".join(resultado["falhas_leitura"]),
                    )
                    if progresso:
                        progresso(indice, len(registros), resultado)
                    break
                atualizar_leitura_processo_sei(
                    id_procedimento=registro["id_procedimento"],
                    lista_origem=inventario["lista_origem"],
                    status_leitura=("INTEGRAL" if resultado["sucesso"]
                                    else "PARCIAL" if resultado["documentos_lidos"] else "FALHA"),
                    documentos_identificados=resultado["documentos_identificados"],
                    documentos_lidos=resultado["documentos_lidos"],
                    erro_leitura="; ".join(resultado["falhas_leitura"]),
                )
                resultados.append(resultado)
                if progresso:
                    progresso(indice, len(registros), resultado)
        finally:
            try:
                if driver.current_url != url_lista:
                    driver.get(url_lista)
            except WebDriverException as erro:
                falhas.append(f"Não foi possível confirmar o retorno à lista do SEI-RN: {erro}")
        total_sucesso = sum(item["sucesso"] for item in resultados)
        houve_erro_indexacao = bool(inventario.get("erros"))
        return {
            **inventario, "resultados": resultados, "lidos_com_sucesso": total_sucesso,
            "falhas_leitura": falhas,
            "sucesso": len(resultados) == len(registros) and not falhas and not houve_erro_indexacao,
            "mensagem": (
                f"Leitura integral confirmada em {total_sucesso} de {len(registros)} processo(s) identificados; "
                f"{sum(item['documentos_lidos'] for item in resultados)} documento(s) tiveram texto extraído. "
                "Confira lacunas, destino sugerido e próxima ação antes de tramitar."
            ),
        }

    # ------------------------------------------------------------------
    # CAPTURA DO PROCESSO EM TELA (núcleo — com leitura incremental)
    # ------------------------------------------------------------------
    def capturar_processo_tela_atual(self, permitir_ia_externa=False,
                                     pesquisar_fontes_oficiais=False) -> Dict[str, Any]:
        if not self.esta_conectado():
            return self._resposta_falha("O navegador Chrome não está aberto. Clique em 'Conectar ao SEI' primeiro.")
        driver = self.driver
        try:
            self._sair_iframes()
            self._fechar_overlays()
            num_proc = self._identificar_numero_tela()
            if not num_proc:
                return self._resposta_falha("Nenhum processo foi identificado na tela atual. Abra um processo no SEI e tente novamente.")
            url_origem = driver.current_url
            falhas_leitura = []
            id_procedimento_raiz = self._extrair_id_procedimento()
            fila = [{"numero": num_proc, "id_procedimento": id_procedimento_raiz, "url": driver.current_url}]
            visitados = set()
            textos, documentos_lidos = [], []
            total_documentos_identificados = 0
            processos_identificados, processos_lidos, processos_nao_abertos = [], set(), []
            primeiro_pdf = None
            documentos_pulados = 0

            while fila:
                item = fila.pop(0)
                numero_item = normalizar_processo(item["numero"])
                chave = item.get("id_procedimento") or numero_item
                if not chave or chave in visitados:
                    continue
                visitados.add(chave)
                visitados.add(numero_item)
                if item.get("id_procedimento"):
                    visitados.add(item["id_procedimento"])
                processo_relacionado = (item.get("id_procedimento")
                                        and item.get("id_procedimento") != id_procedimento_raiz)
                if processo_relacionado:
                    try:
                        url_processo = (
                            f"{URL_SEI}controlador.php?acao=procedimento_trabalhar"
                            f"&id_procedimento={item['id_procedimento']}"
                        )
                        driver.get(url_processo)
                        WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                            EC.presence_of_element_located((By.TAG_NAME, "body")))
                    except WebDriverException as erro:
                        falhas_leitura.append(
                            f"Processo relacionado {numero_item or item['id_procedimento']}: "
                            f"não foi possível abrir na sessão atual ({erro})")
                        processos_nao_abertos.append(
                            f"{numero_item or item['id_procedimento']} (não acessível na sessão atual)")
                        try:
                            driver.get(url_origem)
                            WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                                EC.presence_of_element_located((By.TAG_NAME, "body")))
                        except WebDriverException as erro_retorno:
                            falhas_leitura.append(
                                f"Não foi possível retornar ao processo original: {erro_retorno}")
                        continue

                try:
                    self._sair_iframes()
                    numero_lido = self._identificar_numero_tela() or numero_item
                    dados_arvore = self._extrair_arvore_documentos()
                    total_documentos_identificados += len(dados_arvore.get("documentos", []))
                    texto_visualizacao = self._extrair_texto_visualizador()
                    texto_docs, lidos, falhas, pulados = self._ler_todos_documentos_arvore_incremental(
                        dados_arvore,
                        id_procedimento=item.get("id_procedimento") or id_procedimento_raiz,
                        numero_processo=numero_lido,
                    )
                    documentos_pulados += pulados
                    for documento in lidos:
                        documento["processo"] = numero_lido
                        documento["id_procedimento"] = item.get("id_procedimento") or id_procedimento_raiz
                    documentos_lidos.extend(lidos)
                    falhas_leitura.extend(f"Processo {numero_lido}: {falha}" for falha in falhas)
                    partes = [f"PROCESSO SEI: {numero_lido}", dados_arvore.get("texto_resumo", ""),
                              texto_visualizacao, texto_docs]
                    texto_processo = "\n\n".join(p for p in partes if p.strip())
                    textos.append(texto_processo)
                    processos_identificados.append(numero_lido)
                    processos_lidos.add(numero_lido)
                    for relacionado in dados_arvore.get("processos_relacionados", []):
                        numero_rel = relacionado.get("numero")
                        id_rel = relacionado.get("id_procedimento")
                        if numero_rel and numero_rel not in processos_identificados:
                            processos_identificados.append(numero_rel)
                        if (id_rel and id_rel != item.get("id_procedimento")
                                and id_rel not in visitados and numero_rel not in processos_lidos):
                            fila.append({"numero": numero_rel or id_rel, "id_procedimento": id_rel})
                        elif numero_rel and not id_rel and numero_rel != numero_lido:
                            processos_nao_abertos.append(
                                f"{numero_rel} (número localizado, sem link/ID navegável)")
                    for num_rel in localizar_relacionados(texto_processo, numero_lido):
                        if num_rel not in processos_identificados:
                            processos_identificados.append(num_rel)
                        if (num_rel != numero_lido and num_rel not in processos_lidos
                                and num_rel not in [p.get("numero") for p in fila]):
                            processos_nao_abertos.append(
                                f"{num_rel} (menção textual; vínculo e acesso não confirmados)")
                    if not primeiro_pdf and len(texto_processo.strip()) < 300:
                        primeiro_pdf = self._baixar_pdf_processo(item.get("id_procedimento") or "")
                        if primeiro_pdf:
                            texto_pdf = self._texto_pdf(primeiro_pdf)
                            if texto_pdf:
                                textos.append(
                                    f"PROCESSO SEI: {numero_lido} — texto extraído do PDF\n{texto_pdf}")
                finally:
                    if processo_relacionado:
                        try:
                            driver.get(url_origem)
                            WebDriverWait(driver, TIMEOUT_NAVEGACAO).until(
                                EC.presence_of_element_located((By.TAG_NAME, "body")))
                        except WebDriverException as erro:
                            falhas_leitura.append(
                                f"Não foi possível retornar ao processo original: {erro}")

            texto_completo = "\n\n".join(t for t in textos if t.strip())
            if len(texto_completo.strip()) < 40:
                return self._resposta_falha(
                    f"Processo {num_proc} localizado, mas não foi possível extrair texto suficiente. "
                    f"Documentos com falha: {len(falhas_leitura)}.",
                    falhas_leitura=falhas_leitura,
                )
            ids_processos = sorted(processos_lidos)
            processo_raiz_normalizado = normalizar_processo(num_proc)
            relacionados_confirmados = sorted(p for p in processos_lidos if p != processo_raiz_normalizado)
            documentos_unicos, documentos_vistos = [], set()
            for doc in documentos_lidos:
                identificador_doc = (doc.get("id_documento"), doc.get("nome"), doc.get("processo"))
                if identificador_doc not in documentos_vistos:
                    documentos_vistos.add(identificador_doc)
                    documentos_unicos.append(doc)
            documentos_sei = [
                {"id_documento": doc.get("id_documento") or "", "nome": doc.get("nome") or "",
                 "processo": doc.get("processo") or ""}
                for doc in documentos_unicos if doc.get("id_documento") or doc.get("nome")
            ]
            documentos_modelo = _selecionar_documentos_modelo(
                documentos_lidos, sorted(set(processos_lidos)),
                contexto_atual=extrair_dados_locais(texto_completo, num_proc),
            )
            if not total_documentos_identificados:
                falhas_leitura.append("Nenhum documento foi identificado na árvore deste processo.")
            escopo = {
                "sem_falhas_detectadas": not falhas_leitura and not processos_nao_abertos,
                "processos_identificados": sorted(set(processos_identificados)),
                "processos_lidos": ids_processos,
                "referencias_a_processos_localizadas": sorted(set(processos_identificados)),
                "documentos_identificados": total_documentos_identificados,
                "documentos_lidos": len([d for d in documentos_lidos if d.get("texto")]),
                "documentos_pulados_cache": documentos_pulados,
                "falhas_leitura": falhas_leitura,
                "processos_nao_abertos": sorted(set(processos_nao_abertos)),
                "documentos_modelo_local": len(documentos_modelo),
                "observacao": (
                    "Os processos vinculados foram lidos sequencialmente na mesma aba quando acessíveis pela sessão atual. "
                    "Documentos já presentes no cache com mesmo hash foram pulados para agilizar. "
                    "Modelos históricos são referências locais de documentos de tipo semelhante, não evidência do processo atual. "
                    "Confira a árvore e os itens não acessados antes de usar a minuta."
                ),
            }
            res_analise = analisar_somente_se_novo(
                numero=num_proc,
                texto=texto_completo,
                caminho_pdf=primeiro_pdf,
                usar_ia=True,
                origem="ROBO_TELA",
                documentos_sei=documentos_sei,
                escopo_leitura=escopo,
                permitir_ia_externa=permitir_ia_externa,
                pesquisar_fontes_oficiais=pesquisar_fontes_oficiais,
                processos_relacionados_confirmados=relacionados_confirmados,
                documentos_modelo=documentos_modelo,
            )
            if not isinstance(res_analise, dict):
                res_analise = {}
            if not res_analise.get("apoio_ia"):
                res_analise["apoio_ia"] = self._apoio_ia_rapido(
                    modulo="processo_sei",
                    dados={
                        "numero_processo": num_proc,
                        "processos_lidos": ids_processos,
                        "documentos_identificados": total_documentos_identificados,
                        "documentos_lidos": escopo["documentos_lidos"],
                        "documentos_pulados_cache": documentos_pulados,
                        "alertas_deterministicos": escopo["falhas_leitura"],
                    },
                    texto=texto_completo,
                )
            self.ultimo_processo_lido = res_analise
            mensagem = (
                f"Leitura finalizada para {len(ids_processos)} processo(s): "
                f"{len(documentos_sei)} documento(s) identificados, "
                f"{escopo['documentos_lidos']} com texto extraído"
                + (f", {documentos_pulados} pulado(s) por cache." if documentos_pulados else ".")
            )
            if not escopo["sem_falhas_detectadas"]:
                mensagem += " Há documentos ou processos não acessados; confira o relatório de cobertura."
            return {
                "sucesso": True, "processo": num_proc, "analise": res_analise,
                "mensagem": mensagem, "escopo_leitura": escopo,
                "apoio_ia": res_analise.get("apoio_ia", {}),
                "fonte_ia": res_analise.get("apoio_ia", {}).get("provedor", "fallback"),
                "reutilizado_banco": bool(res_analise.get("reutilizado")),
            }
        except Exception as e:
            return self._resposta_falha(f"Erro durante a leitura do processo: {e}")

    def _resposta_falha(self, mensagem: str, falhas_leitura: Optional[List[str]] = None) -> Dict[str, Any]:
        return {
            "sucesso": False,
            "mensagem": mensagem,
            "falhas_leitura": falhas_leitura or [mensagem],
            "apoio_ia": {
                "modulo": "processo_sei", "sucesso": False, "provedor": "fallback",
                "modelo": "", "resumo_ia": "", "alertas_ia": [],
                "proximos_passos_ia": [], "texto_bruto": "", "erro": mensagem,
            },
            "fonte_ia": "fallback",
        }

    def _apoio_ia_rapido(self, modulo: str, dados: Dict[str, Any], texto: str = "") -> Dict[str, Any]:
        try:
            return enriquecer_analise_com_ia(
                modulo=modulo, dados=dados,
                texto_documental=_limitar_texto(texto, LIMITE_TEXTO_IA),
                pergunta_especifica=(
                    "Resuma em JSON com chaves resumo (str), alertas (list[str]) "
                    "e proximos_passos (list[str]). Seja conciso e direto."
                ),
            )
        except Exception as erro:
            return {
                "modulo": modulo, "sucesso": False, "provedor": "fallback", "modelo": "",
                "resumo_ia": "", "alertas_ia": [], "proximos_passos_ia": [],
                "texto_bruto": "", "erro": str(erro),
            }

    # ------------------------------------------------------------------
    # LEITURA INCREMENTAL DE DOCUMENTOS
    # ------------------------------------------------------------------
    def _ler_todos_documentos_arvore_incremental(
        self,
        dados_arvore: Dict[str, Any],
        id_procedimento: str = "",
        numero_processo: str = "",
    ) -> Tuple[str, List[Dict[str, Any]], List[str], int]:
        """
        Percorre a árvore e só abre documentos cujo hash NÃO está no cache.
        CORREÇÃO: usa obter_hash_documento para verificar cache antes de abrir,
        e se o documento já está em cache, recupera o texto do cache para incluir
        no texto_completo (evita perda de conteúdo em releituras).
        """
        driver = self.driver
        docs = dados_arvore.get("documentos", [])
        textos, documentos_lidos, falhas = [], [], []
        pulados = 0
        for doc in docs:
            id_doc = doc.get("id_documento") or ""
            nome_doc = doc["nome"]

            hash_cache = ""
            try:
                if id_doc:
                    hash_cache = obter_hash_documento(id_procedimento, id_doc, nome_doc) or ""
            except Exception:
                pass

            if hash_cache:
                try:
                    docs_cache = obter_documentos_sei_cache(
                        numero_processo=numero_processo, limite=500
                    ) or []
                    texto_cache = ""
                    for dc in docs_cache:
                        if dc.get("id_documento") == id_doc and dc.get("nome_documento") == nome_doc:
                            texto_cache = str(dc.get("texto") or "")
                            break
                    pulados += 1
                    documentos_lidos.append({
                        "id_documento": id_doc,
                        "nome": nome_doc,
                        "texto": texto_cache,
                        "cache": True,
                    })
                    if texto_cache:
                        textos.append(
                            f"--- DOCUMENTO: {nome_doc}"
                            f"{' (Doc. SEI nº ' + id_doc + ')' if id_doc else ''} ---\n{texto_cache}"
                        )
                    continue
                except Exception:
                    pass

            texto, ultima_falha = "", "o item não abriu ou não apresentou texto"
            for tentativa in range(2):
                try:
                    self._sair_iframes()
                    driver.switch_to.frame("ifrArvore")
                    candidatos = driver.find_elements(By.XPATH, "//a")
                    el_documento = None
                    for candidato in candidatos:
                        href = candidato.get_attribute("href") or ""
                        onclick = candidato.get_attribute("onclick") or ""
                        anchor_id = candidato.get_attribute("id") or ""
                        assinatura = doc.get("assinatura") or ""
                        texto_candidato = candidato.text.strip()
                        atributos = " ".join((href, onclick, anchor_id))
                        if (
                            (id_doc and id_doc in atributos)
                            or (assinatura and assinatura in atributos)
                            or (not id_doc and texto_candidato == nome_doc)
                        ):
                            el_documento = candidato
                            break
                    if not el_documento:
                        ultima_falha = "item não localizado novamente na árvore"
                    elif not self._clicar_seguro(el_documento, nome_doc):
                        ultima_falha = "clique no item da árvore não foi aceito"
                    else:
                        self._sair_iframes()
                        try:
                            texto = WebDriverWait(driver, TIMEOUT_LEITURA_DOC, poll_frequency=0.5).until(
                                lambda _: self._extrair_texto_visualizador() or False
                            )
                        except TimeoutException:
                            ultima_falha = f"visualizador sem texto após {TIMEOUT_LEITURA_DOC} segundos"
                    if texto:
                        break
                except WebDriverException as erro:
                    ultima_falha = str(erro)
                    self._sair_iframes()
                if tentativa == 0:
                    time.sleep(0.5)

            if texto:
                try:
                    resultado_cache = salvar_documento_sei_cache(
                        id_procedimento=str(id_procedimento or ""),
                        numero_processo=str(numero_processo or ""),
                        id_documento=str(id_doc),
                        nome_documento=str(nome_doc),
                        texto=texto,
                    )
                except Exception:
                    resultado_cache = {"novo": False, "alterado": False}
                documentos_lidos.append({
                    "id_documento": id_doc,
                    "nome": nome_doc,
                    "texto": texto,
                    "cache": False,
                    "cache_novo": resultado_cache.get("novo", False),
                    "cache_alterado": resultado_cache.get("alterado", False),
                })
                textos.append(
                    f"--- DOCUMENTO: {nome_doc}"
                    f"{' (Doc. SEI nº ' + id_doc + ')' if id_doc else ''} ---\n{texto}"
                )
            else:
                documentos_lidos.append({
                    "id_documento": id_doc,
                    "nome": nome_doc,
                    "texto": "",
                    "cache": False,
                })
                falhas.append(
                    f"{nome_doc or 'Documento sem título'} "
                    f"(leitura não concluída após duas tentativas: {ultima_falha})"
                )
        self._sair_iframes()
        if dados_arvore.get("erro"):
            falhas.append(f"Árvore de documentos não pôde ser lida: {dados_arvore['erro']}")
        return "\n\n".join(textos), documentos_lidos, falhas, pulados

    # ------------------------------------------------------------------
    # VARREDURA DE ATRIBUÍDOS (com leitura incremental)
    # ------------------------------------------------------------------
    def varrer_processos_atribuidos(self, limite=None, permitir_ia_externa=False,
                                    pesquisar_fontes_oficiais=False) -> Dict[str, Any]:
        if not self.esta_conectado():
            return {"sucesso": False,
                    "mensagem": "Conecte-se ao SEI pelo Chrome controlado pelo robô.",
                    "processos": [], "erros": []}
        if not self.verificar_login_realizado():
            return {"sucesso": False,
                    "mensagem": "Autentique-se no SEI pela janela do Chrome controlada pelo app.",
                    "processos": [], "erros": []}
        driver = self.driver
        url_origem = driver.current_url or ""
        resultados, erros, registros_para_ler = [], [], []
        pulados = 0
        try:
            self._sair_iframes()
            driver.get(f"{URL_SEI}controlador.php?acao=procedimento_controlar")
            time.sleep(2)
            self._fechar_overlays()
            try:
                link = WebDriverWait(driver, 6).until(
                    EC.element_to_be_clickable((By.XPATH,
                        "//a[contains(.,'atribuídos a mim') or contains(.,'Atribuídos a mim')]"))
                )
                if not self._clicar_seguro(link, "atribuídos a mim"):
                    erros.append("Não foi possível selecionar 'Atribuídos a mim' no SEI.")
                time.sleep(2)
            except TimeoutException:
                texto_tela = driver.find_element(By.TAG_NAME, "body").text or ""
                if "remover filtro de processos atribuídos a mim" not in texto_tela.casefold():
                    erros.append("A opção 'Atribuídos a mim' não pôde ser selecionada na página do SEI.")
            if not erros:
                inventario = self.indexar_processos_lista_atual()
                if not inventario.get("sucesso"):
                    erros.extend(inventario.get("erros") or
                                 [inventario.get("mensagem") or "Não foi possível indexar a lista."])
                else:
                    registros = inventario.get("processos") or []
                    try:
                        ja_integrais = set(processos_ja_lidos_integrais(inventario.get("lista_origem", "")))
                    except Exception:
                        ja_integrais = set()
                    novos = [r for r in registros if r["id_procedimento"] not in ja_integrais]
                    pulados = len(registros) - len(novos)
                    registros_para_ler = novos if limite is None else novos[:max(0, limite)]

            for registro in registros_para_ler:
                url = registro["url"]
                identificacao = (registro.get("numero_processo") or registro.get("id_procedimento")
                                 or "processo sem identificador")
                try:
                    driver.get(url)
                    time.sleep(2)
                    res = self.capturar_processo_tela_atual(
                        permitir_ia_externa=permitir_ia_externa,
                        pesquisar_fontes_oficiais=pesquisar_fontes_oficiais,
                    )
                    if res.get("sucesso"):
                        analise = res.get("analise")
                        if isinstance(analise, dict):
                            analise_com_escopo = dict(analise)
                            analise_com_escopo["escopo_leitura"] = res.get("escopo_leitura") or {}
                            analise_com_escopo["mensagem_leitura"] = res.get("mensagem", "")
                            analise_com_escopo.setdefault("numero", registro.get("numero_processo") or "")
                            analise_com_escopo["id_procedimento"] = registro.get("id_procedimento")
                            analise_com_escopo["apoio_ia"] = (
                                res.get("apoio_ia") or analise_com_escopo.get("apoio_ia") or {})
                            analise_com_escopo["fonte_ia"] = analise_com_escopo["apoio_ia"].get("provedor", "fallback")
                            analise_com_escopo["reutilizado_banco"] = bool(res.get("reutilizado_banco"))
                            resultados.append(analise_com_escopo)
                    else:
                        erros.append(f"{identificacao}: {res.get('mensagem') or 'leitura incompleta'}")
                except WebDriverException as erro:
                    erros.append(f"{identificacao}: {erro}")
        except WebDriverException as erro:
            erros.append(f"Falha ao acessar a lista de processos atribuídos: {erro}")
        finally:
            self._sair_iframes()
            if url_origem.startswith(URL_SEI) and self.esta_conectado():
                try:
                    driver.get(url_origem)
                except WebDriverException as erro:
                    erros.append(f"Não foi possível retornar à página original do SEI: {erro}")
        return {
            "sucesso": (bool(resultados) or not registros_para_ler) and not erros,
            "mensagem": (
                f"{len(resultados)} processo(s) analisado(s) de {len(registros_para_ler)} novo(s)"
                + (f" ({pulados} já integral(is) no cache)." if pulados else ".")
                if registros_para_ler or pulados
                else ("Nenhum processo encontrado em 'Atribuídos a mim'." if not erros
                      else "Não foi possível ler a lista de processos atribuídos.")
            ),
            "processos": resultados,
            "processos_pulados_cache": pulados,
            "erros": erros,
        }

    # ------------------------------------------------------------------
    # AUXILIARES DE LEITURA INTERNA
    # ------------------------------------------------------------------
    def _sair_iframes(self):
        try:
            self.driver.switch_to.default_content()
        except Exception:
            pass

    def _fechar_overlays(self):
        try:
            botoes = self.driver.find_elements(
                By.XPATH,
                "//button[contains(@class,'close')] | //a[contains(.,'Fechar')] | "
                "//a[contains(.,'OK')] | //span[contains(.,'×')]",
            )
            for b in botoes:
                if b.is_displayed():
                    self.driver.execute_script("arguments[0].click();", b)
                    time.sleep(0.2)
                    return True
        except Exception:
            pass
        return False

    def _clicar_seguro(self, elemento, descricao=""):
        try:
            elemento.click()
            return True
        except Exception:
            try:
                self.driver.execute_script("arguments[0].click();", elemento)
                return True
            except Exception:
                return False

    def _identificar_numero_tela(self) -> Optional[str]:
        driver = self.driver
        num_title = extrair_numero_processo(driver.title or "")
        if num_title:
            return num_title
        self._sair_iframes()
        try:
            driver.switch_to.frame("ifrArvore")
            for el in driver.find_elements(By.XPATH,
                                           "//a[contains(@class,'infraArvore')] | //span | //b"):
                num = extrair_numero_processo(el.text)
                if num:
                    self._sair_iframes()
                    return num
            self._sair_iframes()
        except Exception:
            self._sair_iframes()
        try:
            for fid in ["ifrVisualizacao", "ifrConteudoVisualizacao"]:
                try:
                    driver.switch_to.frame(fid)
                    el_proto = driver.find_elements(By.ID, "txtProtocolo")
                    if el_proto:
                        num = extrair_numero_processo(el_proto[0].get_attribute("value") or "")
                        if num:
                            self._sair_iframes()
                            return num
                    num_corpo = extrair_numero_processo(
                        driver.find_element(By.TAG_NAME, "body").text)
                    if num_corpo:
                        self._sair_iframes()
                        return num_corpo
                    self._sair_iframes()
                except Exception:
                    self._sair_iframes()
        except Exception:
            self._sair_iframes()
        return extrair_numero_processo(driver.current_url or "")

    def _extrair_arvore_documentos(self) -> Dict[str, Any]:
        driver = self.driver
        self._sair_iframes()
        docs, relacionados, erro_arvore = [], [], ""
        try:
            driver.switch_to.frame("ifrArvore")
            for el in driver.find_elements(By.XPATH, "//a"):
                txt = el.text.strip()
                href = el.get_attribute("href") or ""
                onclick = el.get_attribute("onclick") or ""
                anchor_id = el.get_attribute("id") or ""
                classe = el.get_attribute("class") or ""
                atributos = " ".join((href, onclick, anchor_id, classe))
                match_doc = re.search(r"(?:id_documento|documento)[^0-9]{0,20}(\d{5,10})",
                                      atributos, re.IGNORECASE)
                match_proc = re.search(r"id_procedimento(?:_relacionado)?[=/'\" :]+(\d+)",
                                       atributos, re.IGNORECASE)
                id_doc = match_doc.group(1) if match_doc else ""
                numero_rel = extrair_numero_processo(txt or "")
                if match_proc or numero_rel:
                    relacionados.append({
                        "numero": numero_rel,
                        "id_procedimento": match_proc.group(1) if match_proc else "",
                        "url": href,
                    })
                is_doc = bool(
                    id_doc
                    or "infraarvore" in classe.lower()
                    or "ancora" in atributos.lower()
                )
                if txt and is_doc:
                    assinatura = id_doc or href or onclick or anchor_id or txt
                    if not any(d["assinatura"] == assinatura for d in docs):
                        docs.append({
                            "nome": txt, "id_documento": id_doc, "href": href,
                            "onclick": onclick, "anchor_id": anchor_id,
                            "assinatura": assinatura,
                        })
            self._sair_iframes()
        except Exception as erro:
            erro_arvore = str(erro)
            self._sair_iframes()
        linhas_resumo = ["=== ÁRVORE DE DOCUMENTOS DO PROCESSO SEI ==="]
        for d in docs:
            tag_id = f" (Doc. SEI nº {d['id_documento']})" if d['id_documento'] else ""
            linhas_resumo.append(f"• {d['nome']}{tag_id}")
        return {"documentos": docs, "texto_resumo": "\n".join(linhas_resumo),
                "processos_relacionados": relacionados, "erro": erro_arvore}

    def _extrair_texto_visualizador(self) -> str:
        driver = self.driver
        self._sair_iframes()
        texto = ""
        for fid in ["ifrVisualizacao", "ifrConteudoVisualizacao", "ifrConteudo",
                    "ifrFormulario", "ifrMain"]:
            try:
                frame = driver.find_element(By.ID, fid)
                if not frame.is_displayed():
                    continue
                driver.switch_to.frame(frame)
                t = driver.find_element(By.TAG_NAME, "body").text
                if t and len(t.strip()) > len(texto):
                    texto = t.strip()
                self._sair_iframes()
            except Exception:
                self._sair_iframes()
                continue
        return texto

    def _extrair_id_procedimento(self) -> str:
        driver = self.driver
        m = re.search(r"id_procedimento=(\d+)", driver.current_url or "")
        if m:
            return m.group(1)
        try:
            el = driver.find_element(By.XPATH, "//input[@name='id_procedimento']")
            return el.get_attribute("value") or ""
        except Exception:
            return ""

    def _baixar_pdf_processo(self, id_procedimento: str) -> Optional[Path]:
        driver = self.driver
        self._sair_iframes()
        antes = set(PASTA_PDF.glob("*.pdf"))
        seletores_pdf = [
            "//img[contains(@title,'Gerar Arquivo PDF') or contains(@alt,'Gerar Arquivo PDF')]",
            "//a[contains(@title,'PDF') or contains(@title,'pdf')]",
            "//button[contains(@title,'PDF') or contains(@title,'pdf')]",
        ]
        seletores_gerar = ["//button[contains(.,'Gerar')]",
                           "//input[@type='submit' and contains(@value,'Gerar')]",
                           "//a[contains(.,'Gerar')]"]
        def _tentar():
            for sel in seletores_pdf:
                for el in driver.find_elements(By.XPATH, sel):
                    if el.is_displayed() and self._clicar_seguro(el, "PDF"):
                        time.sleep(1.5)
                        for sg in seletores_gerar:
                            for b in driver.find_elements(By.XPATH, sg):
                                if b.is_displayed() and self._clicar_seguro(b, "Gerar"):
                                    return self._esperar_download(antes, timeout=15)
            return None
        p = _tentar()
        if p:
            return p
        self._sair_iframes()
        for fid in ["ifrVisualizacao", "ifrConteudoVisualizacao", "ifrArvore"]:
            try:
                driver.switch_to.frame(fid)
                p = _tentar()
                self._sair_iframes()
                if p:
                    return p
            except Exception:
                self._sair_iframes()
        return None

    def _esperar_download(self, antes: set, timeout: int = 15) -> Optional[Path]:
        t0 = time.time()
        while time.time() - t0 < timeout:
            time.sleep(1)
            novos = [f for f in (set(PASTA_PDF.glob("*.pdf")) - antes)
                     if not f.name.endswith(".crdownload")]
            if novos:
                return novos[0]
        return None

    def _texto_pdf(self, caminho: Path) -> str:
        try:
            leitor = PdfReader(str(caminho))
            return "\n\n".join(pg.extract_text() or "" for pg in leitor.pages)
        except Exception:
            return ""

    # ------------------------------------------------------------------
    # APIs RÁPIDAS PARA CARDS (IA paralela, sem Chrome)
    # ------------------------------------------------------------------
    def consultar_ia_para_card(self, modulo: str, dados: Dict[str, Any], texto: str = "") -> Dict[str, Any]:
        return self._apoio_ia_rapido(modulo=modulo, dados=dados, texto=texto)

    def consultar_ias_em_paralelo(self, tarefas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        resultados = [None] * len(tarefas)
        try:
            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="sei-ia-card") as ex:
                futuros = {
                    ex.submit(self._apoio_ia_rapido, t.get("modulo", "card"),
                              t.get("dados", {}), t.get("texto", "")): i
                    for i, t in enumerate(tarefas)
                }
                for futuro in as_completed(futuros):
                    i = futuros[futuro]
                    try:
                        resultados[i] = futuro.result()
                    except Exception as erro:
                        resultados[i] = {
                            "modulo": tarefas[i].get("modulo", "card"), "sucesso": False,
                            "provedor": "fallback", "modelo": "", "resumo_ia": "",
                            "alertas_ia": [], "proximos_passos_ia": [],
                            "texto_bruto": "", "erro": str(erro),
                        }
        except Exception as erro:
            for i, t in enumerate(tarefas):
                if resultados[i] is None:
                    resultados[i] = {
                        "modulo": t.get("modulo", "card"), "sucesso": False,
                        "provedor": "fallback", "modelo": "", "resumo_ia": "",
                        "alertas_ia": [], "proximos_passos_ia": [],
                        "texto_bruto": "", "erro": str(erro),
                    }
        return resultados

    def gerar_minuta_processo(self, tipo_documento: str, numero_processo: str,
                              instrucoes: str = "") -> Dict[str, Any]:
        try:
            docs = obter_documentos_sei_cache(numero_processo=numero_processo, limite=200) or []
            texto = "\n\n".join(str(d.get("texto") or "") for d in docs
                                if str(d.get("texto") or "").strip())
            modelo = _selecionar_documentos_modelo(
                documentos_atuais=docs, processos_atuais=[numero_processo],
                contexto_atual=extrair_dados_locais(texto, numero_processo),
            )
            return gerar_minuta_com_ia(
                tipo_documento=tipo_documento,
                dados_processo={
                    "numero_processo": numero_processo,
                    "documentos_identificados": len(docs),
                    "documentos_com_texto": sum(1 for d in docs
                                                if str(d.get("texto") or "").strip()),
                },
                documentos_modelo=modelo,
                instrucoes_adicionais=instrucoes,
            )
        except Exception as erro:
            return {
                "tipo_documento": tipo_documento, "numero_processo": numero_processo,
                "sucesso": False, "provedor": "fallback", "modelo": "",
                "minuta": "", "exemplos_usados": [], "erro": str(erro),
            }


# ==============================================================================
# FUNÇÃO ACESSADORA DO SINGLETON
# ==============================================================================

def get_robo() -> GerenciadorSEI:
    return GerenciadorSEI.obter_instancia()


# ==============================================================================
# EXECUÇÃO STANDALONE
# ==============================================================================

if __name__ == "__main__":
    robo = get_robo()
    print("=" * 65)
    print("🚀 [ROBÔ SEI-RN] Iniciando navegador Chrome...")
    print("=" * 65)
    robo.abrir_navegador()
    print("\n👉 Faça seu login com CPF e senha na janela do Chrome.")
    print("Aguardando login...")
    while not robo.verificar_login_realizado():
        time.sleep(2)
    print("✅ Login realizado com sucesso!")
    while True:
        print("\n" + "=" * 65)
        print("🎛️ CONTROLE DO ROBÔ SEI-RN:")
        print("=" * 65)
        print("[1] ⚡ LER O PROCESSO QUE ESTÁ ABERTO NA TELA DO CHROME")
        print("[2] 🔄 Varrer automaticamente processos 'atribuídos a mim'")
        print("[S] ❌ Sair e Fechar Chrome")
        print("=" * 65)
        op = input("Escolha uma opção e pressione ENTER: ").strip().upper()
        if op in ("1", ""):
            res = robo.capturar_processo_tela_atual()
            if res.get("sucesso"):
                extra = " (reaproveitado do banco)" if res.get("reutilizado_banco") else ""
                print(f"✅ Sucesso! Processo {res['processo']} analisado.{extra} IA: {res.get('fonte_ia')}")
            else:
                print(f"⚠️ {res.get('mensagem')}")
        elif op == "2":
            res_lista = robo.varrer_processos_atribuidos()
            print(f"✅ {len(res_lista.get('processos') or [])} processos analisados. "
                  f"{res_lista.get('mensagem', '')}")
            for erro in res_lista.get("erros") or []:
                print(f"⚠️ {erro}")
        elif op == "S":
            robo.fechar_navegador()
            break