"""Versão editável (.docx) de ofício, requerimento e relatório (mesmo padrão do PDF)."""

from __future__ import annotations

import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image as PILImage
from docx.shared import Cm, Pt

from . import normalizador as nz
from .schemas import DadosOficio, SaidaRedator


def _fonte_estilo(estilo, nome: str, tamanho: int):
    estilo.font.name, estilo.font.size = nome, Pt(tamanho)
    rpr = estilo.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for atr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(atr), nome)


def _campo_pagina(par):
    run = par.add_run()
    for tipo, texto in (("begin", None), (None, "PAGE"), ("end", None)):
        if tipo:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tipo)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = texto
        run._r.append(el)


def _borda_superior(par):
    ppr = par._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    top = OxmlElement("w:top")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "000000")):
        top.set(qn(k), v)
    bdr.append(top)
    ppr.append(bdr)


def gerar_docx(
    d: DadosOficio,
    s: SaidaRedator,
    brasao: bytes | None = None,
    fonte: str = "Calibri",
    tamanho: int = 12,
    brasao_cm: float = 2.2,
    margem_esq_cm: float = 3.0,
    margem_dir_cm: float = 1.5,
    margem_sup_cm: float = 2.0,
    margem_inf_cm: float = 2.5,
) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin, sec.right_margin = Cm(margem_esq_cm), Cm(margem_dir_cm)
    sec.top_margin, sec.bottom_margin = Cm(margem_sup_cm), Cm(margem_inf_cm)
    largura_util = 21 - margem_esq_cm - margem_dir_cm

    normal = doc.styles["Normal"]
    _fonte_estilo(normal, fonte, tamanho)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.5

    def par(texto="", negrito=False, alinhamento=None, depois=0, linha=None, recuo=None, tam=None):
        p = doc.add_paragraph()
        if texto:
            r = p.add_run(texto)
            r.bold = negrito
            if tam:
                r.font.size = Pt(tam)
        if alinhamento is not None:
            p.alignment = alinhamento
        p.paragraph_format.space_after = Pt(depois)
        if linha:
            p.paragraph_format.line_spacing = linha
        if recuo:
            p.paragraph_format.first_line_indent = Cm(recuo)
        return p

    C, J = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.JUSTIFY
    local_data = nz.local_data(d)

    def cabecalho():
        if brasao:
            p = doc.add_paragraph()
            p.alignment = C
            p.add_run().add_picture(io.BytesIO(brasao), width=Cm(brasao_cm))
        for linha in d.orgao_linhas:
            par(linha, negrito=True, alinhamento=C, linha=1.15)
        if d.orgao_linhas or brasao:
            par(depois=6)

    def enderecamento():
        par(nz.tratamento_destinatario(d), linha=1.15)
        if d.destinatario_nome:
            par(d.destinatario_nome, negrito=True, linha=1.15)
        par(d.destinatario_cargo, linha=1.15)
        if d.destinatario_orgao:
            par(d.destinatario_orgao, linha=1.15)
        if d.estilo != "simples":
            par(f"{d.cidade}/{d.uf}", linha=1.15, depois=14)
        else:
            par(linha=1.15, depois=14)

    def assinatura():
        """Devolve os parágrafos do bloco de assinatura (mantidos juntos)."""
        esp = par()
        esp.paragraph_format.space_before = Pt(34)  # espaço para assinatura
        nome = par(d.signatario_nome, negrito=True, alinhamento=C, linha=1.15)
        nome.paragraph_format.left_indent = Cm(4)
        nome.paragraph_format.right_indent = Cm(4)
        _borda_superior(nome)
        blocos = [esp, nome]
        if d.signatario_cargo:
            blocos.append(par(d.signatario_cargo, alinhamento=C, linha=1.15))
        if d.signatario_ato:
            blocos.append(par(d.signatario_ato, alinhamento=C, linha=1.15))
        return blocos

    def manter_juntos(paragrafos):
        for p in paragrafos[:-1]:
            p.paragraph_format.keep_with_next = True

    # =============================== OFÍCIO ===============================
    if d.tipo == "oficio":
        cabecalho()
        p = doc.add_paragraph()
        p.paragraph_format.tab_stops.add_tab_stop(Cm(largura_util), WD_TAB_ALIGNMENT.RIGHT)
        p.add_run(nz.identificacao(d)).bold = True
        p.add_run(f"\t{local_data}")
        par(depois=6)
        enderecamento()
        p = doc.add_paragraph()
        p.add_run("Assunto: ").bold = True
        p.add_run(s.assunto)
        p.paragraph_format.space_after = Pt(12)
        if d.estilo != "simples":
            par(nz.vocativo(d), depois=4)
        corpo = [par(t, alinhamento=J, depois=6, recuo=2.5) for t in s.paragrafos]
        fecho = par(nz.fecho(d))
        manter_juntos([corpo[-1], fecho, *assinatura()])

    # ============================= REQUERIMENTO ============================
    elif d.tipo == "requerimento":
        cabecalho()
        enderecamento()
        par("REQUERIMENTO", negrito=True, alinhamento=C, depois=10, tam=tamanho + 2)
        p = doc.add_paragraph()
        p.add_run("Assunto: ").bold = True
        p.add_run(s.assunto)
        p.paragraph_format.space_after = Pt(12)
        nome, resto = nz.abertura_requerimento(d)
        p = doc.add_paragraph()
        p.alignment = J
        p.paragraph_format.first_line_indent = Cm(2.5)
        p.paragraph_format.space_after = Pt(6)
        p.add_run(nome).bold = True
        p.add_run(resto)
        corpo = [par(t, alinhamento=J, depois=6, recuo=2.5) for t in s.paragrafos]
        fecho = par(nz.FECHO_REQUERIMENTO, recuo=2.5, depois=8)
        data = par(local_data)
        manter_juntos([corpo[-1], fecho, data, *assinatura()])

    # ============================== RELATÓRIO ==============================
    else:
        cabecalho()
        par(s.assunto.upper(), negrito=True, alinhamento=C, tam=tamanho + 2)
        par(nz.identificacao(d), alinhamento=C, depois=8)
        ident = [("Unidade:", d.unidade), ("Período:", d.periodo),
                 ("Responsável:", f"{d.signatario_nome} — {d.signatario_cargo}")]
        for rotulo, valor in ident:
            if valor:
                p = par(linha=1.15)
                p.add_run(rotulo + " ").bold = True
                p.add_run(valor)
        par(depois=8)
        ultimo_par = None
        for i, secao in enumerate(s.secoes, start=1):
            h = par(f"{i}. {secao.titulo}", negrito=True)
            h.paragraph_format.keep_with_next = True
            for b in [x.strip() for x in secao.texto.split("\n\n") if x.strip()]:
                ultimo_par = par(b, alinhamento=J, depois=6, recuo=2.5)
        data = par(local_data)
        data.paragraph_format.space_before = Pt(10)
        manter_juntos([ultimo_par, data, *assinatura()])

    if d.anexos:
        doc.add_page_break()
        par("ANEXO – REGISTRO FOTOGRÁFICO", negrito=True, alinhamento=C, tam=tamanho + 2)
        doc.add_paragraph()
        
        # Agrupar anexos em pares
        for i in range(0, len(d.anexos), 2):
            par_foto = doc.add_paragraph()
            par_foto.alignment = C
            
            # Tabela para organizar fotos (2 colunas)
            table = doc.add_table(rows=1, cols=2)
            table.alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            for j, anexo in enumerate(d.anexos[i:i+2]):
                cell = table.cell(0, j)
                p = cell.add_paragraph()
                p.alignment = C
                
                # Calcular dimensões
                img_data = io.BytesIO(anexo.bytes)
                pil_img = PILImage.open(img_data)
                w, h = pil_img.size
                aspect = h / float(w)
                
                # Definir largura máxima em cm, converter para Cm do docx
                max_w_cm = 7
                if w > h:
                    width_cm = min(max_w_cm, w/100) # Simulação simples para tamanho
                    height_cm = width_cm * aspect
                else:
                    height_cm = min(7, h/100)
                    width_cm = height_cm / aspect
                    
                p.add_run().add_picture(img_data, width=Cm(width_cm))
                if anexo.legenda:
                    cell.add_paragraph(anexo.legenda, style=None).alignment = C
            
            # Ajustar colunas se houver apenas uma imagem na linha
            if len(d.anexos[i:i+2]) == 1:
                table.cell(0, 1).merge(table.cell(0, 1)) # Não faz nada útil para centralizar

    # Rodapé: contato em todas as páginas; "Página N" só da 2ª em diante
    sec.different_first_page_header_footer = True
    contato = d.rodape_contato.strip()
    for rodape, numerar in ((sec.first_page_footer, False), (sec.footer, True)):
        rodape.is_linked_to_previous = False
        p = rodape.paragraphs[0]
        p.alignment = C
        if contato:
            p.add_run(contato).font.size = Pt(9)
        if numerar:
            p2 = rodape.add_paragraph()
            p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p2.add_run("Página ").font.size = Pt(9)
            _campo_pagina(p2)

    doc.core_properties.title = f"{nz.identificacao(d)} - {s.assunto}"
    doc.core_properties.author = d.signatario_nome
    doc.core_properties.subject = s.assunto

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
