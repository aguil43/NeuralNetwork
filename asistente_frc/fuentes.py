"""Descarga las fuentes del asistente, solo de sitios que lo permiten.

Se revisaron la licencia y el robots.txt de cada una (diciembre de 2026):
  WPILib        CC BY 4.0
  REV Robotics  robots.txt: ai-train=yes, search=yes, ai-input=yes
  Game Manual 0 CC BY-NC 2.0 (sin uso comercial)
  PhotonVision  GPL-3.0
Quedan fuera Chief Delphi (ai-train=no) y FRCDesign.org (no indica licencia).
"""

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
}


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

    listo = DATOS / "fuentes_completas"
    if listo.exists():
        return
    print("Descargando REV Robotics...", flush=True)
    paginas = {}
    for mapa in re.findall(r"<loc>(.*?)</loc>", bajar(REV + "sitemap.xml").decode()):
        for url in re.findall(r"<loc>(.*?)</loc>", bajar(mapa).decode()):
            camino = url.removeprefix(REV)
            if camino.startswith(REV_SECCIONES):
                paginas[camino.replace("/", "__") + ".md"] = url + ".md"
    bajar_paginas(DATOS / "REV Robotics", paginas)

    for nombre, (sitio, omitir) in SPHINX.items():
        print(f"Descargando {nombre}...", flush=True)
        # searchindex.js trae la lista de todas las páginas de un sitio Sphinx.
        indice = bajar(sitio + "searchindex.js").decode()
        lista = re.search(r'"?docnames"?:\s*\[(.*?)\]', indice)[1]
        paginas = {p.replace("/", "__") + ".html": f"{sitio}{p}.html"
                   for p in re.findall(r'"([^"]+)"', lista) if not re.search(omitir, p)}
        bajar_paginas(DATOS / nombre, paginas)
    listo.touch()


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


if __name__ == "__main__":
    descargar()
