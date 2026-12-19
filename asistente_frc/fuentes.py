"""Descarga las fuentes del asistente, solo de sitios que lo permiten.

Se revisaron la licencia y el robots.txt de cada una (diciembre de 2026):
  WPILib        CC BY 4.0
  REV Robotics  robots.txt: ai-train=yes, search=yes, ai-input=yes
  Game Manual 0 CC BY-NC 2.0 (sin uso comercial)
  PhotonVision  GPL-3.0
  CTRE          CC BY-NC-ND 4.0: se puede copiar citando el origen y sin uso
                comercial, pero no publicar versiones adaptadas. Las explicaciones
                en español lo son: no abras este asistente al público con ella.
  PathPlanner   MIT
  Limelight     MIT, solo la biblioteca LimelightHelpers
Quedan fuera Chief Delphi (ai-train=no), FRCDesign.org y la documentación web de
Limelight (no indican licencia).
"""

import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

DATOS = Path(__file__).resolve().parent.parent / "datos" / "frc"
PAUSA = 0.3  # segundos entre páginas, para no cargar los servidores

WPILIB = "https://docs.wpilib.org/en/stable/"
WPILIB_ZIP = "https://docs.wpilib.org/_/downloads/en/stable/htmlzip/"
REV = "https://docs.revrobotics.com/"
REV_SECCIONES = ("ion-build/", "ion-control/", "brushless/", "revlib/",
                 "frc-kickoff-concepts/", "rev-crossover-products/", "docs/ion/")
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
    archivo = DATOS / "wpilib-2026.zip"
    if not archivo.exists():
        print("Descargando WPILib (unos 100 MB)...", flush=True)
        temporal = archivo.with_suffix(".parcial")
        temporal.write_bytes(bajar(WPILIB_ZIP))
        temporal.rename(archivo)

    for nombre, bajar_fuente in FUENTES.items():
        # Cada fuente tiene su marca, para poder añadir otras sin repetir todo.
        listo = DATOS / nombre / ".completa"
        if not listo.exists():
            print(f"Descargando {nombre}...", flush=True)
            bajar_fuente(nombre)
            listo.touch()


def bajar_rev(nombre):
    paginas = {}
    for mapa in re.findall(r"<loc>(.*?)</loc>", bajar(REV + "sitemap.xml").decode()):
        for url in re.findall(r"<loc>(.*?)</loc>", bajar(mapa).decode()):
            camino = url.removeprefix(REV)
            if camino.startswith(REV_SECCIONES):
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


FUENTES = {"REV Robotics": bajar_rev, **dict.fromkeys(SPHINX, bajar_sphinx),
           "PathPlanner": bajar_pathplanner, "Limelight": bajar_limelight}


def leer():
    """Entrega (fuente, dirección, formato, contenido) de cada página."""
    with zipfile.ZipFile(DATOS / "wpilib-2026.zip") as z:
        for n in sorted(z.namelist()):
            pagina = n.split("/", 1)[-1]
            if (n.endswith(".html") and pagina.startswith("docs/")
                    and not pagina.startswith(("docs/contributing/", "docs/legal/", "docs/beta/"))):
                yield "WPILib", WPILIB + pagina, "html", z.read(n).decode("utf-8")
    for archivo in sorted((DATOS / "REV Robotics").glob("*.md")):
        url = REV + archivo.stem.replace("__", "/")
        yield "REV Robotics", url, "md", archivo.read_text(encoding="utf-8")
    for nombre, (sitio, _) in SPHINX.items():
        for archivo in sorted((DATOS / nombre).glob("*.html")):
            yield nombre, sitio + archivo.name.replace("__", "/"), "html", archivo.read_text(encoding="utf-8")
    for archivo in sorted((DATOS / "PathPlanner").glob("*.md")):
        yield ("PathPlanner", f"https://pathplanner.dev/{archivo.stem.lower()}.html", "md",
               archivo.read_text(encoding="utf-8"))
    repo, commit = LIMELIGHT
    yield ("Limelight", f"https://github.com/{repo}/blob/{commit}/LimelightHelpers.java", "java",
           (DATOS / "Limelight" / "LimelightHelpers.java").read_text(encoding="utf-8"))


if __name__ == "__main__":
    descargar()
