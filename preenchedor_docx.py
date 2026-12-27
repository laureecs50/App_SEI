# preenchedor_docx.py
# Gerador de documentos oficiais .docx para processos do SEI-RN
# Formatação padrão ABNT / Governo do Estado do Rio Grande do Norte

import io
import re
from typing import Dict, Any, Optional

try:
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import nsdecls, qn
    DOCX_DISPONIVEL = True
except ImportError:
    DOCX_DISPONIVEL = False


def _configurar_celula(cell, background_hex=None, bold=False, font_size=9):
    """
    Auxiliar para estilizar células de tabelas no docx.
    CORREÇÃO: valida background_hex (aceita só 6 hex chars, com ou sem '#')
    e remove w:shd existente antes de adicionar (evita OOXML inválido com
    dois w:shd na mesma célula).
    """
    if background_hex:
        hex_limpo = str(background_hex).lstrip("#").strip()
        if re.fullmatch(r"[0-9A-Fa-f]{6}", hex_limpo):
            tcPr = cell._tc.get_or_add_tcPr()
            for el in tcPr.findall(qn("w:shd")):
                tcPr.remove(el)
            try:
                shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_limpo}"/>')
                tcPr.append(shading)
            except Exception:
                pass
    for p in cell.paragraphs:
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        for r in p.runs:
            r.font.name = "Arial"
            r.font.size = Pt(font_size)
            r.font.bold = bold


def gerar_docx_minuta(
    titulo: str,
    texto_minuta: str,
    dados_processo: Optional[Dict[str, Any]] = None,
    orgao: str = "SECRETARIA DE ESTADO DA ADMINISTRAÇÃO - SEAD/RN",
    destacar_campos_pendentes: bool = False,
) -> Optional[bytes]:
    """
    Gera um arquivo .docx completo com cabeçalho institucional do Estado do RN,
    tabela de metadados do SEI e texto integral justificado e pronto para
    arquivamento ou impressão.

    Retorna bytes do arquivo .docx, ou None se python-docx não estiver instalado
    (verificar DOCX_DISPONIVEL antes de chamar).
    """
    if not DOCX_DISPONIVEL:
        # CORREÇÃO: retorna None em vez de texto UTF-8 disfarçado de .docx
        # (antes retornava texto_minuta.encode("utf-8"), que o Word abria
        # como arquivo corrompido)
        return None

    dados = dados_processo or {}
    doc = Document()

    # Configuração das margens do modelo gerado.
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(1.1)
        section.right_margin = Inches(0.8)

    # 1. Cabeçalho Institucional
    p_cab = doc.add_paragraph()
    p_cab.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cab.paragraph_format.space_after = Pt(2)
    p_cab.paragraph_format.space_before = Pt(0)

    run_estado = p_cab.add_run("GOVERNO DO ESTADO DO RIO GRANDE DO NORTE\n")
    run_estado.font.name = "Arial"
    run_estado.font.size = Pt(11)
    run_estado.font.bold = True
    run_estado.font.color.rgb = RGBColor(15, 43, 72)  # Azul Marinho Governamental

    run_orgao = p_cab.add_run(f"{orgao.upper()}\nSISTEMA ELETRÔNICO DE INFORMAÇÕES - SEI-RN")
    run_orgao.font.name = "Arial"
    run_orgao.font.size = Pt(9.5)
    run_orgao.font.bold = True
    run_orgao.font.color.rgb = RGBColor(70, 80, 95)

    # Linha divisória fina
    p_div = doc.add_paragraph()
    p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_div.paragraph_format.space_before = Pt(4)
    p_div.paragraph_format.space_after = Pt(14)
    run_line = p_div.add_run("―" * 45)
    run_line.font.color.rgb = RGBColor(180, 190, 205)

    # 2. Título do Documento
    p_tit = doc.add_paragraph()
    p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tit.paragraph_format.space_after = Pt(12)
    run_tit = p_tit.add_run(titulo.upper())
    run_tit.font.name = "Arial"
    run_tit.font.size = Pt(12)
    run_tit.font.bold = True
    run_tit.font.color.rgb = RGBColor(15, 43, 72)

    # 3. Caixa de Identificação Rápida do Processo SEI
    num_proc = dados.get("numero") or dados.get("numero_processo")
    if num_proc:
        tabela = doc.add_table(rows=2, cols=2)
        tabela.alignment = WD_TABLE_ALIGNMENT.CENTER
        tabela.autofit = True

        r0c0 = tabela.cell(0, 0)
        r0c0.text = f"Processo SEI-RN: {num_proc}"
        _configurar_celula(r0c0, background_hex="F1F5F9", bold=True, font_size=9)

        r0c1 = tabela.cell(0, 1)
        regime = dados.get("regime_legal", {})
        regime_str = (
            regime.get("regime", "Não identificado")
            if isinstance(regime, dict)
            else str(regime or "Não identificado")
        )
        r0c1.text = f"Regime Legal: {regime_str}"
        _configurar_celula(r0c1, background_hex="F1F5F9", bold=True, font_size=9)

        r1c0 = tabela.cell(1, 0)
        # CORREÇÃO: verifica tanto "contratos" (lista) quanto "contrato" (string)
        # antes só considerava "contratos"
        contratos_raw = dados.get("contratos")
        if isinstance(contratos_raw, list) and contratos_raw:
            contrato_val = contratos_raw[0]
        elif contratos_raw and not isinstance(contratos_raw, list):
            contrato_val = str(contratos_raw)
        else:
            contrato_val = dados.get("contrato", "—") or "—"
        r1c0.text = f"Contrato: {contrato_val}"
        _configurar_celula(r1c0, background_hex="FFFFFF", font_size=8.5)

        r1c1 = tabela.cell(1, 1)
        ids_sei = dados.get("ids_documentos") or []
        # CORREÇÃO: trata ids como lista ou string (antes str(lista) virava "[...]")
        if isinstance(ids_sei, list):
            ids_str = ", ".join(str(x) for x in ids_sei[:4])
        else:
            ids_str = str(ids_sei)[:80]
        r1c1.text = f"Docs SEI citados: {ids_str or '—'}"
        _configurar_celula(r1c1, background_hex="FFFFFF", font_size=8.5)

        p_esp = doc.add_paragraph()
        p_esp.paragraph_format.space_before = Pt(8)
        p_esp.paragraph_format.space_after = Pt(2)

    # 4. Corpo do Documento (Parágrafos)
    linhas = texto_minuta.split("\n")

    def adicionar_runs_formatados(paragrafo, texto, tamanho, negrito, cor):
        partes = re.split(r"(\[[^\]\r\n]{1,160}\])", texto)
        for parte in partes:
            if not parte:
                continue
            run = paragrafo.add_run(parte)
            run.font.name = "Arial"
            run.font.size = Pt(tamanho)
            run.font.bold = negrito
            cor_run = (
                RGBColor(198, 40, 40)
                if destacar_campos_pendentes
                and re.fullmatch(r"\[[^\]\r\n]{1,160}\]", parte)
                else cor
            )
            run.font.color.rgb = cor_run

    for linha in linhas:
        l = linha.strip()
        if not l:
            continue

        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.15

        # CORREÇÃO: detecção de título de seção numerado agora cobre
        # "1." a "99." (antes só cobria "1." a "6."). E o critério
        # isupper() exige pelo menos uma letra (antes "123" era tratado
        # como título porque "123".isupper() == True).
        is_secao_numerada = bool(re.match(r"^\d{1,2}\.\s+\S", l)) and len(l) < 60
        is_titulo_upper = (
            l.isupper()
            and len(l) < 40
            and any(c.isalpha() for c in l)
        )

        if is_secao_numerada or is_titulo_upper:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(10)
            adicionar_runs_formatados(
                p, l, 10.5, True, RGBColor(15, 43, 72)
            )
        elif l.startswith(("[Nome", "Fiscal", "Comissão", "Gestor", "Secretaria")):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(14)
            adicionar_runs_formatados(
                p, l, 10, True, RGBColor(20, 20, 20)
            )
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Inches(0.5)
            adicionar_runs_formatados(
                p, l, 10.5, False, RGBColor(20, 20, 20)
            )

    # Salva em memória buffer
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()