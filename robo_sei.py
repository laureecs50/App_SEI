# robo_sei.py — Robô Selenium SEI-RN
# Login manual + navegação + download PDF (URL direta ou botão) + análise IA local.
# Local: C:\App_SEI

import re
import time
from pathlib import Path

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

from banco import inicializar, ja_analisado
from analisador_sei import analisar
from utils import extrair_numero_processo

# ------------------------------------------------------------------
# CAMINHOS
# ------------------------------------------------------------------
BASE_DIR = Path(r"C:\App_SEI")
PASTA_PDF = BASE_DIR / "pdfs_processos"

if PASTA_PDF.exists() and not PASTA_PDF.is_dir():
    PASTA_PDF.unlink()
PASTA_PDF.mkdir(parents=True, exist_ok=True)

URL_SEI = "https://sei.rn.gov.br/sei/"
CPF_SERVIDOR = "01235778452"

PADROES_PROCESSO = [
    "acao=procedimento_trabalhar",
    "acao=procedimento_abrir",
    "id_procedimento",
]

# ------------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------------
def _sair_iframes(driver):
    try:
        driver.switch_to.default_content()
    except WebDriverException:
        pass


def _fechar_overlays(driver):
    """Fecha overlays/modais do SEI-RN (sparkling-modal-overlay)."""
    try:
        botoes = driver.find_elements(
            By.XPATH,
            "//div[contains(@class,'sparkling-modal')]//button"
            " | //div[contains(@class,'sparkling-modal')]//a[contains(.,'Fechar')]"
            " | //div[contains(@class,'sparkling-modal')]//a[contains(.,'OK')]"
            " | //div[contains(@class,'sparkling-modal')]//a[contains(.,'Ciente')]"
            " | //div[contains(@class,'sparkling-modal')]//span[contains(.,'×')]"
            " | //div[contains(@class,'sparkling-modal')]//span[contains(.,'X')]"
        )
        for b in botoes:
            try:
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    time.sleep(0.5)
                    return True
            except Exception:
                continue

        removido = driver.execute_script("""
            var overlays = document.querySelectorAll(
                '.sparkling-modal-overlay, [id^="divInfraSparklingModalOverlay"]'
            );
            var n = 0;
            overlays.forEach(function(o){ o.remove(); n++; });
            return n;
        """)
        if removido and removido > 0:
            print(f"   🧹 Overlay removido via JS ({removido} elemento(s)).")
            return True
    except Exception as e:
        print(f"   ⚠️ Não foi possível fechar overlay: {e}")
    return False


def _clicar_seguro(driver, elemento, descricao: str = ""):
    """Clica no elemento; se interceptado, usa JS."""
    try:
        elemento.click()
        return True
    except Exception as e:
        print(f"   ⚠️ Clique interceptado em '{descricao}': {type(e).__name__}. Tentando via JS...")
        try:
            driver.execute_script("arguments[0].click();", elemento)
            return True
        except Exception as e2:
            print(f"   ❌ Falha no clique via JS em '{descricao}': {e2}")
            return False


def _texto_pdf(caminho: Path) -> str:
    try:
        leitor = PdfReader(str(caminho))
        partes = []
        for pg in leitor.pages:
            t = pg.extract_text() or ""
            if t:
                partes.append(re.sub(r"\s+", " ", t).strip())
        return "\n\n".join(partes)
    except Exception as e:
        print(f"   ⚠️ Erro ao ler PDF: {e}")
        return ""


def _esperar_download(antes: set, timeout: int = 120) -> Path | None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(2)
        novos = [
            f for f in (set(PASTA_PDF.glob("*.pdf")) - antes)
            if not f.name.endswith(".crdownload")
        ]
        if novos:
            tam = -1
            while True:
                try:
                    atual = novos[0].stat().st_size
                except FileNotFoundError:
                    break
                if atual == tam:
                    break
                tam = atual
                time.sleep(1)
            return novos[0]
    return None


def _coletar_links(driver) -> list[str]:
    _sair_iframes(driver)
    links = []
    for padrao in PADROES_PROCESSO:
        try:
            for el in driver.find_elements(By.XPATH, f"//a[contains(@href, '{padrao}')]"):
                href = el.get_attribute("href")
                if href and href not in links:
                    links.append(href)
        except WebDriverException:
            continue
    return links


def _extrair_id_procedimento(driver, url: str) -> str | None:
    """Extrai id_procedimento da URL ou do HTML da página/iframes."""
    m = re.search(r"id_procedimento=(\d+)", url or "")
    if m:
        return m.group(1)

    try:
        el = driver.find_element(By.XPATH, "//input[@name='id_procedimento']")
        v = el.get_attribute("value")
        if v and v.isdigit():
            return v
    except WebDriverException:
        pass

    try:
        for inp in driver.find_elements(By.TAG_NAME, "input"):
            name = (inp.get_attribute("name") or "").lower()
            if "id_procedimento" in name:
                v = inp.get_attribute("value") or ""
                if v.isdigit():
                    return v
    except WebDriverException:
        pass

    try:
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        for i in range(len(iframes)):
            try:
                driver.switch_to.frame(i)
                for inp in driver.find_elements(By.TAG_NAME, "input"):
                    name = (inp.get_attribute("name") or "").lower()
                    if "id_procedimento" in name:
                        v = inp.get_attribute("value") or ""
                        if v.isdigit():
                            _sair_iframes(driver)
                            return v
                _sair_iframes(driver)
            except WebDriverException:
                _sair_iframes(driver)
                continue
    except WebDriverException:
        _sair_iframes(driver)

    return None


def _extrair_numero(driver) -> tuple[str | None, str | None]:
    """
    Retorna (numero, frame_id_onde_achou).
    Prioriza iframes do SEI; faz DEBUG mostrando o começo do body de cada frame.
    """

    def _tentar_no_frame_atual() -> str | None:
        try:
            v = driver.find_element(By.ID, "txtProtocolo").get_attribute("value")
            num = extrair_numero_processo(v)
            if num:
                return num
        except WebDriverException:
            pass

        try:
            for inp in driver.find_elements(By.TAG_NAME, "input"):
                val = inp.get_attribute("value") or ""
                num = extrair_numero_processo(val)
                if num:
                    return num
        except WebDriverException:
            pass

        try:
            for el in driver.find_elements(
                By.XPATH,
                "//*[contains(translate(text(),'PROCESSO','processo'),'processo')]"
            ):
                num = extrair_numero_processo(el.text or "")
                if num:
                    return num
        except WebDriverException:
            pass

        try:
            num = extrair_numero_processo(
                driver.find_element(By.TAG_NAME, "body").text
            )
            if num:
                return num
        except WebDriverException:
            pass

        return None

    try:
        WebDriverWait(driver, 10).until(
            lambda d: len(d.find_element(By.TAG_NAME, "body").text) > 100
        )
    except TimeoutException:
        pass

    _sair_iframes(driver)
    num = _tentar_no_frame_atual()
    if num:
        return num, "(frame principal)"

    try:
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        print(f"      🔍 {len(iframes)} iframe(s) encontrado(s). Testando cada um...")
        for i, frame in enumerate(iframes):
            try:
                fid = (
                    frame.get_attribute("id")
                    or frame.get_attribute("name")
                    or f"iframe[{i}]"
                )
                driver.switch_to.frame(frame)
                try:
                    WebDriverWait(driver, 8).until(
                        lambda d: len(d.find_element(By.TAG_NAME, "body").text) > 20
                    )
                except TimeoutException:
                    pass
                corpo = driver.find_element(By.TAG_NAME, "body").text[:200]
                print(f"      [frame {i} id={fid!r}] {corpo!r}")
                num = _tentar_no_frame_atual()
                _sair_iframes(driver)
                if num:
                    print(f"      ✅ Número encontrado no frame {i} (id={fid!r})")
                    return num, fid
            except WebDriverException as e:
                print(f"      [frame {i}] erro: {e}")
                _sair_iframes(driver)
    except WebDriverException:
        _sair_iframes(driver)

    return None, None


def _baixar_pdf_processo(driver, id_procedimento: str | None, url_original: str) -> Path | None:
    """
    Estratégia 1: navega para a URL de geração de PDF (acao=procedimento_gerar_pdf).
    Estratégia 2 (fallback): procura o botão de PDF em todos os frames.
    """
    _sair_iframes(driver)
    antes = set(PASTA_PDF.glob("*.pdf"))

    # --- Estratégia 1: URL direta de geração de PDF ---
    try:
        m_sis = re.search(r"infra_sistema=([^&]+)", url_original)
        m_uni = re.search(r"infra_unidade_atual=([^&]+)", url_original)
        m_hash = re.search(r"infra_hash=([^&]+)", url_original)

        if id_procedimento and m_sis and m_uni and m_hash:
            url_pdf = (
                f"{URL_SEI}controlador.php?acao=procedimento_gerar_pdf"
                f"&id_procedimento={id_procedimento}"
                f"&infra_sistema={m_sis.group(1)}"
                f"&infra_unidade_atual={m_uni.group(1)}"
                f"&infra_hash={m_hash.group(1)}"
            )
            print(f"      🌐 Tentando URL direta de PDF: {url_pdf[:120]}...")
            driver.get(url_pdf)
            time.sleep(3)
            _sair_iframes(driver)
            _fechar_overlays(driver)

            try:
                btn = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((
                        By.XPATH,
                        "//button[contains(.,'Gerar')] "
                        "| //input[@type='submit' and contains(@value,'Gerar')] "
                        "| //a[contains(.,'Gerar')]"
                    ))
                )
                if _clicar_seguro(driver, btn, "Gerar (URL direta)"):
                    pdf = _esperar_download(antes, timeout=120)
                    if pdf:
                        print("      ✅ PDF baixado via URL direta!")
                        return pdf
            except TimeoutException:
                pdf = _esperar_download(antes, timeout=15)
                if pdf:
                    print("      ✅ PDF baixado direto via URL!")
                    return pdf
                print("      ⚠️ URL de geração não mostrou botão 'Gerar' nem baixou PDF.")
    except Exception as e:
        print(f"      ⚠️ Erro na URL direta: {e}")

    # --- Estratégia 2: procurar botão de PDF em todos os frames ---
    _sair_iframes(driver)
    seletores_pdf = [
        "//img[contains(@title,'Gerar Arquivo PDF') or contains(@alt,'Gerar Arquivo PDF')]",
        "//img[contains(translate(@title,'PDF','pdf'),'pdf')]",
        "//img[contains(translate(@src,'PDF','pdf'),'pdf')]",
        "//a[contains(@title,'PDF') or contains(@title,'pdf')]",
        "//button[contains(@title,'PDF') or contains(@title,'pdf')]",
        "//a[contains(@href,'pdf') or contains(@onclick,'PDF')]",
    ]
    seletores_gerar = [
        "//button[contains(.,'Gerar')]",
        "//input[@type='submit' and contains(@value,'Gerar')]",
        "//a[contains(.,'Gerar')]",
    ]

    def _tentar_no_frame_atual() -> Path | None:
        for sel in seletores_pdf:
            try:
                for el in driver.find_elements(By.XPATH, sel):
                    if el.is_displayed():
                        print(f"      🎯 Botão PDF encontrado: {sel}")
                        if _clicar_seguro(driver, el, "PDF"):
                            time.sleep(2)
                            for sg in seletores_gerar:
                                try:
                                    for b in driver.find_elements(By.XPATH, sg):
                                        if b.is_displayed() and _clicar_seguro(driver, b, "Gerar"):
                                            return _esperar_download(antes)
                                except WebDriverException:
                                    continue
            except WebDriverException:
                continue
        return None

    print("      🖱️ Fallback: procurando botão de PDF nos frames...")
    pdf = _tentar_no_frame_atual()
    if pdf:
        return pdf
    _sair_iframes(driver)

    for fid in ["ifrConteudoVisualizacao", "ifrVisualizacao", "ifrConteudo", "ifrArvore",
                "ifrFormulario", "ifrMain", "ifrNavegacao"]:
        try:
            frame = driver.find_element(By.ID, fid)
            driver.switch_to.frame(frame)
            print(f"      🖱️ Tentando no frame '{fid}'...")
            pdf = _tentar_no_frame_atual()
            _sair_iframes(driver)
            if pdf:
                return pdf
        except WebDriverException:
            _sair_iframes(driver)
            continue

    print("      ⚠️ Botão de PDF não encontrado em nenhum lugar.")
    return None


# ------------------------------------------------------------------
# FLUXO PRINCIPAL
# ------------------------------------------------------------------
def iniciar_varredura_sei():
    inicializar()

    opts = webdriver.ChromeOptions()
    opts.add_argument("--start-maximized")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("prefs", {
        "download.default_directory": str(PASTA_PDF.absolute()),
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
    })

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=opts,
    )

    try:
        print("=" * 60)
        print("🚀 [ROBÔ SEI-RN] Iniciado")
        print(f"👤 CPF: {CPF_SERVIDOR}")
        print(f"📁 Projeto: {BASE_DIR}")
        print(f"📁 PDFs:    {PASTA_PDF.absolute()}")
        print("=" * 60)

        driver.get(URL_SEI)
        input("👉 Faça o LOGIN no SEI-RN e pressione ENTER aqui para continuar...")

        print("\n🧹 Verificando overlays pós-login...")
        if _fechar_overlays(driver):
            print("   ✅ Overlay tratado.")
        else:
            print("   ℹ️ Nenhum overlay encontrado.")

        # --- Controle de Processos ---
        print("\n🔄 Navegando para 'Controle de Processos'...")
        _fechar_overlays(driver)
        try:
            link = WebDriverWait(driver, 15).until(
                EC.element_to_be_clickable((
                    By.XPATH,
                    "//a[contains(@title,'Controle de Processos') "
                    "or contains(.,'Controle de Processos') "
                    "or contains(@href,'controle_processo')]"
                ))
            )
            if not _clicar_seguro(driver, link, "Controle de Processos"):
                raise RuntimeError("clique falhou")
            time.sleep(2)
            print("   ✅ Aberto.")
        except Exception:
            input("   👉 Abra 'Controle de Processos' manualmente e pressione ENTER...")

        # --- Filtro 'atribuídos a mim' ---
        print("\n🎯 Filtrando 'atribuídos a mim'...")
        _fechar_overlays(driver)
        try:
            link = WebDriverWait(driver, 15).until(
                EC.element_to_be_clickable((
                    By.XPATH,
                    "//a[contains(.,'atribuídos a mim') "
                    "or contains(.,'Atribuídos a mim') "
                    "or contains(.,'atribuidos a mim')]"
                ))
            )
            if not _clicar_seguro(driver, link, "atribuídos a mim"):
                raise RuntimeError("clique falhou")
            time.sleep(2)
            print("   ✅ Filtro aplicado.")
        except Exception:
            input("   👉 Garanta a lista 'atribuídos a mim' visível e pressione ENTER...")

        links = _coletar_links(driver)
        if not links:
            print("\n⚠️ Nenhum processo encontrado.")
            return

        print(f"\n🎯 {len(links)} processo(s) na tela.")

        novos = pulados = erros = 0
        nao_extraidos = []

        for idx, url in enumerate(links, 1):
            print(f"\n📂 [{idx}/{len(links)}] Processando...")
            try:
                driver.get(url)
                time.sleep(8.0)
                _sair_iframes(driver)
                _fechar_overlays(driver)

                id_proc = _extrair_id_procedimento(driver, url)
                if id_proc:
                    print(f"   🆔 id_procedimento: {id_proc}")
                else:
                    print("   ⚠️ id_procedimento não identificado")

                num, frame_id = _extrair_numero(driver)

                if not num:
                    try:
                        corpo = driver.find_element(By.TAG_NAME, "body").text[:400]
                    except WebDriverException:
                        corpo = "(body inacessível)"
                    print(f"   ⚠️ Número não extraído. Início do body: {corpo!r}")
                    nao_extraidos.append((url, id_proc, corpo))
                    erros += 1
                    continue
                print(f"   📋 Número: {num}  (frame: {frame_id})")

                if ja_analisado(num):
                    print("   ⏭️ Já analisado. Pulando.")
                    pulados += 1
                    continue

                # Baixa PDF (URL direta -> fallback botão)
                pdf = _baixar_pdf_processo(driver, id_proc, url)
                if not pdf:
                    print("   ⚠️ PDF não baixado. Pulando.")
                    erros += 1
                    continue

                novo_nome = PASTA_PDF / f"{num.replace('/', '_').replace('.', '_')}.pdf"
                try:
                    if pdf != novo_nome:
                        pdf.replace(novo_nome)
                        pdf = novo_nome
                except Exception:
                    pass
                print(f"   ✅ PDF: {pdf.name}")

                texto = _texto_pdf(pdf)
                if len(texto) < 100:
                    print("   ⚠️ Texto insuficiente no PDF. Pulando.")
                    erros += 1
                    continue

                print("   🤖 Analisando com IA local...")
                analisar(num, texto, pdf)
                print(f"   ✅ {num} analisado e salvo.")
                novos += 1

            except WebDriverException as e:
                print(f"   ❌ Erro no processo: {e}")
                erros += 1

        print("\n" + "=" * 60)
        print("🎉 [FINALIZADO]")
        print(f"   ✅ Novos analisados: {novos}")
        print(f"   ⏭️  Já existentes:    {pulados}")
        print(f"   ❌ Com erro:         {erros}")
        print("=" * 60)

        if nao_extraidos:
            print("\n🔎 DEBUG — processos com número não extraído:")
            for url, id_proc, corpo in nao_extraidos[:3]:
                print(f"\n   URL: {url}")
                print(f"   id_procedimento: {id_proc}")
                print(f"   Body: {corpo!r}")
            if len(nao_extraidos) > 3:
                print(f"   ... (+{len(nao_extraidos) - 3} outros)")

        print("\n👉 Agora rode: python -m streamlit run app.py")

    except KeyboardInterrupt:
        print("\n⚠️ Interrompido pelo usuário.")
    finally:
        driver.quit()
        print("Chrome fechado.")


if __name__ == "__main__":
    iniciar_varredura_sei()