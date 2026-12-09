"""Compuerta de calidad del borrador de la documentación (Markdown y Word).

Uso (entorno efímero de uv, sin tocar pyproject.toml ni uv.lock):

    uv run --no-project --python 3.14 --with python-docx==1.2.0 \
        python tools/check_borrador.py MD DOCX [--filled all|N,N,...] \
        [--env-file PATH] [--device-config PATH] [--requirements PATH] \
        [--pruebas-dir PATH]

Código de salida 0 con una línea `borrador ok: ...`; código 1 imprimiendo cada
fallo en su propia línea con el prefijo `FALLA:`. Nunca imprime un secreto: solo
el nombre de la clave. Los archivos de secretos (.env y la configuración local del
dispositivo) se leen dentro del proceso; faltar no es un fallo.
"""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from docx import Document
from docx.oxml.ns import qn

RAIZ = Path(__file__).resolve().parent.parent

H1 = [
    "1. Portada", "2. Introducción", "3. Planteamiento del problema", "4. Objetivos",
    "5. Alcance del proyecto", "6. Limitaciones", "7. Descripción de la solución propuesta",
    "8. Requerimientos del sistema", "9. Tecnologías utilizadas", "10. Diseño del proyecto",
    "11. Desarrollo e implementación", "12. Pruebas realizadas", "13. Resultados obtenidos",
    "14. Conclusiones", "15. Recomendaciones", "16. Bibliografía",
]
H2 = {
    3: ["3.1 ¿Cuál es el problema?", "3.2 ¿A quién afecta?",
        "3.3 ¿Por qué es importante solucionarlo?", "3.4 Justificación"],
    4: ["4.1 Objetivo general", "4.2 Objetivos específicos"],
    7: ["7.1 Funcionamiento de la maqueta", "7.2 Funcionamiento de la aplicación",
        "7.3 Relación entre hardware, software y base de datos",
        "7.4 Procesos principales del sistema"],
    8: ["8.1 Requerimientos funcionales", "8.2 Requerimientos no funcionales"],
    10: ["10.1 Diseño de la maqueta", "10.2 Componentes utilizados", "10.3 Diagrama de conexión",
         "10.4 Diseño de pantallas principales", "10.5 Modelo de base de datos",
         "10.6 Flujo general del sistema"],
    11: ["11.1 Desarrollo de la aplicación", "11.2 Programación del microcontrolador",
         "11.3 Configuración de la base de datos", "11.4 Integración entre la maqueta y el sistema",
         "11.5 Funcionalidades implementadas"],
}
MARCADORES_PORTADA = [
    "[[PENDIENTE: logo de la institución]]", "[[PENDIENTE: nombre de la institución]]",
    "[[PENDIENTE: nombre del estudiante]]", "[[PENDIENTE: matrícula]]",
    "[[PENDIENTE: nombre del docente]]", "[[PENDIENTE: fecha de entrega]]",
]
ESTADOS = ["Implementado y probado", "Probado en portátil, pendiente en placa",
           "En desarrollo", "Planificado"]
HARDWARE = ["DEV-01", "DEV-02", "DEV-03", "DEV-04", "MAQ-03", "MAQ-04", "MAQ-05"]

SEP_RE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
PEND_RE = re.compile(r"\[\[PENDIENTE[^\]]*\]\]")
CRED_URL_RE = re.compile(r"://[^\s/:@]+:[^\s/@]+@")


def es_separador(linea):
    s = linea.strip()
    return s.startswith("|") and bool(SEP_RE.match(s)) and "-" in s


def partir_fila(linea):
    s = linea.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def lineas_sin_codigo(texto):
    """Líneas del Markdown fuera de bloques de código con vallas."""
    fuera, en_valla = [], False
    for linea in texto.splitlines():
        if linea.strip().startswith("```"):
            en_valla = not en_valla
            continue
        if not en_valla:
            fuera.append(linea)
    return fuera


def tablas_md(lineas):
    """Filas de cada tabla Markdown (misma regla que el conversor)."""
    tablas, i = [], 0
    while i < len(lineas):
        if lineas[i].strip().startswith("|") and i + 1 < len(lineas) and es_separador(lineas[i + 1]):
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                filas.append(lineas[i])
                i += 1
            tablas.append(filas)
        else:
            i += 1
    return tablas


def secciones_md(lineas):
    """Devuelve (lista de H1, dict n -> cuerpo H1, dict n -> {h2: cuerpo})."""
    h1s, cuerpo1, cuerpo2 = [], {}, {}
    n, h2 = 0, None
    for linea in lineas:
        m1 = re.match(r"^# (.+?)\s*$", linea)
        m2 = re.match(r"^## (.+?)\s*$", linea)
        if m1:
            h1s.append(m1.group(1))
            n = len(h1s)
            cuerpo1[n], cuerpo2[n], h2 = [], {}, None
        elif m2 and n:
            h2 = m2.group(1)
            cuerpo2[n][h2] = []
        elif n:
            cuerpo1[n].append(linea)
            if h2 is not None:
                cuerpo2[n][h2].append(linea)
    return h1s, cuerpo1, cuerpo2


def palabras(lineas):
    return len(re.findall(r"\S+", " ".join(lineas)))


def texto_docx(doc):
    partes = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for fila in t.rows:
            for celda in fila.cells:
                partes.append(celda.text)
    return "\n".join(partes)


def parrafos_antes_del_primer_salto(doc):
    antes = []
    for p in doc.paragraphs:
        salto = False
        for br in p._element.iter(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                salto = True
        if salto:
            break
        antes.append(p.text)
    return antes


def parsear_env(ruta):
    """Pares (clave, valor) de secretos de un archivo KEY=VALUE, sin imprimir valores."""
    sec = []
    p = Path(ruta)
    if not p.is_file():
        return sec
    for linea in p.read_text(encoding="utf-8", errors="replace").splitlines():
        s = linea.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        clave, valor = s.split("=", 1)
        clave = clave.strip()
        if clave.startswith("export "):
            clave = clave[7:].strip()
        valor = valor.strip().strip("'\"")
        if any(w in clave.upper() for w in ("TOKEN", "SECRET", "PASSWORD", "KEY")):
            sec.append((clave, valor))
        try:
            clave_url = urlsplit(valor)
            if clave_url.password:
                sec.append((clave, valor))
                sec.append((clave, clave_url.password))
        except ValueError:
            pass
    return sec


def recorrer_json(obj, ruta, sec):
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub = "%s.%s" % (ruta, k) if ruta else k
            if isinstance(v, str) and (k.lower() == "password" or "token" in k.lower()
                                       or "secret" in k.lower()):
                sec.append((sub, v))
            else:
                recorrer_json(v, sub, sec)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            recorrer_json(v, "%s[%d]" % (ruta, i), sec)


def parsear_device_config(ruta):
    sec = []
    p = Path(ruta)
    if not p.is_file():
        return sec
    try:
        recorrer_json(json.loads(p.read_text(encoding="utf-8")), "", sec)
    except (ValueError, OSError):
        pass
    return sec


def ids_requisitos(ruta):
    p = Path(ruta)
    if not p.is_file():
        return None
    ids = re.findall(r"\*\*([A-Z]+-\d{2})\*\*", p.read_text(encoding="utf-8"))
    vistos = []
    for i in ids:
        if i.split("-")[0] in ("DOC", "EXT") or i in vistos:
            continue
        vistos.append(i)
    return vistos


def pasan(directorio):
    """IDs de requisito con fila Pasa en docs/pruebas: (todas, solo planes de placa)."""
    todas, placa = set(), set()
    d = Path(directorio)
    if not d.is_dir():
        return todas, placa
    for archivo in sorted(d.glob("*.md")):
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if not linea.startswith("| F"):
                continue
            celdas = partir_fila(linea)
            if len(celdas) < 8 or not celdas[7].startswith("Pasa"):
                continue
            for rid in re.findall(r"[A-Z]+-\d{2}", celdas[1]):
                todas.add(rid)
                if archivo.name in ("01-05.md", "01-06.md"):
                    placa.add(rid)
    return todas, placa


def verificar(args):
    fallas = []
    md_texto = Path(args.md).read_text(encoding="utf-8")
    doc = Document(args.docx)
    fuera = lineas_sin_codigo(md_texto)
    h1s, cuerpo1, cuerpo2 = secciones_md(fuera)

    llenas = list(range(2, 17)) if args.filled == "all" else \
        [int(x) for x in args.filled.split(",") if x.strip()]
    todo = args.filled == "all"

    # 1. Encabezados del Markdown.
    if h1s != H1:
        fallas.append("FALLA: los encabezados H1 del Markdown no son las 16 secciones esperadas "
                      "en orden (hay %d: faltan %s)" % (
                          len(h1s), [t for t in H1 if t not in h1s] or "ninguno; orden distinto"))
    for n, titulos in H2.items():
        for t in titulos:
            if n not in cuerpo2 or t not in cuerpo2[n]:
                fallas.append("FALLA: falta el subencabezado «%s» en la sección %d" % (t, n))

    # 2. Relleno.
    for n in llenas:
        if n in cuerpo1:
            cuerpo = [l for l in cuerpo1[n] if not l.strip().startswith("#")]
            if palabras(cuerpo) < 30:
                fallas.append("FALLA: la sección %d tiene menos de 30 palabras" % n)
        else:
            fallas.append("FALLA: la sección %d no existe en el Markdown" % n)
    if todo:
        for n, titulos in H2.items():
            for t in titulos:
                if n in cuerpo2 and t in cuerpo2[n] and palabras(cuerpo2[n][t]) < 15:
                    fallas.append("FALLA: el apartado «%s» tiene menos de 15 palabras" % t)

    # 3. Marcadores PENDIENTE.
    docx_texto = texto_docx(doc)
    for m in MARCADORES_PORTADA:
        if m not in md_texto:
            fallas.append("FALLA: falta el marcador %s en el Markdown" % m)
        if m not in docx_texto:
            fallas.append("FALLA: falta el marcador %s en el docx" % m)
    marcadores = PEND_RE.findall(md_texto)
    if todo:
        if not any(m.startswith("[[PENDIENTE: fotografía") for m in marcadores):
            fallas.append("FALLA: ningún marcador [[PENDIENTE: fotografía ...]]")
        if not any(m.startswith("[[PENDIENTE: captura") for m in marcadores):
            fallas.append("FALLA: ningún marcador [[PENDIENTE: captura ...]]")
        for n in (13, 14):
            if not PEND_RE.search("\n".join(cuerpo1.get(n, []))):
                fallas.append("FALLA: la sección %d no tiene ningún marcador [[PENDIENTE" % n)

    # 4. Estructura del docx.
    h1_docx = [p.text.strip() for p in doc.paragraphs if p.style.name == "Heading 1"]
    if h1_docx != H1[1:]:
        fallas.append("FALLA: los Heading 1 del docx no son las secciones 2 a 16 en orden")
    h2_docx = {p.text.strip() for p in doc.paragraphs if p.style.name == "Heading 2"}
    for titulos in H2.values():
        for t in titulos:
            if t not in h2_docx:
                fallas.append("FALLA: el docx no tiene el Heading 2 «%s»" % t)
    portada = "\n".join(parrafos_antes_del_primer_salto(doc))
    for clave in ("Casa Domótica", "Institución:", "Asignatura:", "Proyecto:", "Integrante:",
                  "Matrícula:", "Docente:", "Fecha de entrega:"):
        if clave not in portada:
            fallas.append("FALLA: la portada del docx no contiene «%s» antes del primer salto de página"
                          % clave)
    with zipfile.ZipFile(args.docx) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    if "TOC \\o" not in xml:
        fallas.append("FALLA: el docx no contiene el campo TOC del índice")
    n_tab_md = len(tablas_md(fuera))
    if len(doc.tables) != n_tab_md or len(doc.tables) < 1:
        fallas.append("FALLA: tablas del docx (%d) distintas de las del Markdown (%d) o ninguna"
                      % (len(doc.tables), n_tab_md))

    # 5. Secretos.
    secretos = parsear_env(args.env_file) + parsear_device_config(args.device_config)
    vistos = set()
    for clave, valor in secretos:
        if len(valor) < 6 or valor.startswith("CHANGE-ME"):
            continue
        if (valor in md_texto or valor in docx_texto) and clave not in vistos:
            vistos.add(clave)
            fallas.append("FALLA: secreto filtrado: %s" % clave)
    for nombre, texto in (("Markdown", md_texto), ("docx", docx_texto)):
        if CRED_URL_RE.search(texto):
            fallas.append("FALLA: credenciales dentro de una URL en el %s" % nombre)

    # 6. Consistencia de la placa y de la base de datos.
    for i, linea in enumerate(md_texto.splitlines(), start=1):
        if "ESP32" in linea and "ESP8266" not in linea:
            fallas.append("FALLA: línea %d menciona ESP32 sin ESP8266" % i)
        if "SQLite" in linea and "PostgreSQL" not in linea:
            fallas.append("FALLA: línea %d menciona SQLite sin PostgreSQL" % i)

    # 7. Honestidad y trazabilidad de los requerimientos.
    if 8 in llenas:
        ids = ids_requisitos(args.requirements)
        if ids is None:
            fallas.append("FALLA: no existe el archivo de requisitos %s" % args.requirements)
            ids = []
        ok_todas, ok_placa = pasan(args.pruebas_dir)
        filas = []
        for tabla in tablas_md(fuera):
            for f in tabla[2:]:
                celdas = partir_fila(f)
                if re.match(r"^N?REQ\d+$", celdas[0]):
                    filas.append(celdas)
        if not any(re.match(r"^REQ\d+$", c[0]) for c in filas):
            fallas.append("FALLA: no hay ninguna fila REQn")
        if not any(re.match(r"^NREQ\d+$", c[0]) for c in filas):
            fallas.append("FALLA: no hay ninguna fila NREQn")
        citados = set()
        for c in filas:
            if len(c) != 4:
                fallas.append("FALLA: la fila %s no tiene 4 columnas" % c[0])
                continue
            rid, _, origen, estado = c
            cita = re.findall(r"[A-Z]+-\d{2}", origen)
            citados.update(cita)
            if not cita:
                fallas.append("FALLA: la fila %s no cita ningún requisito en Origen" % rid)
            if estado not in ESTADOS:
                fallas.append("FALLA: la fila %s tiene un Estado no permitido" % rid)
                continue
            if estado in ESTADOS[:2]:
                for r in cita:
                    if r not in ok_todas:
                        fallas.append("FALLA: la fila %s es «%s» pero %s no tiene fila Pasa en docs/pruebas"
                                      % (rid, estado, r))
            if estado == ESTADOS[0]:
                for r in cita:
                    if r in HARDWARE and r not in ok_placa:
                        fallas.append("FALLA: la fila %s es «Implementado y probado» pero %s depende "
                                      "de la placa y no tiene prueba Pasa en los planes de placa"
                                      % (rid, r))
        for r in ids:
            if r not in citados:
                fallas.append("FALLA: el requisito %s no aparece en ninguna fila REQ/NREQ" % r)

    return fallas, n_tab_md, len(marcadores)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("md")
    ap.add_argument("docx")
    ap.add_argument("--filled", default="all")
    ap.add_argument("--env-file", default=str(RAIZ / ".env"))
    ap.add_argument("--device-config", default=str(RAIZ / "firmware" / "device_config.json"))
    ap.add_argument("--requirements", default=str(RAIZ / ".planning" / "REQUIREMENTS.md"))
    ap.add_argument("--pruebas-dir", default=str(RAIZ / "docs" / "pruebas"))
    args = ap.parse_args(argv)
    fallas, n_tab, n_pend = verificar(args)
    if fallas:
        for f in fallas:
            print(f)
        return 1
    print("borrador ok: 16 secciones, %d tablas, %d marcadores PENDIENTE" % (n_tab, n_pend))
    return 0


if __name__ == "__main__":
    sys.exit(main())
