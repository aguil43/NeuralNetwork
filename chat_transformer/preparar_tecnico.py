"""Reúne textos técnicos en español para la etapa de entrenamiento técnico.

Uso:  python chat_transformer/preparar_tecnico.py

Fuentes:
  - Wikipedia en español (CC BY-SA 3.0), en la copia oficial wikimedia/wikipedia
    de Hugging Face, versión 20231101. Solo se usan los artículos de ingeniería.
  - Traducción oficial al español de la documentación de WPILib (CC BY 4.0).
"""

import re
import sys
import urllib.request

import numpy as np
import pyarrow.parquet as pq
from tokenizers import Tokenizer

from preparar_datos import ARCHIVO_TOKENIZADOR, CARPETA, DIALOGOS, TURNO

WIKIPEDIA = CARPETA.parent / "datos" / "wikipedia"
URL = "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/20231101.es/"
PARTES = 13
TOKENS_TECNICOS = DIALOGOS / "tokens_tecnicos.npy"

TERMINOS = re.compile(
    r"\b(robots?|robótic\w+|engranajes?|piñón|piñones|cadena de transmisión|poleas?|"
    r"rodamientos?|cojinetes?|par motor|torque|revoluciones por minuto|rpm|"
    r"motor(?:es)? eléctricos?|servomotor\w*|voltajes?|tensión eléctrica|voltios|amperios|"
    r"corriente eléctrica|corriente continua|resistencias?|condensador\w*|transistor\w*|"
    r"diodos?|circuitos?|baterías?|sensor(?:es)?|actuador\w*|microcontrolador\w*|"
    r"neumátic[oa]s?|compresor\w*|cilindros?|válvulas?|algoritmos?|programación|"
    r"lenguaje de programación|software|controlador\w*|retroalimentación|"
    r"aluminio|acero|soldadura|tornillos?|mecanizado|fresadora|torno|impresión 3D|"
    r"ingeniería|mecanismos?|chasis|frecuencia|señal(?:es)?|velocidad angular|aceleración|"
    r"fricción|rozamiento|energía|potencia)\b", re.I)


def es_tecnico(titulo, texto):
    """Exige muchos términos técnicos distintos para el largo del artículo."""
    if len(texto) < 800:
        return False
    muestra = texto[:6000]
    halladas = [t.lower() for t in TERMINOS.findall(muestra)]
    return len(set(halladas)) >= 5 and len(halladas) / len(muestra.split()) > 0.02


def parrafos(texto):
    for p in texto.split("\n"):
        p = " ".join(p.split())
        # Descarta títulos, listas y restos de fórmulas.
        if 60 <= len(p) <= 900 and p[-1] in ".:;" and not re.search(r"[{}\\|=]", p):
            yield p


def textos():
    WIKIPEDIA.mkdir(parents=True, exist_ok=True)
    articulos = 0
    for i in range(PARTES):
        nombre = f"train-{i:05d}-of-{PARTES:05d}.parquet"
        archivo = WIKIPEDIA / nombre
        if not archivo.exists():
            print(f"Descargando {nombre}...", flush=True)
            temporal = archivo.with_suffix(".parcial")
            urllib.request.urlretrieve(URL + nombre, temporal)
            temporal.rename(archivo)
        for lote in pq.ParquetFile(archivo).iter_batches(2000, columns=["title", "text"]):
            for titulo, texto in zip(lote["title"].to_pylist(), lote["text"].to_pylist()):
                if es_tecnico(titulo, texto):
                    articulos += 1
                    yield from parrafos(texto)
    print(f"{articulos:,} artículos técnicos de Wikipedia")

    sys.path.append(str(CARPETA.parent / "asistente_frc"))
    from indexar import leer_traducciones

    # Cinco copias: es poco texto, pero es justo el tema del proyecto.
    traducciones = [t for t in leer_traducciones().values() if len(t) >= 40]
    print(f"{len(traducciones):,} párrafos de WPILib en español")
    for _ in range(5):
        yield from traducciones


if __name__ == "__main__":
    tokenizador = Tokenizer.from_file(str(ARCHIVO_TOKENIZADOR))
    trozos, lote = [], []

    def codificar():
        ids = [i for e in tokenizador.encode_batch(lote) for i in e.ids + [TURNO]]
        trozos.append(np.array(ids, dtype=np.uint16))
        lote.clear()

    for p in textos():
        lote.append(p)
        if len(lote) == 20_000:
            codificar()
    codificar()
    azar = np.random.default_rng(0)
    azar.shuffle(trozos)
    np.save(TOKENS_TECNICOS, np.concatenate(trozos))
    print(f"{sum(map(len, trozos)):,} tokens técnicos")
