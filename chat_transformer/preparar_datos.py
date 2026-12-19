"""Descarga y limpia los subtítulos, y arma las charlas de conversaciones.txt.

Los subtítulos vienen de OpenSubtitles (http://www.opensubtitles.org), a través
de OPUS (https://opus.nlpl.eu). Solo se descarga una parte: 80 MB.
"""

import random
import re
import sys
import unicodedata
import urllib.request
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

from modelo import VOCABULARIO

CARPETA = Path(__file__).resolve().parent
SALIDA = CARPETA / "salida"
DIALOGOS = CARPETA.parent / "datos" / "dialogos"
SUBTITULOS = DIALOGOS / "es_parcial.txt.gz"
URL = "https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/mono/es.txt.gz"
TOKENS = DIALOGOS / "tokens.npy"
PARES = DIALOGOS / "pares.txt"
ARCHIVO_NOMBRES = DIALOGOS / "nombres.txt"
ARCHIVO_CONVERSACIONES = CARPETA / "conversaciones.txt"
ARCHIVO_TOKENIZADOR = SALIDA / "tokenizador.json"

# Tokens especiales: relleno, inicio de conversación y fin de turno
RELLENO, INICIO, TURNO = 0, 1, 2
ESPECIALES = ["<relleno>", "<inicio>", "<turno>"]
NOMBRES = ("Ana Luis María Carlos Sofía Jorge Lucía Pedro Elena Miguel Laura Diego Carmen "
           "Andrés Paula Juan Marta Daniel Rosa Pablo Julia Raúl Valeria Óscar Claudia "
           "Iván Sara Hugo Natalia Fernando Gabriela Ricardo Camila Roberto Irene").split()


DESCARTAR = re.compile(
    r"subt[ií]tul|www|http|\.com|sincroniz|traduc|[\[\]{}<>#*♪@\\/_|=]|"
    r"\b(put[ao]s?|mierda|joder|jodid\w*|co[ñn]o|cabr[oó]n\w*|chinga\w*|pendej\w*|"
    r"polla|verga|pene|vagina|sexo|sexual\w*|follar\w*|viol(?:ar|ó|ad\w*|ación)|"
    r"perra|zorra|maric[oó]n\w*|negrat\w*|culo|tetas|gilipollas|carajo)\b", re.I)


def leer_subtitulos():
    """Lee el archivo línea por línea; está cortado, así que se ignora el final."""
    if not SUBTITULOS.exists():
        print("Descargando 80 MB de subtítulos...")
        DIALOGOS.mkdir(parents=True, exist_ok=True)
        pedido = urllib.request.Request(URL, headers={"Range": "bytes=0-79999999"})
        with urllib.request.urlopen(pedido) as r:
            SUBTITULOS.write_bytes(r.read(80_000_000))
    descomprimir, resto = zlib.decompressobj(31), b""
    with open(SUBTITULOS, "rb") as f:
        while bloque := f.read(1 << 20):
            *lineas, resto = (resto + descomprimir.decompress(bloque)).split(b"\n")
            for linea in lineas:
                yield linea.decode("utf-8", "ignore").strip()


def limpiar(linea):
    """Quita el guion inicial; devuelve None si la línea no sirve."""
    texto = linea.lstrip("-–— ").strip('" ')
    if not 2 <= len(texto) <= 120 or DESCARTAR.search(texto) or " - " in texto:
        return None
    if not any(c.isalpha() for c in texto) or texto.isupper():
        return None
    return texto


def preparar_datos():
    if TOKENS.exists() and PARES.exists() and ARCHIVO_TOKENIZADOR.exists():
        return
    print("Preparando los datos (solo la primera vez)...", flush=True)
    lineas, pares, anterior, anterior_guion = [], [], None, False
    for cruda in leer_subtitulos():
        texto, guion = limpiar(cruda), cruda.startswith("-")
        if texto:
            lineas.append(texto)
            # Hay cambio de persona si ambas líneas llevan guion, o si es
            # una pregunta seguida de algo que no es otra pregunta.
            responde = anterior and (guion and anterior_guion or
                                     anterior.endswith("?") and not texto.endswith("?"))
            if responde and len(anterior) <= 70 and 4 <= len(texto) <= 70:
                pares.append(f"{anterior}\t{texto}")
        anterior, anterior_guion = texto, guion

    tokenizador = Tokenizer(models.BPE())
    tokenizador.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=True)
    tokenizador.decoder = decoders.ByteLevel()
    tokenizador.train_from_iterator(
        lineas[::4], trainers.BpeTrainer(vocab_size=VOCABULARIO, special_tokens=ESPECIALES,
                                         initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
                                         show_progress=False))
    trozos = []
    for i in range(0, len(lineas), 100_000):
        ids = []
        for e in tokenizador.encode_batch(lineas[i : i + 100_000]):
            ids += e.ids + [TURNO]
        trozos.append(np.array(ids, dtype=np.uint16))
    np.save(TOKENS, np.concatenate(trozos))
    PARES.write_text("\n".join(dict.fromkeys(pares)), encoding="utf-8")
    tokenizador.save(str(ARCHIVO_TOKENIZADOR))
    print(f"{len(lineas):,} líneas, {sum(map(len, trozos)):,} tokens, {len(pares):,} pares")


def leer_nombres():
    """Saca miles de nombres propios de los subtítulos.

    Con una lista corta el modelo memoriza los nombres; con miles, le resulta
    más fácil aprender a copiar el que escribió la persona.
    """
    if not ARCHIVO_NOMBRES.exists():
        # Palabras con mayúscula que no empiezan frase: casi siempre son nombres.
        buscar = re.compile(r"(?<=[a-záéíóúñ,] )[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,10}\b")
        cuenta, minusculas = Counter(), Counter()
        for linea in leer_subtitulos():
            cuenta.update(buscar.findall(linea))
            minusculas.update(re.findall(r"\b[a-záéíóúñ]{3,11}\b", linea))
        nombres = [n for n, veces in cuenta.items()
                   if veces >= 8 and minusculas[n.lower()] < veces * 0.1
                   and not DESCARTAR.search(n)]
        ARCHIVO_NOMBRES.write_text("\n".join(sorted(nombres)), encoding="utf-8")
    return ARCHIVO_NOMBRES.read_text(encoding="utf-8").split("\n")


def leer_conversaciones():
    """Lee conversaciones.txt: bloques (saludo, despedida y normal) y listas @."""
    grupos = {"saludo": [], "despedida": [], "normal": []}
    listas = {"nombre": NOMBRES}
    for bloque in re.split(r"\n\s*\n", ARCHIVO_CONVERSACIONES.read_text(encoding="utf-8")):
        tipo, turnos = "normal", []
        for linea in map(str.strip, bloque.splitlines()):
            if linea.startswith("["):
                tipo = linea.strip("[]")
            elif linea.startswith("@"):
                clave, valores = linea[1:].split(":", 1)
                listas[clave.strip()] = [v.strip() for v in valores.split("|")]
            elif linea.startswith(("p:", "r:")):
                turnos.append([v.strip() for v in linea[2:].split("|")])
        if turnos:
            if len(turnos) % 2 or tipo not in grupos:
                sys.exit(f"Bloque no válido en conversaciones.txt:\n{bloque}")
            grupos[tipo].append(turnos)
    for hueco in re.findall(r"\{(\w+)\}", str(grupos)):
        if hueco not in listas:
            sys.exit(f"Falta la lista @{hueco} en conversaciones.txt")
    grupos["listas"] = listas
    return grupos


def informal(texto):
    """Imita cómo se escribe en un chat: sin mayúsculas, signos ni acentos."""
    if random.random() < 0.5:
        return texto
    texto = re.sub(r"[¿¡]", "", texto).lower()
    if random.random() < 0.5:
        texto = texto.rstrip("?!.")
    if random.random() < 0.6:
        texto = "".join(c for c in unicodedata.normalize("NFD", texto.replace("ñ", "\0"))
                        if not unicodedata.combining(c)).replace("\0", "ñ")
    return texto


# Muletillas que se añaden a veces, para que no dependa de la frase exacta
ANTES = ["Oye, ", "Pues ", "Bueno, ", "Mira, ", "La verdad, ", "Hoy ", "Fíjate que ", "Ay, "]
DESPUES = [" hoy", " ahora", ", amigo", ", la verdad", ", ¿sabes?", " jaja", ", Neurona"]


def variar(texto):
    if random.random() < 0.15:
        texto = random.choice(ANTES) + texto[0].lower() + texto[1:]
    if random.random() < 0.10 and texto[-1].isalnum():
        texto += random.choice(DESPUES)
    return texto


def elegir_bloque(bloques, listas):
    """Elige un bloque y sus variantes, y rellena los huecos."""
    # Los bloques con huecos tienen más combinaciones: aparecen el doble.
    pesos = [2 if "{" in str(b) else 1 for b in bloques]
    bloque = random.choices(bloques, pesos)[0]
    valores = {clave: random.choice(lista) for clave, lista in listas.items()}
    if random.random() < 0.3:
        valores["nombre"] = random.choice(NOMBRES)  # refuerza los más comunes
    turnos = []
    for i, variantes in enumerate(bloque):
        texto = re.sub(r"\{(\w+)\}", lambda m: valores[m[1]], random.choice(variantes))
        turnos.append(variar(texto) if i % 2 == 0 else texto[0].upper() + texto[1:])
    return turnos


def conversacion_propia(grupos):
    """Arma una charla al azar: quizá un saludo, varios temas y quizá un adiós."""
    listas = grupos["listas"]
    turnos = []
    if random.random() < 0.3:
        turnos += elegir_bloque(grupos["saludo"], listas)
    for _ in range(random.randint(1, 3)):
        turnos += elegir_bloque(grupos["normal"], listas)
    if random.random() < 0.2:
        turnos += elegir_bloque(grupos["despedida"], listas)
    return turnos
