"""Renderizador de PDF (reportlab, fontes TTF embutidas) para ofício,
requerimento e relatório.

Layout padrão: A4, margem esquerda 3 cm, direita 1,5 cm, corpo 12 pt,
entrelinha 1,5, parágrafos justificados com recuo de 2,5 cm na 1ª linha,
numeração de página somente a partir da página 2.
"""

from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from PIL import Image as PILImage
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, PageBreak,
)

from . import normalizador as nz
from .schemas import DadosOficio, SaidaRedator

FONTES_DIR = Path(__file__).resolve().parent.parent / "assets" / "fontes"

FAMILIAS = {
    "Carlito (Calibri)": ("Carlito", "Carlito-Regular.ttf", "Carlito-Bold.ttf",
                          "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf"),
    "Liberation Serif (Times)": ("LibSerif", "LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf",
                                 "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    "Liberation Sans (Arial)": ("LibSans", "LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf",
                                "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
}


def _registrar_familia(nome_ui: str) -> str:
    base, r, b, i, bi = FAMILIAS[nome_ui]
    if base not in pdfmetrics.getRegisteredFontNames():
        for sufixo, arq in (("", r), ("-Bold", b), ("-Italic", i), ("-BoldItalic", bi)):
            pdfmetrics.registerFont(TTFont(base + sufixo, str(FONTES_DIR / arq)))
        pdfmetrics.registerFontFamily(
            base, normal=base, bold=base + "-Bold", italic=base + "-Italic",
            boldItalic=base + "-BoldItalic",
        )
    return base


def _local_data(d: DadosOficio) -> str:
    return nz.local_data(d)


def gerar_pdf(
    d: DadosOficio,
    s: SaidaRedator,
    brasao: bytes | None = None,
    fonte: str = "Carlito (Calibri)",
    tamanho: int = 12,
    brasao_cm: float = 2.2,
    margem_esq_cm: float = 3.0,
    margem_dir_cm: float = 1.5,
    margem_sup_cm: float = 2.0,
    margem_inf_cm: float = 2.5,
) -> bytes:
    base = _registrar_familia(fonte)
    largura_util = A4[0] - (margem_esq_cm + margem_dir_cm) * cm
    entrelinha = tamanho * 1.5

    def estilo(nome, **kw):
        padrao = dict(fontName=base, fontSize=tamanho, leading=entrelinha, alignment=TA_LEFT)
        padrao.update(kw)
        return ParagraphStyle(nome, **padrao)

    st_timbre = estilo("timbre", fontName=base + "-Bold", alignment=TA_CENTER, leading=tamanho * 1.25)
    st_linha = estilo("linha")
    st_ender = estilo("ender", leading=tamanho * 1.3)
    st_corpo = estilo("corpo", alignment=TA_JUSTIFY, firstLineIndent=2.5 * cm, spaceAfter=tamanho * 0.5)
    st_centro = estilo("centro", alignment=TA_CENTER, leading=tamanho * 1.3)
    st_data = estilo("data", alignment=TA_RIGHT)
    st_titulo = estilo("titulo", fontName=base + "-Bold", alignment=TA_CENTER, fontSize=tamanho + 2)
    st_secao = estilo("secao", fontName=base + "-Bold", spaceBefore=tamanho * 0.4)

    def p(texto, st):
        return Paragraph(escape(texto), st)

    def cabecalho():
        itens = []
        if brasao:
            w, h = ImageReader(io.BytesIO(brasao)).getSize()
            largura = brasao_cm * cm
            img = Image(io.BytesIO(brasao), width=largura, height=largura * h / w)
            img.hAlign = "CENTER"
            itens += [img, Spacer(1, 0.2 * cm)]
        itens += [p(linha, st_timbre) for linha in d.orgao_linhas]
        if d.orgao_linhas or brasao:
            itens.append(Spacer(1, 0.9 * cm))
        return itens

    def tabela_sem_borda(linhas, larguras, hAlign="LEFT"):
        t = Table(linhas, colWidths=larguras, hAlign=hAlign)
        t.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    # o Frame do reportlab tem 6 pt de folga de cada lado; descontamos para alinhar
    util = largura_util - 12

    def enderecamento():
        itens = [p(nz.tratamento_destinatario(d), st_ender)]
        if d.destinatario_nome:
            itens.append(Paragraph(f"<b>{escape(d.destinatario_nome)}</b>", st_ender))
        itens.append(p(d.destinatario_cargo, st_ender))
        if d.destinatario_orgao:
            itens.append(p(d.destinatario_orgao, st_ender))
        if d.estilo != "simples":
            itens.append(p(f"{d.cidade}/{d.uf}", st_ender))
        return itens

    def assinatura(com_cargo=True):
        itens = [
            Spacer(1, 1.8 * cm),  # espaço para assinatura (manual ou digital)
            HRFlowable(width=8 * cm, thickness=0.6, color="black", hAlign="CENTER"),
            Spacer(1, 0.15 * cm),
            Paragraph(f"<b>{escape(d.signatario_nome)}</b>", st_centro),
        ]
        if com_cargo and d.signatario_cargo:
            itens.append(p(d.signatario_cargo, st_centro))
        if com_cargo and d.signatario_ato:
            itens.append(p(d.signatario_ato, st_centro))
        return itens

    story = []

    # =============================== OFÍCIO ===============================
    if d.tipo == "oficio":
        story += cabecalho()
        story.append(tabela_sem_borda(
            [[Paragraph(f"<b>{escape(nz.identificacao(d))}</b>", st_linha), p(_local_data(d), st_data)]],
            [util * 0.5, util * 0.5],
        ))
        story += [Spacer(1, 0.8 * cm), *enderecamento(), Spacer(1, 0.7 * cm)]
        story.append(Paragraph(f"<b>Assunto:</b> {escape(s.assunto)}", st_linha))
        if d.estilo != "simples":
            story += [Spacer(1, 0.5 * cm), p(nz.vocativo(d), st_linha), Spacer(1, 0.2 * cm)]
        else:
            story.append(Spacer(1, 0.5 * cm))
        story += [p(x, st_corpo) for x in s.paragrafos[:-1]]
        story.append(KeepTogether([
            p(s.paragrafos[-1], st_corpo), Spacer(1, 0.3 * cm), p(nz.fecho(d), st_linha), *assinatura(),
        ]))

    # ============================= REQUERIMENTO ============================
    elif d.tipo == "requerimento":
        story += cabecalho()
        story += [*enderecamento(), Spacer(1, 1.0 * cm)]
        story += [Paragraph("REQUERIMENTO", st_titulo), Spacer(1, 0.6 * cm)]
        story.append(Paragraph(f"<b>Assunto:</b> {escape(s.assunto)}", st_linha))
        story.append(Spacer(1, 0.5 * cm))
        nome, resto = nz.abertura_requerimento(d)
        story.append(Paragraph(f"<b>{escape(nome)}</b>{escape(resto)}", st_corpo))
        story += [p(x, st_corpo) for x in s.paragrafos[:-1]]
        story.append(KeepTogether([
            p(s.paragrafos[-1], st_corpo), Spacer(1, 0.3 * cm),
            p(nz.FECHO_REQUERIMENTO, estilo("fecho_req", firstLineIndent=2.5 * cm)),
            Spacer(1, 0.4 * cm), p(_local_data(d), st_linha), *assinatura(),
        ]))

    # ============================== RELATÓRIO ==============================
    else:
        story += cabecalho()
        story += [Paragraph(escape(s.assunto.upper()), st_titulo), Spacer(1, 0.2 * cm)]
        story.append(Paragraph(f"<para alignment='center'>{escape(nz.identificacao(d))}</para>", st_linha))
        story.append(Spacer(1, 0.5 * cm))
        ident = [("Unidade:", d.unidade), ("Período:", d.periodo),
                 ("Responsável:", f"{d.signatario_nome} — {d.signatario_cargo}")]
        linhas = [[Paragraph(f"<b>{escape(r)}</b>", st_ender), p(v, st_ender)] for r, v in ident if v]
        story += [tabela_sem_borda(linhas, [3.2 * cm, util - 3.2 * cm]), Spacer(1, 0.7 * cm)]
        for i, sec in enumerate(s.secoes, start=1):
            story.append(p(f"{i}. {sec.titulo}", st_secao))
            blocos = [b.strip() for b in sec.texto.split("\n\n") if b.strip()] or [""]
            ultima = i == len(s.secoes)
            if ultima:
                story += [p(b, st_corpo) for b in blocos[:-1]]
                story.append(KeepTogether([
                    p(blocos[-1], st_corpo), Spacer(1, 0.5 * cm), p(_local_data(d), st_linha), *assinatura(),
                ]))
            else:
                story += [p(b, st_corpo) for b in blocos]

        # =========================== ANEXOS FOTOGRÁFICOS ===========================
    anexos = getattr(d, "anexos", None) or []
    if anexos:
        story.append(PageBreak())
        story.append(Paragraph("ANEXO – REGISTRO FOTOGRÁFICO", st_titulo))
        story.append(Spacer(1, 0.6 * cm))

        col_w = util / 2.0
        max_w = col_w - 0.6 * cm
        max_h = 8.0 * cm

        cells = []
        for idx, anexo in enumerate(anexos, start=1):
            img_bytes = getattr(anexo, "dados", None) or getattr(anexo, "bytes", None)
            if not img_bytes:
                continue
            
            pil_img = PILImage.open(io.BytesIO(img_bytes))
            orig_w, orig_h = pil_img.size
            escala = min(max_w / float(orig_w), max_h / float(orig_h))
            
            img = Image(io.BytesIO(img_bytes), width=orig_w * escala, height=orig_h * escala)
            img.hAlign = "CENTER"

            legenda = getattr(anexo, "legenda", "").strip()
            texto_leg = f"Foto {idx:02d}: {escape(legenda)}" if legenda else f"Foto {idx:02d}"
            p_leg = Paragraph(texto_leg, estilo(f"leg_{idx}", fontSize=9, alignment=TA_CENTER, leading=11))

            cells.append([img, Spacer(1, 0.15 * cm), p_leg])

        # Pad cells se o número for ímpar, para manter a grade 2xN
        if len(cells) % 2 != 0:
            cells.append([""])

        rows = []
        for i in range(0, len(cells), 2):
            rows.append([cells[i], cells[i+1]])

        if rows:
            t = Table(rows, colWidths=[col_w, col_w], hAlign="CENTER")
            t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0.2 * cm),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0.2 * cm),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6 * cm),
            ]))
            story.append(t)


    # --- Rodapé e numeração (página 2 em diante) ---
    contato = d.rodape_contato.strip()

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont(base, 9)
        if contato:
            canvas.setLineWidth(0.4)
            canvas.line(margem_esq_cm * cm, 1.9 * cm, A4[0] - margem_dir_cm * cm, 1.9 * cm)
            canvas.drawCentredString(
                (margem_esq_cm * cm + A4[0] - margem_dir_cm * cm) / 2, 1.45 * cm, contato
            )
        if doc.page >= 2:
            canvas.drawRightString(A4[0] - margem_dir_cm * cm, 1.0 * cm, f"Página {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=margem_esq_cm * cm, rightMargin=margem_dir_cm * cm,
        topMargin=margem_sup_cm * cm, bottomMargin=margem_inf_cm * cm,
        title=f"{nz.identificacao(d)} - {s.assunto}",
        author=d.signatario_nome, subject=s.assunto, creator="Fábrica de Documentos",
    )
    doc.build(story, onFirstPage=rodape, onLaterPages=rodape)
    return buf.getvalue()
