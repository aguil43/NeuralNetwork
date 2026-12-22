"""Guarda lo que opinan quienes usan la página, para revisarlo y mejorar el asistente.

Uso:  python asistente_frc/opiniones.py            # resumen, respuestas malas y sugerencias
      python asistente_frc/opiniones.py --todas    # también las respuestas útiles

Se guardan en esta computadora, en equipo/opiniones.jsonl, sin datos de quién
escribió: la fecha, el tipo, la pregunta, la respuesta, el motivo, el comentario y,
si la dio, la respuesta que esperaba y dónde la leyó. Los mentores las revisan en
la página de mentores (web.py, /mentores); su estado se guarda en equipo/estados.json.
"""

import json
import secrets
import sys
import threading
from collections import Counter
from datetime import datetime

from verificadas import CARPETA

OPINIONES = CARPETA / "opiniones.jsonl"
ESTADOS = CARPETA / "estados.json"
ESTADOS_VALIDOS = ("pendiente", "resuelta", "descartada")
MAX_RESPUESTA = 20_000       # caracteres
MAX_ARCHIVO = 20_000_000     # bytes; evita llenar el disco
VALORES = {"util": "Le sirvió", "no_util": "No le sirvió", "sugerencia": "Sugerencia"}
# Deben coincidir con los botones de la página (MOTIVOS en web.py).
MOTIVOS = ("Datos incorrectos", "No respondió lo que pregunté", "Fuentes equivocadas",
           "Incompleta o cortada", "El código no sirve", "Otro")
cerrojo = threading.Lock()


def guardar(pregunta, respuesta, comentario="", valor="no_util", motivo="", esperada="", fuente=""):
    """Devuelve False si el archivo ya está lleno."""
    if valor == "util":
        respuesta = ""  # basta con saber qué pregunta salió bien
    linea = json.dumps({"id": secrets.token_hex(8), "fecha": datetime.now().isoformat(timespec="seconds"),
                        "valor": valor, "pregunta": pregunta[:500], "respuesta": respuesta[:MAX_RESPUESTA],
                        "motivo": motivo[:100], "comentario": comentario[:500],
                        "esperada": esperada[:2000], "fuente": fuente[:500]}, ensure_ascii=False)
    with cerrojo:
        CARPETA.mkdir(exist_ok=True)
        if OPINIONES.exists() and OPINIONES.stat().st_size > MAX_ARCHIVO:
            return False
        with open(OPINIONES, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    return True


def leer():
    if not OPINIONES.exists():
        return []
    # Las primeras versiones solo guardaban respuestas malas, sin "valor".
    estados = leer_estados()
    lista = []
    for i, linea in enumerate(OPINIONES.read_text(encoding="utf-8").splitlines()):
        if linea.strip():
            o = {"id": f"linea{i}", "valor": "no_util", "motivo": "", "esperada": "", "fuente": "",
                 **json.loads(linea)}
            lista.append({**o, "estado": estados.get(o["id"], "pendiente")})
    return lista


def leer_estados():
    return json.loads(ESTADOS.read_text(encoding="utf-8")) if ESTADOS.exists() else {}


def marcar(identificador, estado):
    """Cambia el estado de revisión de una opinión."""
    with cerrojo:
        estados = leer_estados()
        estados[identificador] = estado
        CARPETA.mkdir(exist_ok=True)
        temporal = ESTADOS.with_suffix(".tmp")
        temporal.write_text(json.dumps(estados, ensure_ascii=False, indent=1), encoding="utf-8")
        temporal.replace(ESTADOS)


if __name__ == "__main__":
    todas = "--todas" in sys.argv
    lista = leer()
    for i, o in enumerate(lista, 1):
        if o["valor"] == "util" and not todas:
            continue
        print(f"\n=== {i}. {o['fecha']} · {VALORES.get(o['valor'], o['valor'])} · {o['estado']}")
        if o["pregunta"]:
            print(f"Pregunta:   {o['pregunta']}")
        if o["motivo"]:
            print(f"Motivo:     {o['motivo']}")
        if o["comentario"]:
            print(f"Comentario: {o['comentario']}")
        if o["esperada"]:
            print(f"Esperaba:   {o['esperada']}")
        if o["fuente"]:
            print(f"Lo leyó en: {o['fuente']}")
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
