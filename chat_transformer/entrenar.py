"""Entrena desde cero un mini-GPT en español que mantiene charlas sencillas.

Uso:  python chat_transformer/entrenar.py           (las dos etapas, cerca de hora y media)
      python chat_transformer/entrenar.py tecnico   (etapa técnica y etapa 2)
      python chat_transformer/entrenar.py ajustar   (solo la etapa 2, unos 25 minutos)
      python chat_transformer/chat.py               (para conversar)

Un modelo de lenguaje hace una sola cosa: predecir el siguiente token (un trozo
de palabra). Al repetirlo, escribe frases enteras. Se entrena por etapas:
  1. Aprender español, con millones de líneas de subtítulos de películas.
     Opcional: español técnico, con Wikipedia y la documentación de WPILib
     (antes hay que ejecutar preparar_tecnico.py).
  2. Aprender a responder, con pares de diálogo y conversaciones.txt.
"""

import math
import random
import sys
import time

import numpy as np
import torch
from tokenizers import Tokenizer
from torch import nn
from torch.nn import functional as F

from evaluar import NOMBRES_DE_PRUEBA
from modelo import CONTEXTO, MiniGPT
from preparar_datos import (
    ARCHIVO_TOKENIZADOR, DIALOGOS, INICIO, PARES, RELLENO, SALIDA, TOKENS, TURNO,
    conversacion_propia, informal, leer_conversaciones, leer_nombres, preparar_datos,
)

# --- Entrenamiento ---
TAMANO_LOTE = 24
MINUTOS_LENGUAJE = 60
MINUTOS_TECNICO = 40
MINUTOS_AJUSTE = 25
PARTE_PROPIA = 0.6   # proporción de conversaciones.txt en la etapa 2
SEMILLA = 42
TOKENS_TECNICOS = DIALOGOS / "tokens_tecnicos.npy"

PESOS_LENGUAJE = SALIDA / "lenguaje.pt"
PESOS_TECNICO = SALIDA / "lenguaje_tecnico.pt"
PESOS_CHAT = SALIDA / "chat.pt"


def entrenar(modelo, crear_lote, evaluar, minutos, tasa, archivo):
    """Entrena durante los minutos indicados y guarda la mejor versión."""
    optimizador = torch.optim.AdamW(modelo.parameters(), lr=tasa, weight_decay=0.05)
    inicio, paso, mejor, suma, siguiente = time.time(), 0, float("inf"), 0.0, 0.1
    desde = 0
    while True:
        avance = (time.time() - inicio) / (60 * minutos)
        if avance >= siguiente or avance >= 1:
            perdida_val = evaluar()
            marca = ""
            if perdida_val < mejor:
                mejor, marca = perdida_val, "  <- guardada"
                torch.save(modelo.state_dict(), archivo)
            print(f"{min(avance, 1):4.0%} | paso {paso:5d} | pérdida ent. "
                  f"{suma / max(1, paso - desde):.3f}, val. {perdida_val:.3f}{marca}", flush=True)
            suma, desde, siguiente = 0.0, paso, siguiente + 0.1
            if avance >= 1:
                break
        # La tasa sube al principio y luego baja poco a poco (coseno).
        factor = min(1, (paso + 1) / 200) * (0.05 + 0.475 * (1 + math.cos(math.pi * avance)))
        for grupo in optimizador.param_groups:
            grupo["lr"] = tasa * factor
        modelo.train()
        x, y = crear_lote()
        perdida = F.cross_entropy(modelo(x).flatten(0, 1), y.flatten(), ignore_index=RELLENO)
        optimizador.zero_grad()
        perdida.backward()
        nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
        optimizador.step()
        suma += perdida.item()
        paso += 1
    modelo.load_state_dict(torch.load(archivo, weights_only=True))


def evaluador(modelo, lotes):
    @torch.no_grad()
    def evaluar():
        modelo.eval()
        return sum(F.cross_entropy(modelo(x).flatten(0, 1), y.flatten(),
                                   ignore_index=RELLENO).item() for x, y in lotes) / len(lotes)
    return evaluar


def lector(archivo):
    """Devuelve dos funciones que toman trozos al azar: entrenamiento y validación."""
    datos = np.load(archivo, mmap_mode="r")
    corte = int(len(datos) * 0.99)  # el último 1% es para validación

    def trozos(desde, hasta, rng, cantidad):
        inicios = rng.integers(desde, hasta - CONTEXTO - 1, cantidad)
        return np.stack([datos[i : i + CONTEXTO + 1] for i in inicios]).astype(np.int64)

    return (lambda rng, n: trozos(0, corte, rng, n),
            lambda rng, n: trozos(corte, len(datos), rng, n))


def separar(v):
    """La respuesta correcta es el mismo texto, un token después."""
    v = torch.from_numpy(v)
    return v[:, :-1], v[:, 1:]


def etapa_lenguaje(modelo):
    print(f"\nEtapa 1: aprender español ({MINUTOS_LENGUAJE} minutos)", flush=True)
    tomar, tomar_val = lector(TOKENS)
    rng, rng_val = np.random.default_rng(SEMILLA), np.random.default_rng(0)
    validacion = [separar(tomar_val(rng_val, TAMANO_LOTE)) for _ in range(20)]
    entrenar(modelo, lambda: separar(tomar(rng, TAMANO_LOTE)), evaluador(modelo, validacion),
             MINUTOS_LENGUAJE, 1e-3, PESOS_LENGUAJE)


def etapa_tecnica(modelo):
    """Dos tercios de textos técnicos y un tercio de diálogos, para no olvidarlos."""
    print(f"\nEtapa técnica ({MINUTOS_TECNICO} minutos)", flush=True)
    tecnicos, dialogos = lector(TOKENS_TECNICOS), lector(TOKENS)
    rng, rng_val = np.random.default_rng(SEMILLA), np.random.default_rng(0)

    def lote(parte, azar):
        n = TAMANO_LOTE // 3
        return separar(np.concatenate([tecnicos[parte](azar, TAMANO_LOTE - n),
                                       dialogos[parte](azar, n)]))

    validacion = [lote(1, rng_val) for _ in range(20)]
    entrenar(modelo, lambda: lote(0, rng), evaluador(modelo, validacion),
             MINUTOS_TECNICO, 7e-4, PESOS_TECNICO)


def etapa_ajuste(modelo, tokenizador):
    print(f"\nEtapa 2: aprender a responder ({MINUTOS_AJUSTE} minutos)", flush=True)
    pares = [p.split("\t") for p in PARES.read_text(encoding="utf-8").split("\n")]
    random.shuffle(pares)
    pares_val, pares = pares[:500], pares[500:]
    grupos = leer_conversaciones()
    # Parte de los nombres se reserva para validar si copia nombres nuevos.
    nombres = [n for n in leer_nombres() if n not in NOMBRES_DE_PRUEBA]
    random.shuffle(nombres)
    grupos["listas"]["nombre"] = nombres[300:]
    grupos_val = {**grupos, "listas": {**grupos["listas"], "nombre": nombres[:300]}}

    def armar(charlas):
        v = torch.full((len(charlas), CONTEXTO + 1), RELLENO)
        for i, turnos in enumerate(charlas):
            ids = [INICIO]
            for j, t in enumerate(turnos):
                ids += tokenizador.encode(informal(t) if j % 2 == 0 else t).ids + [TURNO]
            ids = ids[: CONTEXTO + 1]
            v[i, : len(ids)] = torch.tensor(ids)
        v = v[:, : int((v != RELLENO).sum(1).max())]
        return v[:, :-1], v[:, 1:]

    def lote():
        return armar([conversacion_propia(grupos) if random.random() < PARTE_PROPIA
                      else random.choice(pares) for _ in range(2 * TAMANO_LOTE)])

    # Se valida con pares que no se entrenan y con charlas de nombres reservados.
    validacion = [armar(pares_val[i : i + 50]) for i in range(0, 500, 50)]
    validacion += [armar([conversacion_propia(grupos_val) for _ in range(50)])
                   for _ in range(10)]
    entrenar(modelo, lote, evaluador(modelo, validacion), MINUTOS_AJUSTE, 3e-4, PESOS_CHAT)


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "completo"
    if modo not in ("completo", "tecnico", "ajustar") or len(sys.argv) > 2:
        sys.exit("Uso: python chat_transformer/entrenar.py [tecnico | ajustar]")
    SALIDA.mkdir(exist_ok=True)
    torch.manual_seed(SEMILLA)
    random.seed(SEMILLA)
    leer_conversaciones()  # avisa de errores antes de empezar
    preparar_datos()
    tokenizador = Tokenizer.from_file(str(ARCHIVO_TOKENIZADOR))
    modelo = MiniGPT()
    print(f"Parámetros de la red: {sum(p.numel() for p in modelo.parameters()):,}")

    if modo == "completo":
        etapa_lenguaje(modelo)
    else:
        # "ajustar" parte de la versión técnica, si existe.
        base = PESOS_LENGUAJE
        if modo == "ajustar" and PESOS_TECNICO.exists():
            base = PESOS_TECNICO
        if not base.exists():
            sys.exit("Falta la etapa 1. Ejecuta: python chat_transformer/entrenar.py")
        modelo.load_state_dict(torch.load(base, weights_only=True))
        if modo == "tecnico":
            if not TOKENS_TECNICOS.exists():
                sys.exit("Ejecuta antes: python chat_transformer/preparar_tecnico.py")
            etapa_tecnica(modelo)
    etapa_ajuste(modelo, tokenizador)
    print("\nListo. Para conversar: python chat_transformer/chat.py")
