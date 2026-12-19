"""Busca código en proyectos de GitHub: oficiales, de fabricantes y de equipos.

Uso:  python asistente_frc/ejemplos.py     # descarga los proyectos y crea el índice

La búsqueda es local: usa una copia de los proyectos de la lista PROYECTOS. Solo
hay proyectos de la temporada 2026 con una licencia que permite reutilizarlos.
Cada uno está fijado en un commit, para que el índice sea siempre el mismo.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

import numpy as np

from buscador import BM25, LENGUAJES, RELLENO, SALIDA, Codificador, ampliar, palabras

DATOS = Path(__file__).resolve().parent.parent / "datos" / "frc" / "github"
EJEMPLOS = SALIDA / "ejemplos.json"
VECTORES_EJEMPLOS = SALIDA / "vectores_ejemplos.npy"

# (tipo, autor, repositorio, commit, licencia, carpetas)
PROYECTOS = [
    ("oficial", "WPILib", "wpilibsuite/allwpilib", "1fd159938f65ee9d0b22c8a369030b68e0efa82c",
     "BSD-3-Clause", ["wpilibjExamples/src/main", "wpilibcExamples/src/main"]),
    ("oficial", "RobotPy", "robotpy/examples", "70cfcfc3965229309c3b0b6264e1789225d080b0",
     "BSD-3-Clause", []),
    ("fabricante", "REV Robotics", "REVrobotics/REVLib-Examples",
     "6b03aa4537a4d3c6e0362db486860fe4186f9df9", "BSD-3-Clause", ["Java", "C++"]),
    ("fabricante", "REV Robotics", "REVrobotics/MAXSwerve-Java-Template",
     "b6145898c3103c22dc060c8133f6672a8afa1844", "BSD-3-Clause", ["src"]),
    ("fabricante", "PhotonVision", "PhotonVision/photonvision",
     "a5be3d062ce5c145f4a759b0207057f218cda6b3", "MIT",
     ["photonlib-java-examples", "photonlib-cpp-examples", "photonlib-python-examples"]),
    ("fabricante", "Limelight", "LimelightVision/limelightlib-wpijava",
     "7a3f813935f0db89e99dbaebd4b075a5946cc1cd", "MIT", []),
    ("fabricante", "Limelight", "LimelightVision/limelightlib-wpicpp",
     "9397f8883cc1dc5d8876e8f28eebb19077f648de", "MIT", []),
    ("equipo", "Equipo 6328", "Mechanical-Advantage/RobotCode2026Public",
     "5f53c922f3bac7607c73b57f71a4e3fa2c1c95f3", "MIT", ["src"]),
    ("equipo", "Equipo 5000", "hammerheads5000/2026Rebuilt",
     "279745f273441470f86b78dece9d9c8653db0e2c", "MIT", ["src"]),
    ("equipo", "Equipo 694", "StuyPulse/StuyPlus-2026",
     "732c6bfab68502941443c553dab9ecc14b7d0779", "MIT", ["src"]),
    ("equipo", "Equipo 4915", "Spartronics4915/2026-Rebuilt",
     "4e46806189dab9ac701b6202adfd11d7e84dde42", "MIT", ["src"]),
    ("equipo", "Equipo 2910", "FRCTeam2910/2026CompetitionRobot-Public",
     "921c85bf725fbd9c488eb7d557e0e065640da095", "MIT", ["src"]),
    ("equipo", "CurtinFRC", "CurtinFRC/2026-Rebuilt",
     "c5b14932c6ec97302b9b212264bbffe04bd3c720", "MIT", ["src"]),
    ("equipo", "Equipo 1540", "flamingchickens1540/robot2026",
     "f59a598093d7da52bc0823b3542102b32ea6cbba", "MIT", ["src"]),
    ("equipo", "Equipo 4533", "4533-phoenix/frc-2026-robot",
     "0562b3e925a8fecc90e870e74b5171d786176531", "BSD-3-Clause", ["src"]),
    ("equipo", "Equipo 4593", "RapidAcceleration-4593/2026RapidAcceleration",
     "e8917336ffd1704ce09c12731e3569c83481ce7b", "BSD-3-Clause", ["src"]),
    ("equipo", "Equipo 6622", "stan-robotix-6622/2026-StanRobotix-FRC",
     "b46b954fb0e7eedc53e1478cc3bbba30492b2c27", "MIT", []),
    ("equipo", "Equipo 6722", "LED-Robotics/Rebuilt-6722",
     "64f69bfcee1f4dc920dd7389bcae050b4355ddf5", "MIT", ["src"]),
]

EXTENSIONES = {".java": "java", ".py": "python", ".cpp": "c++", ".h": "c++"}
OMITIR = re.compile(r"(^|/)(tests?|build|generated|_templates|lib)/"
                    r"|(^|/)(Main|main|BuildConstants|LimelightHelpers|package-info)\.\w+$"
                    r"|ReplaceMe|robotbase|/pyfrc_test")
OTRA_LICENCIA = re.compile(r"GNU|General Public|GPL|All rights reserved", re.I)
MINIMO_LINEAS = 15
MAX_LINEAS = 90   # un archivo más largo se muestra en parte
PIDE_GITHUB = re.compile(r"\b(github|equipos?|fabricantes?|oficial(es)?|proyectos?|"
                         r"robots? reales?|c[oó]digo completo|programa completo|"
                         r"ejemplos? completos?)\b", re.I)
PIDE_TIPO = {"equipo": r"\bequipos?\b|robots? reales?", "fabricante": r"\bfabricantes?\b",
             "oficial": r"\boficial(es)?\b"}
RELLENO_GITHUB = re.compile(r"\b(equipo \d+|github|c[oó]mo|programan?|los|su|sus|para|en|de|otros?|por|frc|completos?|proyectos?|equipos?|"
                            r"fabricantes?|oficial(es)?|robots? reales?|programas?|busca\w*)\b", re.I)


def solo_tema(pregunta):
    sin_signos = re.sub(r"[¿?¡!]", " ", pregunta)
    return " ".join(RELLENO_GITHUB.sub(" ", RELLENO.sub(" ", sin_signos)).split())


def tema_de(pregunta):
    """La pregunta sin las palabras que solo dicen dónde o cómo buscar."""
    return solo_tema(pregunta) or pregunta


def enlace_github(pregunta, lenguaje):
    """Búsqueda en todo GitHub, para abrirla en el navegador (pide iniciar sesión)."""
    terminos = []
    for palabra in tema_de(pregunta).split():
        ingles = ampliar(palabra).split()[1:2]
        terminos += ingles or ([palabra] if palabra.isascii() else [])
    return ("https://github.com/search?type=code&q="
            + quote(" ".join(["edu.wpi.first" if lenguaje == "java" else "frc",
                              *dict.fromkeys(terminos), f"language:{lenguaje}"])))


def git(carpeta, *orden):
    programa = shutil.which("git")
    if not programa:
        raise SystemExit("Hace falta git. En Ubuntu: sudo apt install git")
    # Entorno mínimo: sin la configuración personal de git ni credenciales.
    subprocess.run([programa, "-C", str(carpeta), *orden], check=True,
                   env={"PATH": "/usr/bin:/bin", "GIT_LFS_SKIP_SMUDGE": "1",
                        "GIT_TERMINAL_PROMPT": "0", "HOME": str(carpeta)})


def descargar():
    """Baja solo las carpetas necesarias, en el commit fijado. No ejecuta nada de ellas."""
    for _, _, repo, commit, _, carpetas in PROYECTOS:
        destino = DATOS / repo.replace("/", "__")
        listo = destino / ".git" / "descargado"
        if listo.exists() and listo.read_text() == commit:
            continue
        print(f"Descargando {repo}...", flush=True)
        destino.mkdir(parents=True, exist_ok=True)
        git(destino, "init", "-q")
        if carpetas:
            git(destino, "sparse-checkout", "set", *carpetas)
        git(destino, "fetch", "-q", "--depth", "1", "--filter=blob:limit=300k",
            f"https://github.com/{repo}", commit)
        # Los archivos que el filtro dejó fuera se piden al sacarlos.
        git(destino, "config", "remote.origin.url", f"https://github.com/{repo}")
        git(destino, "config", "remote.origin.promisor", "true")
        git(destino, "-c", "advice.detachedHead=false", "checkout", "-q", "--force", commit)
        listo.write_text(commit)


def descripciones(carpeta):
    """WPILib describe cada ejemplo en un JSON: {carpeta del ejemplo: descripción}."""
    resultado = {}
    for lista in carpeta.rglob("*.json"):
        if lista.name in ("examples.json", "templates.json", "snippets.json"):
            for e in json.loads(lista.read_text(encoding="utf-8")):
                resultado[str(lista.parent.relative_to(carpeta) / e["foldername"])] = (
                    f"{e['name']}. {e['description']} {', '.join(e.get('tags', []))}")
    return resultado


def quitar_cabecera(codigo):
    """Quita la nota de licencia inicial, que se muestra aparte. Devuelve (nota, código)."""
    m = re.match(r"\s*((?:(?://|#)[^\n]*\n)+|/\*.*?\*/)", codigo, re.S)
    if m and re.search(r"copyright|licen[sc]e", m[0], re.I):
        return m[0], codigo[m.end():].strip("\n")
    return "", codigo.strip("\n")


def leer_proyectos():
    for tipo, autor, repo, commit, licencia, _ in PROYECTOS:
        carpeta, cuenta = DATOS / repo.replace("/", "__"), 0
        temas = descripciones(carpeta)
        for archivo in sorted(carpeta.rglob("*")):
            lenguaje = EXTENSIONES.get(archivo.suffix)
            ruta = archivo.relative_to(carpeta).as_posix()
            if (not lenguaje or archivo.is_symlink() or not archivo.is_file()
                    or ruta.startswith(".git/")
                    # Los equipos copian LimelightHelpers: basta con el original.
                    or OMITIR.search(ruta) and autor != "Limelight"):
                continue
            nota, codigo = quitar_cabecera(
                archivo.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n"))
            if OTRA_LICENCIA.search(nota) or codigo.count("\n") + 1 < MINIMO_LINEAS:
                continue
            if repo == "robotpy/examples" and "WPILib BSD license" not in nota:
                continue  # el repositorio no tiene licencia general; estos archivos sí
            tema = next((t for c, t in temas.items() if ruta.startswith(c + "/")), "")
            cuenta += 1
            yield {"tipo": tipo, "fuente": autor, "repo": repo, "licencia": licencia,
                   "ruta": ruta, "tema": tema, "lenguaje": lenguaje, "texto": codigo,
                   "url": f"https://github.com/{repo}/blob/{commit}/{quote(ruta)}"}
        print(f"  {repo}: {cuenta} archivos", flush=True)


def resumen(e):
    """Texto que representa al archivo en la búsqueda por significado."""
    partes = e["ruta"].split("/")
    comentarios = re.findall(r"/\*\*(.*?)\*/|\"\"\"(.*?)\"\"\"|//+ ?([^\n]+)|^ *# ?([^\n]+)",
                             e["texto"], re.S | re.M)
    notas = " ".join(re.sub(r"[\s*]+", " ", "".join(c)) for c in comentarios)[:700]
    funciones = re.findall(r"(?:public|private|def|void|double|bool|boolean|Command)\s+"
                           r"(?:\w+\s+)*(\w+)\(", e["texto"])
    nombres = " ".join(dict.fromkeys(funciones))[:400]
    return f"{e['tema']}\n{' '.join(partes[-3:])}\n{notas}\n{nombres}"


def fragmento_util(e, buscadas, maximo=MAX_LINEAS):
    """(primera línea, líneas) de la parte del archivo que más trata el tema."""
    lineas = e["texto"].split("\n")
    if len(lineas) <= maximo:
        return 0, lineas
    valor = np.array([len(buscadas & set(palabras(x))) if not x.startswith(("import", "#include"))
                      else 0 for x in lineas], dtype=float)
    suma = np.convolve(valor, np.ones(maximo // 2), "valid")
    inicio = int(suma.argmax())
    # Empieza después de una línea en blanco, para no cortar un método.
    while inicio > 0 and lineas[inicio - 1].strip():
        inicio -= 1
    fin = min(inicio + maximo // 2 + 10, len(lineas))
    while fin < min(inicio + maximo, len(lineas)) and lineas[fin].strip():
        fin += 1
    return inicio, lineas[inicio:fin]


class BuscadorEjemplos:
    def __init__(self, codificar):
        self.codificar = codificar
        self.ejemplos = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
        self.autores = list(dict.fromkeys(e["fuente"] for e in self.ejemplos))
        self.vectores = np.load(VECTORES_EJEMPLOS)
        # El nombre del archivo y la descripción dicen más que el resto del código.
        self.bm25_titulo = BM25([f"{e['tema']} {' '.join(e['ruta'].split('/')[-3:])}"
                                 for e in self.ejemplos])
        self.bm25_codigo = BM25([e["texto"] for e in self.ejemplos])
        # Los archivos muy cortos, los simuladores y las interfaces explican poco.
        self.interes = np.array([(0.8 if e["texto"].count("\n") < 30 else 1)
                                 * (0.6 if re.search(r"Sim\.\w+$|simul|/sim/", e["ruta"]) else 1)
                                 * (0.6 if re.search(r"^public interface ", e["texto"], re.M) else 1)
                                 for e in self.ejemplos])

    def buscar(self, pregunta, lenguaje, cantidad=3):
        """Archivos sobre el tema. Sin un tipo pedido, trae uno de cada tipo."""
        tema = tema_de(pregunta)
        consulta = ampliar(tema)
        pedidos = [t for t, patron in PIDE_TIPO.items() if re.search(patron, pregunta, re.I)]
        numero = re.search(r"\bequipo\s+(\d+)", pregunta, re.I)

        parecido = self.vectores @ self.codificar([tema], "query")[0]
        titulo, codigo = self.bm25_titulo(consulta), self.bm25_codigo(consulta)
        puntos = np.zeros(len(self.ejemplos))
        for nota, peso in ((parecido, 1), (titulo, 1), (codigo, 0.7)):
            puesto = np.argsort(np.argsort(-nota))
            puntos += np.where(nota > 0, peso / (20 + puesto), 0)

        if "simul" not in consulta.lower():
            puntos *= self.interes
        elegidos, vistos = [], set()
        for i in np.argsort(-puntos):
            e = self.ejemplos[i]
            # Al menos una palabra del tema debe estar en el archivo.
            if e["lenguaje"] != lenguaje or (titulo[i] == 0 and codigo[i] == 0):
                continue
            if numero:
                if e["fuente"] != f"Equipo {numero[1]}":
                    continue
            elif pedidos and e["tipo"] not in pedidos:
                continue
            # Variedad: de cada tipo (o de cada autor, si se pidió un tipo), uno.
            clave = e["ruta"] if numero else e["repo"] if pedidos else e["tipo"]
            if clave in vistos:
                continue
            vistos.add(clave)
            buscadas = {p for p in palabras(consulta) if len(p) > 2}
            primera, lineas = fragmento_util(e, buscadas)
            elegidos.append({
                **e, "primera": primera, "total": e["texto"].count("\n") + 1,
                "codigo": [[lenguaje, "\n".join(lineas)]]})
            if len(elegidos) == cantidad:
                break
        return elegidos


def para_explicar(e):
    """Convierte un ejemplo al formato de fragmento que usa el explicador."""
    return {"fuente": f"{e['fuente']} (GitHub)", "ruta": e["ruta"].split("/")[-1],
            "texto": f"{e['tema']} Código de {e['fuente']}.".strip(), "codigo": e["codigo"],
            "url": e["url"], "proyecto": True}


if __name__ == "__main__":
    descargar()
    ejemplos = list(leer_proyectos())
    print(f"{len(ejemplos)} archivos. Calculando vectores...", flush=True)
    vectores = Codificador()([resumen(e) for e in ejemplos], "passage")
    SALIDA.mkdir(exist_ok=True)
    np.save(VECTORES_EJEMPLOS, vectores)
    EJEMPLOS.write_text(json.dumps(ejemplos, ensure_ascii=False), encoding="utf-8")
    print("Listo. Para usarlo: python asistente_frc/asistente.py")
