"""Descarga las fuentes del asistente, solo de sitios que lo permiten.

Se revisaron la licencia y el robots.txt de cada una (diciembre de 2026):
  WPILib        CC BY 4.0. Desde 2027 está en dos sitios: docs.wpilib.org (software)
                y frcdocs.wpilib.org (hardware, Systemcore, primeros pasos)
  REV Robotics  robots.txt: ai-train=yes, search=yes, ai-input=yes
  West Coast Products  robots.txt: ai-train=yes, search=yes, ai-input=yes
  Game Manual 0 CC BY-NC 2.0 (sin uso comercial)
  PhotonVision  GPL-3.0
  CTRE          CC BY-NC-ND 4.0: se puede copiar citando el origen y sin uso
                comercial, pero no publicar versiones adaptadas. Las explicaciones
                en español lo son: no abras este asistente al público con ella.
  PathPlanner   MIT
  Limelight     MIT, solo la biblioteca LimelightHelpers
  LearnFRC      CC BY-NC-SA 4.0, solo el glosario de su repositorio de GitHub
Quedan fuera Chief Delphi y AndyMark (ai-train=no), FRCDesign.org, The Thrifty Bot
y la documentación web de Limelight (no indican licencia), Onshape (sus términos
prohíben el acceso automático y la minería de datos), LearnFRC (su texto es
CC BY-NC-SA 4.0, pero sus términos prohíben el scraping y las lecciones solo están
en la web; se usa su glosario, que está en GitHub) y firstinspires.org (prohíbe el acceso automático; permite descargar a
mano para uso personal y no comercial).

Lo descargado a mano, como el manual del juego o las guías de premios de FIRST, va
en datos/frc/Documentos del equipo/ (ver leer_documentos).
"""

import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from bs4 import BeautifulSoup

DATOS = Path(__file__).resolve().parent.parent / "datos" / "frc"
PAUSA = 0.3  # segundos entre páginas, para no cargar los servidores

# Temporada 2027: Systemcore. Cada sitio se guarda en su propio ZIP.
WPILIB = {  # archivo -> (dirección, ZIP)
    "wpilib-2027.zip": ("https://docs.wpilib.org/en/stable/",
                        "https://docs.wpilib.org/_/downloads/en/stable/htmlzip/"),
    "frcdocs-2027.zip": ("https://frcdocs.wpilib.org/en/stable/",
                         "https://frcdocs.wpilib.org/_/downloads/en/stable/htmlzip/"),
}
REV = "https://docs.revrobotics.com/"
GITBOOK = {  # nombre -> (dirección, mapa del sitio, secciones; None = todas)
    "REV Robotics": (REV, REV + "sitemap.xml",
                     ("ion-build/", "ion-control/", "brushless/", "revlib/",
                      "frc-kickoff-concepts/", "rev-crossover-products/", "docs/ion/")),
    "West Coast Products": ("https://docs.wcproducts.com/welcome/",
                            "https://docs.wcproducts.com/welcome/sitemap.xml", None),
}
DOCUMENTOS = DATOS / "Documentos del equipo"
EXTENSIONES = (".pdf", ".html", ".htm", ".md", ".txt")
SPHINX = {  # nombre -> (dirección, páginas que se omiten)
    "Game Manual 0": ("https://gm0.org/en/latest/",
                      r"contribut|software/|appendix|gm0-|index$|awards|style"),
    "PhotonVision": ("https://docs.photonvision.org/en/latest/", r"contributing|index$"),
    "CTR Electronics (CC BY-NC-ND)": (
        "https://v6.docs.ctr-electronics.com/en/stable/",
        r"^(404|index)$|migration/|licensing/|devblog|tuner-history|tuner-evolution|nonfrc"),
}
# Versiones fijas de la temporada 2026
PATHPLANNER = ("mjansen4857/pathplanner", "e02bbf3176588166e8fe5192ab8dea85f6d62f7a")
LIMELIGHT = ("LimelightVision/limelightlib-wpijava", "7a3f813935f0db89e99dbaebd4b075a5946cc1cd")
LEARNFRC = ("kidflash2jahaan/LearnFRC", "8e8624c8f6b31fecb70d4e90e278ae96af942fbf")
GITHUB_CRUDO = "https://raw.githubusercontent.com/{}/{}/"


def bajar(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "proyecto-educativo-frc/1.0"})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        return r.read()


def bajar_paginas(carpeta, paginas):
    """Baja {nombre de archivo: dirección}; omite las que ya están."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, url in paginas.items():
        archivo = carpeta / nombre
        if archivo.exists():
            continue
        try:
            archivo.write_bytes(bajar(url))
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"  omitida {url}: {error}")
        time.sleep(PAUSA)


def descargar():
    DATOS.mkdir(parents=True, exist_ok=True)
    for nombre, (_, zip_) in WPILIB.items():
        archivo = DATOS / nombre
        if not archivo.exists():
            print(f"Descargando {nombre}...", flush=True)
            temporal = archivo.with_suffix(".parcial")
            temporal.write_bytes(bajar(zip_))
            temporal.rename(archivo)

    for nombre, bajar_fuente in FUENTES.items():
        # Cada fuente tiene su marca, para poder añadir otras sin repetir todo.
        listo = DATOS / nombre / ".completa"
        if not listo.exists():
            print(f"Descargando {nombre}...", flush=True)
            bajar_fuente(nombre)
            listo.touch()


def bajar_gitbook(nombre):
    """Los sitios de GitBook dan cada página en Markdown añadiendo ".md"."""
    sitio, mapa_principal, secciones = GITBOOK[nombre]
    paginas = {}
    for mapa in re.findall(r"<loc>(.*?)</loc>", bajar(mapa_principal).decode()):
        for url in re.findall(r"<loc>(.*?)</loc>", bajar(mapa).decode()):
            camino = url.removeprefix(sitio)
            if url.startswith(sitio) and camino and (secciones is None or camino.startswith(secciones)):
                paginas[camino.replace("/", "__") + ".md"] = url + ".md"
    bajar_paginas(DATOS / nombre, paginas)


def bajar_sphinx(nombre):
    sitio, omitir = SPHINX[nombre]
    # searchindex.js trae la lista de todas las páginas de un sitio Sphinx.
    indice = bajar(sitio + "searchindex.js").decode()
    lista = re.search(r'"?docnames"?:\s*\[(.*?)\]', indice)[1]
    bajar_paginas(DATOS / nombre, {
        p.replace("/", "__") + ".html": f"{sitio}{p}.html"
        for p in re.findall(r'"([^"]+)"', lista) if not re.search(omitir, p)})


def bajar_pathplanner(nombre):
    repo, commit = PATHPLANNER
    arbol = json.loads(bajar(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))
    temas = [x["path"] for x in arbol["tree"] if re.match(r"Writerside/topics/.+\.md$", x["path"])]
    bajar_paginas(DATOS / nombre, {
        t.split("/")[-1]: GITHUB_CRUDO.format(repo, commit) + t for t in temas})


def bajar_limelight(nombre):
    bajar_paginas(DATOS / nombre, {
        "LimelightHelpers.java": GITHUB_CRUDO.format(*LIMELIGHT) + "LimelightHelpers.java"})


def bajar_learnfrc(nombre):
    bajar_paginas(DATOS / nombre, {
        "glossary-data.ts": GITHUB_CRUDO.format(*LEARNFRC) + "src/lib/glossary-data.ts"})


def glosario_learnfrc(codigo):
    """Cada término del glosario de LearnFRC, desde su archivo de TypeScript."""
    cadena = r'"((?:[^"\\]|\\.)*)"'
    for bloque in re.split(r"\n  \{\n", codigo)[1:]:
        campos = {c: json.loads(f'"{v}"') for c, v in re.findall(r"(\w+):\s*" + cadena, bloque)}
        otros = re.search(r"alsoCalled:\s*\[([^\]]*)\]", bloque)
        if "term" in campos and "definition" in campos:
            campos["alsoCalled"] = re.findall(cadena, otros[1]) if otros else []
            yield campos


FUENTES = {**dict.fromkeys(GITBOOK, bajar_gitbook), **dict.fromkeys(SPHINX, bajar_sphinx),
           "PathPlanner": bajar_pathplanner, "Limelight": bajar_limelight,
           "LearnFRC (CC BY-NC-SA)": bajar_learnfrc}


def leer():
    """Entrega (fuente, dirección, formato, contenido) de cada página."""
    vistas = set()
    for nombre, (sitio, _) in WPILIB.items():
        with zipfile.ZipFile(DATOS / nombre) as z:
            for n in sorted(z.namelist()):
                pagina = n.split("/", 1)[-1]
                if (not n.endswith(".html") or not pagina.startswith("docs/") or pagina in vistas
                        or pagina.startswith(("docs/contributing/", "docs/legal/", "docs/beta/"))):
                    continue
                html = z.read(n).decode("utf-8")
                # Cada sitio trae avisos que redirigen a las páginas que se mudaron al otro.
                if 'http-equiv="refresh"' not in html:
                    vistas.add(pagina)
                    yield "WPILib", sitio + pagina, "html", html
    for nombre, (sitio, _, _) in GITBOOK.items():
        for archivo in sorted((DATOS / nombre).glob("*.md")):
            md = archivo.read_text(encoding="utf-8")
            if not md.startswith("# Page Not Found"):  # páginas de sección sin versión .md
                yield nombre, sitio + archivo.stem.replace("__", "/"), "md", md
    for nombre, (sitio, _) in SPHINX.items():
        for archivo in sorted((DATOS / nombre).glob("*.html")):
            yield nombre, sitio + archivo.name.replace("__", "/"), "html", archivo.read_text(encoding="utf-8")
    for archivo in sorted((DATOS / "PathPlanner").glob("*.md")):
        yield ("PathPlanner", f"https://pathplanner.dev/{archivo.stem.lower()}.html", "md",
               archivo.read_text(encoding="utf-8"))
    repo, commit = LIMELIGHT
    yield ("Limelight", f"https://github.com/{repo}/blob/{commit}/LimelightHelpers.java", "java",
           (DATOS / "Limelight" / "LimelightHelpers.java").read_text(encoding="utf-8"))
    codigo = (DATOS / "LearnFRC (CC BY-NC-SA)" / "glossary-data.ts").read_text(encoding="utf-8")
    for t in glosario_learnfrc(codigo):
        enlace = re.sub(r"[^a-z0-9]+", "-", t["term"].lower()).strip("-")
        texto = t["definition"]
        if t.get("abbr"):
            texto = f"{t['term']} ({t['abbr']}): {texto}"
        if t["alsoCalled"]:
            texto += "\nAlso called: " + ", ".join(t["alsoCalled"]) + "."
        if t.get("inMatch"):
            texto += "\n" + t["inMatch"]
        yield ("LearnFRC (CC BY-NC-SA)", f"https://learnfrc.com/glossary/{enlace}", "texto",
               (f"LearnFRC > Glosario > {t['category']} > {t['term']}", texto))
    yield from leer_documentos()


def leer_documentos():
    """Archivos que el equipo descargó a mano: el manual del juego, guías de premios...

    Admite PDF, HTML, Markdown y texto. El archivo opcional "fuentes.txt" da a cada
    uno un nombre y la dirección de donde se bajó, una línea por archivo:
        manual-2027.pdf | Manual del juego 2027 | https://...
    Entrega (fuente, dirección, "texto", (título, texto)); un PDF, una vez por página.
    """
    if not DOCUMENTOS.exists():
        return
    datos = {}
    lista = DOCUMENTOS / "fuentes.txt"
    if lista.exists():
        for linea in lista.read_text(encoding="utf-8").splitlines():
            partes = [p.strip() for p in linea.split("|")]
            if len(partes) >= 2 and not linea.startswith("#"):
                datos[partes[0]] = (partes[1], partes[2] if len(partes) > 2 else "")
    for archivo in sorted(DOCUMENTOS.iterdir()):
        if archivo.suffix.lower() not in EXTENSIONES or archivo.name == "fuentes.txt":
            continue
        titulo, url = datos.get(archivo.name, (archivo.stem.replace("-", " ").replace("_", " "), ""))
        url = url or f"documento:{archivo.name}"  # sin dirección, se cita el archivo
        if archivo.suffix.lower() == ".pdf":
            from pypdf import PdfReader

            for n, pagina in enumerate(PdfReader(archivo).pages, 1):
                yield ("Documentos del equipo", f"{url}#page={n}", "texto",
                       (f"{titulo} > Página {n}", pagina.extract_text() or ""))
        elif archivo.suffix.lower() in (".html", ".htm"):
            sopa = BeautifulSoup(archivo.read_text(encoding="utf-8", errors="replace"), "html.parser")
            for sobra in sopa(["script", "style", "nav", "header", "footer", "noscript"]):
                sobra.decompose()
            cuerpo = sopa.find("main") or sopa.body or sopa
            yield "Documentos del equipo", url, "texto", (titulo, cuerpo.get_text("\n"))
        elif archivo.suffix.lower() == ".md":
            yield "Documentos del equipo", url, "md", archivo.read_text(encoding="utf-8")
        else:
            yield "Documentos del equipo", url, "texto", (titulo, archivo.read_text(encoding="utf-8"))


if __name__ == "__main__":
    descargar()
