"""Convierte el borrador en Markdown a un documento Word (.docx).

Uso (entorno efímero de uv, sin tocar pyproject.toml ni uv.lock):

    uv run --no-project --python 3.14 --with python-docx==1.2.0 \
        python tools/md_to_docx.py ENTRADA.md SALIDA.docx

Soporta solo lo que usa el borrador: encabezados (# ## ###), párrafos, listas con
viñetas y numeradas, tablas con barras verticales, bloques de código con vallas,
negrita, cursiva, código en línea, enlaces y marcadores [[PENDIENTE: ...]]
resaltados en amarillo. La sección «Portada» no se emite como encabezado: se
convierte en la carátula (página 1), seguida de una página con el Índice (campo
TOC de Word) y el resto del documento.

Limitación conocida: todas las listas numeradas comparten una sola numeración de
Word, por lo que el borrador debe tener como máximo una lista numerada.

Solo usa la biblioteca estándar y `docx`; nunca importa código del proyecto.
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

USO = "Uso: python tools/md_to_docx.py ENTRADA.md SALIDA.docx"

TITULO = "Casa Domótica — Borrador inicial de la documentación"

TOKEN_RE = re.compile(
    r"(?P<pend>\[\[PENDIENTE:[^\]]*\]\])"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|`(?P<code>[^`]+)`"
    r"|\[(?P<ltext>[^\]]+)\]\((?P<lurl>[^)]+)\)"
    r"|\*(?P<ital>[^*]+)\*"
)
SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def es_separador(linea):
    """True si la línea es la fila separadora de una tabla Markdown."""
    s = linea.strip()
    return s.startswith("|") and bool(SEP_RE.match(s)) and "-" in s


def partir_fila(linea):
    """Devuelve las celdas de una fila de tabla Markdown."""
    s = linea.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def fuente_monoespaciada(run, size=None):
    run.font.name = "Courier New"
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is not None:
        rfonts.set(qn("w:eastAsia"), "Courier New")
        rfonts.set(qn("w:cs"), "Courier New")
    if size is not None:
        run.font.size = Pt(size)


def agregar_inline(par, texto, negrita=False, tam=None):
    """Agrega al párrafo `texto` con el formato en línea del Markdown."""
    pos = 0
    for m in TOKEN_RE.finditer(texto):
        if m.start() > pos:
            r = par.add_run(texto[pos:m.start()])
            r.bold = negrita or None
            if tam:
                r.font.size = Pt(tam)
        if m.group("pend") is not None:
            r = par.add_run(m.group("pend"))
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            r.bold = negrita or None
        elif m.group("bold") is not None:
            r = par.add_run(m.group("bold"))
            r.bold = True
        elif m.group("code") is not None:
            r = par.add_run(m.group("code"))
            fuente_monoespaciada(r, tam if tam else 10)
            r.bold = negrita or None
        elif m.group("ltext") is not None:
            r = par.add_run("%s (%s)" % (m.group("ltext"), m.group("lurl")))
            r.bold = negrita or None
        else:
            r = par.add_run(m.group("ital"))
            r.italic = True
            r.bold = negrita or None
        if tam and m.group("code") is None:
            r.font.size = Pt(tam)
        pos = m.end()
    if pos < len(texto):
        r = par.add_run(texto[pos:])
        r.bold = negrita or None
        if tam:
            r.font.size = Pt(tam)


def campo_complejo(par, instruccion, relleno):
    """Inserta un campo complejo de Word (begin, instrText, separate, texto, end)."""
    def fld(tipo):
        run = par.add_run()
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), tipo)
        run._element.append(el)

    fld("begin")
    run = par.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruccion
    run._element.append(instr)
    fld("separate")
    par.add_run(relleno)
    fld("end")


def configurar_documento(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is not None:
        rfonts.set(qn("w:eastAsia"), "Calibri")
        rfonts.set(qn("w:cs"), "Calibri")
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "es-ES")
    lang.set(qn("w:eastAsia"), "es-ES")
    rpr.append(lang)

    props = doc.core_properties
    props.title = TITULO
    props.author = ""
    props.last_modified_by = ""
    props.comments = ""

    # Word ofrece actualizar el índice al abrir el archivo.
    settings = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    despues_de = ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars",
                  "rsids", "mathPr", "themeFontLang", "clrSchemeMapping",
                  "decimalSymbol", "listSeparator")
    destino = None
    for hijo in settings:
        if hijo.tag.split("}")[-1] in despues_de:
            destino = hijo
            break
    if destino is not None:
        destino.addprevious(upd)
    else:
        settings.append(upd)


def cerrar_portada(doc):
    """Salto de página tras la carátula, Índice con campo TOC y otro salto."""
    doc.add_page_break()
    par = doc.add_paragraph()
    r = par.add_run("Índice")
    r.bold = True
    r.font.size = Pt(16)
    par = doc.add_paragraph()
    campo_complejo(par, ' TOC \\o "1-2" \\h \\z \\u ',
                   "Clic derecho y «Actualizar campo» para generar el índice.")
    doc.add_page_break()


def agregar_tabla(doc, filas):
    cab = partir_fila(filas[0])
    cuerpo = [partir_fila(f) for f in filas[2:]]
    ncols = len(cab)
    tabla = doc.add_table(rows=1 + len(cuerpo), cols=ncols)
    tabla.style = "Table Grid"
    for j, texto in enumerate(cab):
        celda = tabla.rows[0].cells[j]
        agregar_inline(celda.paragraphs[0], texto, negrita=True)
    for i, fila in enumerate(cuerpo, start=1):
        for j in range(ncols):
            texto = fila[j] if j < len(fila) else ""
            agregar_inline(tabla.rows[i].cells[j].paragraphs[0], texto)
    doc.add_paragraph()


def convertir(src, out):
    lineas = Path(src).read_text(encoding="utf-8").splitlines()
    doc = Document()
    configurar_documento(doc)

    n_enc = 0
    n_tab = 0
    en_valla = False
    en_portada = False
    parrafo = []

    def volcar_parrafo():
        if not parrafo:
            return
        texto = " ".join(p.strip() for p in parrafo)
        parrafo.clear()
        if en_portada:
            par = doc.add_paragraph()
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if texto.startswith("**Proyecto:**"):
                agregar_inline(par, texto, negrita=True, tam=18)
            else:
                agregar_inline(par, texto, tam=14)
        else:
            agregar_inline(doc.add_paragraph(), texto)

    i = 0
    while i < len(lineas):
        linea = lineas[i]
        s = linea.strip()

        if s.startswith("```"):
            volcar_parrafo()
            en_valla = not en_valla
            i += 1
            continue
        if en_valla:
            par = doc.add_paragraph()
            par.paragraph_format.space_before = Pt(0)
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = 1.0
            fuente_monoespaciada(par.add_run(linea), 9)
            i += 1
            continue

        if (s.startswith("<!--") and s.endswith("-->")) or s == "---":
            i += 1
            continue
        if not s:
            volcar_parrafo()
            i += 1
            continue

        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            volcar_parrafo()
            nivel, titulo = len(m.group(1)), m.group(2).strip()
            if en_portada:
                cerrar_portada(doc)
                en_portada = False
            if nivel == 1 and titulo.endswith("Portada"):
                en_portada = True
            else:
                doc.add_heading(titulo, level=nivel)
                n_enc += 1
            i += 1
            continue

        if s.startswith("|") and i + 1 < len(lineas) and es_separador(lineas[i + 1]):
            volcar_parrafo()
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                filas.append(lineas[i])
                i += 1
            agregar_tabla(doc, filas)
            n_tab += 1
            continue

        mb = re.match(r"^(\s*)[-*]\s+(.*)$", linea)
        mn = re.match(r"^(\s*)\d+\.\s+(.*)$", linea)
        if mb or mn:
            volcar_parrafo()
            if mb:
                estilo = "List Bullet 2" if len(mb.group(1)) >= 2 else "List Bullet"
                texto = mb.group(2)
            else:
                estilo = "List Number"
                texto = mn.group(2)
            agregar_inline(doc.add_paragraph(style=estilo), texto)
            i += 1
            continue

        parrafo.append(linea)
        i += 1

    volcar_parrafo()
    if en_portada:
        cerrar_portada(doc)

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return n_enc, n_tab


def main(argv):
    if len(argv) != 3:
        print(USO, file=sys.stderr)
        return 2
    n_enc, n_tab = convertir(argv[1], argv[2])
    print("docx ok: %d encabezados, %d tablas" % (n_enc, n_tab))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
