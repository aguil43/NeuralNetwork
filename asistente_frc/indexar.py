"""Crea el índice de búsqueda a partir de las fuentes descargadas.

Uso:  python asistente_frc/indexar.py

Cada fragmento conserva su dirección, para citar siempre la fuente original.
Si un párrafo de WPILib tiene traducción oficial al español, se guarda también.
"""

import html as html_
import io
import json
import re
import sys
import tarfile

import numpy as np
from bs4 import BeautifulSoup, Tag

import fuentes
from buscador import (FRAGMENTOS, SALIDA, VECTORES, VECTORES_CHARLA, Codificador,
                      frases_de_charla, texto_indexable)

VERSION = "2027"  # "stable" cambia cada temporada: se comprueba al indexar
MAX_PALABRAS = 180
OMITIR = re.compile(
    r"/(404|genindex|search)\.html$"
    r"|docs/migration/"  # guía de Phoenix 5 a 6: mezcla código obsoleto
    r"|frc-kickoff-concepts/20\d\d/game-breakdown"  # reglas de temporadas pasadas
    r"|wcproducts\.com/.*kit-contents")  # listas de piezas: solo números de catálogo
# En esta página, los datos del NEO 2.0 aparecen sin decir de qué motor son. La
# página propia del NEO 2.0 los da bien.
AMBIGUOS = {("ion-build/motion/neo-brushless-motors", "NEO Brushless Motors > Motor Specifications")}
PREFIJOS = {"CTR Electronics (CC BY-NC-ND)": "Phoenix 6 > ", "PathPlanner": "PathPlanner > ",
            "West Coast Products": "WCP > "}
TRADUCCIONES = "https://codeload.github.com/wpilibsuite/wpilib-docs-translations/tar.gz/refs/heads/main"


def limpio(nodo):
    texto = " ".join(nodo.get_text(" ", strip=True).split())
    return re.sub(r" ([.,;:)\]])", r"\1", re.sub(r"([(\[]) ", r"\1", texto))


def leer_tabla(tabla):
    return [[limpio(c) for c in fila.find_all(["td", "th"])] for fila in tabla.find_all("tr")]


def filas_de_tabla(filas):
    """Escribe cada fila con el nombre de sus columnas.

    Sin eso, "Stall Torque 3.6 4.21" no dice a qué motor corresponde cada valor.
    """
    filas = [f for f in filas if any(f)]
    if not filas:
        return
    # Una celda inicial vacía repite la de arriba (celdas combinadas).
    for arriba, fila in zip(filas[1:], filas[2:]):
        for i in range(min(len(arriba), len(fila))):
            if fila[i]:
                break
            fila[i] = arriba[i]
    titulos = filas[0]
    if len(titulos) <= 2 or len(filas) == 1:
        yield from (" | ".join(f) for f in filas)
        return
    for fila in filas[1:]:
        celdas = [f"{t}: {c}" if t else c for t, c in zip(titulos[1:], fila[1:]) if c]
        yield f"{fila[0]} | " + " | ".join(celdas)


def bloques(nodo, lenguaje=""):
    """Recorre una sección y entrega ("texto" | "codigo", contenido, lenguaje)."""
    for hijo in nodo.children:
        if not isinstance(hijo, Tag):
            continue
        clases = hijo.get("class") or []
        if hijo.name in ("section", "h1", "h2", "h3", "h4", "h5", "h6",
                         "script", "style", "img", "video", "iframe", "input"):
            continue  # las subsecciones se procesan aparte
        if "toctree-wrapper" in clases:
            continue
        if "sphinx-tabs" in clases or "sd-tab-set" in clases:
            nombre = ""
            for parte in hijo.find_all(["label", "button", "div"]):
                c = parte.get("class") or []
                if "sd-tab-label" in c or "sphinx-tabs-tab" in c:
                    nombre = limpio(parte)
                elif "sd-tab-content" in c or "sphinx-tabs-panel" in c:
                    yield from bloques(parte, nombre)
        elif hijo.name == "pre":
            yield "codigo", hijo.get_text().strip("\n"), lenguaje
        elif hijo.name == "table":
            for fila in filas_de_tabla(leer_tabla(hijo)):
                yield "texto", fila, ""
        elif hijo.name == "dt":
            yield "texto", limpio(hijo) + ":", ""
        elif hijo.name in ("p", "figcaption"):
            if texto := limpio(hijo):
                yield "texto", texto, ""
        elif hijo.name in ("ul", "ol"):
            for li in hijo.find_all("li", recursive=False):
                if not li.find("pre"):
                    yield "texto", "- " + limpio(li), ""
                else:
                    yield from bloques(li, lenguaje)
        else:
            yield from bloques(hijo, lenguaje)


def normal(texto):
    """Deja solo letras y números, sin marcas de reStructuredText, para comparar."""
    texto = re.sub(r":[\w:+-]+:`([^`<]*?)\s*(?:<[^>]*>)?`", r"\1", texto)
    texto = re.sub(r"`([^`<]+?)\s*<[^>]*>`_*", r"\1", texto)
    texto = texto.replace("|reg|", "").replace("\\", "").replace("®", "")
    return " ".join(re.findall(r"\w+", texto.lower()))


def marcas_fuera(texto):
    texto = re.sub(r":[\w:+-]+:`([^`<]*?)\s*(?:<[^>]*>)?`", r"\1", texto)
    texto = re.sub(r"`([^`<]+?)\s*<[^>]*>`_*", r"\1", texto)
    return texto.replace("\\ |reg|", "®").replace("|reg|", "®").replace("``", "").replace("**", "")


def leer_traducciones():
    """Devuelve {párrafo en inglés normalizado: párrafo oficial en español}."""
    archivo = fuentes.DATOS / "traducciones.tar.gz"
    if not archivo.exists():
        archivo.write_bytes(fuentes.bajar(TRADUCCIONES))

    def campo(bloque, clave):
        m = re.search(rf'^{clave} ((?:".*"\n?)+)', bloque, re.M)
        return "".join(re.findall(r'"(.*)"', m[1])).replace('\\"', '"').replace("\\\\", "\\") if m else ""

    resultado = {}
    with tarfile.open(archivo) as tar:
        for miembro in tar:
            if "/locale/es/" in miembro.name and miembro.name.endswith(".po"):
                contenido = io.TextIOWrapper(tar.extractfile(miembro), "utf-8").read()
                for bloque in contenido.split("\n\n")[1:]:
                    ingles, espanol = campo(bloque, "msgid"), campo(bloque, "msgstr")
                    if ingles and espanol and ingles != espanol and "#, fuzzy" not in bloque:
                        resultado[normal(ingles)] = marcas_fuera(espanol)
    return resultado


def agrupar(base, partes):
    """Junta los bloques de una sección en fragmentos de tamaño parecido."""
    texto, codigo, largo = [], [], 0
    for tipo, contenido, lenguaje in partes:
        if tipo == "codigo":
            codigo.append([lenguaje, contenido])
            continue
        # Un párrafo larguísimo se corta por frases.
        trozos = [contenido]
        if len(contenido.split()) > MAX_PALABRAS:
            trozos = re.split(r"(?<=[.;]) ", contenido)
        for trozo in trozos:
            n = len(trozo.split())
            if texto and largo + n > MAX_PALABRAS:
                yield {**base, "texto": "\n".join(texto), "codigo": codigo}
                texto, codigo, largo = [], [], 0
            texto.append(trozo)
            largo += n
    if codigo or largo >= 10:  # descarta secciones vacías
        yield {**base, "texto": "\n".join(texto), "codigo": codigo}


def fragmentar_html(fuente, url, html):
    sopa = BeautifulSoup(html, "html.parser")
    cuerpo = (sopa.find(attrs={"itemprop": "articleBody"}) or sopa.find(attrs={"role": "main"})
              or sopa.find("article"))
    if not cuerpo:
        return
    for sobra in cuerpo.select("a.headerlink, span.linenos"):
        sobra.decompose()
    for seccion in cuerpo.find_all("section"):
        titulos = []
        for s in [seccion, *seccion.find_parents("section")]:
            titulo = s.find(["h1", "h2", "h3", "h4", "h5", "h6"], recursive=False)
            if titulo:
                titulos.insert(0, limpio(titulo))
        base = {"fuente": fuente, "ruta": " > ".join(titulos),
                "url": f"{url}#{seccion.get('id', '')}"}
        yield from agrupar(base, bloques(seccion))


def fragmentar_md(fuente, url, md):
    """Divide las páginas de REV y PathPlanner, que vienen en Markdown."""
    md = re.sub(r"^> For the complete documentation index.*$", "", md, flags=re.M)
    md = re.sub(r"\{%.*?%\}", "", md)
    md = re.sub(r'^\{style=.*\}$|^> ?', "", md, flags=re.M)  # avisos de PathPlanner
    titulos, partes, codigo, tabla = [], [], None, []
    # Las tablas HTML van en una sola línea: se pasan al formato de barras.
    md = re.sub(r"<table.*?</table>", lambda m: "\n" + "\n".join(
        "| " + " | ".join(f) + " |" for f in leer_tabla(BeautifulSoup(m[0], "html.parser"))) + "\n",
        md, flags=re.S)

    def cerrar_tabla():
        partes.extend(("texto", fila, "") for fila in filas_de_tabla(tabla))
        tabla.clear()

    def cerrar():
        base = {"fuente": fuente, "ruta": " > ".join(titulos), "url": url}
        return list(agrupar(base, partes))

    for linea in md.split("\n"):
        if codigo is None and linea.strip().startswith("|"):
            if not re.fullmatch(r"[\s|:-]*", linea):
                tabla.append([limpiar_md(c) for c in linea.strip().strip("|").split("|")])
            continue
        cerrar_tabla()
        if linea.strip().startswith("```"):
            if codigo is None:
                codigo = [linea.strip("` \t").split(" ")[0], []]
            else:
                partes.append(("codigo", "\n".join(codigo[1]), codigo[0]))
                codigo = None
        elif codigo is not None:
            codigo[1].append(linea)
        elif m := re.match(r"(#{1,5}) (.+)", linea):
            yield from cerrar()
            partes = []
            titulos = titulos[: len(m[1]) - 1] + [limpiar_md(m[2])]
        elif not re.fullmatch(r"[\s|:-]*", linea) and (texto := limpiar_md(linea)):
            partes.append(("texto", texto, ""))
    cerrar_tabla()
    yield from cerrar()


def fragmentar_java(fuente, url, codigo):
    """Un fragmento por cada método público, con su descripción (Javadoc) si la tiene."""
    patron = (r"(?:/\*\*((?:(?!\*/).)*)\*/\s*)?(?:@\w+(?:\([^)]*\))?\s*)*"
              r"(public static (?!class)[^{;=]+\([^{;=]*\)\s*)\{")
    for m in re.finditer(patron, codigo, re.S):
        nota = "" if m[1] else "Method: " + " ".join(re.findall(
            r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", re.search(r"(\w+)\s*\(", m[2])[1]))
        nota = nota or " ".join(re.sub(r"^\s*\*", "", x).strip() for x in m[1].split("\n"))
        nota = re.sub(r"\{@\w+ ([^}]*)\}|<[^>]+>", r"\1", nota)
        nota = re.sub(r"\s*@param (\w+)", r"\n- \1:", nota).replace("@return", "\nReturns:")
        firma = " ".join(m[2].split())
        nombre = re.search(r"(\w+)\s*\(", firma)[1]
        if re.search(r"LimelightNT|DoubleArray|^to[A-Z]|^extract", nombre):
            continue  # funciones internas
        linea = codigo[: m.start(2)].count("\n") + 1
        yield {"fuente": fuente, "ruta": f"Limelight > LimelightHelpers > {nombre}",
               "url": f"{url}#L{linea}", "texto": " ".join(nota.split(" ")).strip(),
               "codigo": [["Java", firma]]}


def fragmentar_texto(fuente, url, contenido):
    """Texto sin formato (un PDF o una página guardada a mano), por párrafos."""
    titulo, texto = contenido
    # Los PDF cortan las líneas a mitad de frase: se juntan hasta un punto final.
    parrafos, actual = [], []
    for linea in texto.split("\n"):
        linea = " ".join(linea.split())
        if not linea:
            if actual:
                parrafos.append(" ".join(actual))
                actual = []
            continue
        actual.append(linea)
        if re.search(r"[.:;!?]$", linea):
            parrafos.append(" ".join(actual))
            actual = []
    if actual:
        parrafos.append(" ".join(actual))
    base = {"fuente": fuente, "ruta": titulo, "url": url}
    yield from agrupar(base, [("texto", p, "") for p in parrafos if len(p.split()) > 1])


def limpiar_md(linea):
    linea = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", linea)
    linea = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", linea)
    linea = html_.unescape(re.sub(r"<[^>]+>", " ", linea))
    linea = re.sub(r"\*\*|__|\\", "", linea).strip()
    linea = re.sub(r"^[*-] ", "- ", linea)
    return " ".join(linea.strip("| ").split())


if __name__ == "__main__":
    fuentes.descargar()
    traducciones = leer_traducciones()
    fragmentos, traducidos, temporada = [], 0, False
    for fuente, url, formato, contenido in fuentes.leer():
        if OMITIR.search(url):
            continue
        # Solo el menú dice la temporada ("2027 Overview"), y no en todas las páginas.
        temporada = temporada or (fuente == "WPILib" and f"{VERSION} Overview" in contenido)
        fragmentar = {"html": fragmentar_html, "md": fragmentar_md, "java": fragmentar_java,
                      "texto": fragmentar_texto}[formato]
        for f in fragmentar(fuente, url, contenido):
            # "Build an Auto" o "Configuration" no dicen de qué programa se trata.
            f["ruta"] = PREFIJOS.get(fuente, "") + f["ruta"]
            if any(url.endswith(u) and f["ruta"] == ruta for u, ruta in AMBIGUOS):
                continue
            if fuente == "WPILib":
                parrafos = f["texto"].split("\n")
                espanol = [traducciones.get(normal(p.removeprefix("- "))) for p in parrafos]
                largo = sum(len(p) for p in parrafos)
                # Solo si está traducido casi todo: mezclar idiomas confunde.
                if sum(len(p) for p, e in zip(parrafos, espanol) if e) > 0.8 * largo:
                    f["espanol"] = "\n".join(e or p for p, e in zip(parrafos, espanol))
                    traducidos += 1
            fragmentos.append(f)
    if not temporada:
        sys.exit(f"La documentación de WPILib descargada no parece ser la {VERSION}.")
    # Quita textos repetidos entre páginas.
    unicos = list({(f["ruta"], f["texto"], str(f["codigo"])): f for f in fragmentos}.values())
    for nombre in dict.fromkeys(f["fuente"] for f in unicos):
        print(f"  {nombre}: {sum(f['fuente'] == nombre for f in unicos)} fragmentos")
    print(f"Con traducción oficial: {traducidos}. Calculando vectores...", flush=True)

    codificar = Codificador()
    SALIDA.mkdir(exist_ok=True)
    textos = [texto_indexable(f) for f in unicos]
    # Reutiliza los vectores de los textos que no cambiaron desde la última vez.
    previos = {}
    if FRAGMENTOS.exists() and VECTORES.exists():
        anteriores = json.loads(FRAGMENTOS.read_text(encoding="utf-8"))
        vectores = np.load(VECTORES)
        if len(anteriores) == len(vectores):
            previos = {texto_indexable(f): v for f, v in zip(anteriores, vectores)}
    nuevos = [t for t in dict.fromkeys(textos) if t not in previos]
    print(f"  {len(nuevos)} textos nuevos o modificados", flush=True)
    if nuevos:
        previos.update(zip(nuevos, codificar(nuevos, "passage")))
    np.save(VECTORES, np.stack([previos[t] for t in textos]))
    np.save(VECTORES_CHARLA, codificar(frases_de_charla(), "query"))
    FRAGMENTOS.write_text(json.dumps(unicos, ensure_ascii=False), encoding="utf-8")
    print("Índice creado. Para usarlo: python asistente_frc/asistente.py")
