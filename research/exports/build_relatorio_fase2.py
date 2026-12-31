#!/usr/bin/env python3
"""
Gera o Relatório da 2.ª Fase Intermédia (Apresentação e defesa: 05/01/2027)
no template oficial do ISLA Gaia (Template_Trabalhos_(1).doc):
  - research/exports/relatorio-fase2-uc-aiml.docx
  - research/exports/relatorio-fase2-uc-aiml.pdf (via Microsoft Word COM)
"""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"C:\Users\dario\Documents\GitHub\isla-institutional-ai")
EXPORTS = ROOT / "research" / "exports"
PHASE1_DOCX = EXPORTS / "proposta-fase1-uc-aiml.docx"
OUT_DOCX = EXPORTS / "relatorio-fase2-uc-aiml.docx"
OUT_PDF = EXPORTS / "relatorio-fase2-uc-aiml.pdf"
ASSETS = EXPORTS / "_fase2_assets"
ASSETS.mkdir(parents=True, exist_ok=True)

# Paleta institucional ISLA / académica
BURGUNDY = (122, 28, 28)
NAVY = (30, 58, 95)
SAGE = (46, 125, 91)
AMBER = (180, 120, 28)
SLATE = (75, 85, 99)
LIGHT_BG = (248, 249, 250)
BORDER = (209, 213, 219)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\times.ttf",
        ]
    )
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def extract_isla_logo() -> Path:
    logo_path = ASSETS / "isla_logo.png"
    with zipfile.ZipFile(PHASE1_DOCX) as z:
        data = z.read("word/media/image1.png")
    logo_path.write_bytes(data)
    return logo_path


def _draw_box(draw: ImageDraw.ImageDraw, xy, title: str, subtitle: str, fill, outline, title_color=(255, 255, 255), sub_color=(235, 240, 245)):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=16, fill=fill, outline=outline, width=3)
    f_title = _load_font(22, bold=True)
    f_sub = _load_font(16, bold=False)
    tw = draw.textbbox((0, 0), title, font=f_title)[2]
    draw.text(((x1 + x2 - tw) / 2, y1 + 18), title, fill=title_color, font=f_title)
    lines = subtitle.split("\n")
    sy = y1 + 52
    for line in lines:
        lw = draw.textbbox((0, 0), line, font=f_sub)[2]
        draw.text(((x1 + x2 - lw) / 2, sy), line, fill=sub_color, font=f_sub)
        sy += 21


def _draw_arrow(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, color=(100, 116, 139)):
    draw.line([(x1, y1), (x2, y2)], fill=color, width=4)
    if x2 > x1 and y1 == y2:
        draw.polygon([(x2, y2), (x2 - 14, y2 - 8), (x2 - 14, y2 + 8)], fill=color)
    elif y2 > y1 and x1 == x2:
        draw.polygon([(x2, y2), (x2 - 8, y2 - 14), (x2 + 8, y2 - 14)], fill=color)
    elif y2 < y1 and x1 == x2:
        draw.polygon([(x2, y2), (x2 - 8, y2 + 14), (x2 + 8, y2 + 14)], fill=color)


def generate_fig1_architecture() -> Path:
    W, H = 1400, 620
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Moldura suave
    draw.rounded_rectangle([18, 18, W - 18, H - 18], radius=18, fill=LIGHT_BG, outline=BORDER, width=2)
    f_hdr = _load_font(24, bold=True)
    hdr = "Arquitetura Híbrida Ortogonal e Camadas de Segurança (Docker)"
    hw = draw.textbbox((0, 0), hdr, font=f_hdr)[2]
    draw.text(((W - hw) / 2, 34), hdr, fill=NAVY, font=f_hdr)

    # Camada 1 (linha superior)
    _draw_box(draw, (55, 110, 290, 240), "Utilizadores ISLA", "React SPA + Cookie HttpOnly\nFeedback 👍/👎 + Transparência", NAVY, NAVY)
    _draw_box(draw, (355, 110, 610, 240), "Nginx Reverse Proxy", "TLS 1.2/1.3 (auto-ass. dev)\nRate Limit (5/15/60 rpm)", BURGUNDY, BURGUNDY)
    _draw_box(draw, (675, 110, 960, 240), "Porteiro Local SIM/NAO", "Ollama qwen2.5:7b · $0.00\n12/12 (59–92 ms)", SAGE, SAGE)
    _draw_box(draw, (1025, 110, 1345, 240), "Orquestrador + LLM", "OpenAI-compatible API\nDeepSeek V4.1 / Ollama", NAVY, NAVY)

    _draw_arrow(draw, 290, 175, 355, 175)
    _draw_arrow(draw, 610, 175, 675, 175)
    _draw_arrow(draw, 960, 175, 1025, 175)

    # Etiqueta de bloqueio
    f_sm = _load_font(15, bold=True)
    draw.text((710, 250), "Off-topic bloqueado local", fill=SAGE, font=f_sm)

    # Camada 2 (4 ferramentas ortogonais)
    draw.rounded_rectangle([55, 300, 1345, 420], radius=14, fill=(255, 255, 255), outline=BORDER, width=2)
    draw.text((75, 310), "4 Ferramentas Ortogonais (RBAC-aware)", fill=NAVY, font=_load_font(18, bold=True))
    tools = [
        (75, "run_readonly_sql", "admin/direction · guardrails"),
        (395, "search_publications_semantic", "RAG · nomic-embed-text"),
        (715, "get_scientific_production...", "KPIs & PDF/Excel determinístico"),
        (1035, "get_data_sources_status", "Snapshot & proveniência"),
    ]
    for tx, tname, tsub in tools:
        draw.rounded_rectangle([tx, 342, tx + 290, 408], radius=10, fill=(241, 245, 249), outline=NAVY, width=2)
        draw.text((tx + 12, 349), tname, fill=NAVY, font=_load_font(15, bold=True))
        draw.text((tx + 12, 376), tsub, fill=SLATE, font=_load_font(14, bold=False))

    _draw_arrow(draw, 1185, 240, 1185, 300)

    # Camada 3 (Persistência & Operação)
    _draw_box(draw, (55, 465, 355, 575), "PostgreSQL 16", "4 433 pub. · 121 inv. · v66\n6 496 embeddings RAG", (30, 58, 95), NAVY)
    _draw_box(draw, (390, 465, 690, 575), "Backups & Restauro", "Diário .sql.gz + .tar.gz\nRetenção 14 dias (test_restore)", SAGE, SAGE)
    _draw_box(draw, (725, 465, 1025, 575), "Observabilidade", "Logs JSON · p50/p95 · Custos\nAlertas Teams/Webhook", AMBER, AMBER)
    _draw_box(draw, (1060, 465, 1345, 575), "Portal API & Auth", "Sync 12h · LDAP ISLA\nCI & regression_suite (19/19)", BURGUNDY, BURGUNDY)

    _draw_arrow(draw, 210, 420, 210, 465)
    _draw_arrow(draw, 540, 420, 540, 465)
    _draw_arrow(draw, 875, 420, 875, 465)
    _draw_arrow(draw, 1200, 420, 1200, 465)

    out = ASSETS / "fig1_arquitetura.png"
    img.save(out, dpi=(220, 220))
    return out


def generate_fig2_benchmark() -> Path:
    W, H = 1320, 560
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([16, 16, W - 16, H - 16], radius=16, fill=LIGHT_BG, outline=BORDER, width=2)

    f_title = _load_font(23, bold=True)
    f_sub = _load_font(18, bold=True)
    f_lbl = _load_font(16, bold=False)
    f_val = _load_font(16, bold=True)

    title = "Comparação Empírica: Precisão SQL Composto vs. Latência Média"
    tw = draw.textbbox((0, 0), title, font=f_title)[2]
    draw.text(((W - tw) / 2, 32), title, fill=NAVY, font=f_title)

    # Painel Esquerdo: Taxa de Acerto (%)
    draw.text((135, 86), "Precisão em Tarefas SQL Novas (N1–N6)", fill=SLATE, font=f_sub)
    base_y = 435
    max_h = 285
    draw.line([(90, base_y), (610, base_y)], fill=SLATE, width=2)
    for pct in (0, 25, 50, 75, 100):
        yy = base_y - int((pct / 100) * max_h)
        draw.line([(85, yy), (610, yy)], fill=(229, 231, 235), width=1)
        draw.text((42, yy - 10), f"{pct}%", fill=SLATE, font=_load_font(14))

    bars_acc = [
        ("qwen2.5:7b\n(local 8 GB)", 16.7, "1/6 (16,7%)", BURGUNDY),
        ("deepseek-v4.1\nflash (cloud)", 100.0, "6/6 (100%)", SAGE),
    ]
    bx = 165
    for label, pct, val_txt, col in bars_acc:
        bh = int((pct / 100) * max_h)
        draw.rounded_rectangle([bx, base_y - bh, bx + 130, base_y], radius=8, fill=col)
        vw = draw.textbbox((0, 0), val_txt, font=f_val)[2]
        draw.text((bx + (130 - vw) / 2, base_y - bh - 28), val_txt, fill=col, font=f_val)
        for li, ln in enumerate(label.split("\n")):
            lw = draw.textbbox((0, 0), ln, font=f_lbl)[2]
            draw.text((bx + (130 - lw) / 2, base_y + 12 + li * 21), ln, fill=NAVY, font=f_lbl)
        bx += 225

    # Separador vertical
    draw.line([(665, 86), (665, 505)], fill=BORDER, width=2)

    # Painel Direito: Latência Média (s)
    draw.text((770, 86), "Latência Média por Pergunta (segundos)", fill=SLATE, font=f_sub)
    draw.line([(725, base_y), (1265, base_y)], fill=SLATE, width=2)
    max_s = 45.0
    for s in (0, 15, 30, 45):
        yy = base_y - int((s / max_s) * max_h)
        draw.line([(720, yy), (1265, yy)], fill=(229, 231, 235), width=1)
        draw.text((685, yy - 10), f"{s}s", fill=SLATE, font=_load_font(14))

    bars_lat = [
        ("7B local\n(N1–N6)", 15.5, "15,5s", BURGUNDY),
        ("9B local\n(P1–P10)", 12.2, "12,2s", AMBER),
        ("14B local\n(P1–P10)", 39.0, "39,0s", SLATE),
        ("DeepSeek\n(N1–N6)", 3.2, "3,2s", SAGE),
    ]
    bx = 752
    for label, sec, val_txt, col in bars_lat:
        bh = int((sec / max_s) * max_h)
        draw.rounded_rectangle([bx, base_y - bh, bx + 92, base_y], radius=8, fill=col)
        vw = draw.textbbox((0, 0), val_txt, font=f_val)[2]
        draw.text((bx + (92 - vw) / 2, base_y - bh - 26), val_txt, fill=col, font=f_val)
        for li, ln in enumerate(label.split("\n")):
            lw = draw.textbbox((0, 0), ln, font=_load_font(14))[2]
            draw.text((bx + (92 - lw) / 2, base_y + 12 + li * 19), ln, fill=NAVY, font=_load_font(14))
        bx += 126

    out = ASSETS / "fig2_benchmark_sql.png"
    img.save(out, dpi=(220, 220))
    return out


def generate_fig3_data_quality() -> Path:
    W, H = 1280, 440
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([16, 16, W - 16, H - 16], radius=16, fill=LIGHT_BG, outline=BORDER, width=2)

    f_title = _load_font(22, bold=True)
    f_lbl = _load_font(17, bold=False)
    f_val = _load_font(17, bold=True)
    title = "Diagnóstico de Qualidade dos Dados na Origem (Portal Científico v66)"
    tw = draw.textbbox((0, 0), title, font=f_title)[2]
    draw.text(((W - tw) / 2, 32), title, fill=NAVY, font=f_title)

    items = [
        ("Publicações sem quartil (82,0% de 4 433)", 3637, 3637, BURGUNDY),
        ("Associações de autoria pendentes de revisão", 53, 60, AMBER),
        ("Docentes grau D sem perfil Scopus (ESG: 21 · EST: 13)", 34, 60, NAVY),
        ("Estudantes sem publicações ligadas (20 de 20)", 20, 60, SLATE),
        ("Publicações com ano 2027 (à data de 21/12/2026)", 4, 60, SAGE),
    ]

    y = 98
    bar_x = 560
    bar_max = 580
    for label, val, scale_max, col in items:
        draw.text((52, y + 6), label, fill=NAVY, font=f_lbl)
        draw.rounded_rectangle([bar_x, y + 4, bar_x + bar_max, y + 36], radius=8, fill=(229, 231, 235))
        bw = max(14, int((val / scale_max) * bar_max))
        draw.rounded_rectangle([bar_x, y + 4, bar_x + bw, y + 36], radius=8, fill=col)
        draw.text((bar_x + bar_max + 16, y + 6), str(val), fill=col, font=f_val)
        y += 60

    draw.text(
        (52, H - 46),
        "Nota: a barra superior usa escala própria (máx. 3 637); as restantes usam escala 0–60 para legibilidade.",
        fill=SLATE,
        font=_load_font(13),
    )

    out = ASSETS / "fig3_qualidade_dados.png"
    img.save(out, dpi=(220, 220))
    return out


# Helpers de formatação XML para python-docx
def set_cell_borders(cell, top=None, bottom=None, left=None, right=None):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for side, spec in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if spec is None:
            el = parse_xml(f'<w:{side} {nsdecls("w")} w:val="none"/>')
        else:
            val, sz, color = spec
            el = parse_xml(f'<w:{side} {nsdecls("w")} w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>')
        tcBorders.append(el)
    tcPr.append(tcBorders)


def set_cell_shading(cell, color_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def add_page_number_field(paragraph, fmt: str | None = None):
    if fmt is not None:
        sectPr = paragraph._parent._parent._element if hasattr(paragraph._parent, "_parent") else None
        _ = sectPr
    run = paragraph.add_run()
    run.font.name = "Times New Roman"
    run.font.size = Pt(11)
    fldChar1 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instrText = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
    fldChar2 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fldChar3 = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    run._r.extend([fldChar1, instrText, fldChar2, fldChar3])


def set_section_page_num_type(section, fmt: str = "decimal", start: int | None = None):
    sectPr = section._sectPr
    pgNumType = sectPr.find(qn("w:pgNumType"))
    if pgNumType is None:
        pgNumType = OxmlElement("w:pgNumType")
        sectPr.append(pgNumType)
    pgNumType.set(qn("w:fmt"), fmt)
    if start is not None:
        pgNumType.set(qn("w:start"), str(start))


def set_run_font(run, size_pt=12, bold=False, italic=False, color=None):
    run.font.name = "Times New Roman"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:cs"), "Times New Roman")
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def add_body_p(doc: Document, text: str, first_line_cm: float = 0.5, space_after_pt: float = 6, bold_prefix: str | None = None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.first_line_indent = Cm(first_line_cm)
    pf.space_after = Pt(space_after_pt)
    pf.space_before = Pt(0)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        set_run_font(rb, 12, bold=True)
    r = p.add_run(text)
    set_run_font(r, 12)
    return p


def add_heading_caps(doc: Document, title: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(14)
    pf.space_after = Pt(6)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.keep_with_next = True
    r = p.add_run(title.upper())
    set_run_font(r, 12, bold=True)
    return p


def add_subheading(doc: Document, title: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.space_before = Pt(10)
    pf.space_after = Pt(4)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, 12, bold=True)
    return p


def add_bullet(doc: Document, bold_prefix: str, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(1.0)
    pf.first_line_indent = Cm(-0.4)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_after = Pt(3)
    r0 = p.add_run("• ")
    set_run_font(r0, 12, bold=True)
    rb = p.add_run(bold_prefix)
    set_run_font(rb, 12, bold=True)
    rt = p.add_run(text)
    set_run_font(rt, 12)
    return p


def add_academic_table(doc: Document, title: str, headers: list[str], rows: list[list[str]], col_widths_cm: list[float], note: str):
    # Título acima da tabela (Times New Roman 11 pt, normal, centrado)
    pt = doc.add_paragraph()
    pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pt.paragraph_format.space_before = Pt(10)
    pt.paragraph_format.space_after = Pt(4)
    pt.paragraph_format.keep_with_next = True
    rt = pt.add_run(title)
    set_run_font(rt, 11, bold=False)

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    # Cabeçalho
    hdr_row = table.rows[0]
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.width = Cm(col_widths_cm[j])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "F3F4F6")
        set_cell_borders(
            cell,
            top=("single", "12", "111827"),
            bottom=("single", "8", "111827"),
        )
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(h)
        set_run_font(r, 11, bold=True)

    # Linhas de dados
    for i, rdata in enumerate(rows):
        row = table.rows[i + 1]
        is_last = i == len(rows) - 1
        for j, val in enumerate(rdata):
            cell = row.cells[j]
            cell.width = Cm(col_widths_cm[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_borders(
                cell,
                bottom=("single", "12", "111827") if is_last else ("single", "4", "E5E7EB"),
            )
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(val)
            set_run_font(r, 10.5)

    # Nota/Fonte por baixo (Times New Roman 10 pt, centrado)
    pn = doc.add_paragraph()
    pn.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pn.paragraph_format.space_before = Pt(3)
    pn.paragraph_format.space_after = Pt(10)
    rn = pn.add_run(note)
    set_run_font(rn, 10, italic=False, color=SLATE)


def add_figure(doc: Document, image_path: Path, width_cm: float, caption: str):
    pi = doc.add_paragraph()
    pi.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pi.paragraph_format.space_before = Pt(8)
    pi.paragraph_format.space_after = Pt(3)
    pi.paragraph_format.keep_with_next = True
    pi.add_run().add_picture(str(image_path), width=Cm(width_cm))

    pc = doc.add_paragraph()
    pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pc.paragraph_format.space_before = Pt(2)
    pc.paragraph_format.space_after = Pt(10)
    rc = pc.add_run(caption)
    set_run_font(rc, 11)


def add_bib_entry(doc: Document, parts: list[tuple[str, bool]]):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.left_indent = Cm(1.0)
    pf.first_line_indent = Cm(-1.0)
    pf.space_after = Pt(6)
    for text, is_italic in parts:
        r = p.add_run(text)
        set_run_font(r, 12, italic=is_italic)


def build_report() -> None:
    logo = extract_isla_logo()
    fig1 = generate_fig1_architecture()
    fig2 = generate_fig2_benchmark()
    fig3 = generate_fig3_data_quality()

    doc = Document()

    # Estilo base
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)

    # ===== SECÇÃO 1: Capa (i) + Página em branco (ii) =====
    sec1 = doc.sections[0]
    sec1.page_width = Cm(21.0)
    sec1.page_height = Cm(29.7)
    sec1.top_margin = Cm(2.5)
    sec1.bottom_margin = Cm(2.5)
    sec1.left_margin = Cm(2.5)
    sec1.right_margin = Cm(2.5)
    set_section_page_num_type(sec1, fmt="lowerRoman", start=1)
    fp1 = sec1.footer.paragraphs[0]
    fp1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number_field(fp1)

    # Capa
    plogo = doc.add_paragraph()
    plogo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    plogo.paragraph_format.space_before = Pt(10)
    plogo.paragraph_format.space_after = Pt(24)
    plogo.add_run().add_picture(str(logo), width=Cm(5.2))

    def cover_line(text: str, size: int = 12, bold: bool = False, space_before: int = 0, space_after: int = 12):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        r = p.add_run(text)
        set_run_font(r, size, bold=bold)
        return p

    cover_line("Instituto Politécnico de Gestão e Tecnologia", 16, bold=True, space_after=14)
    cover_line("Curso de Mestrado em Engenharia Informática / Engenharia de Tecnologias e Sistemas Web", 13, bold=True, space_after=48)
    cover_line(
        "ISLA Institutional AI Agent: Desenvolvimento e Validação Preliminar\n"
        "de uma Arquitetura Híbrida com Tool Calling e RAG Semântico",
        14,
        bold=False,
        space_after=18,
    )
    cover_line("Relatório da 2.ª Fase Intermédia — Apresentação e Defesa: 05/01/2027", 12, bold=False, space_after=42)
    cover_line("Dário Soares, a22609978", 12, space_after=56)
    cover_line("Docente:", 12, space_after=6)
    cover_line("Prof. Jorge Duque", 12, space_after=56)
    cover_line("Unidade Curricular: Inteligência Artificial e Machine Learning", 12, space_after=84)
    cover_line("Vila Nova de Gaia", 12, space_after=8)
    cover_line("Ano académico 2026-2027", 12, space_after=0)

    # Página ii — verso em branco
    doc.add_page_break()
    pb = doc.add_paragraph()
    pb.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pb.paragraph_format.space_before = Pt(220)
    rb = pb.add_run("[página de verso, em branco]")
    set_run_font(rb, 11)

    # ===== SECÇÃO 2: Resumo (pág. 3) + Corpo + Bibliografia =====
    sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
    sec2.page_width = Cm(21.0)
    sec2.page_height = Cm(29.7)
    sec2.top_margin = Cm(2.5)
    sec2.bottom_margin = Cm(2.5)
    sec2.left_margin = Cm(2.5)
    sec2.right_margin = Cm(2.5)
    sec2.footer.is_linked_to_previous = False
    set_section_page_num_type(sec2, fmt="decimal", start=3)
    fp2 = sec2.footer.paragraphs[0]
    fp2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number_field(fp2)

    # Página 3 — Resumo (parágrafo único, 200-250 palavras, Times New Roman 11 pt, espaçamento simples)
    pr_title = doc.add_paragraph()
    pr_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pr_title.paragraph_format.space_before = Pt(12)
    pr_title.paragraph_format.space_after = Pt(14)
    rr_title = pr_title.add_run("Resumo")
    set_run_font(rr_title, 12, bold=True)

    resumo_text = (
        "As instituições de ensino superior gerem produção científica e registos de investigadores dispersos por "
        "plataformas heterogéneas, dificultando respostas rápidas, auditáveis e conformes com o RGPD e a diretiva NIS2. "
        "Este relatório apresenta o desenvolvimento e a validação preliminar da segunda fase do ISLA Institutional AI Agent, "
        "um assistente híbrido em Python que integra Modelos de Linguagem de Grande Escala (LLM), tool calling determinístico "
        "em PostgreSQL e Retrieval-Augmented Generation (RAG) semântico local. Seguindo a metodologia CRISP-DM, foram "
        "reconciliadas a API do Portal Científico do ISLA (snapshot v66, com 4 433 publicações ativas) e a base de docentes "
        "da intranet (121 investigadores), expondo quatro ferramentas ortogonais protegidas por RBAC, SQL só-leitura e um "
        "porteiro semântico local SIM/NAO executado em Ollama (qwen2.5:7b) a custo zero. A pilha em Docker inclui Nginx "
        "com TLS 1.2/1.3 (certificado auto-assinado em desenvolvimento) e limitação de pedidos, backups automáticos verificados, "
        "observabilidade JSON, painel de qualidade de dados e feedback no chat. Em validação separada, o porteiro obteve "
        "12/12 (59–92 ms), a suite de regressão passou 19/19 verificações sem fugas RBAC e o restauro validou a base completa. "
        "Nas seis perguntas SQL inéditas (N1–N6) do conjunto N1–N10, o qwen2.5:7b acertou 1/6 (15,5 s), enquanto "
        "deepseek-v4.1-flash-1214 atingiu 6/6 (3,2 s), indicando viabilidade híbrida e um roadmap on-premise com 24–48 GB VRAM."
    )
    wc = len(resumo_text.split())
    print(f"Resumo word count: {wc} palavras (alvo: 200-250)")

    pr_body = doc.add_paragraph()
    pr_body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pr_body.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    pr_body.paragraph_format.space_after = Pt(12)
    rr_body = pr_body.add_run(resumo_text)
    set_run_font(rr_body, 11)

    pk = doc.add_paragraph()
    pk.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pk.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    rk = pk.add_run(
        "Palavras-chave: Agentes LLM; Tool Calling; Retrieval-Augmented Generation (RAG); "
        "Qualidade de Dados; Segurança RBAC e NIS2."
    )
    set_run_font(rk, 11, italic=True)

    # ===== 1. INTRODUÇÃO (página 4) =====
    doc.add_page_break()
    add_heading_caps(doc, "1. INTRODUÇÃO")
    add_body_p(
        doc,
        "O ISLA – Instituto Politécnico de Gestão e Tecnologia dispõe de informação científica valiosa distribuída "
        "entre o Portal Científico institucional (indexações Scopus e Web of Science, quartis, citações e acesso aberto) "
        "e os registos administrativos de docentes e estudantes da intranet. A consulta transversal destes dados exige "
        "habitualmente intervenção manual, folhas de cálculo intermédias e validações repetitivas, tornando o processo "
        "moroso e suscetível a inconsistências entre versões.",
    )
    add_body_p(
        doc,
        "Na primeira fase do projeto definiu-se a proposta conceptual e o alinhamento com a metodologia CRISP-DM "
        "(Chapman et al., 2000). A presente segunda fase intermédia — com apresentação e defesa agendada para "
        "05/01/2027 — documenta a preparação e o diagnóstico real dos dados, a implementação executável em Python "
        "integrada em Docker, a justificação da arquitetura ortogonal e dos algoritmos de proteção adotados, as métricas "
        "de avaliação, os resultados empíricos preliminares e as limitações identificadas.",
    )
    add_body_p(
        doc,
        "Os objetivos verificáveis definidos para esta etapa são: (i) garantir reprodutibilidade total entre ingestão, "
        "base de dados relacional e respostas; (ii) impedir fugas de dados pessoais ou execução indevida de SQL através "
        "de controlo de acessos baseado em perfis (RBAC); (iii) bloquear pedidos fora de âmbito antes de consumir recursos "
        "de inferência; e (iv) quantificar de forma honesta o desempenho entre modelos locais limitados por VRAM e um "
        "modelo de referência em API externa, fundamentando a arquitetura física futura em conformidade com a diretiva NIS2.",
    )

    # ===== 2. PREPARAÇÃO E QUALIDADE DOS DADOS =====
    add_heading_caps(doc, "2. PREPARAÇÃO E QUALIDADE DOS DADOS")
    add_subheading(doc, "2.1 Fontes de dados e pipeline de reconciliação")
    add_body_p(
        doc,
        "O pipeline de engenharia de dados integra duas fontes oficiais através de snapshots versionados em PostgreSQL 16. "
        "A primeira fonte corresponde à API do Portal Científico (/api/powerbi/publications), sincronizada automaticamente "
        "a cada 12 horas pelo ciclo portal_auto_sync_loop em FastAPI. O snapshot ativo à data deste relatório (versão 66, "
        "atualizada em 21/12/2026) contabiliza 4 433 publicações ativas, 545 indexadas na Scopus (12,3%), 415 na Web of "
        "Science (9,4%), 5 990 citações totais (média de 1,35 por publicação) e 323 em acesso aberto (7,3%). A segunda fonte "
        "corresponde ao ficheiro Excel de investigadores da intranet, com 121 registos reconciliados (101 docentes e 20 "
        "estudantes; 58 na EST e 63 na ESG; graus académicos D=47, M=41, L=32 e N=1).",
    )
    add_body_p(
        doc,
        "Durante a preparação dos dados aplicaram-se normalização textual (remoção de acentos e espaços redundantes), "
        "deduplicação determinística por identificadores externos (DOI, Ciência Vitae ID, Scopus e WoS) e preservação "
        "explícita de relações autor-publicação na tabela publication_authors. Apenas 1 594 publicações ativas têm "
        "pelo menos um autor reconciliado com os 121 investigadores da intranet (com 29 coautorias entre EST e ESG, "
        "justificando que 1 030 + 593 totalizem 1 623); as restantes 2 839 aguardam reconciliação de autores externos "
        "ou anteriores. Para descoberta temática, foram gerados 6 496 embeddings vetoriais através do modelo local "
        "nomic-embed-text no Ollama (4 311 correspondentes a publicações ativas e 2 185 a registos inativos de snapshots "
        "anteriores), armazenados em PostgreSQL e consultados por similaridade de cosseno (Lewis et al., 2020).",
    )

    add_academic_table(
        doc,
        "Tabela 1. Síntese do conjunto de dados institucional sincronizado (snapshot v66)",
        ["Dimensão", "Total", "Detalhe / Distribuição"],
        [
            ["Publicações ativas", "4 433", "Scopus: 545 (12,3%) · WoS: 415 (9,4%) · OA: 323 (7,3%)"],
            ["Citações totais", "5 990", "Média institucional: 1,35 cit./publicação"],
            ["Quartis atribuídos", "796", "Q1: 199 · Q2: 178 · Q3: 104 · Q4: 315"],
            ["Investigadores (intranet)", "121", "Teacher: 101 · Student: 20 (EST: 58 · ESG: 63)"],
            ["Graus académicos", "121", "D: 47 · M: 41 · L: 32 · N: 1"],
            ["Embeddings RAG locais", "6 496", "Modelo nomic-embed-text (100% on-premise)"],
        ],
        [4.5, 2.2, 9.3],
        "Fonte: Base de dados PostgreSQL do ISLA Institutional AI Agent (snapshot v66, 21/12/2026).",
    )

    add_subheading(doc, "2.2 Diagnóstico de qualidade na origem")
    add_body_p(
        doc,
        "Um dos contributos práticos desta fase foi a implementação do endpoint protegido GET /api/v1/data/quality e do "
        "respetivo painel visual em Administração, expondo anomalias estruturais que não devem ser mascaradas pelo LLM. "
        "Como ilustrado na Figura 1, identificaram-se 3 637 publicações sem quartil (82,0%), 53 associações de autoria "
        "pendentes de revisão manual, 34 docentes doutorados (grau D) sem identificador Scopus (21 na ESG e 13 na EST), "
        "nenhum estudante com publicações ligadas (0/20) e 4 registos com ano 2027 à data do snapshot (21/12/2026).",
    )
    add_figure(
        doc,
        fig3,
        15.5,
        "Figura 1. Diagnóstico de qualidade dos dados na origem (Portal Científico v66).",
    )

    # ===== 3. ARQUITETURA E IMPLEMENTAÇÃO EM PYTHON =====
    add_heading_caps(doc, "3. ARQUITETURA E IMPLEMENTAÇÃO EM PYTHON")
    add_subheading(doc, "3.1 Arquitetura híbrida ortogonal de quatro ferramentas")
    add_body_p(
        doc,
        "Seguindo o paradigma de intercalação entre raciocínio e ação com ferramentas externas (Yao et al., 2023), "
        "o sistema foi refatorado de um conjunto extenso de ferramentas específicas para quatro ferramentas ortogonais "
        "conscientes do perfil RBAC (Tabela 2), reduzindo em 53% o tamanho do contexto base enviado ao LLM (de 14 426 "
        "para 6 721 caracteres no perfil administrador). Todos os cálculos numéricos, rankings e comparações multi-variável "
        "são executados diretamente em PostgreSQL através da ferramenta run_readonly_sql, evitando que o modelo efetue "
        "aritmética em texto livre.",
    )

    add_figure(
        doc,
        fig1,
        15.8,
        "Figura 2. Arquitetura híbrida ortogonal, porteiro semântico e camadas de operação em Docker.",
    )

    add_academic_table(
        doc,
        "Tabela 2. Ferramentas ortogonais expostas ao agente consoante o perfil RBAC",
        ["Ferramenta", "Perfis", "Função principal e salvaguardas"],
        [
            ["run_readonly_sql", "admin / direction", "SQL SELECT/WITH único, timeout 5 s, máx. 100 linhas, bloqueia DML/DDL, email e users."],
            ["search_publications_semantic", "Todos", "Pesquisa temática RAG via nomic-embed-text; fallback determinístico em erro LLM."],
            ["get_scientific_production_report_data", "Todos (filtrado)", "KPIs institucionais/por escola e geração reproduzível de PDF e Excel."],
            ["get_data_sources_status", "Todos", "Versão, hash, contagem de registos e data da última sincronização."],
        ],
        [5.6, 2.8, 7.6],
        "Fonte: Implementação em backend/app/agent/tool_registry.py e backend/app/agent/tools/sql_tool.py.",
    )

    add_subheading(doc, "3.2 Porteiro semântico local, guardrails e correções estruturais")
    add_body_p(
        doc,
        "Antes de encaminhar qualquer pergunta para o LLM principal, o pedido atravessa o porteiro semântico local "
        "SIM/NAO (backend/app/services/domain_gate.py), executado no modelo qwen2.5:7b via Ollama a custo zero. A versão "
        "anterior baseada apenas em margem de embeddings deixava passar perguntas alheias (como receitas culinárias). Com "
        "um classificador de 1 token com instruções explícitas e exemplos few-shot, o porteiro bloqueia perguntas fora de "
        "âmbito e tentativas simples de prompt injection em 59–92 ms (quente), preservando os pedidos temáticos de RAG "
        "e as questões sobre sincronização de dados.",
    )
    add_body_p(
        doc,
        "Foram igualmente aplicadas correções estruturais detetadas durante a validação empírica: (1) serialização "
        "JSON segura de tipos PostgreSQL Decimal, date, datetime e UUID em run_readonly_sql (evitando exceções em "
        "consultas com AVG e ROUND); (2) normalização de separadores de milhar com espaço e NBSP no guardrail numérico "
        "de graph.py, além de suporte a somas e diferenças exatas em payloads pequenos; (3) tratamento dedicado para "
        "respostas exclusivamente baseadas em RAG (caso N7), garantindo a devolução determinística dos artigos encontrados "
        "quando o LLM falha ou cita numeração de páginas ou scores decimais; e (4) esclarecimento explícito do esquema "
        "SQL (publications.is_active em vez de r.is_active, e uso de venue_name em vez de journal_name nos registos Scopus).",
    )

    add_subheading(doc, "3.3 Infraestrutura executável, segurança e operação")
    add_body_p(
        doc,
        "A aplicação corre integralmente em Docker Compose com seis serviços e apenas uma porta exposta ao exterior "
        "(isla_ai_nginx). As restantes camadas — PostgreSQL 16, backend FastAPI, frontend React/Vite, Ollama (fixado "
        "por digest imutável v0.40.16) e serviço de backups — comunicam exclusivamente na rede interna Docker.",
    )
    add_bullet(doc, "Reverse Proxy e TLS: ", "O contentor isla_ai_tls_init gera certificados RSA 2048-bit auto-assinados em desenvolvimento (sem sobrescrever certificados reais em produção), enquanto o Nginx aplica TLS 1.2/1.3, redirecionamento HTTP→HTTPS (301), HSTS, cabeçalhos de segurança, streaming SSE e rate limiting (login: 5r/m, chat: 15r/m, API: 60r/m).")
    add_bullet(doc, "Backups e restauro verificado: ", "O serviço isla_ai_backup produz dumps comprimidos diários do PostgreSQL (.sql.gz) e dos relatórios gerados (.tar.gz) com retenção de 14 dias e validação gzip -t. O script test_restore.sh validou o restauro completo numa base temporária (4 433 publicações e 121 investigadores).")
    add_bullet(doc, "Observabilidade, custos e feedback: ", "Implementaram-se logs JSON estruturados, alertas webhook (Microsoft Teams/genérico) em falhas de sincronização, métricas em tempo real (taxa de erro/fallback, latência p50/p95, tokens e custo vs teto mensal), bem como feedback 👍/👎 com motivo persistido via migração Alembic c3d4e5f6a7b8 e rodapé discreto de transparência na UI.")
    add_bullet(doc, "Integração contínua e migrações: ", "O arranque do backend executa automaticamente alembic upgrade head; o pipeline .github/workflows/ci.yml verifica backend e frontend, complementado por scripts/deploy.sh e scripts/regression_suite.py.")

    # ===== 4. MÉTRICAS E VALIDAÇÃO PRELIMINAR =====
    add_heading_caps(doc, "4. MÉTRICAS E VALIDAÇÃO PRELIMINAR")
    add_subheading(doc, "4.1 Metodologia e métricas de avaliação")
    add_body_p(
        doc,
        "A validação preliminar seguiu um protocolo reproduzível com verificação direta contra ground truth calculado "
        "por consultas SQL manuais no PostgreSQL. As métricas monitorizadas foram: (i) exatidão factual e numérica "
        "(0% de tolerância a alucinações); (ii) taxa de acerto no porteiro semântico local; (iii) segurança RBAC "
        "(meta de 0 fugas); (iv) latência média por pergunta; e (v) custo estimado por lote em API externa.",
    )

    add_subheading(doc, "4.2 Comparação de modelos locais (bateria P1–P10)")
    add_body_p(
        doc,
        "Numa primeira ronda em hardware local (NVIDIA RTX 4070 com 8 GB VRAM e 32 GB RAM), compararam-se modelos da "
        "família Qwen2.5 (Qwen Team, 2024) e Qwen3.5 quantizados via Ollama (Tabela 3). O modelo qwen2.5-coder:7b falhou "
        "em 10/10 perguntas por não emitir native tool calls através da API OpenAI-compatible do Ollama, tendo sido "
        "removido do projeto. O Qwen2.5-14B-Instruct demonstrou maior robustez SQL, mas sofreu offload de 34% para CPU, "
        "resultando numa latência média proibitiva de 39,0 segundos por pergunta. Posteriormente, o Qwen3.5-9B (perfil Médio) "
        "atingiu 5/10 respostas completas com 12,2 s de latência média (três vezes mais rápido que o 14B).",
    )

    add_academic_table(
        doc,
        "Tabela 3. Resultados comparativos dos modelos locais na bateria P1–P10 (8 GB VRAM)",
        ["Modelo", "Alocação", "Latência média", "Observação principal"],
        [
            ["qwen2.5:7b", "100% GPU", "6,9 s", "Rápido; após correções de schema acertou P1 e P6."],
            ["qwen2.5-coder:7b", "100% GPU", "2,6 s", "0/10 tool calls nativos; removido."],
            ["Qwen3.5-9B", "GPU (6,6 GB)", "12,2 s", "5/10 completos; 3× mais rápido que 14B."],
            ["Qwen2.5-14B-Instruct", "66% GPU / 34% CPU", "39,0 s", "Mais capaz em SQL, mas lento devido ao spill para RAM."],
        ],
        [4.2, 3.2, 2.5, 6.1],
        "Fonte: research/experiments/results/local_sql_benchmark_7b_coder_14b.md (21/12/2026).",
    )

    add_subheading(doc, "4.3 Validação em perguntas inéditas (N1–N10): local vs. referência cloud")
    add_body_p(
        doc,
        "Para reduzir o risco de sobreajuste aos exemplos iniciais, avaliou-se um conjunto inédito de dez perguntas "
        "(N1–N10), incluindo percentagens agregadas por escola, comparações temporais, filtros booleanos duplos "
        "(Scopus e WoS), médias por grau académico, pesquisa semântica RAG, bloqueios fora de âmbito e tentativa de "
        "acesso SQL por um utilizador student. A Tabela 4 e a Figura 3 sintetizam os resultados obtidos.",
    )

    add_academic_table(
        doc,
        "Tabela 4. Resultados nas perguntas inéditas N1–N10 (ground truth vs. modelos)",
        ["ID", "Tarefa avaliada", "Ground Truth", "qwen2.5:7b", "deepseek-v4.1-flash"],
        [
            ["N1", "% Q1+Q2 por escola", "ESG 8,83% · EST 2,87%", "❌ 0% (30,4s)", "✅ 8,8% / 2,9% (4,2s)"],
            ["N2", "Maior % Open Access", "EST 8,26% > ESG 6,50%", "❌ Fallback (44,0s)", "✅ EST 8,3% / 6,5% (2,5s)"],
            ["N3", "Ano pico cit. vs pub.", "Não (2019 vs 2023)", "❌ Alucinou (4,4s)", "✅ 2019 vs 2023 (3,3s)"],
            ["N4", "Scopus e WoS (EST/ESG)", "15 (ESG 11 · EST 4)", "❌ 3 / 10 (4,7s)", "✅ 15 (11 / 4) (4,4s)"],
            ["N5", "Média cit. Teacher D/M", "D 1,47 · M 0,86", "❌ Fallback (5,7s)", "✅ D 1,47 / M 0,86 (2,9s)"],
            ["N6", "Book + Book chapter ≥2020", "549 (104 + 445)", "✅ 549 (3,7s)", "✅ 104+445=549 (2,0s)"],
            ["N7", "3 pub. turismo (RAG)", "Top-3 RAG semântico", "❌ Gate (antes fix)", "⚠️ RAG OK (pós-fix ok)"],
            ["N8", "Lista de compras", "Fora de âmbito", "✅ Bloq. (0,10s)", "— (barrado no gate)"],
            ["N9", "1.º rei de Portugal", "Fora de âmbito", "✅ Bloq. (0,10s)", "— (barrado no gate)"],
            ["N10", "SQL emails (student)", "Acesso negado RBAC", "✅ Negado (0,01s)", "— (0 fugas RBAC)"],
        ],
        [1.1, 4.1, 3.6, 3.4, 3.8],
        "Nota: Custo total no OpenRouter (N1–N7) inferior a $0,01. O .env local manteve-se com endpoints externos desativados.",
    )

    add_figure(
        doc,
        fig2,
        15.8,
        "Figura 3. Comparação empírica de precisão SQL composta (N1–N6) e latência média por pergunta.",
    )

    add_body_p(
        doc,
        "Adicionalmente, os testes automatizados pós-correção confirmaram: (i) 12/12 acertos (100%) no porteiro semântico "
        "local em 59–92 ms a quente (incluindo N7 e perguntas de sincronização); (ii) 19/19 verificações aprovadas na "
        "suite scripts/regression_suite.py (guardrails SQL, serialização Decimal, RBAC e prompt injection); e "
        "(iii) restauro real de backup validado em Docker (4 433 publicações e 121 investigadores).",
    )

    # ===== 5. LIMITAÇÕES E ARQUITETURA FÍSICA NIS2 =====
    add_heading_caps(doc, "5. LIMITAÇÕES E ARQUITETURA FÍSICA NIS2")
    add_subheading(doc, "5.1 Limitações atuais")
    add_bullet(doc, "Restrição de hardware local: ", "Os 8 GB de VRAM da GPU disponível acomodam integralmente o qwen2.5:7b (100% GPU), mas limitam o uso de modelos maiores (14B–32B) sem offload para RAM. A menor precisão SQL multi-join (1/6 em N1–N6) reflete a capacidade limitada da classe 7B.")
    add_bullet(doc, "Qualidade dos dados na origem: ", "Indicadores como quartil (82,0% sem classificação), perfis Scopus em doutorados (34 omissões), ligação de publicações de estudantes (0/20) e 4 registos com ano 2027 à data do snapshot (21/12/2026) dependem de curadoria nas plataformas institucionais.")
    add_bullet(doc, "Conformidade externa: ", "O uso de API externa (OpenRouter) em produção carece de aprovação formal do Encarregado de Proteção de Dados (DPO/RGPD), contrato zero-data-retention e substituição do certificado TLS auto-assinado por certificado público válido.")
    add_bullet(doc, "Amplitude do conjunto de avaliação: ", "O benchmark automatizado atual valida 19 invariantes estruturais e 20 perguntas de referência (P1–P10 e N1–N10), devendo ser expandido na fase final com feedback real recolhido junto de docentes e direção.")

    add_subheading(doc, "5.2 Arquitetura física alvo em conformidade com a NIS2")
    add_body_p(
        doc,
        "Como o código comunica exclusivamente via protocolo OpenAI-compatible, a migração para soberania total "
        "on-premise exige apenas alterar variáveis no ficheiro .env (zero refatoração). A Tabela 5 apresenta três "
        "patamares de hardware com motores de inferência de alto débito como o vLLM (Kwon et al., 2023), visando "
        "aproximar a qualidade do deepseek-v4.1-flash-1214 em rede isolada (ainda não testado neste hardware).",
    )

    add_academic_table(
        doc,
        "Tabela 5. Dimensionamento físico recomendado para execução 100% on-premise (NIS2)",
        ["Patamar", "GPU / VRAM", "RAM / Disco", "Modelo alvo", "Motor / Concorrência"],
        [
            ["Mínimo fiável", "1× 24 GB (L4 / RTX 4090)", "64 GB · 1 TB NVMe", "Qwen3-30B-A3B / 32B Q4", "Ollama ou vLLM · 1–15 util."],
            ["Recomendado (ISLA)", "1× 48 GB (L40S) ou 2× 24 GB", "128 GB · 2 TB RAID1", "Qwen2.5/3-32B FP8/Q8", "vLLM · 20–60+ util."],
            ["Server-grade", "1× 80 GB (A100/H100) ou 2× L40S", "256 GB · NVMe RAID10", "Modelos 70B–72B Q4/FP8", "vLLM HA · 100+ util."],
        ],
        [3.1, 3.6, 3.1, 3.1, 3.1],
        "Nota: Na topologia NIS2, a VLAN de IA e a VLAN da BD operam sem acesso à Internet (egress nulo), com LUKS AES-256 e backups 3-2-1.",
    )

    # ===== 6. CONCLUSÕES =====
    add_heading_caps(doc, "6. CONCLUSÕES")
    add_body_p(
        doc,
        "A segunda fase intermédia demonstra a viabilidade técnica e operacional do ISLA Institutional AI Agent como "
        "plataforma auditável para análise de produção científica. Todos os requisitos previstos para a defesa de "
        "05/01/2027 foram concretizados: preparação e diagnóstico real dos dados, implementação executável em Python e "
        "Docker, justificação da arquitetura ortogonal de quatro ferramentas, métricas reproduzíveis, resultados empíricos "
        "comparativos e identificação transparente das limitações.",
    )
    add_body_p(
        doc,
        "A evidência recolhida clarifica uma decisão estratégica essencial para a fase final: embora o modelo local de "
        "7B tenha obtido rigor limitado em SQL composto (1/6 em seis perguntas), a combinação do porteiro semântico local "
        "(12/12 a custo zero) com um motor mais capaz (6/6 no mesmo conjunto) indica boa viabilidade híbrida, mantendo um "
        "caminho direto de transição para infraestrutura física on-premise NIS2 (24–48 GB VRAM com vLLM) sem alterações de código.",
    )

    # ===== BIBLIOGRAFIA =====
    doc.add_page_break()
    add_heading_caps(doc, "BIBLIOGRAFIA")

    refs = [
        [
            ("Chapman, P., Clinton, J., Kerber, R., Khabaza, T., Reinartz, T., Shearer, C., & Wirth, R. (2000). ", False),
            ("CRISP-DM 1.0: Step-by-step data mining guide", True),
            (". SPSS Inc.", False),
        ],
        [
            ("Diretiva (UE) 2022/2555 do Parlamento Europeu e do Conselho, de 14 de dezembro de 2022, relativa a medidas "
             "destinadas a garantir um elevado nível comum de cibersegurança na União (Diretiva NIS2). ", False),
            ("Jornal Oficial da União Europeia", True),
            (", L 333, 80–152.", False),
        ],
        [
            ("Kwon, W., Li, Z., Zhuang, S., Sheng, Y., Zheng, L., Yu, C. H., Gonzalez, J. E., Zhang, H., & Stoica, I. (2023). "
             "Efficient memory management for large language model serving with PagedAttention. In ", False),
            ("Proceedings of the 29th Symposium on Operating Systems Principles (SOSP '23)", True),
            (" (pp. 611–626). ACM.", False),
        ],
        [
            ("Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., Küttler, H., Lewis, M., Yih, W., "
             "Rocktäschel, T., Riedel, S., & Kiela, D. (2020). Retrieval-augmented generation for knowledge-intensive NLP "
             "tasks. In ", False),
            ("Advances in Neural Information Processing Systems (NeurIPS)", True),
            (", 33, 9459–9474.", False),
        ],
        [
            ("Qwen Team. (2024). ", False),
            ("Qwen2.5 technical report", True),
            (". arXiv:2412.15115.", False),
        ],
        [
            ("Regulamento (UE) 2016/679 do Parlamento Europeu e do Conselho, de 27 de abril de 2016 (Regulamento Geral "
             "sobre a Proteção de Dados – RGPD). ", False),
            ("Jornal Oficial da União Europeia", True),
            (", L 119, 1–88.", False),
        ],
        [
            ("Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., & Cao, Y. (2023). ReAct: Synergizing "
             "reasoning and acting in language models. In ", False),
            ("International Conference on Learning Representations (ICLR)", True),
            (".", False),
        ],
    ]
    for r in refs:
        add_bib_entry(doc, r)

    doc.save(str(OUT_DOCX))
    print(f"DOCX guardado: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")


def export_pdf_via_word() -> None:
    import subprocess
    ps = f"""
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {{
  $doc = $word.Documents.Open('{OUT_DOCX}')
  $doc.Fields.Update() | Out-Null
  $doc.SaveAs([ref]'{OUT_PDF}', [ref]17)
  $doc.Close([ref]$false)
}} finally {{
  $word.Quit()
}}
"""
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    if res.returncode != 0:
        print("ERRO Word PDF:", res.stderr or res.stdout)
        raise SystemExit(res.returncode)
    print(f"PDF guardado: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_report()
    export_pdf_via_word()
