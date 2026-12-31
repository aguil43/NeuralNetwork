"""Asistente de FIRST Robotics: responde con la documentación y sabe conversar.

Uso:  python asistente_frc/asistente.py

Cada mensaje va a uno de tres destinos:
  - documentos:   pregunta técnica; explica en español lo que dice la
                  documentación y da sus direcciones. Si pide código, también
                  busca en proyectos de GitHub.
  - charla:       lo contesta el Transformer de chat_transformer/.
  - desconocido:  no se encontró nada fiable, y lo dice.
"""

import re
import textwrap
from urllib.parse import quote_plus

from buscador import LENGUAJES, PIDE_CODIGO, Buscador, ampliar, codigo_en, productos
from ejemplos import (EJEMPLOS, PIDE_GITHUB, BuscadorEjemplos, enlace_github,
                      para_explicar, solo_tema, tema_de)
import verificadas
from explicador import ARCHIVO_MODELO, FRAGMENTOS_A_EXPLICAR, Explicador, filas_originales, sin_respaldo

MINIMO_CHARLA = 0.90      # parecido con los ejemplos de charla
MINIMO_DOCUMENTOS = 0.81  # parecido con la documentación
MINIMO_TECNICO = 0.79     # igual, si la pregunta usa términos técnicos
PREGUNTA = re.compile(r"\?|^\W*(qu[eé]|c[oó]mo|cu[aá]l|cu[aá]nt|d[oó]nde|por qu[eé]|para qu[eé])\b", re.I)
COLOR = re.compile(r"\b(naranja|roj[oa]|verde|amarill[oa]|azul|morad[oa]|magenta|blanc[oa]|cian)s?\b", re.I)
MAX_LINEAS_CODIGO = 40
MAX_PALABRAS_SEGUIDA = 12  # una pregunta más larga suele entenderse sola
# Empieza como continuación de algo, sin contar "¿y tú?", que es charla
CONTINUA = re.compile(r"^\W*(y|pero|entonces|ahora)\b(?!\W+(t[uú]|a ti|vos|usted)\b)", re.I)

# Lo que fija el reglamento de cada temporada, que no está entre las fuentes
REGLAMENTO = re.compile(
    r"\b(reglas? del (juego|robot)|reglamento|es legal|son legales|penalizaci[oó]n\w*|inspecci[oó]n del robot)\b"
    r"|^(?=.*\brobot\b)(?=.*\b(m[aá]xim[oa]s?|l[ií]mite|permitid[oa]s?)\b)"
    r"(?=.*\b(pes[oae]r?|med(ir|idas?)|altura|alto|tama[ñn]o|dimensiones|per[ií]metro)\b)", re.I)
# Se refiere a algo ya dicho
ALUDE = re.compile(r"\b(lo|eso|esto|es[ae]|est[ae]|ello)\b", re.I)
# "¿y de otros equipos?", "ahora del equipo 1540", "¿y en github?"
CAMBIA_ORIGEN = re.compile(r"^\W*(?:(?:y|ahora)\W+)?(?:(?:el|la|los|las|uno?)\s+)?((?:en|del?)\b.*?)\W*$", re.I)

# Palabras de una pregunta que no son su tema
DE_PREGUNTA = re.compile(r"[¿?¡!.,]|\b(para qu[eé]|qu[eé]|c[oó]mo|cu[aá]l(es)?|cu[aá]nt[oa]s?|sirven?|es|"
                         r"son|hago|hacer|uso|usar|implemento|programo|tiene|y|se|lo|la|I|P|D)\b")


def cargar_buscador():
    return Buscador()


def decidir(buscador, pregunta, cantidad=3):
    """Devuelve (destino, resultados, parecidos)."""
    resultados, documentos, charla = buscador.buscar(pregunta, cantidad)
    # Un color por sí solo no hace técnica una pregunta ("lavar una camisa blanca").
    sin_colores = COLOR.sub("", pregunta)
    tecnica = ampliar(sin_colores) != sin_colores and PREGUNTA.search(pregunta)
    if tecnica and documentos >= MINIMO_TECNICO:
        destino = "documentos"
    elif charla >= MINIMO_CHARLA and charla > documentos + 0.04:
        destino = "charla"
    elif documentos >= MINIMO_DOCUMENTOS:
        destino = "documentos"
    else:
        destino = "desconocido"
    return destino, resultados, (documentos, charla)


def ajustar(texto, sangria="  "):
    return "\n".join(textwrap.fill(p, 92, initial_indent=sangria, subsequent_indent=sangria)
                     for p in texto.split("\n"))


def mostrar_fragmento(f, lenguaje, completo=True):
    print(f"\n[{f['fuente']}] {f['ruta']}")
    if completo:
        if "espanol" in f:
            print("  (traducción oficial)")
        print(ajustar(f.get("espanol") or f["texto"]))
        for nombre, codigo in f["codigo"]:
            if nombre.lower().startswith(LENGUAJES[lenguaje]) or not nombre:
                print(f"\n  --- {nombre or 'código'} ---")
                print(textwrap.indent("\n".join(codigo.split("\n")[:40]), "  "))
                break
    print(f"  {f['url']}")


def mostrar_codigo(resultados, lenguaje):
    """Muestra los ejemplos tal como están en la documentación."""
    print(f"Código de la documentación ({lenguaje}):")
    for i, f in enumerate(resultados, 1):
        codigos = codigo_en(f, lenguaje)
        if codigos:
            print(f"\n[{i}] {f['ruta'].split(' > ')[-1]}")
        for codigo in codigos:
            lineas = codigo.split("\n")
            print(textwrap.indent("\n".join(lineas[:MAX_LINEAS_CODIGO]), "    "))
            if len(lineas) > MAX_LINEAS_CODIGO:
                print(f"    (... {len(lineas) - MAX_LINEAS_CODIGO} líneas más en el enlace)")
    print()


def explicar(explicador, pregunta, resultados, lenguaje, con_codigo=False):
    """Escribe la explicación según se genera, y después sus fuentes y avisos."""
    print("Neurona: ", end="", flush=True)
    texto = ""
    for parte in explicador(pregunta, resultados, LENGUAJES[lenguaje], con_codigo):
        print(parte, end="", flush=True)
        texto += parte
    if filas := filas_originales(texto, pregunta, resultados):
        print("\n\nDatos copiados del original (si difieren de lo anterior, valen estos):", end="")
        ultima = None
        for i, ruta, fila in filas:
            if (i, ruta) != ultima:
                print(f"\n  [{i}] {ruta}")
                ultima = i, ruta
            print(f"      {fila}")
    print("\n\nFuentes:")
    for i, f in enumerate(resultados, 1):
        print(f"  [{i}] {f['fuente']}: {f['ruta']}\n      {f['url']}")
    if dudosos := sin_respaldo(texto, pregunta, resultados):
        print(f"\n⚠ No encontré en la fuente citada: {', '.join(dudosos)}. "
              "Puede ser un error: compruébalo en el original.")


def enlace_foro(pregunta):
    """Solo enlaza al buscador de Chief Delphi; no copia su contenido."""
    return "https://www.chiefdelphi.com/search?q=" + quote_plus(pregunta)


def mostrar_ejemplo(e, completo=False):
    """Código de un proyecto de GitHub, con su autor y su licencia."""
    print(f"\n{e['ruta'].split('/')[-1]} — {e['fuente']} ({e['tipo']}, licencia {e['licencia']})")
    lineas = e["texto"].split("\n") if completo else e["codigo"][0][1].split("\n")
    primera = 0 if completo else e["primera"]
    print(textwrap.indent("\n".join(lineas), "    "))
    if len(lineas) < e["total"]:
        print(f"    (parte del archivo: líneas {primera + 1} a {primera + len(lineas)} "
              f"de {e['total']}, sin contar la nota de licencia)")
    print(f"  {e['url']}\n")


def listar_ejemplos(ejemplos, pregunta, lenguaje):
    if ejemplos:
        print("Código en proyectos de GitHub:")
        for i, e in enumerate(ejemplos, 1):
            print(f"  {i}. {e['fuente']} ({e['tipo']}): {'/'.join(e['ruta'].split('/')[-2:])}")
        print("/ver 1 lo muestra y lo explica; /ver 1 completo muestra el archivo entero.")
    print(f"Buscar en todo GitHub: {enlace_github(pregunta, lenguaje)}")


class Asistente:
    def __init__(self):
        import chat

        self.buscador = cargar_buscador()
        self.chat, (self.modelo, self.tokenizador) = chat, chat.cargar()
        self.github = BuscadorEjemplos(self.buscador.codificar) if EJEMPLOS.exists() else None
        self.explicador = Explicador() if ARCHIVO_MODELO.exists() else None
        self.con_explicacion = self.explicador is not None
        self.lenguaje, self.historial = "java", []
        self.anterior, self.ejemplos, self.pregunta = [], [], ""
        self.previa = ""  # última pregunta técnica, ya completa
        self.verificadas = verificadas.Verificadas(self.buscador.codificar)
        # Con el manual del juego entre los documentos del equipo, las preguntas de
        # reglamento se responden con él en vez de remitir al manual.
        self.hay_manual = any(f["fuente"] == "Documentos del equipo" and re.search(r"manual", f["ruta"], re.I)
                              for f in self.buscador.fragmentos)

    def orden(self, texto):
        partes = texto[1:].lower().split()
        nombre = partes[0] if partes else ""
        if nombre in LENGUAJES:
            self.lenguaje = nombre
            print(f"(código en {nombre})\n")
        elif nombre == "explicar" and self.explicador:
            # "/explicar si" o "/explicar no" lo fijan; sin nada, lo alterna.
            opcion = partes[1] if len(partes) > 1 else ""
            self.con_explicacion = {"si": True, "sí": True, "no": False}.get(
                opcion, not self.con_explicacion)
            print(f"(explicaciones {'activadas' if self.con_explicacion else 'desactivadas'})\n")
        elif nombre == "original" and self.anterior:
            for f in self.anterior:
                mostrar_fragmento(f, self.lenguaje)
            print()
        elif nombre == "ver" and self.ejemplos:
            numero = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() else 1
            if 1 <= numero <= len(self.ejemplos):
                self.ver(self.ejemplos[numero - 1], completo="completo" in partes)
            else:
                print(f"Elige un número del 1 al {len(self.ejemplos)}.\n")
        else:
            print("Órdenes: /java, /python, /c++, /ver, /explicar, /original y /salir\n")

    def ver(self, ejemplo, completo=False):
        mostrar_ejemplo(ejemplo, completo)
        if self.con_explicacion and not completo:
            explicar(self.explicador, self.pregunta, [para_explicar(ejemplo)],
                     ejemplo["lenguaje"], con_codigo=True)
            print()

    def en_otros_lenguajes(self, buscar):
        """Prueba primero el lenguaje elegido. Devuelve (resultados, lenguaje)."""
        for lenguaje in [self.lenguaje] + [n for n in LENGUAJES if n != self.lenguaje]:
            if resultados := buscar(lenguaje):
                return resultados, lenguaje
        return [], self.lenguaje

    def completar(self, texto):
        """Si la pregunta depende de la anterior, le añade el tema que le falta."""
        origen = CAMBIA_ORIGEN.search(texto)
        if self.previa and origen and PIDE_GITHUB.search(texto):
            completa = f"código de {tema_de(DE_PREGUNTA.sub(" ", self.previa))} {origen[1]}"
            print(f"(Entendido como: {completa})\n")
            return completa
        if not (self.previa and self.explicador) or len(texto.split()) > MAX_PALABRAS_SEGUIDA:
            return texto
        tecnica = CONTINUA.search(texto) or PIDE_CODIGO.search(texto)
        if not CONTINUA.search(texto) and not ALUDE.search(texto) and (
                productos(texto) or PIDE_CODIGO.search(texto) and solo_tema(texto)):
            return texto  # ya dice de qué trata
        if not tecnica and decidir(self.buscador, texto)[0] == "charla":
            return texto
        completa = self.explicador.completar(self.previa, texto)
        if re.findall(r"[\w+]+", completa.lower()) == re.findall(r"[\w+]+", texto.lower()):
            return texto
        cambia_lenguaje = any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", texto.lower())
                              for n in LENGUAJES)
        if (cambia_lenguaje or PIDE_CODIGO.search(texto)) and not PIDE_CODIGO.search(completa):
            completa += " con código"
        print(f"(Entendido como: {completa})\n")
        return completa

    def responder(self, texto):
        texto = self.completar(texto)
        pide_codigo = bool(PIDE_CODIGO.search(texto))
        en_github = self.github and (re.search(r"\bgithub\b", texto, re.I)
                                     or pide_codigo and PIDE_GITHUB.search(texto))
        if pide_codigo or en_github:
            for nombre in LENGUAJES:  # "en python" cambia el lenguaje
                if re.search(rf"(?<!\w){re.escape(nombre)}(?!\w)", texto.lower()):
                    self.lenguaje = nombre
        # Lo que un mentor ya respondió va antes que todo lo demás.
        hallada = None if en_github else self.verificadas.buscar(texto)
        if hallada and hallada[3]:
            self.previa, self.anterior = texto, []
            return verificadas.mostrar(hallada[0])
        if en_github:
            self.previa = texto
            return self.responder_con_github(texto)

        destino, resultados, _ = decidir(
            self.buscador, texto, FRAGMENTOS_A_EXPLICAR if self.con_explicacion else 3)
        if destino == "charla" and re.search(r"\bc[oó]digo\b", texto, re.I):
            destino = "documentos"
        if hallada and destino != "charla":
            verificadas.mostrar(hallada[0], hallada[1])
            print("Lo que dice la documentación:")
        if destino == "charla":
            self.historial.append(texto)
            self.historial.append(
                self.chat.responder(self.modelo, self.tokenizador, self.historial))
            print(f"Neurona: {self.historial[-1]}\n")
        elif REGLAMENTO.search(texto) and not self.hay_manual:
            # Otras fuentes dan pesos o medidas típicas, que no son el límite oficial.
            print("Neurona: Eso lo fija el manual del juego de cada temporada, que todavía no está "
                  "entre mis fuentes. Consúltalo en el manual oficial de FIRST.\n")
        elif destino == "documentos":
            self.previa = texto
            self.responder_con_documentos(texto, resultados, pide_codigo)
        else:
            print("Neurona: No encontré nada fiable sobre eso en la documentación.\n")

    def responder_con_github(self, texto):
        encontrados, usado = self.en_otros_lenguajes(lambda n: self.github.buscar(texto, n))
        if not encontrados:
            print("Neurona: No encontré código sobre eso en los proyectos guardados.\n"
                  f"Son de: {', '.join(self.github.autores)}.\n"
                  f"Buscar en todo GitHub: {enlace_github(texto, self.lenguaje)}\n")
            return
        if usado != self.lenguaje:
            print(f"No encontré ejemplos en {self.lenguaje}; estos son en {usado}.")
        self.ejemplos, self.pregunta = encontrados, texto
        self.ver(encontrados[0])
        listar_ejemplos(encontrados, texto, usado)
        print()

    def responder_con_documentos(self, texto, resultados, pide_codigo):
        usado, ejemplos = self.lenguaje, []
        if pide_codigo and self.con_explicacion:
            ejemplos, usado = self.en_otros_lenguajes(
                lambda n: self.buscador.buscar_codigo(texto, n))
            if not ejemplos:
                print("No encontré ejemplos de código sobre esto en la documentación.\n")
            elif usado != self.lenguaje:
                print(f"No encontré ejemplos en {self.lenguaje}; estos son en {usado}.\n")
        if ejemplos:
            resultados = ejemplos
            mostrar_codigo(resultados, usado)
        self.anterior = resultados
        if self.con_explicacion:
            explicar(self.explicador, texto, resultados, usado, bool(ejemplos))
            print("\n/original muestra el texto de la documentación.")
        else:
            print("Neurona: Esto dice la documentación:")
            mostrar_fragmento(resultados[0], self.lenguaje)
            print("\nTambién puede servirte:", end="")
            for f in resultados[1:]:
                mostrar_fragmento(f, self.lenguaje, completo=False)
            print()
        if pide_codigo and self.github:
            self.ejemplos, self.pregunta = self.github.buscar(texto, self.lenguaje), texto
            listar_ejemplos(self.ejemplos, texto, self.lenguaje)
        if "limelight" in texto.lower():
            # Su documentación web no tiene licencia para copiarla: solo se enlaza.
            print("Buscar en la documentación de Limelight: "
                  f"https://docs.limelightvision.io/search?q={quote_plus(tema_de(DE_PREGUNTA.sub(" ", ampliar(texto))))}")
        print(f"Buscar en el foro Chief Delphi: {enlace_foro(texto)}\n")


if __name__ == "__main__":
    print("Cargando...", flush=True)
    asistente = Asistente()
    if not asistente.explicador:
        print("Sin explicaciones en español. Para tenerlas, ejecuta:\n"
              "  python asistente_frc/descargar_modelo.py\n")
    if not asistente.github:
        print("Sin código de GitHub. Para tenerlo, ejecuta:\n"
              "  python asistente_frc/ejemplos.py\n")
    print("Pregunta sobre programación, electrónica o mecánica de FRC.\n"
          "/java, /python o /c++ eligen el lenguaje del código; /ver muestra código de\n"
          "GitHub; /explicar activa o quita las explicaciones; /original muestra el texto\n"
          "de la última respuesta; /salir.\n")
    while True:
        try:
            texto = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if texto == "/salir":
            break
        if texto.startswith("/"):
            asistente.orden(texto)
        elif texto:
            asistente.responder(texto)
