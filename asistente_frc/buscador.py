"""Busca en la documentación los fragmentos que responden a una pregunta.

Combina dos búsquedas, porque cada una falla donde la otra acierta:
  - Por significado: un modelo ya entrenado convierte cada texto en un vector.
    Textos parecidos dan vectores parecidos, aunque estén en idiomas distintos.
  - Por palabras (BM25): encuentra nombres exactos, como `PIDController`.
"""

import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

SALIDA = Path(__file__).resolve().parent / "salida"
FRAGMENTOS = SALIDA / "fragmentos.json"
VECTORES = SALIDA / "vectores.npy"
VECTORES_CHARLA = SALIDA / "vectores_charla.npy"

# Permite usar los módulos del chat
sys.path.append(str(SALIDA.parent.parent / "chat_transformer"))

# Modelo multilingüe con licencia MIT. La revisión fija evita cambios inesperados.
MODELO = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"


class Codificador:
    """Convierte textos en vectores de longitud 1."""

    def __init__(self):
        from transformers import AutoModel, AutoTokenizer
        from transformers.utils import logging

        logging.set_verbosity_error()
        logging.disable_progress_bar()
        self.tokenizador = AutoTokenizer.from_pretrained(MODELO, revision=REVISION)
        self.modelo = AutoModel.from_pretrained(MODELO, revision=REVISION).eval()

    def __call__(self, textos, tipo, lote=16):
        """`tipo` es "query" para preguntas o "passage" para documentos."""
        import torch

        # Agrupar textos de largo parecido evita calcular relleno inútil.
        orden = sorted(range(len(textos)), key=lambda i: len(textos[i]))
        textos = [textos[i] for i in orden]
        vectores = []
        for i in range(0, len(textos), lote):
            entrada = self.tokenizador([f"{tipo}: {t}" for t in textos[i : i + lote]],
                                       padding=True, truncation=True, max_length=512,
                                       return_tensors="pt")
            with torch.no_grad():
                salida = self.modelo(**entrada).last_hidden_state
            mascara = entrada["attention_mask"].unsqueeze(-1)
            promedio = (salida * mascara).sum(1) / mascara.sum(1)
            vectores.append(torch.nn.functional.normalize(promedio, dim=1).numpy())
        resultado = np.concatenate(vectores)
        resultado[orden] = resultado.copy()  # vuelve al orden original
        return resultado


def palabras(texto):
    """Separa en palabras; de `PIDController` saca también `pid` y `controller`."""
    resultado = []
    for p in re.findall(r"\w+", texto):
        resultado.append(p.lower())
        partes = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", p)
        if len(partes) > 1:
            resultado += [x.lower() for x in partes]
    return resultado


# Términos de FRC en español -> inglés, para la búsqueda por palabras.
# Se compara el principio de cada palabra, sin acentos: "engran" vale para
# engrane, engranes y engranaje.
GLOSARIO = {
    "actuador": "actuator", "alianza": "alliance", "aliment": "power supply", "antena": "radio",
    "aire": "air pneumatics", "autonom": "autonomous auto", "banda": "belt", "bateria": "battery",
    "boton": "button trigger", "brazo": "arm", "broca": "drill", "cable": "wire wiring cable",
    "cadena": "chain", "camara": "camera", "cancha": "field", "carrera": "stroke",
    "chasis": "drivetrain chassis frame", "cilindro": "cylinder", "comando": "command",
    "compresor": "compressor", "conect": "connect wiring", "control": "controller control",
    "corrient": "current", "correa": "belt", "depur": "debug", "desliz": "slide slip",
    "elevador": "elevator", "engran": "gear gears gearbox ratio", "estado": "status state",
    "flecha": "shaft", "eje": "shaft axis", "fusible": "fuse", "ganancia": "gain tuning",
    "garra": "claw gripper", "giroscopio": "gyro gyroscope", "imagen": "image imaging",
    "impresion": "printing", "instal": "install installation", "interruptor": "switch",
    "limite": "limit", "llanta": "wheel tire", "luz": "light led", "luces": "lights led",
    "mando": "joystick controller gamepad", "manguera": "tubing", "material": "material",
    "motor": "motor", "neumatic": "pneumatic pneumatics", "odometria": "odometry",
    "palanca": "joystick lever", "pantalla": "dashboard display", "parpade": "blinking blink",
    "polea": "pulley", "posicion": "position pose", "presion": "pressure", "prob": "test",
    "red": "network", "regulador": "regulator", "relacion": "ratio", "rodamiento": "bearing",
    "balero": "bearing", "rueda": "wheel", "secuencia": "sequence sequential",
    "paralelo": "parallel", "sensor": "sensor", "simul": "simulation", "soldad": "solder weld",
    "sprocket": "sprocket", "catarina": "sprocket", "subir": "deploy", "subo": "deploy",
    "subsistema": "subsystem", "tanque": "tank", "telemetria": "telemetry", "tension": "tension voltage",
    "tornillo": "screw bolt fastener", "torreta": "turret", "transmision": "transmission gearbox",
    "trayectoria": "trajectory path", "tuerca": "nut", "valvula": "valve solenoid",
    "filtr": "filter", "ruido": "noise", "program": "program programming", "dato": "data log",
    "registr": "log logging", "guard": "save store", "mecanism": "mechanism",
    "naranja": "orange", "rojo": "red", "roja": "red", "verde": "green", "amarill": "yellow",
    "azul": "blue", "morad": "magenta", "magenta": "magenta", "blanc": "white", "cian": "cyan",
    "torque": "torque", "potencia": "power", "peso": "weight", "potente": "power",
    "solenoid": "solenoid", "lanzador": "shooter launcher flywheel", "dispar": "shooter launcher",
    "tirador": "shooter launcher", "recolector": "intake", "escalador": "climber climb",
    "velocidad": "velocity speed", "vision": "vision", "voltaje": "voltage", "codigo": "code",
}


def ampliar(consulta):
    """Añade a la pregunta los términos en inglés que le corresponden."""
    plano = "".join(c for c in unicodedata.normalize("NFD", consulta.lower())
                    if not unicodedata.combining(c))
    extra = []
    for palabra in re.findall(r"\w+", plano):
        # Las claves cortas exigen la palabra exacta: "red" no es "reducir".
        extra += [v for k, v in GLOSARIO.items()
                  if palabra == k or palabra == k + "s" or (len(k) > 4 and palabra.startswith(k))]
    return " ".join([consulta, *extra])


class BM25:
    """Puntúa más las palabras raras y las que se repiten en un texto corto."""

    def __init__(self, textos, k=1.5, b=0.75):
        conteos = [Counter(palabras(t)) for t in textos]
        largos = np.array([sum(c.values()) for c in conteos])
        norma = k * (1 - b + b * largos / largos.mean())
        indice = {}
        for i, c in enumerate(conteos):
            for palabra, veces in c.items():
                indice.setdefault(palabra, []).append((i, veces))
        self.n, self.pesos = len(textos), {}
        for palabra, lista in indice.items():
            ids = np.array([i for i, _ in lista])
            veces = np.array([v for _, v in lista])
            rareza = np.log(1 + (self.n - len(ids) + 0.5) / (len(ids) + 0.5))
            self.pesos[palabra] = ids, rareza * veces * (k + 1) / (veces + norma[ids])

    def __call__(self, consulta):
        puntos = np.zeros(self.n)
        for palabra in set(palabras(consulta)):
            if palabra in self.pesos:
                ids, valores = self.pesos[palabra]
                puntos[ids] += valores
        return puntos


def texto_indexable(f):
    return f"{f['ruta']}\n{f['texto']}"


def frases_de_charla():
    """Ejemplos de lo que se le escribe al chat, para reconocer la charla."""
    from preparar_datos import leer_conversaciones

    grupos, azar = leer_conversaciones(), random.Random(0)
    listas = grupos.pop("listas")
    frases = set()
    for bloque in sum(grupos.values(), []):
        for variantes in bloque[::2]:
            for texto in variantes * 3:
                frases.add(re.sub(r"\{(\w+)\}", lambda m: azar.choice(listas[m[1]]), texto))
    return sorted(frases)


# Prefijos con los que la documentación nombra cada lenguaje
LENGUAJES = {"java": ("java",), "python": ("python", "py"), "c++": ("c++", "cpp")}
PIDE_CODIGO = re.compile(r"\b(c[oó]digos?(?! de (luz|luces|color|colores|error|errores|parpadeo))|ejemplos?|implement\w*|sintaxis|code|"
                         r"c[oó]mo (se )?program\w*|programar?)\b", re.I)
# Palabras del pedido que no dicen de qué tema se trata
RELLENO = re.compile(r"\b(expl[ií]ca\w*|mu[eé]stra\w*|ens[eé][ñn]a\w*|da(me|rme)|quiero|"
                     r"necesito|puedes|por favor|con|un|una|el|la|de|en|del|"
                     r"c[oó]digos?|ejemplos?|java|python|c\+\+)(?!\w)", re.I)


def codigo_en(f, lenguaje):
    """Ejemplos de un fragmento en el lenguaje pedido."""
    return [c for nombre, c in f["codigo"] if nombre.lower().startswith(LENGUAJES[lenguaje])]


class Buscador:
    def __init__(self):
        if not all(a.exists() for a in (FRAGMENTOS, VECTORES, VECTORES_CHARLA)):
            sys.exit("Falta el índice. Ejecuta primero: python asistente_frc/indexar.py")
        self.fragmentos = json.loads(FRAGMENTOS.read_text(encoding="utf-8"))
        self.vectores = np.load(VECTORES)
        self.charla = np.load(VECTORES_CHARLA)
        self.introduccion = np.array([" > " not in f["ruta"] for f in self.fragmentos])
        self.codificar = Codificador()
        self.bm25 = BM25([texto_indexable(f) for f in self.fragmentos])

    def puntuar(self, pregunta):
        """Puntos de cada fragmento y sus parecidos por significado y por palabras."""
        vector = self.codificar([pregunta], "query")[0]
        parecido = self.vectores @ vector
        # Cada búsqueda ordena a su manera; se suman las posiciones (RRF).
        puntos = 1 / (20 + np.argsort(np.argsort(-parecido)))
        por_palabras = self.bm25(ampliar(pregunta))
        orden = np.argsort(np.argsort(-por_palabras))
        puntos += np.where(por_palabras > 0, 0.5 / (20 + orden), 0)
        return puntos, vector, parecido, por_palabras

    def buscar_codigo(self, pregunta, lenguaje, cantidad=4):
        """Ejemplos de código sobre un tema, todos de la página que mejor lo trata.

        Tomarlos de una sola página, y en su orden, da una explicación seguida en
        vez de trozos sueltos. Al final añade la introducción del tema. Devuelve []
        si las páginas que tratan el tema no tienen ejemplos en ese lenguaje.
        """
        tema = " ".join(RELLENO.sub(" ", pregunta).split()) or pregunta
        puntos = self.puntuar(tema)[0]
        cercanas = {self.fragmentos[i]["url"].split("#")[0] for i in np.argsort(-puntos)[:12]}
        paginas = {}
        for i, f in enumerate(self.fragmentos):
            if f["url"].split("#")[0] in cercanas and codigo_en(f, lenguaje):
                paginas.setdefault(f["url"].split("#")[0], []).append(i)
        if not paginas:
            return []
        # Cuenta la mejor sección de la página y, algo menos, sus ejemplos.
        mejores = {}
        for i, f in enumerate(self.fragmentos):
            pagina = f["url"].split("#")[0]
            if pagina in paginas:
                mejores[pagina] = max(mejores.get(pagina, 0), puntos[i])

        def valor(pagina):
            ejemplos = sorted((puntos[i] for i in paginas[pagina]), reverse=True)[:3]
            return mejores[pagina] + sum(ejemplos)

        ids = paginas[max(paginas, key=valor)]
        elegidos = sorted(sorted(ids, key=lambda i: -puntos[i])[:cantidad])
        ejemplos = [self.fragmentos[i] for i in elegidos]
        concepto = self.buscar(f"qué es {tema}", 1)[0][0]
        return ejemplos + [concepto] * (concepto["ruta"] not in {f["ruta"] for f in ejemplos})

    def buscar(self, pregunta, cantidad=3):
        """Devuelve los fragmentos ordenados, sin repetir sección, y dos parecidos:
        el de la pregunta con la documentación y con los ejemplos de charla."""
        puntos, vector, parecido, por_palabras = self.puntuar(pregunta)
        if re.search(r"\b(qu[eé] (es|son|significa)|para qu[eé] sirve)\b", pregunta, re.I):
            # Para una definición conviene la introducción de la página.
            puntos = puntos * np.where(self.introduccion, 1.3, 1)
        elegidos, vistos = [], set()
        for i in np.argsort(-puntos):
            f = self.fragmentos[i]
            seccion = f["url"] + f["ruta"]
            if seccion not in vistos:
                vistos.add(seccion)
                elegidos.append({**f, "parecido": float(parecido[i])})
            if len(elegidos) == cantidad:
                break
        if cantidad > 3:
            # El último puesto es para otra sección de una página ya encontrada:
            # la respuesta suele estar en una tabla vecina.
            paginas = {f["url"].split("#")[0] for f in elegidos[:-1]}
            rutas = {f["ruta"] for f in elegidos[:-1]}
            vecinos = [i for i, f in enumerate(self.fragmentos)
                       if f["url"].split("#")[0] in paginas and f["ruta"] not in rutas]
            if vecinos:
                i = max(vecinos, key=lambda i: por_palabras[i])
                elegidos[-1] = {**self.fragmentos[i], "parecido": float(parecido[i])}
        return elegidos, float(parecido.max()), float((self.charla @ vector).max())
