"""Página web para conversar con el asistente de FRC desde el navegador.

Uso:  python asistente_frc/web.py [puerto]      (8001 si no se indica)

Escucha en todas las interfaces, así que otras computadoras de la red privada
pueden usarla. Cada navegador tiene su propia conversación; los modelos se
cargan una sola vez y se comparten. Como todo corre en la CPU, se atiende una
pregunta a la vez y las demás esperan su turno.

/mentores es el panel de los mentores: revisan las opiniones y escriben
respuestas verificadas. Pide la clave de equipo/clave_mentores.txt, que se crea
al primer arranque y se muestra en la terminal.
"""

import contextlib
import copy
import hmac
import json
import re
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import opiniones
from asistente import Asistente
from verificadas import CARPETA

DIRECCION = "0.0.0.0"  # todas las interfaces; "127.0.0.1" = solo esta computadora
PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
MAX_CARACTERES = 500
MAX_SESIONES = 50
DURACION_SESION = 2 * 3600  # segundos sin uso antes de olvidar una conversación
ID_SESION = re.compile(r"[0-9a-f]{32}")
CLAVE = CARPETA / "clave_mentores.txt"


def clave_mentores():
    """La clave del panel de mentores. La primera vez se crea al azar."""
    if not CLAVE.exists():
        CARPETA.mkdir(exist_ok=True)
        CLAVE.write_text(secrets.token_urlsafe(9) + "\n", encoding="utf-8")
        CLAVE.chmod(0o600)  # solo la puede leer el dueño de la computadora
    return CLAVE.read_text(encoding="utf-8").strip()


def limpio(valor, maximo):
    return " ".join(str(valor).split())[:maximo]


def ip_local():
    """IP de esta computadora en la red privada (no envía ningún dato)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 80))  # en UDP solo elige la interfaz de salida
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Sesiones:
    """Una conversación por navegador. Comparten los modelos de `base`."""

    def __init__(self, base):
        self.base, self.lista, self.cerrojo = base, {}, threading.Lock()

    def obtener(self, clave):
        with self.cerrojo:
            ahora = time.time()
            for vieja in [c for c, (_, uso) in self.lista.items() if ahora - uso > DURACION_SESION]:
                del self.lista[vieja]
            if clave not in self.lista:
                if len(self.lista) >= MAX_SESIONES:
                    del self.lista[min(self.lista, key=lambda c: self.lista[c][1])]
                # Copia superficial: comparte modelos, pero no el estado de la charla.
                sesion = copy.copy(self.base)
                sesion.historial, sesion.anterior, sesion.ejemplos = [], [], []
                self.lista[clave] = [sesion, ahora]
            self.lista[clave][1] = ahora
            return self.lista[clave][0]


class Flujo:
    """Recibe lo que el asistente imprime y lo envía al navegador al instante."""

    def __init__(self, salida):
        self.salida = salida

    def write(self, texto):
        self.salida.write(texto.encode("utf-8"))
        self.salida.flush()
        return len(texto)

    def flush(self):
        pass


class Servidor(BaseHTTPRequestHandler):
    sesiones = None
    verificadas = None
    clave = ""
    turno = threading.Lock()  # una respuesta a la vez: la CPU no da para más

    def log_message(self, formato, *args):
        pass  # sin registro de cada petición en la terminal

    def responder_simple(self, codigo, tipo, cuerpo):
        datos = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def responder_json(self, codigo, datos):
        self.responder_simple(codigo, "application/json; charset=utf-8", json.dumps(datos, ensure_ascii=False))

    def leer_json(self, maximo):
        largo = int(self.headers.get("Content-Length", 0))
        if not 0 < largo <= maximo:
            raise ValueError
        datos = json.loads(self.rfile.read(largo))
        if not isinstance(datos, dict):
            raise ValueError
        return datos

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.responder_simple(200, "text/html; charset=utf-8", PAGINA)
        elif self.path == "/mentores":
            self.responder_simple(200, "text/html; charset=utf-8", PAGINA_MENTORES)
        else:
            self.responder_simple(404, "text/plain; charset=utf-8", "No existe")

    def guardar_opinion(self):
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if not 0 < largo <= 5 * opiniones.MAX_RESPUESTA:
                raise ValueError
            datos = json.loads(self.rfile.read(largo))
            esperada = str(datos.get("esperada", "")).strip()
            fuente = limpio(datos.get("fuente", ""), 500)
            valor = str(datos.get("valor", "no_util"))
            motivo = str(datos.get("motivo", ""))
            pregunta, respuesta = str(datos.get("pregunta", "")), str(datos.get("respuesta", ""))
            comentario = str(datos.get("comentario", "")).strip()
            if (valor not in opiniones.VALORES or (motivo and motivo not in opiniones.MOTIVOS)
                    or (valor == "sugerencia" and not comentario)
                    or (valor != "sugerencia" and not pregunta)):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.responder_simple(400, "text/plain; charset=utf-8", "Petición no válida")
        guardada = opiniones.guardar(pregunta, respuesta, comentario, valor, motivo, esperada, fuente)
        self.responder_simple(200 if guardada else 507, "text/plain; charset=utf-8",
                              "Guardada" if guardada else "Sin espacio")

    def mentores(self):
        """Acciones del panel de mentores. Todas piden la clave."""
        if not hmac.compare_digest(self.headers.get("X-Clave", "").encode(), self.clave.encode()):
            time.sleep(1)  # frena a quien intente adivinarla
            return self.responder_json(403, {"error": "Clave incorrecta"})
        try:
            datos = self.leer_json(100_000)
            accion = datos.get("accion")
            if accion == "listar":
                todas = opiniones.leer()
                return self.responder_json(200, {
                    "opiniones": [o for o in todas if o["valor"] != "util"],
                    "utiles": sum(o["valor"] == "util" for o in todas),
                    "verificadas": self.verificadas.lista})
            if accion == "estado":
                identificador, estado = str(datos["id"]), str(datos["estado"])
                if estado not in opiniones.ESTADOS_VALIDOS or not re.fullmatch(r"[0-9a-z]{1,40}", identificador):
                    raise ValueError
                opiniones.marcar(identificador, estado)
                return self.responder_json(200, {"ok": True})
            if accion == "agregar":
                preguntas = [p for p in (limpio(p, 300) for p in datos["preguntas"][:10]) if p]
                respuesta = str(datos["respuesta"]).strip()[:4000]
                fuente, autor = limpio(datos["fuente"], 500), limpio(datos["autor"], 80)
                opinion = str(datos.get("opinion", ""))
                if not (preguntas and respuesta and fuente and autor) or not re.fullmatch(r"[0-9a-z]{0,40}", opinion):
                    raise ValueError
                entrada = self.verificadas.agregar(preguntas, respuesta, fuente, autor, opinion)
                if opinion:
                    opiniones.marcar(opinion, "resuelta")
                return self.responder_json(200, entrada)
            if accion == "eliminar":
                borrada = self.verificadas.eliminar(str(datos["id"]))
                return self.responder_json(200 if borrada else 404, {"ok": borrada})
            if accion == "probar":
                hallada = self.verificadas.buscar(limpio(datos["pregunta"], 500))
                return self.responder_json(200, {"hallada": hallada and {
                    "id": hallada[0]["id"], "pregunta": hallada[1],
                    "parecido": round(hallada[2], 3), "segura": hallada[3]}})
            raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.responder_simple(400, "text/plain; charset=utf-8", "Petición no válida")

    def do_POST(self):
        if self.path == "/opinion":
            return self.guardar_opinion()
        if self.path == "/mentores":
            return self.mentores()
        if self.path != "/preguntar":
            return self.responder_simple(404, "text/plain; charset=utf-8", "No existe")
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if not 0 < largo <= 4 * MAX_CARACTERES:
                raise ValueError
            datos = json.loads(self.rfile.read(largo))
            texto = " ".join(str(datos["texto"]).split())[:MAX_CARACTERES]
            if not ID_SESION.fullmatch(str(datos["sesion"])) or not texto:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.responder_simple(400, "text/plain; charset=utf-8", "Petición no válida")

        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        flujo = Flujo(self.wfile)
        try:
            if not self.turno.acquire(blocking=False):
                flujo.write("(Otra persona está preguntando. Esperando turno...)\n\n")
                self.turno.acquire()
            try:
                asistente = self.sesiones.obtener(datos["sesion"])
                with contextlib.redirect_stdout(flujo):
                    if texto.startswith("/"):
                        asistente.orden(texto)
                    else:
                        asistente.responder(texto)
            finally:
                self.turno.release()
        except (BrokenPipeError, ConnectionResetError):
            pass  # el navegador cerró la página: se deja de generar


PAGINA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Asistente FRC</title>
<style>
  :root {
    --fondo: #f5f6f8; --panel: #ffffff; --panel-2: #f0f2f5; --texto: #161a20; --suave: #5d6876;
    --borde: #e1e5ea; --acento: #2563eb; --acento-2: #7c3aed; --sobre-acento: #ffffff;
    --codigo: #0f172a; --codigo-texto: #e2e8f0; --aviso-fondo: #fff7e6; --aviso: #8a5300;
    --exito: #15803d; --sombra: 0 1px 2px rgba(16, 24, 40, .06), 0 4px 16px rgba(16, 24, 40, .06);
    --radio: 14px;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fondo: #0d1117; --panel: #161b22; --panel-2: #1f2630; --texto: #e6edf3; --suave: #9aa6b2;
      --borde: #2a323d; --acento: #5b8cff; --acento-2: #a78bfa; --codigo: #0a0d12;
      --codigo-texto: #e2e8f0; --aviso-fondo: #2b2110; --aviso: #f0c060; --exito: #4ade80;
      --sombra: 0 1px 2px rgba(0, 0, 0, .3), 0 4px 16px rgba(0, 0, 0, .25);
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; height: 100dvh; display: flex; flex-direction: column;
    background: var(--fondo); color: var(--texto);
    font: 15.5px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  }
  svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 2;
        stroke-linecap: round; stroke-linejoin: round; flex-shrink: 0; }
  button, select, input, textarea { font: inherit; color: inherit; }
  button { cursor: pointer; }
  button:disabled { opacity: .45; cursor: default; }
  :focus-visible { outline: 2px solid var(--acento); outline-offset: 2px; }

  /* Cabecera */
  header {
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap; padding: 10px 20px;
    background: color-mix(in srgb, var(--panel) 85%, transparent); backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--borde); position: relative; z-index: 2;
  }
  .marca { display: flex; align-items: center; gap: 10px; margin-right: auto; }
  .logo {
    width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center;
    background: linear-gradient(135deg, var(--acento), var(--acento-2)); color: #fff;
    font-weight: 800; font-size: 13px; letter-spacing: .5px;
  }
  .marca h1 { font-size: 16px; margin: 0; line-height: 1.2; }
  .marca small { color: var(--suave); font-size: 12.5px; }
  .preliminar { font-size: 11px; font-weight: 600; vertical-align: 2px; margin-left: 6px; padding: 2px 8px;
    border-radius: 999px; background: var(--aviso-fondo); color: var(--aviso); }
  .verificada { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600;
    color: var(--exito); background: color-mix(in srgb, var(--exito) 12%, transparent);
    padding: 3px 10px; border-radius: 999px; margin-bottom: 10px !important; }
  .nota a { color: inherit; }
  .ajustes { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .segmentado {
    display: inline-flex; background: var(--panel-2); border: 1px solid var(--borde);
    border-radius: 999px; padding: 3px;
  }
  .segmentado button {
    border: 0; background: none; padding: 4px 12px; border-radius: 999px; font-size: 13px; color: var(--suave);
  }
  .segmentado button[aria-pressed="true"] { background: var(--panel); color: var(--texto); box-shadow: var(--sombra); font-weight: 600; }
  .interruptor { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; color: var(--suave); cursor: pointer; }
  .interruptor input { appearance: none; width: 34px; height: 20px; border-radius: 999px; margin: 0;
    background: var(--borde); position: relative; cursor: pointer; transition: background .2s; }
  .interruptor input::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px;
    border-radius: 50%; background: #fff; transition: transform .2s; box-shadow: 0 1px 2px rgba(0,0,0,.3); }
  .interruptor input:checked { background: var(--acento); }
  .interruptor input:checked::after { transform: translateX(14px); }
  .boton {
    display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; font-size: 13.5px;
    background: var(--panel); border: 1px solid var(--borde); border-radius: 10px; transition: border-color .15s, background .15s;
  }
  .boton:hover:not(:disabled) { border-color: var(--acento); }
  .boton.primario { background: var(--acento); border-color: var(--acento); color: var(--sobre-acento); }

  /* Conversación */
  main { flex: 1; overflow-y: auto; padding: 24px 16px 8px; scroll-behavior: smooth; }
  .chat { max-width: 840px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }
  .fila { display: flex; gap: 12px; animation: aparecer .25s ease-out; }
  @keyframes aparecer { from { opacity: 0; transform: translateY(6px); } }
  .fila.tu { justify-content: flex-end; }
  .tu .mensaje {
    max-width: 78%; padding: 10px 16px; border-radius: 18px 18px 4px 18px; white-space: pre-wrap;
    background: linear-gradient(135deg, var(--acento), color-mix(in srgb, var(--acento) 70%, var(--acento-2)));
    color: var(--sobre-acento); overflow-wrap: anywhere; box-shadow: var(--sombra);
  }
  .avatar {
    width: 32px; height: 32px; border-radius: 10px; flex-shrink: 0; display: grid; place-items: center;
    background: linear-gradient(135deg, var(--acento), var(--acento-2)); color: #fff; font-weight: 700; font-size: 14px;
  }
  .neurona .mensaje {
    flex: 1; min-width: 0; padding: 14px 18px; background: var(--panel); border: 1px solid var(--borde);
    border-radius: 4px var(--radio) var(--radio) var(--radio); box-shadow: var(--sombra); overflow-wrap: anywhere;
  }
  .mensaje p { margin: 0 0 8px; white-space: pre-wrap; }
  .mensaje > :last-child { margin-bottom: 0; }
  .mensaje a { color: var(--acento); text-underline-offset: 2px; }
  .seccion { font-size: 12px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
    color: var(--suave); margin: 16px 0 8px !important; }
  .aviso { background: var(--aviso-fondo); color: var(--aviso); padding: 8px 12px; border-radius: 10px; font-size: 14px; }
  .tenue { color: var(--suave); font-size: 13.5px; }
  .chip { display: inline-block; background: var(--panel-2); color: var(--suave); font-size: 13px;
    padding: 3px 10px; border-radius: 999px; margin-bottom: 10px !important; }
  .escribiendo::after { content: ""; display: inline-block; width: 8px; height: 1em; margin-left: 2px;
    vertical-align: -2px; background: var(--acento); border-radius: 2px; animation: parpadeo 1s steps(1) infinite; }
  @keyframes parpadeo { 50% { opacity: 0; } }
  .pensando { display: inline-flex; gap: 4px; padding: 4px 0; }
  .pensando i { width: 7px; height: 7px; border-radius: 50%; background: var(--suave); animation: rebote 1.2s infinite; }
  .pensando i:nth-child(2) { animation-delay: .15s; } .pensando i:nth-child(3) { animation-delay: .3s; }
  @keyframes rebote { 0%, 60%, 100% { opacity: .3; transform: none; } 30% { opacity: 1; transform: translateY(-4px); } }

  /* Código */
  .codigo { margin: 6px 0 12px; border-radius: 12px; overflow: hidden; background: var(--codigo); border: 1px solid var(--borde); }
  .codigo .barra { display: flex; justify-content: space-between; align-items: center; padding: 6px 8px 6px 14px;
    font-size: 12px; color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,.08); }
  .codigo .barra button { display: inline-flex; align-items: center; gap: 5px; background: none; border: 0;
    color: #cbd5e1; font-size: 12px; padding: 3px 8px; border-radius: 6px; }
  .codigo .barra button:hover { background: rgba(255,255,255,.08); }
  .codigo .barra svg { width: 14px; height: 14px; }
  pre { margin: 0; padding: 12px 14px; overflow-x: auto; color: var(--codigo-texto);
    font: 13px/1.5 ui-monospace, "Cascadia Code", "JetBrains Mono", Menlo, Consolas, monospace; }

  /* Fuentes y ejemplos */
  .lista { display: grid; gap: 6px; margin-bottom: 10px; }
  .tarjeta {
    display: flex; align-items: center; gap: 10px; padding: 8px 12px; border: 1px solid var(--borde);
    border-radius: 10px; background: var(--panel-2); color: inherit !important; text-decoration: none;
    text-align: left; width: 100%; font-size: 14px; transition: border-color .15s, transform .15s;
  }
  a.tarjeta:hover, button.tarjeta:hover:not(:disabled) { border-color: var(--acento); transform: translateY(-1px); }
  .tarjeta .num { min-width: 24px; height: 24px; border-radius: 7px; display: grid; place-items: center;
    background: var(--panel); border: 1px solid var(--borde); font-size: 12px; font-weight: 700; color: var(--acento); }
  .tarjeta .cuerpo { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .tarjeta .origen { font-size: 12px; color: var(--suave); }
  .tarjeta .ruta { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tarjeta .dominio { font-size: 12px; color: var(--suave); white-space: nowrap; }
  .dato-titulo { font-size: 13px; font-weight: 600; margin: 8px 0 4px !important; }
  .dato { display: flex; flex-wrap: wrap; gap: 4px 6px; margin-bottom: 4px; font-size: 13.5px; }
  .dato span { background: var(--panel-2); border: 1px solid var(--borde); border-radius: 7px; padding: 2px 8px; }
  .dato span:first-child { font-weight: 600; }
  .acciones { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }

  /* Opiniones */
  .opinion { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 14px;
    padding-top: 12px; border-top: 1px dashed var(--borde); font-size: 13.5px; color: var(--suave); }
  .icono { display: inline-grid; place-items: center; width: 32px; height: 32px; border-radius: 9px;
    border: 1px solid transparent; background: none; color: var(--suave); }
  .icono:hover:not(:disabled) { background: var(--panel-2); border-color: var(--borde); color: var(--texto); }
  .panel-opinion { width: 100%; display: grid; gap: 10px; margin-top: 6px; padding: 12px;
    background: var(--panel-2); border-radius: 12px; }
  .motivos { display: flex; flex-wrap: wrap; gap: 6px; }
  .motivos button { border: 1px solid var(--borde); background: var(--panel); border-radius: 999px;
    padding: 4px 12px; font-size: 13px; color: var(--texto); }
  .motivos button[aria-pressed="true"] { background: var(--acento); border-color: var(--acento); color: var(--sobre-acento); }
  textarea.campo { resize: vertical; }
  .campo { width: 100%; padding: 8px 12px; border: 1px solid var(--borde); border-radius: 10px; background: var(--panel); }
  .gracias { color: var(--exito); font-weight: 600; }

  /* Bienvenida */
  .bienvenida { text-align: center; margin: 4vh auto 0; max-width: 640px; }
  .bienvenida .logo { width: 56px; height: 56px; border-radius: 16px; font-size: 18px; margin: 0 auto 14px; }
  .bienvenida h2 { margin: 0 0 6px; font-size: 26px; letter-spacing: -.02em; }
  .bienvenida p { color: var(--suave); margin: 0 0 22px; }
  .ejemplos { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; text-align: left; }
  .ejemplos button { padding: 12px 14px; border: 1px solid var(--borde); border-radius: var(--radio);
    background: var(--panel); box-shadow: var(--sombra); text-align: left; transition: border-color .15s, transform .15s; }
  .ejemplos button:hover { border-color: var(--acento); transform: translateY(-2px); }
  .ejemplos small { display: block; font-size: 11.5px; font-weight: 700; letter-spacing: .05em;
    text-transform: uppercase; color: var(--acento); margin-bottom: 2px; }

  /* Entrada */
  footer { padding: 8px 16px 14px; }
  #formulario {
    max-width: 840px; margin: 0 auto; display: flex; align-items: flex-end; gap: 8px; padding: 6px 6px 6px 16px;
    background: var(--panel); border: 1px solid var(--borde); border-radius: 22px; box-shadow: var(--sombra);
    transition: border-color .15s;
  }
  #formulario:focus-within { border-color: var(--acento); }
  #entrada { flex: 1; resize: none; border: 0; background: none; padding: 8px 0; max-height: 180px; outline: none; }
  #enviar { width: 38px; height: 38px; border-radius: 50%; border: 0; display: grid; place-items: center;
    background: var(--acento); color: var(--sobre-acento); }
  .nota { max-width: 840px; margin: 8px auto 0; font-size: 12px; color: var(--suave); text-align: center; }

  dialog { border: 1px solid var(--borde); border-radius: 18px; padding: 22px; width: min(480px, 92vw);
    background: var(--panel); color: var(--texto); box-shadow: 0 20px 60px rgba(0,0,0,.3); }
  dialog::backdrop { background: rgba(10, 14, 20, .45); backdrop-filter: blur(2px); }
  dialog h3 { margin: 0 0 6px; } dialog p { margin: 0 0 12px; color: var(--suave); font-size: 14px; }
  dialog textarea { min-height: 110px; resize: vertical; }
  dialog .acciones { justify-content: flex-end; }
  .aviso-flotante { position: fixed; left: 50%; bottom: 96px; transform: translateX(-50%); z-index: 5;
    background: var(--texto); color: var(--fondo); padding: 8px 16px; border-radius: 10px; font-size: 14px;
    animation: aparecer .2s ease-out; }

  @media (max-width: 640px) {
    header { padding: 10px 12px; } .marca small { display: none; }
    .avatar { display: none; } .tu .mensaje { max-width: 90%; }
    main { padding: 16px 10px 8px; } .bienvenida h2 { font-size: 22px; }
  }
  @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
</head>
<body>
<header>
  <div class="marca">
    <div class="logo" aria-hidden="true">FRC</div>
    <div><h1>Asistente FRC <span class="preliminar">Versión preliminar</span></h1><small>La documentación oficial, explicada en español</small></div>
  </div>
  <div class="ajustes">
    <div class="segmentado" role="group" aria-label="Lenguaje del código" id="lenguajes">
      <button type="button" data-lenguaje="java" aria-pressed="true">Java</button>
      <button type="button" data-lenguaje="python" aria-pressed="false">Python</button>
      <button type="button" data-lenguaje="c++" aria-pressed="false">C++</button>
    </div>
    <label class="interruptor"><input type="checkbox" id="explicar" checked> Explicar</label>
    <button class="boton" id="sugerir" type="button" title="Enviar una sugerencia">
      <svg viewBox="0 0 24 24"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>Sugerencias</button>
    <button class="boton" id="nueva" type="button">
      <svg viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>Nueva</button>
  </div>
</header>
<main id="desplazable">
  <div class="chat" id="chat">
    <div class="bienvenida" id="bienvenida">
      <div class="logo" aria-hidden="true">FRC</div>
      <h2>¿En qué te ayudo hoy?</h2>
      <p>Pregunta sobre programación, electrónica o mecánica. Cada respuesta enlaza a su fuente.</p>
      <div class="ejemplos">
        <button type="button" data-pregunta="Explícame el PID con código"><small>Programación</small>Explícame el PID con código</button>
        <button type="button" data-pregunta="¿Qué es un brownout?"><small>Electrónica</small>¿Qué es un brownout?</button>
        <button type="button" data-pregunta="¿Cómo configuro AutoBuilder?"><small>PathPlanner</small>¿Cómo configuro AutoBuilder?</button>
        <button type="button" data-pregunta="¿Qué es Motion Magic?"><small>Phoenix 6</small>¿Qué es Motion Magic?</button>
      </div>
    </div>
  </div>
</main>
<footer>
  <form id="formulario">
    <textarea id="entrada" rows="1" maxlength="500" placeholder="Escribe tu pregunta…" aria-label="Pregunta"></textarea>
    <button id="enviar" type="submit" aria-label="Enviar">
      <svg viewBox="0 0 24 24"><line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/></svg></button>
  </form>
  <div class="nota">Versión preliminar: las explicaciones las redacta un modelo pequeño y pueden tener errores. Comprueba siempre la fuente enlazada. · <a href="/mentores">Mentores</a></div>
</footer>
<dialog id="dialogo">
  <form method="dialog" id="form-sugerencia">
    <h3>Sugerencias</h3>
    <p>¿Qué le falta al asistente o qué mejorarías? Se guarda en la computadora del equipo, sin tu nombre.</p>
    <textarea class="campo" id="sugerencia" maxlength="500" required aria-label="Sugerencia"></textarea>
    <div class="acciones">
      <button class="boton" type="button" id="cancelar">Cancelar</button>
      <button class="boton primario" type="submit">Enviar</button>
    </div>
  </form>
</dialog>
<script>
// Iconos de Feather (licencia MIT).
const ICONO = {
  arriba: '<svg viewBox="0 0 24 24"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>',
  abajo: '<svg viewBox="0 0 24 24"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>',
  copiar: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
};
const MOTIVOS = ["Datos incorrectos", "No respondió lo que pregunté", "Fuentes equivocadas",
                 "Incompleta o cortada", "El código no sirve", "Otro"];

const chat = document.getElementById("chat");
const desplazable = document.getElementById("desplazable");
const entrada = document.getElementById("entrada");
const enviar = document.getElementById("enviar");
const explicar = document.getElementById("explicar");
let lenguaje = "java", ocupado = false;

function nuevaSesion() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const id = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
  sessionStorage.setItem("sesion", id);
  return id;
}
let sesion = sessionStorage.getItem("sesion") || nuevaSesion();

// Crea un elemento con clase y texto. El texto recibido nunca se inserta como HTML.
function el(etiqueta, clase, texto) {
  const e = document.createElement(etiqueta);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function alFinal() {
  return desplazable.scrollHeight - desplazable.scrollTop - desplazable.clientHeight < 80;
}

function avisar(texto) {
  const a = el("div", "aviso-flotante", texto);
  a.setAttribute("role", "status");
  document.body.appendChild(a);
  setTimeout(() => a.remove(), 2200);
}

function conEnlaces(elemento, texto) {
  texto.split(/(https?:\/\/[^\s<>"]+)/g).forEach((parte, i) => {
    if (i % 2) {
      const a = el("a", "", parte);
      a.href = parte; a.target = "_blank"; a.rel = "noopener noreferrer";
      elemento.appendChild(a);
    } else if (parte) {
      elemento.appendChild(document.createTextNode(parte));
    }
  });
}

// En una página sin HTTPS no existe navigator.clipboard: se copia a la antigua.
async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); return true; } catch (e) { /* sigue */ }
  const area = el("textarea");
  area.value = texto; area.style.position = "fixed"; area.style.opacity = "0";
  document.body.appendChild(area); area.select();
  let bien = false;
  try { bien = document.execCommand("copy"); } catch (e) { /* sin permiso */ }
  area.remove();
  return bien;
}

function bloqueCodigo(caja) {
  const bloque = el("div", "codigo");
  const barra = el("div", "barra", "");
  barra.appendChild(el("span", "", "Código"));
  const b = el("button");
  b.type = "button"; b.innerHTML = ICONO.copiar; b.append("Copiar");
  const pre = el("pre");
  b.addEventListener("click", async () => avisar(await copiar(pre.textContent) ? "Código copiado" : "No se pudo copiar"));
  barra.appendChild(b);
  bloque.append(barra, pre);
  caja.appendChild(bloque);
  return pre;
}

function tarjetaFuente(lista, numero, texto) {
  const a = el("a", "tarjeta");
  a.target = "_blank"; a.rel = "noopener noreferrer";
  const corte = texto.indexOf(": ");
  const cuerpo = el("span", "cuerpo");
  cuerpo.append(el("span", "origen", corte > 0 ? texto.slice(0, corte) : ""),
                el("span", "ruta", corte > 0 ? texto.slice(corte + 2) : texto));
  a.append(el("span", "num", numero), cuerpo, el("span", "dominio", ""));
  a.title = texto;
  lista.appendChild(a);
  return a;
}

function tarjetaEjemplo(numero, texto) {
  const b = el("button", "tarjeta");
  b.type = "button";
  const corte = texto.indexOf(": ");
  const cuerpo = el("span", "cuerpo");
  cuerpo.append(el("span", "origen", corte > 0 ? texto.slice(0, corte) : "GitHub"),
                el("span", "ruta", corte > 0 ? texto.slice(corte + 2) : texto));
  b.append(el("span", "num", numero), cuerpo, el("span", "dominio", "Ver y explicar"));
  b.addEventListener("click", () => preguntar(`/ver ${numero}`, `Ver ejemplo ${numero}: ${texto}`));
  return b;
}

const SECCIONES = /^(Lo que dice la documentación|Fuentes|Código en proyectos de GitHub|Código de la documentación.*|Datos copiados del original.*|También puede servirte):?/;

// Convierte la salida de texto del asistente en párrafos, código, fuentes y botones.
function dibujar(caja, texto, terminado) {
  caja.replaceChildren();
  texto = texto.replace(/^Neurona: /gm, "");
  let codigo = null, vacias = 0, seccion = null, lista = null, fuente = null, original = false;
  for (const linea of texto.split("\n")) {
    if (seccion === "fuentes") {
      const m = linea.match(/^\s+\[(\d+)\] (.+)$/);
      if (m) { fuente = tarjetaFuente(lista, m[1], m[2]); continue; }
      const u = linea.match(/^\s+(https?:\/\/\S+)$/);
      if (u && fuente) {
        fuente.href = u[1];
        try { fuente.querySelector(".dominio").textContent = new URL(u[1]).hostname.replace(/^www\./, ""); } catch (e) { /* sin dominio */ }
        continue;
      }
      seccion = null;
    } else if (seccion === "datos") {
      // Filas de tablas copiadas del original: no son código.
      const m = linea.match(/^\s+(\[\d+\] .+)$/);
      if (m && !/^ {6}/.test(linea)) { caja.appendChild(el("p", "dato-titulo", m[1])); continue; }
      if (/^ {6}\S/.test(linea)) {
        const fila = caja.appendChild(el("div", "dato"));
        linea.trim().split(" | ").forEach(celda => fila.appendChild(el("span", "", celda)));
        continue;
      }
      if (!linea.trim()) continue;
      seccion = null;
    } else if (seccion === "github") {
      const m = linea.match(/^\s+(\d+)\. (.+)$/);
      if (m) { lista.appendChild(tarjetaEjemplo(m[1], m[2])); continue; }
      seccion = null;
    }
    if (/^ {4}/.test(linea) && !/^ {4,}https?:/.test(linea)) {
      if (!codigo) codigo = bloqueCodigo(caja);
      codigo.textContent += (codigo.textContent ? "\n".repeat(vacias + 1) : "") + linea.slice(4);
      vacias = 0;
      continue;
    }
    if (!linea.trim()) { if (codigo) vacias++; continue; }
    codigo = null; vacias = 0;
    if (/^\/original\b/.test(linea)) { original = true; continue; }
    if (/^\/ver\b/.test(linea)) continue;
    const titulo = linea.match(SECCIONES);
    if (titulo) {
      caja.appendChild(el("p", "seccion", linea.replace(/:\s*$/, "")));
      if (linea.startsWith("Datos copiados")) seccion = "datos";
      if (/^(Fuentes|Código en proyectos)/.test(linea)) {
        lista = caja.appendChild(el("div", "lista"));
        seccion = linea.startsWith("Fuentes") ? "fuentes" : "github";
      }
      continue;
    }
    let clase = "";
    if (/^✔/.test(linea)) clase = "verificada";
    else if (/^⚠|^No encontré ejemplos en/.test(linea)) clase = "aviso";
    else if (/^\(Entendido como|^\(código en|^\(Otra persona/.test(linea)) clase = "chip";
    else if (/^(Buscar en|Verificada por|\s+https?:)/.test(linea)) clase = "tenue";
    const p = el("p", clase);
    conEnlaces(p, linea.replace(/^\s+/, ""));
    caja.appendChild(p);
  }
  if (!terminado) {
    if (!caja.childElementCount) {
      const puntos = el("span", "pensando");
      puntos.setAttribute("aria-label", "Pensando");
      puntos.append(el("i"), el("i"), el("i"));
      caja.appendChild(puntos);
    } else {
      caja.lastElementChild.classList.add("escribiendo");
    }
    return;
  }
  if (original) {
    const acciones = caja.appendChild(el("div", "acciones"));
    const b = el("button", "boton", "Ver texto original");
    b.type = "button";
    b.addEventListener("click", () => preguntar("/original", "Ver texto original"));
    acciones.appendChild(b);
  }
}

async function guardarOpinion(datos) {
  try {
    return (await fetch("/opinion", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos),
    })).ok;
  } catch (e) { return false; }
}

// "¿Te sirvió?" debajo de cada respuesta.
function opinion(caja, pregunta, respuesta) {
  const fila = caja.appendChild(el("div", "opinion"));
  fila.appendChild(el("span", "", "¿Te sirvió?"));
  const si = el("button", "icono"), no = el("button", "icono");
  si.type = no.type = "button";
  si.innerHTML = ICONO.arriba; no.innerHTML = ICONO.abajo;
  si.setAttribute("aria-label", "Sí, me sirvió"); si.title = "Sí, me sirvió";
  no.setAttribute("aria-label", "No me sirvió"); no.title = "No me sirvió";
  const base = { pregunta, respuesta: respuesta.slice(0, 20000) };
  const gracias = texto => fila.replaceChildren(el("span", "gracias", texto));

  si.addEventListener("click", async () => {
    si.disabled = no.disabled = true;
    if (await guardarOpinion({ ...base, valor: "util" })) gracias("¡Gracias!");
    else { si.disabled = no.disabled = false; avisar("No se guardó. Inténtalo otra vez."); }
  });
  no.addEventListener("click", () => {
    si.disabled = no.disabled = true;
    const panel = fila.appendChild(el("form", "panel-opinion"));
    panel.appendChild(el("span", "", "¿Qué falló?"));
    const motivos = panel.appendChild(el("div", "motivos"));
    let motivo = "";
    for (const m of MOTIVOS) {
      const b = motivos.appendChild(el("button", "", m));
      b.type = "button"; b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", () => {
        motivo = motivo === m ? "" : m;
        motivos.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", String(x.textContent === motivo)));
      });
    }
    const campo = panel.appendChild(el("input", "campo"));
    campo.maxLength = 500; campo.placeholder = "Detalles (opcional): qué dato está mal, qué faltó…";
    campo.setAttribute("aria-label", "Detalles");
    const esperada = panel.appendChild(el("textarea", "campo"));
    esperada.maxLength = 2000; esperada.rows = 2;
    esperada.placeholder = "¿Qué respuesta esperabas? (opcional)";
    esperada.setAttribute("aria-label", "Respuesta esperada");
    const fuente = panel.appendChild(el("input", "campo"));
    fuente.maxLength = 500; fuente.placeholder = "¿Dónde lo leíste? Enlace o página (opcional)";
    fuente.setAttribute("aria-label", "Dónde lo leíste");
    const acciones = panel.appendChild(el("div", "acciones"));
    const cancelar = acciones.appendChild(el("button", "boton", "Cancelar"));
    const listo = acciones.appendChild(el("button", "boton primario", "Enviar"));
    cancelar.type = "button"; listo.type = "submit";
    cancelar.addEventListener("click", () => { panel.remove(); si.disabled = no.disabled = false; });
    panel.addEventListener("submit", async e => {
      e.preventDefault();
      listo.disabled = true;
      if (await guardarOpinion({ ...base, valor: "no_util", motivo, comentario: campo.value,
                                   esperada: esperada.value, fuente: fuente.value })) {
        gracias("Gracias. La revisaremos para mejorar el asistente.");
      } else { listo.disabled = false; avisar("No se guardó. Inténtalo otra vez."); }
    });
  });
  fila.append(si, no);
}

function burbuja(clase, texto) {
  document.getElementById("bienvenida")?.remove();
  const fila = el("div", "fila " + clase);
  if (clase === "neurona") fila.appendChild(el("div", "avatar", "N")).setAttribute("aria-hidden", "true");
  const mensaje = fila.appendChild(el("div", "mensaje", texto));
  chat.appendChild(fila);
  desplazable.scrollTop = desplazable.scrollHeight;
  return mensaje;
}

async function enviarAlServidor(texto, caja) {
  const respuesta = await fetch("/preguntar", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sesion, texto }),
  });
  if (!respuesta.ok) throw new Error(await respuesta.text());
  const lector = respuesta.body.getReader();
  const decodificador = new TextDecoder();
  let acumulado = "";
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    acumulado += decodificador.decode(value, { stream: true });
    if (caja) {
      const seguir = alFinal();
      dibujar(caja, acumulado, false);
      if (seguir) desplazable.scrollTop = desplazable.scrollHeight;
    }
  }
  return acumulado;
}

// Las órdenes de ajuste (/java, /explicar) se envían sin mostrarse.
async function ajuste(orden) {
  try { await enviarAlServidor(orden, null); } catch (e) { /* se reintenta en la próxima */ }
}

async function preguntar(texto, mostrado) {
  texto = texto.trim();
  if (!texto || ocupado) return;
  ocupado = true; enviar.disabled = true;
  burbuja("tu", mostrado || texto);
  const caja = burbuja("neurona", "");
  dibujar(caja, "", false);
  try {
    const final = await enviarAlServidor(texto, caja);
    dibujar(caja, final.trim() || "(sin respuesta)", true);
    if (!texto.startsWith("/")) opinion(caja, texto, final);
  } catch (error) {
    caja.replaceChildren(el("p", "aviso", "No se pudo conectar con el asistente. ¿Sigue abierto el programa web.py?"));
  }
  ocupado = false; enviar.disabled = false;
  entrada.focus();
}

document.getElementById("formulario").addEventListener("submit", e => {
  e.preventDefault();
  const texto = entrada.value;
  entrada.value = ""; entrada.style.height = "";
  preguntar(texto);
});
entrada.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    document.getElementById("formulario").requestSubmit();
  }
});
entrada.addEventListener("input", () => {
  entrada.style.height = "";
  entrada.style.height = entrada.scrollHeight + "px";
});
document.querySelectorAll(".ejemplos button").forEach(b =>
  b.addEventListener("click", () => preguntar(b.dataset.pregunta)));

const botonesLenguaje = document.querySelectorAll("#lenguajes button");
function elegirLenguaje(nombre, enviarOrden) {
  lenguaje = nombre;
  botonesLenguaje.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lenguaje === nombre)));
  if (enviarOrden) ajuste("/" + nombre);
}
botonesLenguaje.forEach(b => b.addEventListener("click", () => elegirLenguaje(b.dataset.lenguaje, true)));
explicar.addEventListener("change", () => ajuste(explicar.checked ? "/explicar si" : "/explicar no"));

document.getElementById("nueva").addEventListener("click", () => {
  if (ocupado) return;
  sesion = nuevaSesion();
  elegirLenguaje("java", false); explicar.checked = true;
  chat.replaceChildren();
  dibujar(burbuja("neurona", ""), "Conversación nueva. ¿En qué te ayudo?", true);
});

const dialogo = document.getElementById("dialogo");
const sugerencia = document.getElementById("sugerencia");
document.getElementById("sugerir").addEventListener("click", () => { sugerencia.value = ""; dialogo.showModal(); });
document.getElementById("cancelar").addEventListener("click", () => dialogo.close());
document.getElementById("form-sugerencia").addEventListener("submit", async e => {
  e.preventDefault();
  const texto = sugerencia.value.trim();
  if (!texto) return;
  if (await guardarOpinion({ valor: "sugerencia", comentario: texto })) {
    dialogo.close(); avisar("¡Gracias por tu sugerencia!");
  } else avisar("No se guardó. Inténtalo otra vez.");
});

// Una sesión guardada puede tener otros ajustes: se fijan los de la página.
ajuste("/" + lenguaje).then(() => ajuste("/explicar si"));
entrada.focus();
</script>
</body>
</html>
"""

PAGINA_MENTORES = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="robots" content="noindex">
<title>Mentores · Asistente FRC</title>
<style>
  :root {
    --fondo: #f5f6f8; --panel: #ffffff; --panel-2: #f0f2f5; --texto: #161a20; --suave: #5d6876;
    --borde: #e1e5ea; --acento: #2563eb; --acento-2: #7c3aed; --peligro: #b42318; --exito: #15803d;
    --aviso-fondo: #fff7e6; --aviso: #8a5300; --sombra: 0 1px 2px rgba(16,24,40,.06), 0 4px 16px rgba(16,24,40,.06);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fondo: #0d1117; --panel: #161b22; --panel-2: #1f2630; --texto: #e6edf3; --suave: #9aa6b2;
      --borde: #2a323d; --acento: #5b8cff; --acento-2: #a78bfa; --peligro: #f97066; --exito: #4ade80;
      --aviso-fondo: #2b2110; --aviso: #f0c060; --sombra: 0 1px 2px rgba(0,0,0,.3), 0 4px 16px rgba(0,0,0,.25);
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--fondo); color: var(--texto);
    font: 15px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  button, input, textarea { font: inherit; color: inherit; }
  button { cursor: pointer; } button:disabled { opacity: .5; cursor: default; }
  :focus-visible { outline: 2px solid var(--acento); outline-offset: 2px; }
  header { display: flex; align-items: center; gap: 12px; padding: 12px 20px; background: var(--panel);
    border-bottom: 1px solid var(--borde); position: sticky; top: 0; z-index: 2; flex-wrap: wrap; }
  .logo { width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; color: #fff;
    background: linear-gradient(135deg, var(--acento), var(--acento-2)); font-weight: 800; font-size: 12px; }
  header h1 { font-size: 16px; margin: 0 auto 0 0; }
  header a { color: var(--acento); font-size: 14px; }
  main { max-width: 900px; margin: 0 auto; padding: 20px 16px 60px; }
  .boton { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; font-size: 13.5px;
    background: var(--panel); border: 1px solid var(--borde); border-radius: 10px; }
  .boton:hover:not(:disabled) { border-color: var(--acento); }
  .primario { background: var(--acento); border-color: var(--acento); color: #fff; }
  .peligro { color: var(--peligro); }
  .tarjeta { background: var(--panel); border: 1px solid var(--borde); border-radius: 14px; padding: 16px 18px;
    box-shadow: var(--sombra); margin-bottom: 12px; }
  .pestanas { display: flex; gap: 4px; flex-wrap: wrap; margin-bottom: 16px; background: var(--panel-2);
    padding: 4px; border-radius: 12px; border: 1px solid var(--borde); }
  .pestanas button { border: 0; background: none; padding: 7px 14px; border-radius: 9px; color: var(--suave); font-size: 14px; }
  .pestanas button[aria-selected="true"] { background: var(--panel); color: var(--texto); font-weight: 600; box-shadow: var(--sombra); }
  .meta { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; font-size: 12.5px; color: var(--suave); margin-bottom: 6px; }
  .insignia { padding: 2px 9px; border-radius: 999px; background: var(--panel-2); border: 1px solid var(--borde); font-size: 12px; }
  .insignia.mala { background: var(--aviso-fondo); color: var(--aviso); border-color: transparent; }
  .insignia.buena { color: var(--exito); }
  .pregunta { font-weight: 600; font-size: 16px; margin: 2px 0 8px; }
  .campo-dato { margin: 6px 0; font-size: 14px; } .campo-dato b { color: var(--suave); font-weight: 600; }
  .texto { white-space: pre-wrap; overflow-wrap: anywhere; }
  details { margin: 8px 0; font-size: 14px; } summary { cursor: pointer; color: var(--acento); }
  details .texto { background: var(--panel-2); border-radius: 10px; padding: 10px 12px; margin-top: 6px; max-height: 320px; overflow: auto; }
  .acciones { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
  label { display: block; font-size: 13.5px; font-weight: 600; margin: 14px 0 6px; }
  label small { font-weight: 400; color: var(--suave); }
  .campo { width: 100%; padding: 9px 12px; border: 1px solid var(--borde); border-radius: 10px; background: var(--panel); }
  textarea.campo { resize: vertical; min-height: 90px; }
  .vacio { text-align: center; color: var(--suave); padding: 40px 0; }
  .ayuda { background: var(--panel-2); border-radius: 12px; padding: 12px 14px; font-size: 14px; color: var(--suave); margin-bottom: 14px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 8px; }
  .resultado { margin-top: 10px; font-size: 14px; }
  #entrar { max-width: 380px; margin: 12vh auto 0; }
  .aviso-flotante { position: fixed; left: 50%; bottom: 30px; transform: translateX(-50%); z-index: 5;
    background: var(--texto); color: var(--fondo); padding: 8px 16px; border-radius: 10px; font-size: 14px; }
</style>
</head>
<body>
<header>
  <div class="logo" aria-hidden="true">FRC</div>
  <h1>Panel de mentores</h1>
  <a href="/">Volver al asistente</a>
  <button class="boton" id="salir" type="button" hidden>Salir</button>
</header>
<main>
  <form class="tarjeta" id="entrar">
    <h2 style="margin:0 0 6px;font-size:20px">Acceso de mentores</h2>
    <p style="margin:0;color:var(--suave);font-size:14px">Escribe la clave que aparece al arrancar el asistente,
      o en <code>asistente_frc/equipo/clave_mentores.txt</code>.</p>
    <label for="clave">Clave</label>
    <input class="campo" id="clave" type="password" autocomplete="current-password" required>
    <div class="acciones"><button class="boton primario" type="submit">Entrar</button></div>
    <p class="resultado" id="error-clave" role="alert"></p>
  </form>
  <div id="panel" hidden>
    <div class="pestanas" role="tablist">
      <button type="button" role="tab" data-vista="pendientes" aria-selected="true">Pendientes</button>
      <button type="button" role="tab" data-vista="revisadas" aria-selected="false">Revisadas</button>
      <button type="button" role="tab" data-vista="verificadas" aria-selected="false">Respuestas verificadas</button>
      <button type="button" role="tab" data-vista="nueva" aria-selected="false">Nueva respuesta</button>
    </div>
    <div id="vista"></div>
  </div>
</main>
<script>
let clave = sessionStorage.getItem("clave_mentores") || "";
let datos = { opiniones: [], verificadas: [], utiles: 0 };
let vista = "pendientes", borrador = null;
const NOMBRES = { util: "Le sirvió", no_util: "No le sirvió", sugerencia: "Sugerencia" };

function el(etiqueta, clase, texto) {
  const e = document.createElement(etiqueta);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
function avisar(texto) {
  const a = el("div", "aviso-flotante", texto);
  a.setAttribute("role", "status");
  document.body.appendChild(a);
  setTimeout(() => a.remove(), 2200);
}

async function api(accion, extra = {}) {
  const r = await fetch("/mentores", {
    method: "POST", headers: { "Content-Type": "application/json", "X-Clave": clave },
    body: JSON.stringify({ accion, ...extra }),
  });
  if (r.status === 403) { salir(); throw new Error("clave"); }
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

async function cargar() {
  datos = await api("listar");
  const pendientes = datos.opiniones.filter(o => o.estado === "pendiente").length;
  const pestanas = document.querySelectorAll(".pestanas button");
  pestanas[0].textContent = `Pendientes (${pendientes})`;
  pestanas[1].textContent = `Revisadas (${datos.opiniones.length - pendientes})`;
  pestanas[2].textContent = `Respuestas verificadas (${datos.verificadas.length})`;
  dibujar();
}

function mostrarPanel() {
  document.getElementById("entrar").hidden = true;
  document.getElementById("panel").hidden = false;
  document.getElementById("salir").hidden = false;
}
function salir() {
  clave = ""; sessionStorage.removeItem("clave_mentores");
  document.getElementById("entrar").hidden = false;
  document.getElementById("panel").hidden = true;
  document.getElementById("salir").hidden = true;
}

function dato(caja, nombre, texto) {
  if (!texto) return;
  const p = caja.appendChild(el("div", "campo-dato"));
  p.append(el("b", "", nombre + ": "), el("span", "texto", texto));
}

function tarjetaOpinion(o) {
  const t = el("div", "tarjeta");
  const meta = t.appendChild(el("div", "meta"));
  meta.append(el("span", "insignia " + (o.valor === "sugerencia" ? "" : "mala"), NOMBRES[o.valor] || o.valor));
  if (o.motivo) meta.append(el("span", "insignia", o.motivo));
  if (o.estado !== "pendiente") meta.append(el("span", "insignia buena", o.estado === "resuelta" ? "Resuelta" : "Descartada"));
  meta.append(el("span", "", o.fecha.replace("T", " ")));
  if (o.pregunta) t.appendChild(el("div", "pregunta", o.pregunta));
  dato(t, o.valor === "sugerencia" ? "Sugerencia" : "Comentario", o.comentario);
  dato(t, "Respuesta esperada", o.esperada);
  dato(t, "Dónde lo leyó", o.fuente);
  if (o.respuesta && o.respuesta.trim()) {
    const d = t.appendChild(el("details"));
    d.append(el("summary", "", "Ver la respuesta que dio el asistente"), el("div", "texto", o.respuesta.trim()));
  }
  const acciones = t.appendChild(el("div", "acciones"));
  const boton = (texto, clase, accion) => {
    const b = acciones.appendChild(el("button", "boton " + clase, texto));
    b.type = "button"; b.addEventListener("click", accion);
  };
  if (o.valor !== "sugerencia" && o.estado === "pendiente") {
    boton("Escribir respuesta verificada", "primario", () => {
      borrador = { preguntas: o.pregunta, respuesta: o.esperada, fuente: o.fuente, opinion: o.id };
      cambiar("nueva");
    });
  }
  const estado = async nuevo => { await api("estado", { id: o.id, estado: nuevo }); await cargar(); };
  if (o.estado === "pendiente") {
    boton("Marcar resuelta", "", () => estado("resuelta"));
    boton("Descartar", "", () => estado("descartada"));
  } else {
    boton("Volver a pendientes", "", () => estado("pendiente"));
  }
  return t;
}

function tarjetaVerificada(v) {
  const t = el("div", "tarjeta");
  const meta = t.appendChild(el("div", "meta"));
  meta.append(el("span", "insignia buena", "✔ Verificada"), el("span", "", `${v.autor} · ${v.fecha}`));
  const chips = t.appendChild(el("div", "chips"));
  v.preguntas.forEach(p => chips.appendChild(el("span", "insignia", p)));
  t.appendChild(el("div", "texto", v.respuesta));
  dato(t, "Fuente", v.fuente);
  const acciones = t.appendChild(el("div", "acciones"));
  const b = acciones.appendChild(el("button", "boton peligro", "Eliminar"));
  b.type = "button";
  b.addEventListener("click", async () => {
    if (!confirm("¿Eliminar esta respuesta verificada? El asistente dejará de usarla.")) return;
    await api("eliminar", { id: v.id }); avisar("Eliminada"); await cargar();
  });
  return t;
}

function vistaProbar(caja) {
  const t = caja.appendChild(el("form", "tarjeta"));
  t.appendChild(el("div", "pregunta", "Probar una pregunta"));
  t.appendChild(el("div", "campo-dato", "Escribe una pregunta como la haría un estudiante y comprueba qué respuesta verificada encuentra."));
  const campo = t.appendChild(el("input", "campo"));
  campo.placeholder = "Por ejemplo: ¿cuál es el peso máximo del robot?"; campo.required = true;
  const acciones = t.appendChild(el("div", "acciones"));
  const b = acciones.appendChild(el("button", "boton", "Probar")); b.type = "submit";
  const resultado = t.appendChild(el("div", "resultado"));
  resultado.setAttribute("aria-live", "polite");
  t.addEventListener("submit", async e => {
    e.preventDefault();
    const { hallada } = await api("probar", { pregunta: campo.value });
    resultado.textContent = !hallada ? "No encuentra ninguna respuesta verificada: usará la documentación."
      : `${hallada.segura ? "Responde solo con" : "Muestra como «pregunta parecida»"} la verificada de «${hallada.pregunta}» (parecido ${hallada.parecido}).`;
  });
}

function vistaNueva(caja) {
  const b = borrador || {};
  borrador = null;
  const ayuda = caja.appendChild(el("div", "ayuda"));
  ayuda.textContent = "La respuesta se mostrará tal cual, con tu nombre, cuando alguien pregunte algo equivalente. " +
    "Escribe varias formas de preguntar lo mismo (una por línea) para que la encuentre mejor. " +
    "Comprueba el dato en la fuente oficial antes de guardarlo.";
  const f = caja.appendChild(el("form", "tarjeta"));
  const campo = (nombre, ayudaTexto, tipo, valor, requerido) => {
    const l = f.appendChild(el("label", "", nombre + " "));
    if (ayudaTexto) l.appendChild(el("small", "", ayudaTexto));
    const c = f.appendChild(el(tipo, "campo"));
    c.value = valor || ""; c.required = requerido;
    l.htmlFor = c.id = "campo-" + nombre.split(" ")[0].toLowerCase();
    return c;
  };
  const preguntas = campo("Preguntas", "(una por línea, hasta 10)", "textarea", b.preguntas, true);
  const respuesta = campo("Respuesta", "(en español; el código, con 4 espacios de sangría)", "textarea", b.respuesta, true);
  respuesta.style.minHeight = "160px";
  const fuente = campo("Fuente", "(enlace o referencia exacta, p. ej. «Manual 2027, regla R104»)", "input", b.fuente, true);
  const autor = campo("Tu nombre", "", "input", localStorage.getItem("autor_mentor"), true);
  respuesta.maxLength = 4000; fuente.maxLength = 500; autor.maxLength = 80;
  const acciones = f.appendChild(el("div", "acciones"));
  const guardar = acciones.appendChild(el("button", "boton primario", "Guardar respuesta verificada"));
  guardar.type = "submit";
  f.addEventListener("submit", async e => {
    e.preventDefault();
    guardar.disabled = true;
    localStorage.setItem("autor_mentor", autor.value.trim());
    try {
      await api("agregar", {
        preguntas: preguntas.value.split("\n").map(p => p.trim()).filter(Boolean),
        respuesta: respuesta.value, fuente: fuente.value, autor: autor.value, opinion: b.opinion || "",
      });
      avisar("Guardada. El asistente ya la usa.");
      await cargar(); cambiar("verificadas");
    } catch (error) { guardar.disabled = false; avisar("No se guardó. Revisa los campos."); }
  });
}

function dibujar() {
  const caja = document.getElementById("vista");
  caja.replaceChildren();
  if (vista === "nueva") return vistaNueva(caja);
  if (vista === "verificadas") {
    vistaProbar(caja);
    if (!datos.verificadas.length) caja.appendChild(el("div", "vacio", "Aún no hay respuestas verificadas."));
    [...datos.verificadas].reverse().forEach(v => caja.appendChild(tarjetaVerificada(v)));
    return;
  }
  const lista = datos.opiniones.filter(o => (o.estado === "pendiente") === (vista === "pendientes")).reverse();
  if (vista === "pendientes") {
    const ayuda = caja.appendChild(el("div", "ayuda"));
    const votos = datos.utiles + datos.opiniones.filter(o => o.valor === "no_util").length;
    ayuda.textContent = `Respuestas marcadas como útiles: ${datos.utiles} de ${votos}. ` +
      "Para cada respuesta mala, comprueba el dato en la fuente oficial y escribe la respuesta verificada, " +
      "o márcala resuelta si ya se corrigió de otra forma.";
  }
  if (!lista.length) caja.appendChild(el("div", "vacio", vista === "pendientes" ? "No hay nada pendiente. 🎉" : "Nada revisado todavía."));
  lista.forEach(o => caja.appendChild(tarjetaOpinion(o)));
}

function cambiar(nueva) {
  vista = nueva;
  document.querySelectorAll(".pestanas button").forEach(b => b.setAttribute("aria-selected", String(b.dataset.vista === vista)));
  dibujar();
}
document.querySelectorAll(".pestanas button").forEach(b => b.addEventListener("click", () => cambiar(b.dataset.vista)));
document.getElementById("salir").addEventListener("click", salir);
document.getElementById("entrar").addEventListener("submit", async e => {
  e.preventDefault();
  clave = document.getElementById("clave").value.trim();
  try {
    await cargar();
    sessionStorage.setItem("clave_mentores", clave);
    mostrarPanel();
  } catch (error) {
    document.getElementById("error-clave").textContent = "Clave incorrecta.";
  }
});
if (clave) cargar().then(mostrarPanel).catch(() => {});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    print("Cargando modelos...", flush=True)
    with contextlib.redirect_stdout(sys.stderr):
        base = Asistente()
        Servidor.sesiones, Servidor.verificadas = Sesiones(base), base.verificadas
    Servidor.clave = clave_mentores()
    try:
        servidor = ThreadingHTTPServer((DIRECCION, PUERTO), Servidor)
    except OSError as error:
        sys.exit(f"No se pudo usar el puerto {PUERTO} ({error}). "
                 f"Prueba otro: python asistente_frc/web.py {PUERTO + 1}")
    servidor.daemon_threads = True
    print(f"En esta computadora: http://127.0.0.1:{PUERTO}")
    print(f"Desde la red privada: http://{ip_local()}:{PUERTO}")
    print(f"Panel de mentores: /mentores (clave en {CLAVE})")
    print("Ctrl+C para terminar.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nPrograma terminado.")
