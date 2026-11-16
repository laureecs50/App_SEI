# robo_sei.py — Robô Selenium SEI-RN (Versão Definitiva)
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
# CAMINHOS E CONFIGURAÇÕES
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
PASTA_PDF = BASE_DIR / "pdfs_processos"

if PASTA_PDF.exists() and not PASTA_PDF.is_dir():
    PASTA_PDF.unlink()
PASTA_PDF.mkdir(parents=True, exist_ok=True)

URL_SEI = "https://sei.rn.gov.br/sei/"

PADROES_PROCESSO = [
    "acao=procedimento_trabalhar",
    "acao=procedimento_abrir",
    "id_procedimento",
]

# ------------------------------------------------------------------
# FUNÇÕES AUXILIARES
# ------------------------------------------------------------------
def _sair_iframes(driver):
    try:
        driver.switch_to.default_content()
    except WebDriverException:
        pass

def _fechar_overlays(driver):
    try:
        botoes = driver.find_elements(
            By.XPATH,
            "//button[contains(@class,'close')] | //a[contains(.,'Fechar')] | "
            "//a[contains(.,'OK')] | //a[contains(.,'Ciente')] | //span[contains(.,'×')]"
        )
        for b in botoes:
            if b.is_displayed():
                driver.execute_script("arguments[0].click();", b)
                time.sleep(0.5)
                return True
    except Exception:
        pass
    
    try:
        driver.execute_script("""
            var overlays = document.querySelectorAll('.sparkling-modal-overlay, [id^="divInfraSparklingModalOverlay"]');
            overlays.forEach(function(o){ o.remove(); });
        """)
    except Exception:
        pass

def _clicar_seguro(driver, elemento, descricao=""):
    try:
        elemento.click()
        return True
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", elemento)
            return True
        except Exception as e:
            print(f"   ❌ Falha ao clicar em '{descricao}': {e}")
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
        novos = [f for f in (set(PASTA_PDF.glob("*.pdf")) - antes) if not f.name.endswith(".crdownload")]
        if novos:
            novo_arquivo = novos[0]
            tam_anterior = -1
            while True:
                try:
                    tam_atual = novo_arquivo.stat().st_size
                except FileNotFoundError:
                    break
                if tam_atual == tam_anterior:
                    return novo_arquivo
                tam_anterior = tam_atual
                time.sleep(1)
    return None

def _coletar_links(driver) -> list[str]:
    _sair_iframes(driver)
    links = []
    for padrao in PADROES_PROCESSO:
        try:
            elementos = driver.find_elements(By.XPATH, f"//a[contains(@href, '{padrao}')]")
            for el in elementos:
                href = el.get_attribute("href")
                if href and href not in links:
                    links.append(href)
        except WebDriverException:
            continue
    return links

def _extrair_id_procedimento(driver, url: str) -> str | None:
    m = re.search(r"id_procedimento=(\d+)", url or "")
    if m: return m.group(1)
    try:
        el = driver.find_element(By.XPATH, "//input[@name='id_procedimento']")
        v = el.get_attribute("value")
        if v and v.isdigit(): return v
    except WebDriverException:
        pass
    return None

def _extrair_numero(driver) -> tuple[str | None, str | None]:
    def _tentar_no_frame_atual() -> str | None:
        try:
            v = driver.find_element(By.ID, "txtProtocolo").get_attribute("value")
            num = extrair_numero_processo(v)
            if num: return num
        except WebDriverException: pass

        try:
            for inp in driver.find_elements(By.TAG_NAME, "input"):
                val = inp.get_attribute("value") or ""
                num = extrair_numero_processo(val)
                if num: return num
        except WebDriverException: pass

        try:
            num = extrair_numero_processo(driver.find_element(By.TAG_NAME, "body").text)
            if num: return num
        except WebDriverException: pass
        return None

    try:
        WebDriverWait(driver, 10).until(lambda d: len(d.find_element(By.TAG_NAME, "body").text) > 100)
    except TimeoutException:
        pass

    _sair_iframes(driver)
    num = _tentar_no_frame_atual()
    if num: return num, "(frame principal)"

    try:
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        for i, frame in enumerate(iframes):
            try:
                driver.switch_to.frame(frame)
                num = _tentar_no_frame_atual()
                _sair_iframes(driver)
                if num: return num, f"iframe[{i}]"
            except WebDriverException:
                _sair_iframes(driver)
    except WebDriverException:
        _sair_iframes(driver)
    return None, None

def _baixar_pdf_processo(driver, id_procedimento: str | None, url_original: str) -> Path | None:
    _sair_iframes(driver)
    antes = set(PASTA_PDF.glob("*.pdf"))

    seletores_pdf = [
        "//img[contains(@title,'Gerar Arquivo PDF') or contains(@alt,'Gerar Arquivo PDF')]",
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
                        print(f"      🎯 Botão PDF encontrado.")
                        if _clicar_seguro(driver, el, "PDF"):
                            time.sleep(2)
                            for sg in seletores_gerar:
                                for b in driver.find_elements(By.XPATH, sg):
                                    if b.is_displayed() and _clicar_seguro(driver, b, "Gerar"):
                                        return _esperar_download(antes)
            except WebDriverException:
                continue
        return None

    pdf = _tentar_no_frame_atual()
    if pdf: return pdf
    _sair_iframes(driver)

    for fid in ["ifrConteudoVisualizacao", "ifrVisualizacao", "ifrConteudo", "ifrArvore", "ifrFormulario", "ifrMain"]:
        try:
            frame = driver.find_element(By.ID, fid)
            driver.switch_to.frame(frame)
            pdf = _tentar_no_frame_atual()
            _sair_iframes(driver)
            if pdf: return pdf
        except WebDriverException:
            _sair_iframes(driver)
            continue

    return None

# ------------------------------------------------------------------
# FLUXO PRINCIPAL
# ------------------------------------------------------------------
def iniciar_varredura_sei():
    inicializar()

    opts = webdriver.ChromeOptions()
    opts.add_argument("--start-maximized")
    opts.add_argument("--disable-blink-features=AutomationControlled") 
    
    prefs = {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
        "download.default_directory": str(PASTA_PDF.absolute()),
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
    }
    opts.add_experimental_option("prefs", prefs)
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)

    try:
        print("=" * 60)
        print("🚀 [ROBÔ SEI-RN] Iniciado")
        print(f"📁 PDFs serão salvos em: {PASTA_PDF.absolute()}")
        print("=" * 60)

        driver.get(URL_SEI)
        
        print("\n" + "="*50)
        print("👉 FAÇA O LOGIN NO SEI-RN (na janela do Chrome que abriu)")
        print("1. Digite seu CPF e senha.")
        print("2. Resolva o Captcha (se houver).")
        print("3. Espere a tela inicial do SEI carregar completamente.")
        print("="*50)
        
        input("👉 SÓ QUANDO ESTIVER NA TELA INICIAL DO SEI, aperte ENTER aqui...")
        
        time.sleep(5)
        _fechar_overlays(driver)

        print("\n🔄 Navegando para 'Controle de Processos'...")
        try:
            link = WebDriverWait(driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@title,'Controle de Processos') or contains(.,'Controle de Processos')]"))
            )
            _clicar_seguro(driver, link, "Controle de Processos")
            time.sleep(2)
        except Exception:
            input("   👉 Abra 'Controle de Processos' manualmente e pressione ENTER...")

        print("\n🎯 Filtrando 'atribuídos a mim'...")
        _fechar_overlays(driver)
        try:
            link = WebDriverWait(driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(.,'atribuídos a mim') or contains(.,'Atribuídos a mim')]"))
            )
            _clicar_seguro(driver, link, "atribuídos a mim")
            time.sleep(2)
        except Exception:
            input("   👉 Garanta a lista 'atribuídos a mim' visível e pressione ENTER...")

        links = _coletar_links(driver)
        if not links:
            print("\n⚠️ Nenhum processo encontrado.")
            return

        print(f"\n🎯 {len(links)} processo(s) encontrado(s).")

        novos = pulados = erros = 0

        for idx, url in enumerate(links, 1):
            print(f"\n📂 [{idx}/{len(links)}] Processando...")
            try:
                driver.get(url)
                time.sleep(6.0)
                _sair_iframes(driver)
                _fechar_overlays(driver)

                id_proc = _extrair_id_procedimento(driver, url)
                num, frame_id = _extrair_numero(driver)

                if not num:
                    print(f"   ⚠️ Número não extraído. Pulando este processo.")
                    erros += 1
                    continue
                print(f"   📋 Número: {num}  (frame: {frame_id})")

                if ja_analisado(num):
                    print("   ⏭️ Já analisado. Pulando.")
                    pulados += 1
                    continue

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
                print(f"   ✅ {num} analisado e salvo no banco.")
                novos += 1

            except WebDriverException as e:
                print(f"   ❌ Erro de navegação: {e}")
                erros += 1

        print("\n" + "=" * 60)
        print("🎉 [FINALIZADO]")
        print(f"   ✅ Novos analisados: {novos}")
        print(f"   ⏭️  Já existentes:    {pulados}")
        print(f"   ❌ Com erro:         {erros}")
        print("=" * 60)
        print("\n👉 Agora rode: python -m streamlit run app.py para ver os resultados.")

    except KeyboardInterrupt:
        print("\n⚠️ Interrompido pelo usuário.")
    finally:
        driver.quit()
        print("Navegador fechado.")

if __name__ == "__main__":
    iniciar_varredura_sei()