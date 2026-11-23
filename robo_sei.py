# robo_sei.py — Gerenciador e Robô Selenium do SEI-RN
# Especializado em SEAD-RN e SESAP-RN (Leitura em Tela Direta + Varredura)

import re
import time
from urllib.parse import parse_qs, urljoin, urlparse
from pathlib import Path
from typing import Dict, Any, Optional, List, Callable

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

try:
    from pypdf import PdfReader
except ImportError:
    from PyPDF2 import PdfReader

from banco import (
    atualizar_leitura_processo_sei,
    inicializar,
    ja_analisado,
    salvar_indice_processo_sei,
)
from analisador_sei import analisar
from utils import extrair_numero_processo, normalizar_processo
from processos_relacionados import localizar_relacionados

# ------------------------------------------------------------------
# CONFIGURAÇÕES
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"
PASTA_PDF.mkdir(parents=True, exist_ok=True)

URL_SEI = "https://sei.rn.gov.br/sei/"


def _id_procedimento_url(url: str) -> str:
    """Extrai o ID interno do procedimento de uma URL SEI."""
    match = re.search(r"[?&]id_procedimento=(\d+)", url or "")
    return match.group(1) if match else ""


def _aba_corresponde_processo(
    aba: Dict[str, str],
    numero: str = "",
    id_procedimento: str = "",
) -> bool:
    """Confirma se uma aba SEI corresponde a um processo relacionado identificado."""
    if numero and aba.get("numero"):
        if normalizar_processo(numero) == normalizar_processo(aba["numero"]):
            return True
    return bool(id_procedimento and aba.get("id_procedimento") == id_procedimento)


# ==============================================================================
# CLASSE GERENCIADORA SINGLETON (NUNCA ABRE DUPLICATAS)
# ==============================================================================

class GerenciadorSEI:
    _instancia = None

    def __init__(self):
        self.driver: Optional[webdriver.Chrome] = None
        self.ultimo_processo_lido: Optional[Dict[str, Any]] = None
        self.status: str = "DESCONECTADO"

    @classmethod
    def obter_instancia(cls):
        if cls._instancia is None:
            cls._instancia = GerenciadorSEI()
        return cls._instancia

    def esta_conectado(self) -> bool:
        """Verifica se o navegador está aberto e respondendo."""
        if self.driver is None:
            return False
        try:
            _ = self.driver.current_url
            return True
        except Exception:
            self.driver = None
            self.status = "DESCONECTADO"
            return False

    def abrir_navegador(self) -> webdriver.Chrome:
        """
        Abre o Google Chrome no SEI-RN.
        Se já estiver aberto, apenas foca na janela e NÃO abre outra aba/janela!
        """
        if self.esta_conectado():
            self.status = "CONECTADO"
            return self.driver

        inicializar()

        opts = webdriver.ChromeOptions()
        opts.add_argument("--start-maximized")
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument("--disable-background-timer-throttling")
        opts.add_argument("--disable-renderer-backgrounding")
        opts.add_argument("--disable-backgrounding-occluded-windows")
        prefs = {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "download.default_directory": str(PASTA_PDF.absolute()),
            "download.prompt_for_download": False,
            "plugins.always_open_pdf_externally": True,
        }
        opts.add_experimental_option("prefs", prefs)
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=opts)
        self.driver.get(URL_SEI)
        self.status = "AGUARDANDO_LOGIN"
        return self.driver

    def indexar_processos_lista_atual(self) -> Dict[str, Any]:
        """Indexa apenas os processos visíveis na lista atual do Controle de Processos."""
        if not self.esta_conectado():
            return {
                "sucesso": False,
                "mensagem": "Conecte-se ao SEI pelo Chrome controlado pelo robô.",
            }

        driver = self.driver
        url_lista = driver.current_url or ""
        parametros = parse_qs(urlparse(url_lista).query)
        if (urlparse(url_lista).hostname or "").lower() != "sei.rn.gov.br":
            return {
                "sucesso": False,
                "mensagem": "Abra a lista do SEI-RN no Chrome controlado pelo robô.",
            }
        texto_tela = driver.find_element(By.TAG_NAME, "body").text or ""
        acao = (parametros.get("acao") or [""])[0]
        eh_controle = acao == "procedimento_controlar" or (
            "Processos recebidos" in texto_tela
            and "Processos gerados" in texto_tela
        )
        if not eh_controle:
            return {
                "sucesso": False,
                "mensagem": (
                    "A tela do Chrome controlado pelo robô não parece ser a lista "
                    "Controle de Processos. Abra essa lista no Chrome do robô."
                ),
            }

        marcadores = (
            "Processos recebidos",
            "Processos gerados",
            "Atribuídos a mim",
            "Visualização detalhada",
            "Ver por marcadores",
            "Ver por tipo",
            "Ver por prioridade",
        )
        secoes = [marcador for marcador in marcadores if marcador in texto_tela]
        titulo = driver.title or "Controle de Processos"
        lista_origem = f"{titulo} — {'; '.join(secoes)}".strip(" —")
        encontrados = {}
        erros = []

        for elemento in driver.find_elements(By.TAG_NAME, "a"):
            href = elemento.get_attribute("href") or ""
            url_processo = urljoin(url_lista, href) if href else ""
            id_procedimento = _id_procedimento_url(url_processo)
            onclick = elemento.get_attribute("onclick") or ""
            if not id_procedimento:
                match_id = re.search(
                    r"id_procedimento[^0-9]{0,20}(\d+)",
                    onclick,
                    re.IGNORECASE,
                )
                id_procedimento = match_id.group(1) if match_id else ""
            if not id_procedimento:
                continue
            host = (urlparse(url_processo).hostname or "").lower()
            if host and host != "sei.rn.gov.br":
                continue
            if not host:
                url_processo = (
                    f"{URL_SEI}controlador.php?acao=procedimento_trabalhar"
                    f"&id_procedimento={id_procedimento}"
                )

            texto_linha = elemento.text or ""
            try:
                linhas = elemento.find_elements(By.XPATH, "./ancestor::tr[1]")
                if linhas and linhas[0].text:
                    texto_linha = linhas[0].text
            except WebDriverException as erro:
                erros.append(
                    f"Não foi possível ler a linha do procedimento {id_procedimento}: {erro}"
                )
            numero = extrair_numero_processo(texto_linha) or ""
            encontrados.setdefault(
                id_procedimento,
                {
                    "id_procedimento": id_procedimento,
                    "numero_processo": numero,
                    "url": url_processo,
                },
            )

        registros = list(encontrados.values())
        for registro in registros:
            salvar_indice_processo_sei(
                id_procedimento=registro["id_procedimento"],
                numero_processo=registro["numero_processo"],
                lista_origem=lista_origem,
            )

        return {
            "sucesso": True,
            "lista_origem": lista_origem,
            "processos": registros,
            "quantidade": len(registros),
            "sem_numero": sum(not registro["numero_processo"] for registro in registros),
            "erros": erros,
        }

    def ler_processos_lista_atual(
        self,
        progresso: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """Lê os processos da lista atual e sinaliza cobertura incompleta."""
        inventario = self.indexar_processos_lista_atual()
        if not inventario.get("sucesso"):
            return inventario
        registros = inventario["processos"]
        if not registros:
            return {
                **inventario,
                "sucesso": False,
                "mensagem": "Nenhum link de processo foi encontrado na lista carregada.",
                "resultados": [],
            }

        driver = self.driver
        url_lista = driver.current_url
        resultados = []
        falhas = []
        try:
            for indice, registro in enumerate(registros, 1):
                url_processo = registro["url"]
                resultado = {
                    "numero_processo": registro["numero_processo"],
                    "id_procedimento": registro["id_procedimento"],
                    "sucesso": False,
                    "mensagem": "",
                    "documentos_lidos": 0,
                    "documentos_identificados": 0,
                    "falhas_leitura": [],
                }
                try:
                    driver.get(url_processo)
                    WebDriverWait(driver, 15).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body"))
                    )
                    leitura = self.capturar_processo_tela_atual(
                        permitir_ia_externa=False,
                        pesquisar_fontes_oficiais=False,
                        ler_abas_relacionadas=False,
                    )
                    escopo = leitura.get("escopo_leitura") or {}
                    analise = leitura.get("analise") or {}
                    orientacao = analise.get("orientacao") or {}
                    ia_resultado = analise.get("ia") or {}
                    acao = orientacao.get("acao_recomendada") or {}
                    resultado["documentos_lidos"] = escopo.get("documentos_lidos", 0)
                    resultado["documentos_identificados"] = escopo.get(
                        "documentos_identificados", 0
                    )
                    resultado["falhas_leitura"] = (
                        escopo.get("falhas_leitura")
                        or leitura.get("falhas_leitura")
                        or []
                    )
                    resultado["sucesso"] = bool(
                        leitura.get("sucesso")
                        and escopo.get("sem_falhas_detectadas")
                    )
                    resultado["mensagem"] = leitura.get("mensagem", "")
                    resultado["numero_processo"] = (
                        leitura.get("processo") or resultado["numero_processo"]
                    )
                    resultado["resumo"] = ia_resultado.get("resumo") or (
                        "A análise não gerou resumo; confira os documentos do processo."
                    )
                    resultado["contexto_modelo"] = ia_resultado.get(
                        "contexto_modelo", {}
                    )
                    resultado["cobertura_leitura"] = ia_resultado.get(
                        "cobertura_leitura", {}
                    )
                    resultado["proxima_acao"] = (
                        acao.get("descricao")
                        or ia_resultado.get("proximos_passos")
                        or "Providência não identificada automaticamente; revisar os autos."
                    )
                    resultado["destino_sugerido"] = (
                        orientacao.get("unidade_destino")
                        or analise.get("unidade_destino")
                        or "Destino não identificado; confirmar competência no SEI-RN."
                    )
                    if not resultado["sucesso"]:
                        if not resultado["falhas_leitura"]:
                            resultado["falhas_leitura"] = [
                                resultado["mensagem"] or "Leitura integral não confirmada."
                            ]
                        motivo = "; ".join(resultado["falhas_leitura"])
                        falhas.append(
                            f"{registro['numero_processo'] or registro['id_procedimento']}: {motivo}"
                        )
                except WebDriverException as erro:
                    resultado["mensagem"] = f"Falha de navegação/leitura: {erro}"
                    resultado["falhas_leitura"] = [resultado["mensagem"]]
                    falhas.append(
                        f"{registro['numero_processo'] or registro['id_procedimento']}: "
                        f"{resultado['mensagem']}"
                    )

                try:
                    driver.get(url_lista)
                    WebDriverWait(driver, 15).until(
                        EC.presence_of_element_located((By.TAG_NAME, "body"))
                    )
                except WebDriverException as erro:
                    resultado["sucesso"] = False
                    resultado["mensagem"] = (
                        f"{resultado['mensagem']} Falha ao retornar à lista: {erro}"
                    ).strip()
                    resultado["falhas_leitura"].append(
                        f"Não foi possível restaurar a lista: {erro}"
                    )
                    falhas.append(
                        f"Não foi possível restaurar a lista do Controle de Processos: {erro}"
                    )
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
                    status_leitura=(
                        "INTEGRAL"
                        if resultado["sucesso"]
                        else "PARCIAL"
                        if resultado["documentos_lidos"]
                        else "FALHA"
                    ),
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
                falhas.append(
                    f"Não foi possível confirmar o retorno à lista do SEI-RN: {erro}"
                )

        total_sucesso = sum(item["sucesso"] for item in resultados)
        houve_erro_indexacao = bool(inventario.get("erros"))
        return {
            **inventario,
            "resultados": resultados,
            "lidos_com_sucesso": total_sucesso,
            "falhas_leitura": falhas,
            "sucesso": (
                len(resultados) == len(registros)
                and not falhas
                and not houve_erro_indexacao
            ),
            "mensagem": (
                f"Leitura integral confirmada em {total_sucesso} de {len(registros)} "
                f"processo(s) identificados; "
                f"{sum(item['documentos_lidos'] for item in resultados)} documento(s) "
                "tiveram texto extraído. Confira lacunas, destino sugerido e próxima "
                "ação antes de tramitar."
            ),
        }

    def fechar_navegador(self):
        """Fecha o navegador e limpa a sessão."""
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
        self.driver = None
        self.status = "DESCONECTADO"

    def verificar_login_realizado(self) -> bool:
        """Checa se o usuário já fez o login com senha no SEI."""
        if not self.esta_conectado():
            return False
        try:
            url = self.driver.current_url or ""
            if "acao=login" not in url and ("sei.rn.gov.br" in url):
                # Se encontrar menu ou elementos pós-login
                for termo in ["Controle de Processos", "Pesquisa", "Iniciar Processo", "divUsuario"]:
                    if termo in self.driver.page_source:
                        self.status = "CONECTADO"
                        return True
        except Exception:
            pass
        return False

    def capturar_processo_tela_atual(
        self,
        permitir_ia_externa: bool = False,
        pesquisar_fontes_oficiais: bool = False,
        ler_abas_relacionadas: bool = False,
    ) -> Dict[str, Any]:
        """
        Lê o processo aberto na janela Selenium e seus documentos acessíveis.
        Processos vinculados podem ser abertos temporariamente em abas próprias;
        nenhuma ação de edição, assinatura ou tramitação é executada.
        """
        if not self.esta_conectado():
            return {"sucesso": False, "mensagem": "O navegador Chrome não está aberto. Clique em 'Conectar ao SEI' primeiro."}

        driver = self.driver

        try:
            self._sair_iframes()
            self._fechar_overlays()
            num_proc = self._identificar_numero_tela()
            if not num_proc:
                return {
                    "sucesso": False,
                    "mensagem": "Nenhum processo foi identificado na tela atual. Abra um processo no SEI e tente novamente.",
                }

            janela_origem = driver.current_window_handle
            abas_sei_iniciais = []
            falhas_leitura = []
            if ler_abas_relacionadas:
                for handle in list(driver.window_handles):
                    if handle == janela_origem:
                        continue
                    try:
                        driver.switch_to.window(handle)
                        url_aba = driver.current_url or ""
                        if (urlparse(url_aba).hostname or "").lower() != "sei.rn.gov.br":
                            continue
                        titulo_aba = driver.title or ""
                        abas_sei_iniciais.append({
                            "handle": handle,
                            "url": url_aba,
                            "numero": extrair_numero_processo(f"{titulo_aba} {url_aba}") or "",
                            "id_procedimento": _id_procedimento_url(url_aba),
                        })
                    except WebDriverException as erro:
                        falhas_leitura.append(
                            f"Não foi possível verificar uma aba aberta: {erro}"
                        )
                driver.switch_to.window(janela_origem)

            id_procedimento_raiz = self._extrair_id_procedimento()
            fila = [{
                "numero": num_proc,
                "id_procedimento": id_procedimento_raiz,
                "url": driver.current_url,
            }]
            visitados = set()
            textos = []
            documentos_lidos = []
            total_documentos_identificados = 0
            processos_identificados = []
            processos_lidos = set()
            processos_nao_abertos = []
            abas_adicionais_lidas = []
            abas_adicionais_lidas_handles = set()
            primeiro_pdf = None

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

                janela_processo = janela_origem
                abriu_aba = False
                usou_aba_existente = False
                if item.get("window_handle"):
                    try:
                        if item["window_handle"] not in driver.window_handles:
                            raise WebDriverException("A aba relacionada foi fechada.")
                        driver.switch_to.window(item["window_handle"])
                        if (urlparse(driver.current_url or "").hostname or "").lower() != "sei.rn.gov.br":
                            raise WebDriverException("A aba não pertence ao domínio oficial do SEI-RN.")
                        janela_processo = item["window_handle"]
                        usou_aba_existente = True
                        WebDriverWait(driver, 15).until(
                            EC.presence_of_element_located((By.TAG_NAME, "body"))
                        )
                    except WebDriverException as erro:
                        falhas_leitura.append(
                            f"Processo relacionado {numero_item or item.get('id_procedimento')}: "
                            f"não foi possível usar a aba aberta ({erro})"
                        )
                        driver.switch_to.window(janela_origem)
                        continue
                elif item.get("id_procedimento") and item.get("id_procedimento") != id_procedimento_raiz:
                    try:
                        handles_antes = set(driver.window_handles)
                        url_link = item.get("url") or ""
                        url_processo = (
                            urljoin(URL_SEI, url_link)
                            if url_link.startswith("/")
                            else url_link
                        )
                        if not url_processo.startswith("http") or "controlador.php" not in url_processo:
                            url_processo = (
                            f"{URL_SEI}controlador.php?acao=procedimento_trabalhar"
                            f"&id_procedimento={item['id_procedimento']}"
                            )
                        driver.execute_script("window.open(arguments[0], '_blank');", url_processo)
                        WebDriverWait(driver, 10).until(
                            lambda navegador: len(navegador.window_handles) > len(handles_antes)
                        )
                        janela_processo = next(
                            handle for handle in driver.window_handles
                            if handle not in handles_antes
                        )
                        driver.switch_to.window(janela_processo)
                        abriu_aba = True
                        WebDriverWait(driver, 15).until(
                            EC.presence_of_element_located((By.TAG_NAME, "body"))
                        )
                    except Exception as erro:
                        falhas_leitura.append(
                            f"Processo relacionado {numero_item or item['id_procedimento']}: não foi possível abrir ({erro})"
                        )
                        processos_nao_abertos.append(
                            f"{numero_item or item['id_procedimento']} (não acessível na sessão atual)"
                        )
                        if abriu_aba:
                            driver.close()
                        driver.switch_to.window(janela_origem)
                        continue

                try:
                    self._sair_iframes()
                    numero_lido = self._identificar_numero_tela() or numero_item
                    dados_arvore = self._extrair_arvore_documentos()
                    total_documentos_identificados += len(dados_arvore.get("documentos", []))
                    texto_visualizacao = self._extrair_texto_visualizador()
                    texto_docs, lidos, falhas = self._ler_todos_documentos_arvore(dados_arvore)
                    for documento in lidos:
                        documento["processo"] = numero_lido
                    documentos_lidos.extend(lidos)
                    falhas_leitura.extend(
                        f"Processo {numero_lido}: {falha}" for falha in falhas
                    )

                    partes = [
                        f"PROCESSO SEI: {numero_lido}",
                        dados_arvore.get("texto_resumo", ""),
                        texto_visualizacao,
                        texto_docs,
                    ]
                    texto_processo = "\n\n".join(parte for parte in partes if parte.strip())
                    textos.append(texto_processo)
                    processos_identificados.append(numero_lido)
                    processos_lidos.add(numero_lido)

                    for relacionado in dados_arvore.get("processos_relacionados", []):
                        numero_rel = relacionado.get("numero")
                        id_rel = relacionado.get("id_procedimento")
                        if numero_rel and numero_rel not in processos_identificados:
                            processos_identificados.append(numero_rel)
                        if (
                            id_rel
                            and id_rel != item.get("id_procedimento")
                            and id_rel not in visitados
                            and numero_rel not in processos_lidos
                        ):
                            aba_existente = next(
                                (
                                    aba for aba in abas_sei_iniciais
                                    if aba["handle"] not in abas_adicionais_lidas_handles
                                    and _aba_corresponde_processo(aba, numero_rel or "", id_rel or "")
                                ),
                                None,
                            )
                            href = relacionado.get("url") or (
                                f"{URL_SEI}controlador.php?acao=procedimento_trabalhar"
                                f"&id_procedimento={id_rel}"
                            )
                            item_fila = {
                                "numero": numero_rel or id_rel,
                                "id_procedimento": id_rel,
                                "url": href,
                            }
                            if aba_existente:
                                item_fila["window_handle"] = aba_existente["handle"]
                            fila.append(item_fila)
                        elif numero_rel and not id_rel and numero_rel != numero_lido:
                            processos_nao_abertos.append(
                                f"{numero_rel} (número localizado, sem link/ID navegável)"
                            )

                    for num_rel in localizar_relacionados(texto_processo, numero_lido):
                        if num_rel not in processos_identificados:
                            processos_identificados.append(num_rel)
                        if (
                            num_rel != numero_lido
                            and num_rel not in processos_lidos
                            and num_rel not in [p.get("numero") for p in fila]
                        ):
                            processos_nao_abertos.append(
                                f"{num_rel} (menção textual; vínculo e acesso não confirmados)"
                            )

                    if not primeiro_pdf and len(texto_processo.strip()) < 300:
                        primeiro_pdf = self._baixar_pdf_processo(
                            item.get("id_procedimento") or ""
                        )
                        if primeiro_pdf:
                            texto_pdf = self._texto_pdf(primeiro_pdf)
                            if texto_pdf:
                                textos.append(
                                    f"PROCESSO SEI: {numero_lido} — texto extraído do PDF\n{texto_pdf}"
                                )
                    if usou_aba_existente:
                        abas_adicionais_lidas.append(numero_lido)
                        abas_adicionais_lidas_handles.add(janela_processo)
                finally:
                    if abriu_aba:
                        driver.close()
                    if abriu_aba or usou_aba_existente:
                        driver.switch_to.window(janela_origem)

            texto_completo = "\n\n".join(texto for texto in textos if texto.strip())
            if len(texto_completo.strip()) < 40:
                return {
                    "sucesso": False,
                    "mensagem": (
                        f"Processo {num_proc} localizado, mas não foi possível extrair texto suficiente. "
                        f"Documentos com falha: {len(falhas_leitura)}."
                    ),
                    "falhas_leitura": falhas_leitura,
                }

            ids_processos = sorted(processos_lidos)
            processo_raiz_normalizado = normalizar_processo(num_proc)
            relacionados_confirmados = sorted(
                processo for processo in processos_lidos
                if processo != processo_raiz_normalizado
            )
            documentos_unicos = {
                (doc.get("id_documento"), doc.get("nome"), doc.get("processo"))
                for doc in documentos_lidos
            }
            documentos_sei = [
                {"id_documento": doc_id, "nome": titulo, "processo": processo}
                for doc_id, titulo, processo in documentos_unicos
                if doc_id or titulo
            ]
            if not total_documentos_identificados:
                falhas_leitura.append("Nenhum documento foi identificado na árvore deste processo.")
            escopo = {
                "sem_falhas_detectadas": not falhas_leitura and not processos_nao_abertos,
                "processos_identificados": sorted(set(processos_identificados)),
                "processos_lidos": ids_processos,
                "referencias_a_processos_localizadas": sorted(set(processos_identificados)),
                "documentos_identificados": total_documentos_identificados,
                "documentos_lidos": len([d for d in documentos_lidos if d.get("texto")]),
                "falhas_leitura": falhas_leitura,
                "processos_nao_abertos": sorted(set(processos_nao_abertos)),
                "abas_adicionais_lidas": sorted(set(abas_adicionais_lidas)),
                "abas_sei_verificadas": len(abas_sei_iniciais),
                "observacao": (
                    "A leitura cobre documentos acessíveis na sessão atual. Abas adicionais "
                    "só foram lidas quando o processo estava vinculado na árvore do SEI. "
                    "Confira a árvore e os itens não acessados antes de usar a minuta."
                ),
            }
            res_analise = analisar(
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
            )
            self.ultimo_processo_lido = res_analise

            mensagem = (
                f"Leitura finalizada para {len(ids_processos)} processo(s): "
                f"{len(documentos_sei)} documento(s) identificados, "
                f"{escopo['documentos_lidos']} com texto extraído."
            )
            if not escopo["sem_falhas_detectadas"]:
                mensagem += " Há documentos ou processos não acessados; confira o relatório de cobertura."
            return {
                "sucesso": True,
                "processo": num_proc,
                "analise": res_analise,
                "mensagem": mensagem,
                "escopo_leitura": escopo,
            }

        except Exception as e:
            return {"sucesso": False, "mensagem": f"Erro durante a leitura do processo: {e}"}

    def varrer_processos_atribuidos(
        self,
        limite: int = 15,
        permitir_ia_externa: bool = False,
        pesquisar_fontes_oficiais: bool = False,
    ) -> List[Dict[str, Any]]:
        """Varre os processos da caixa 'atribuídos a mim'."""
        if not self.esta_conectado():
            return []

        driver = self.driver
        resultados = []

        try:
            self._sair_iframes()
            # Navega para o controle de processos
            driver.get(f"{URL_SEI}controlador.php?acao=procedimento_controlar")
            time.sleep(2)
            self._fechar_overlays()

            # Clica em 'atribuídos a mim' se existir
            try:
                link = WebDriverWait(driver, 6).until(
                    EC.element_to_be_clickable((By.XPATH, "//a[contains(.,'atribuídos a mim') or contains(.,'Atribuídos a mim')]"))
                )
                self._clicar_seguro(link, "atribuídos a mim")
                time.sleep(2)
            except Exception:
                pass

            # Coleta links de processos
            links = []
            for padrao in ["acao=procedimento_trabalhar", "acao=procedimento_abrir", "id_procedimento"]:
                for el in driver.find_elements(By.XPATH, f"//a[contains(@href, '{padrao}')]"):
                    href = el.get_attribute("href")
                    if href and href not in links:
                        links.append(href)

            # Processa cada um até o limite
            for url in links[:limite]:
                try:
                    driver.get(url)
                    time.sleep(2)
                    res = self.capturar_processo_tela_atual(
                        permitir_ia_externa=permitir_ia_externa,
                        pesquisar_fontes_oficiais=pesquisar_fontes_oficiais,
                    )
                    if res.get("sucesso"):
                        resultados.append(res["analise"])
                except Exception:
                    continue

        except Exception:
            pass

        return resultados

    # ------------------------------------------------------------------
    # MÉTODOS AUXILIARES DE LEITURA INTERNA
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
                "//button[contains(@class,'close')] | //a[contains(.,'Fechar')] | //a[contains(.,'OK')] | //span[contains(.,'×')]",
            )
            for b in botoes:
                if b.is_displayed():
                    self.driver.execute_script("arguments[0].click();", b)
                    time.sleep(0.2)
                    return True
        except Exception:
            pass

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
        """Tenta identificar o número do processo SEI em vários locais da tela."""
        driver = self.driver

        # 1. No título da aba do navegador (ex: SEI - 00610023.001234/2024-56)
        num_title = extrair_numero_processo(driver.title or "")
        if num_title:
            return num_title

        # 2. No frame da árvore (ifrArvore)
        self._sair_iframes()
        try:
            driver.switch_to.frame("ifrArvore")
            # Procura nós da árvore
            for el in driver.find_elements(By.XPATH, "//a[contains(@class,'infraArvore')] | //span | //b"):
                num = extrair_numero_processo(el.text)
                if num:
                    self._sair_iframes()
                    return num
            self._sair_iframes()
        except Exception:
            self._sair_iframes()

        # 3. No visualizador (txtProtocolo ou corpo)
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
                    num_corpo = extrair_numero_processo(driver.find_element(By.TAG_NAME, "body").text)
                    if num_corpo:
                        self._sair_iframes()
                        return num_corpo
                    self._sair_iframes()
                except Exception:
                    self._sair_iframes()
        except Exception:
            self._sair_iframes()

        # 4. Na URL
        return extrair_numero_processo(driver.current_url or "")

    def _extrair_arvore_documentos(self) -> Dict[str, Any]:
        """Inventaria documentos e vínculos de processos visíveis na árvore do SEI."""
        driver = self.driver
        self._sair_iframes()
        docs = []
        relacionados = []
        erro_arvore = ""

        try:
            driver.switch_to.frame("ifrArvore")
            elementos = driver.find_elements(By.XPATH, "//a")
            for el in elementos:
                txt = el.text.strip()
                href = el.get_attribute("href") or ""
                onclick = el.get_attribute("onclick") or ""
                anchor_id = el.get_attribute("id") or ""
                classe = el.get_attribute("class") or ""
                atributos = " ".join((href, onclick, anchor_id, classe))
                match_doc = re.search(
                    r"(?:id_documento|documento)[^0-9]{0,20}(\d{5,10})",
                    atributos,
                    re.IGNORECASE,
                )
                match_proc = re.search(
                    r"id_procedimento(?:_relacionado)?[=/'\" :]+(\d+)",
                    atributos,
                    re.IGNORECASE,
                )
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
                    or "id_documento" in atributos.lower()
                    or "ancora" in atributos.lower()
                    or "documento" in atributos.lower()
                )
                if txt and is_doc:
                    assinatura = id_doc or href or onclick or anchor_id or txt
                    if not any(d["assinatura"] == assinatura for d in docs):
                        docs.append({
                            "nome": txt,
                            "id_documento": id_doc,
                            "href": href,
                            "onclick": onclick,
                            "anchor_id": anchor_id,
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

        return {
            "documentos": docs,
            "texto_resumo": "\n".join(linhas_resumo),
            "processos_relacionados": relacionados,
            "erro": erro_arvore,
        }

    def _extrair_texto_visualizador(self) -> str:
        """Extrai o texto do frame de visualização direito (documento atualmente em tela)."""
        driver = self.driver
        self._sair_iframes()
        texto = ""

        for fid in ["ifrVisualizacao", "ifrConteudoVisualizacao", "ifrConteudo", "ifrFormulario", "ifrMain"]:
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

    def _ler_todos_documentos_arvore(
        self,
        dados_arvore: Dict[str, Any],
    ) -> tuple[str, List[Dict[str, Any]], List[str]]:
        """Tenta abrir cada documento inventariado e registra falhas de extração."""
        driver = self.driver
        docs = dados_arvore.get("documentos", [])
        textos = []
        documentos_lidos = []
        falhas = []

        for doc in docs:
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
                    texto = candidato.text.strip()
                    atributos = " ".join((href, onclick, anchor_id))
                    if (
                        (doc.get("id_documento") and doc["id_documento"] in atributos)
                        or (assinatura and assinatura in atributos)
                        or (not doc.get("id_documento") and texto == doc["nome"])
                    ):
                        el_documento = candidato
                        break
                if not el_documento or not self._clicar_seguro(el_documento, doc["nome"]):
                    falhas.append(f"{doc['nome']} (não foi possível abrir o item da árvore)")
                    self._sair_iframes()
                    continue
                self._sair_iframes()
                try:
                    texto = WebDriverWait(
                        driver,
                        15,
                        poll_frequency=0.25,
                    ).until(
                        lambda _: self._extrair_texto_visualizador() or False
                    )
                except TimeoutException:
                    texto = ""
                documentos_lidos.append({
                    "id_documento": doc.get("id_documento") or "",
                    "nome": doc["nome"],
                    "texto": texto,
                })
                if texto:
                    textos.append(
                        f"--- DOCUMENTO: {doc['nome']}"
                        f"{' (Doc. SEI nº ' + doc['id_documento'] + ')' if doc.get('id_documento') else ''} ---\n"
                        f"{texto}"
                    )
                else:
                    falhas.append(
                        f"{doc['nome']} (documento aberto, mas texto não extraído em até 15 segundos)"
                    )
            except Exception as erro:
                self._sair_iframes()
                falhas.append(f"{doc.get('nome') or 'Documento sem título'} ({erro})")
                continue

        self._sair_iframes()
        if dados_arvore.get("erro"):
            falhas.append(f"Árvore de documentos não pôde ser lida: {dados_arvore['erro']}")
        return "\n\n".join(textos), documentos_lidos, falhas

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
        seletores_gerar = [
            "//button[contains(.,'Gerar')]",
            "//input[@type='submit' and contains(@value,'Gerar')]",
            "//a[contains(.,'Gerar')]",
        ]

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
            novos = [f for f in (set(PASTA_PDF.glob("*.pdf")) - antes) if not f.name.endswith(".crdownload")]
            if novos:
                return novos[0]
        return None

    def _texto_pdf(self, caminho: Path) -> str:
        try:
            leitor = PdfReader(str(caminho))
            partes = [pg.extract_text() or "" for pg in leitor.pages]
            return "\n\n".join(partes)
        except Exception:
            return ""


# ==============================================================================
# FUNÇÃO ACESSADORA DO SINGLETON
# ==============================================================================

def get_robo() -> GerenciadorSEI:
    """Retorna a instância única do robô SEI-RN."""
    return GerenciadorSEI.obter_instancia()


# ==============================================================================
# EXECUÇÃO STANDALONE EM TERMINAL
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
        if op == "1" or op == "":
            res = robo.capturar_processo_tela_atual()
            if res.get("sucesso"):
                print(f"✅ Sucesso! Processo {res['processo']} analisado.")
            else:
                print(f"⚠️ {res.get('mensagem')}")
        elif op == "2":
            res_lista = robo.varrer_processos_atribuidos()
            print(f"✅ {len(res_lista)} processos analisados.")
        elif op == "S":
            robo.fechar_navegador()
            break
