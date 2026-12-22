"""Guarda lo que opinan quienes usan la página, para revisarlo y mejorar el asistente.

Uso:  python asistente_frc/opiniones.py            # resumen, respuestas malas y sugerencias
      python asistente_frc/opiniones.py --todas    # también las respuestas útiles

Se guardan en esta computadora, en salida/opiniones.jsonl, sin datos de quién
preguntó: solo la fecha, el tipo, la pregunta, la respuesta, el motivo y el comentario.
"""

import json
import sys
import threading
from collections import Counter
from datetime import datetime

from buscador import SALIDA

OPINIONES = SALIDA / "opiniones.jsonl"
MAX_RESPUESTA = 20_000       # caracteres
MAX_ARCHIVO = 20_000_000     # bytes; evita llenar el disco
VALORES = {"util": "Le sirvió", "no_util": "No le sirvió", "sugerencia": "Sugerencia"}
# Deben coincidir con los botones de la página (MOTIVOS en web.py).
MOTIVOS = ("Datos incorrectos", "No respondió lo que pregunté", "Fuentes equivocadas",
           "Incompleta o cortada", "El código no sirve", "Otro")
cerrojo = threading.Lock()


def guardar(pregunta, respuesta, comentario="", valor="no_util", motivo=""):
    """Devuelve False si el archivo ya está lleno."""
    if valor == "util":
        respuesta = ""  # basta con saber qué pregunta salió bien
    linea = json.dumps({"fecha": datetime.now().isoformat(timespec="seconds"), "valor": valor,
                        "pregunta": pregunta[:500], "respuesta": respuesta[:MAX_RESPUESTA],
                        "motivo": motivo[:100], "comentario": comentario[:500]}, ensure_ascii=False)
    with cerrojo:
        if OPINIONES.exists() and OPINIONES.stat().st_size > MAX_ARCHIVO:
            return False
        with open(OPINIONES, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    return True


def leer():
    if not OPINIONES.exists():
        return []
    # Las primeras versiones solo guardaban respuestas malas, sin "valor".
    return [{"valor": "no_util", "motivo": "", **json.loads(linea)}
            for linea in OPINIONES.read_text(encoding="utf-8").splitlines() if linea.strip()]


if __name__ == "__main__":
    todas = "--todas" in sys.argv
    lista = leer()
    for i, o in enumerate(lista, 1):
        if o["valor"] == "util" and not todas:
            continue
        print(f"\n=== {i}. {o['fecha']} · {VALORES.get(o['valor'], o['valor'])}")
        if o["pregunta"]:
            print(f"Pregunta:   {o['pregunta']}")
        if o["motivo"]:
            print(f"Motivo:     {o['motivo']}")
        if o["comentario"]:
            print(f"Comentario: {o['comentario']}")
        if o["respuesta"].strip():
            print(f"Respuesta:\n{o['respuesta'].strip()}")
    tipos = Counter(o["valor"] for o in lista)
    print(f"\nResumen: {len(lista)} opiniones.")
    for valor, nombre in VALORES.items():
        print(f"  {nombre}: {tipos[valor]}")
    if votos := tipos["util"] + tipos["no_util"]:
        print(f"  Respuestas útiles: {100 * tipos['util'] / votos:.0f}%")
    for motivo, veces in Counter(o["motivo"] for o in lista if o["motivo"]).most_common():
        print(f"  Motivo \"{motivo}\": {veces}")
