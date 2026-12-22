"""Respuestas verificadas por los mentores del equipo.

Uso:  python asistente_frc/verificadas.py      # lista las respuestas y comprueba que se encuentran

Un mentor escribe la respuesta correcta a una pregunta, con su fuente, desde la
página de mentores (web.py, /mentores). Cuando alguien pregunta lo mismo, el
asistente muestra esa respuesta tal cual, sin pasarla por el modelo de
explicaciones, con el nombre del mentor y la fecha.

Se guardan en equipo/verificadas.json, que no se sube a Git: son del equipo y
pueden resumir documentación cuya licencia no permite publicar adaptaciones.
"""

import json
import re
import secrets
import threading
from datetime import date
from pathlib import Path

import numpy as np

from buscador import productos

CARPETA = Path(__file__).resolve().parent / "equipo"
ARCHIVO = CARPETA / "verificadas.json"
# Parecido entre preguntas con el modelo de búsqueda. Con 17 pares de prueba, las
# formas de una misma pregunta dieron 0.84-0.99 y preguntas distintas 0.83-0.94:
# por encima de SEGURA se responde solo con la verificada; entre PARECIDA y SEGURA
# se muestra como "pregunta parecida", diciendo a qué pregunta responde.
SEGURA = 0.96
PARECIDA = 0.92
URL = re.compile(r"https?://[^\s<>\"]+")


class Verificadas:
    def __init__(self, codificar):
        self.codificar = codificar
        self.cerrojo = threading.Lock()
        self.lista = json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else []
        self.indice = self.vectorizar(self.lista)

    def vectorizar(self, lista):
        """Un vector por cada forma de preguntar, y a qué respuesta pertenece."""
        textos = [p for v in lista for p in v["preguntas"]]
        duenos = [v for v in lista for _ in v["preguntas"]]
        vectores = self.codificar(textos, "query") if textos else None
        return vectores, duenos, textos

    def guardar(self, lista):
        CARPETA.mkdir(exist_ok=True)
        temporal = ARCHIVO.with_suffix(".tmp")
        temporal.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")
        temporal.replace(ARCHIVO)  # nunca queda un archivo a medias
        self.lista, self.indice = lista, self.vectorizar(lista)

    def agregar(self, preguntas, respuesta, fuente, autor, opinion=""):
        entrada = {"id": secrets.token_hex(8), "fecha": date.today().isoformat(),
                   "preguntas": preguntas, "respuesta": respuesta, "fuente": fuente,
                   "autor": autor, "opinion": opinion}
        with self.cerrojo:
            self.guardar(self.lista + [entrada])
        return entrada

    def eliminar(self, identificador):
        with self.cerrojo:
            restantes = [v for v in self.lista if v["id"] != identificador]
            if len(restantes) == len(self.lista):
                return False
            self.guardar(restantes)
        return True

    def buscar(self, pregunta):
        """Devuelve (respuesta, pregunta parecida, parecido, segura) o None."""
        vectores, duenos, textos = self.indice
        if vectores is None:
            return None
        parecidos = vectores @ self.codificar([pregunta], "query")[0]
        pedidos = productos(pregunta)
        for i in np.argsort(-parecidos):
            if parecidos[i] < PARECIDA:
                break
            # La de un Talon FX no vale para un SPARK MAX, por mucho que se parezcan.
            if productos(textos[i]) == pedidos:
                return duenos[i], textos[i], float(parecidos[i]), bool(parecidos[i] >= SEGURA)
        return None


def mostrar(entrada, pregunta_parecida=None):
    """Imprime la respuesta verificada tal como la escribió el mentor."""
    if pregunta_parecida:
        print(f"✔ Respuesta verificada para una pregunta parecida: «{pregunta_parecida}»")
    else:
        print("✔ Respuesta verificada por los mentores del equipo")
    print(f"Neurona: {entrada['respuesta'].strip()}\n")
    print(f"Verificada por {entrada['autor']} el {entrada['fecha']}.\n")
    enlace = URL.search(entrada["fuente"])
    texto = " ".join(URL.sub(" ", entrada["fuente"]).split()) or "Página enlazada"
    print("Fuentes:")
    print(f"  [1] Verificada por mentores: {texto}")
    if enlace:
        print(f"      {enlace.group()}")
    print()


if __name__ == "__main__":
    from buscador import Codificador

    verificadas = Verificadas(Codificador())
    if not verificadas.lista:
        print("Todavía no hay respuestas verificadas. Se añaden desde la página de mentores.")
    for v in verificadas.lista:
        print(f"\n=== {v['fecha']} · {v['autor']}\nPreguntas: {' | '.join(v['preguntas'])}\n"
              f"Fuente:    {v['fuente']}\nRespuesta: {v['respuesta'].strip()}")
    # Cada forma de preguntar debe encontrar su propia respuesta.
    errores = 0
    for v in verificadas.lista:
        for p in v["preguntas"]:
            hallada = verificadas.buscar(p)
            if not hallada or hallada[0]["id"] != v["id"]:
                errores += 1
                otra = hallada[1] if hallada else "ninguna"
                print(f"\n⚠ «{p}» encuentra otra respuesta ({otra}). Conviene reformular una de las dos.")
    total = sum(len(v["preguntas"]) for v in verificadas.lista)
    print(f"\n{len(verificadas.lista)} respuestas verificadas; {total - errores} de {total} "
          "preguntas encuentran la suya.")
