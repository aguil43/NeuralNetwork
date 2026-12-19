"""Guarda las respuestas que no sirvieron, para revisarlas y corregirlas.

Uso:  python asistente_frc/opiniones.py      # muestra las guardadas

Se guardan en esta computadora, en salida/opiniones.jsonl, sin datos de quién
preguntó: solo la fecha, la pregunta, la respuesta y el comentario.
"""

import json
import threading
from datetime import datetime

from buscador import SALIDA

OPINIONES = SALIDA / "opiniones.jsonl"
MAX_RESPUESTA = 20_000       # caracteres
MAX_ARCHIVO = 20_000_000     # bytes; evita llenar el disco
cerrojo = threading.Lock()


def guardar(pregunta, respuesta, comentario=""):
    """Devuelve False si el archivo ya está lleno."""
    linea = json.dumps({"fecha": datetime.now().isoformat(timespec="seconds"),
                        "pregunta": pregunta[:500], "respuesta": respuesta[:MAX_RESPUESTA],
                        "comentario": comentario[:500]}, ensure_ascii=False)
    with cerrojo:
        if OPINIONES.exists() and OPINIONES.stat().st_size > MAX_ARCHIVO:
            return False
        with open(OPINIONES, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    return True


if __name__ == "__main__":
    lineas = OPINIONES.read_text(encoding="utf-8").splitlines() if OPINIONES.exists() else []
    for i, linea in enumerate(lineas, 1):
        o = json.loads(linea)
        print(f"\n=== {i}. {o['fecha']}\nPregunta:   {o['pregunta']}")
        if o["comentario"]:
            print(f"Comentario: {o['comentario']}")
        print(f"Respuesta:\n{o['respuesta'].strip()}")
    print(f"\n{len(lineas)} respuestas guardadas.")
