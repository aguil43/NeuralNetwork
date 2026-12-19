"""Conversa en la terminal con el modelo que entrena entrenar.py."""

import re
import sys

import torch
from tokenizers import Tokenizer

from entrenar import PESOS_CHAT
from modelo import CONTEXTO, MiniGPT
from preparar_datos import ARCHIVO_TOKENIZADOR, INICIO, RELLENO, TURNO

TEMPERATURA = 0.5   # más alta = más variado y más errático
MEJORES = 20        # elige solo entre los 20 tokens más probables
MAX_TOKENS = 40     # largo máximo de cada respuesta


def cargar():
    if not PESOS_CHAT.exists():
        sys.exit("Falta el modelo. Ejecuta primero: python chat_transformer/entrenar.py")
    modelo = MiniGPT()
    modelo.load_state_dict(torch.load(PESOS_CHAT, weights_only=True))
    modelo.eval()
    return modelo, Tokenizer.from_file(str(ARCHIVO_TOKENIZADOR))


# El modelo copia bien los nombres comunes, pero deforma los raros. Por eso el
# nombre real se cambia por COMODIN antes de generar, y se restaura después.
COMODIN = "Ricardo"
PIDE_NOMBRE = re.compile(r"\b(c[oó]mo (dije que )?me llamo|mi nombre|qui[eé]n soy)\b(?! es)", re.I)
NO_SON_NOMBRES = {"muy", "un", "una", "el", "la", "de", "del", "yo", "así", "como", "tu", "igual"}


def buscar_nombre(historial):
    """Devuelve el último nombre con el que se presentó la persona, o None."""
    nombre = None
    for texto in historial[::2]:  # solo sus turnos
        m = re.search(r"\b(?:me llamo|mi nombre es|me dicen)\s+([^\W\d_]{2,})", texto, re.I)
        # "soy" es ambiguo ("soy médico"): exige mayúscula y que acabe ahí.
        m = m or re.search(r"\b[Ss]oy\s+([A-ZÁÉÍÓÚÑ][^\W\d_]+)\s*(?:[,.!]|$)", texto)
        if m and m[1].lower() not in NO_SON_NOMBRES:
            nombre = m[1]
    return nombre


def responder(modelo, tokenizador, historial):
    """Responde al historial, cuidando que el nombre de la persona salga bien."""
    nombre = buscar_nombre(historial)
    if not nombre:
        return generar(modelo, tokenizador, historial)
    real = re.compile(rf"\b{re.escape(nombre)}\b", re.I)
    turnos = [real.sub(COMODIN, t) for t in historial]
    if PIDE_NOMBRE.search(turnos[-1]):
        # Solo la presentación y la pregunta: si en medio aparece otro nombre
        # (una mascota, un amigo), el modelo los confunde.
        turnos = [f"Me llamo {COMODIN}", f"Mucho gusto, {COMODIN}.", turnos[-1]]
    respuesta = generar(modelo, tokenizador, turnos)
    return respuesta.replace(COMODIN, nombre[0].upper() + nombre[1:])


@torch.no_grad()
def generar(modelo, tokenizador, historial):
    """Escribe la respuesta token a token, hasta que el modelo termina su turno."""
    turnos = [tokenizador.encode(t).ids + [TURNO] for t in historial]
    # Si la charla no cabe en la memoria del modelo, olvida lo más antiguo,
    # de dos en dos turnos para no confundir quién habla.
    espacio = CONTEXTO - MAX_TOKENS - 1
    while len(turnos) > 1 and sum(map(len, turnos)) > espacio:
        turnos = turnos[2:]
    ids = [INICIO] + [i for t in turnos for i in t][-espacio:]

    respuesta = []
    while len(respuesta) < MAX_TOKENS:
        puntos = modelo(torch.tensor([ids + respuesta]))[0, -1]
        puntos[[RELLENO, INICIO]] = float("-inf")
        if not respuesta:
            puntos[TURNO] = float("-inf")  # no permite respuestas vacías
        valores, indices = puntos.topk(MEJORES)
        elegido = torch.multinomial((valores / TEMPERATURA).softmax(0), 1)
        token = indices[elegido].item()
        if token == TURNO:
            break
        respuesta.append(token)
    return tokenizador.decode(respuesta).strip()


if __name__ == "__main__":
    modelo, tokenizador = cargar()
    print("Escribe algo. /nuevo empieza otra charla y /salir termina.\n")
    historial = []
    while True:
        try:
            texto = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if texto == "/salir":
            break
        if texto == "/nuevo":
            historial = []
            print("(charla nueva)\n")
        elif texto:
            historial.append(texto)
            historial.append(responder(modelo, tokenizador, historial))
            print(f"Neurona: {historial[-1]}\n")
