"""Explica en español lo que dicen los fragmentos encontrados.

Usa un modelo de lenguaje ya entrenado que se ejecuta en esta computadora. Los
modelos pequeños inventan con facilidad, así que hay dos protecciones:
  1. Solo se le pide resumir los fragmentos, nunca responder de memoria.
  2. Después se comprueba, frase por frase, que sus números y nombres de código
     aparezcan en el fragmento que cita. Lo que no aparezca se avisa.
Aun así puede leer mal una tabla sin que se detecte. Por eso las filas de las
tablas relacionadas se muestran además copiadas del original.
"""

import re
from pathlib import Path

ARCHIVO_MODELO = (Path(__file__).resolve().parent.parent / "datos" / "modelos"
                  / "gemma-4-E2B-it-qat-UD-Q4_K_XL.gguf")
FRAGMENTOS_A_EXPLICAR = 5
PALABRAS_POR_FRAGMENTO = 220
MAX_TOKENS = 800  # margen amplio: el largo lo limitan las instrucciones

INSTRUCCIONES = """Eres un mentor de un equipo de FIRST Robotics Competition (FRC). \
Explicas en español, de forma clara y breve, lo que dice la documentación.

Reglas:
- Usa SOLO la información de los fragmentos. No añadas datos, números ni pasos que no estén ahí.
- Cita el fragmento después de cada idea, así: [1].
- Escribe texto sencillo para una terminal: sin LaTeX ni signos $.
- Copia los números con su unidad y di siempre de qué modelo o pieza son. Si hay varios modelos, da el dato de cada uno por separado.
- Si responden solo en parte, explica lo que sí dicen y aclara qué falta.
- Si no dicen nada sobre la pregunta, contesta solo: "La documentación encontrada no responde a esto."
- No traduzcas nombres de clases, métodos, menús ni productos.
- Responde primero lo que se pregunta. Máximo 150 palabras, sin introducción ni despedida."""


INSTRUCCIONES_CODIGO = """

La persona ya está viendo el código de cada fragmento. No lo repitas ni escribas código nuevo. \
Empieza con una o dos frases sobre qué es y para qué sirve el tema. Después explica en orden qué hace cada ejemplo y para qué sirven sus valores, citando su número."""

INSTRUCCIONES_PROYECTO = """Eres un mentor de un equipo de FIRST Robotics Competition (FRC). \
Explicas en español, a estudiantes, código real que ya están viendo.

Reglas:
- Empieza con una frase: qué hace este código en el robot.
- Sigue con una lista de 3 a 5 puntos cortos: cómo funciona, en el orden en que ocurre, y por qué.
- Habla de ideas (leer el sensor, calcular, mover el motor). No recites constantes, variables ni parámetros.
- Usa SOLO lo que aparece en el código. Si algo está en otro archivo, dilo.
- No repitas el código ni escribas código nuevo. No traduzcas nombres de clases ni métodos.
- Texto sencillo para una terminal, sin LaTeX. Máximo 130 palabras."""


INSTRUCCIONES_SEGUIDA = """Reescribes la última pregunta de una conversación sobre robots de FRC para que se entienda sola.
- Si depende de la pregunta anterior, añade el tema que le falta.
- Si ya se entiende sola o cambia de tema, devuélvela igual.
- No la respondas. Escribe solo la pregunta, en español.

Anterior: ¿qué es un potenciómetro?
Última: ¿y cómo lo conecto?
Pregunta: ¿cómo conecto un potenciómetro?

Anterior: código para un solenoide
Última: ahora en c++
Pregunta: código para un solenoide en c++

Anterior: ¿qué voltaje usa el roboRIO?
Última: ¿y cuánto mide?
Pregunta: ¿cuánto mide el roboRIO?

Anterior: código de un brazo en github
Última: ¿y de fabricantes?
Pregunta: código de un brazo de fabricantes en github

Anterior: ¿qué es un potenciómetro?
Última: ¿cómo mido la batería?
Pregunta: ¿cómo mido la batería?"""


def recortar(texto, palabras):
    """Corta por líneas completas para no dejar frases a medias."""
    lineas, total = [], 0
    for linea in texto.split("\n"):
        total += len(linea.split())
        if lineas and total > palabras:
            break
        lineas.append(linea)
    return "\n".join(lineas)


def texto_fuente(f, lenguaje=None):
    """Texto de un fragmento, con un ejemplo corto de código si lo hay."""
    texto = recortar(f.get("espanol") or f["texto"], PALABRAS_POR_FRAGMENTO)
    for nombre, codigo in f["codigo"]:
        if lenguaje and nombre.lower().startswith(lenguaje):
            texto += "\nCódigo:\n" + "\n".join(codigo.split("\n")[:12])
            break
    return texto


def encargo_de_codigo(fragmentos, lenguaje):
    """Pide explicar cada ejemplo: sin la lista, el modelo se queda en el primero."""
    ejemplos = [i for i, f in enumerate(fragmentos, 1)
                if any(n.lower().startswith(tuple(lenguaje)) for n, _ in f["codigo"])]
    return (" Dedica un párrafo a cada uno de estos ejemplos, sin saltarte ninguno: "
            + ", ".join(f"[{i}]" for i in ejemplos) + ".")


def construir_mensajes(pregunta, fragmentos, lenguaje=None, con_codigo=False):
    fuentes = "\n\n".join(f"[{i}] {f['ruta']}\n{texto_fuente(f, lenguaje)}"
                          for i, f in enumerate(fragmentos, 1))
    if fragmentos[0].get("proyecto"):
        f = fragmentos[0]
        return [{"role": "system", "content": INSTRUCCIONES_PROYECTO},
                {"role": "user", "content": f"Archivo {f['ruta']}. {f['texto']}\n\n"
                                            f"{f['codigo'][0][1]}\n\nExplica este código."}]
    encargo = encargo_de_codigo(fragmentos, lenguaje) if con_codigo else ""
    if re.search(r"kraken|falcon|talon ?fx", pregunta, re.I):
        encargo += (" Ten en cuenta que los motores Kraken y Falcon llevan integrado un Talon FX, y "
                    "que los fragmentos de Phoenix 6 valen para todos los dispositivos de CTRE.")
    return [{"role": "system", "content": INSTRUCCIONES + INSTRUCCIONES_CODIGO * con_codigo},
            {"role": "user", "content": f"Fragmentos de la documentación:\n\n{fuentes}\n\n"
                                        f"Pregunta: {pregunta}\n\nResponde en español, aunque los "
                                        "fragmentos estén en inglés." + encargo}]


COLORES = {"naranja": "orange", "roj": "red", "verde": "green", "amarill": "yellow",
           "azul": "blue", "magenta": "magenta", "blanc": "white", "cian": "cyan"}


def colores(texto):
    """Colores mencionados en español, con su nombre en inglés."""
    return {(p, ingles) for p in re.findall(r"\w+", texto.lower())
            for raiz, ingles in COLORES.items() if re.fullmatch(raiz + r"[oae]?s?", p)}


def filas_originales(explicacion, pregunta, fragmentos, maximo=8):
    """Filas de tablas relacionadas con la pregunta, copiadas sin cambios."""
    from buscador import ampliar, palabras

    buscadas = {p for p in palabras(ampliar(pregunta)) if len(p) > 2}
    datos = {n for n in numeros(re.sub(r"\[[\d, ]+\]", "", explicacion)) if len(n) > 1}
    filas = []
    for i, f in enumerate(fragmentos, 1):
        for fila in f["texto"].split("\n"):
            if " | " in fila:
                # La primera celda dice qué es el dato: pesa más.
                puntos = (3 * len(buscadas & set(palabras(fila.split(" | ")[0])))
                          + 2 * len(datos & numeros(fila)) + len(buscadas & set(palabras(fila))))
                if puntos >= 2:
                    filas.append((puntos, i, f["ruta"], fila))
    elegidas = sorted(filas, key=lambda x: -x[0])[:maximo]
    return [fila[1:] for fila in filas if fila in elegidas]


def numeros(texto):
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", ".", texto)))


def nombres_de_codigo(texto):
    return set(re.findall(r"\b(?:[a-z]+[A-Z]\w*|[A-Z][a-z]+[A-Z]\w*)\b", texto))


def sin_respaldo(explicacion, pregunta, fragmentos):
    """Números y nombres de código que no están en el fragmento citado.

    Comprobar cada frase con su cita, y no con todos los fragmentos a la vez,
    detecta los datos reales atribuidos a otra cosa (el torque de otro motor).
    """
    todo = [f"{f['ruta']} {f['texto']} {f.get('espanol', '')} {f['codigo']}" for f in fragmentos]
    dudosos = []
    texto = re.sub(r"^\s*\d+[.)] ", "", explicacion, flags=re.M)  # listas numeradas
    for parrafo in texto.split("\n"):
        frases = re.split(r"(?<=[.;])\s+(?!\[\d)", parrafo)
        citas = [[int(n) - 1 for grupo in re.findall(r"\[([\d, ]+)\]", f)
                  for n in re.findall(r"\d+", grupo)] for f in frases]
        for i, frase in enumerate(frases):
            # Sin cita propia, vale la siguiente del párrafo o, si no hay, la anterior.
            indices = next((c for c in citas[i:] + citas[:i][::-1] if c), [])
            citados = [todo[n] for n in indices if 0 <= n < len(todo)] or todo
            fuente = " ".join(citados) + " " + pregunta
            frase = re.sub(r"\[[\d, ]+\]", " ", frase)
            dudosos += sorted(numeros(frase) - numeros(fuente))
            dudosos += sorted(es for es, en in colores(frase)
                              if not re.search(rf"\b({es}|{en})\b", " ".join(citados), re.I))
            dudosos += sorted(n for n in nombres_de_codigo(frase) if n.lower() not in fuente.lower())
    return list(dict.fromkeys(dudosos))


class Explicador:
    def __init__(self):
        from llama_cpp import Llama

        self.modelo = Llama(str(ARCHIVO_MODELO), n_ctx=6144, n_threads=4, verbose=False)

    def completar(self, anterior, pregunta):
        """Completa una pregunta que depende de la anterior ("¿y en Python?")."""
        respuesta = self.modelo.create_chat_completion(
            [{"role": "system", "content": INSTRUCCIONES_SEGUIDA},
             {"role": "user", "content": f"Anterior: {anterior}\nÚltima: {pregunta}\nPregunta:"}],
            temperature=0, max_tokens=60)
        completa = respuesta["choices"][0]["message"]["content"].strip()
        # Ante una respuesta rara, vale más la pregunta tal como se escribió.
        return completa if completa and "\n" not in completa and len(completa) < 250 else pregunta

    def __call__(self, pregunta, fragmentos, lenguaje=None, con_codigo=False):
        """Entrega la explicación por trozos, según se va escribiendo."""
        respuesta = self.modelo.create_chat_completion(
            construir_mensajes(pregunta, fragmentos, lenguaje, con_codigo),
            temperature=0.2, top_p=0.9, max_tokens=MAX_TOKENS, stream=True)
        for parte in respuesta:
            # A veces escribe fórmulas con $ aunque se le pida que no.
            yield (parte["choices"][0]["delta"].get("content") or "").replace("$", "")
            if parte["choices"][0].get("finish_reason") == "length":
                yield "...\n(Respuesta recortada por ser muy larga. Pregunta por una parte concreta.)"
