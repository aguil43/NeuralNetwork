"""Página web para conversar con el asistente de FRC desde el navegador.

Uso:  python asistente_frc/web.py [puerto]      (8001 si no se indica)

Escucha en todas las interfaces, así que otras computadoras de la red privada
pueden usarla. Cada navegador tiene su propia conversación; los modelos se
cargan una sola vez y se comparten. Como todo corre en la CPU, se atiende una
pregunta a la vez y las demás esperan su turno.
"""

import contextlib
import copy
import json
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import opiniones
from asistente import Asistente

DIRECCION = "0.0.0.0"  # todas las interfaces; "127.0.0.1" = solo esta computadora
PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
MAX_CARACTERES = 500
MAX_SESIONES = 50
DURACION_SESION = 2 * 3600  # segundos sin uso antes de olvidar una conversación
ID_SESION = re.compile(r"[0-9a-f]{32}")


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

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.responder_simple(200, "text/html; charset=utf-8", PAGINA)
        else:
            self.responder_simple(404, "text/plain; charset=utf-8", "No existe")

    def guardar_opinion(self):
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if not 0 < largo <= 5 * opiniones.MAX_RESPUESTA:
                raise ValueError
            datos = json.loads(self.rfile.read(largo))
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
        guardada = opiniones.guardar(pregunta, respuesta, comentario, valor, motivo)
        self.responder_simple(200 if guardada else 507, "text/plain; charset=utf-8",
                              "Guardada" if guardada else "Sin espacio")

    def do_POST(self):
        if self.path == "/opinion":
            return self.guardar_opinion()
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
    <div><h1>Asistente FRC</h1><small>La documentación oficial, explicada en español</small></div>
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
  <div class="nota">Las explicaciones las redacta un modelo pequeño y pueden tener errores. Comprueba siempre la fuente enlazada.</div>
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

const SECCIONES = /^(Fuentes|Código en proyectos de GitHub|Código de la documentación.*|Datos copiados del original.*|También puede servirte):?/;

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
    if (/^⚠|^No encontré ejemplos en/.test(linea)) clase = "aviso";
    else if (/^\(Entendido como|^\(código en|^\(Otra persona/.test(linea)) clase = "chip";
    else if (/^(Buscar en|\s+https?:)/.test(linea)) clase = "tenue";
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
    campo.maxLength = 500; campo.placeholder = "Detalles (opcional): qué esperabas, qué dato está mal…";
    campo.setAttribute("aria-label", "Detalles");
    const acciones = panel.appendChild(el("div", "acciones"));
    const cancelar = acciones.appendChild(el("button", "boton", "Cancelar"));
    const listo = acciones.appendChild(el("button", "boton primario", "Enviar"));
    cancelar.type = "button"; listo.type = "submit";
    cancelar.addEventListener("click", () => { panel.remove(); si.disabled = no.disabled = false; });
    panel.addEventListener("submit", async e => {
      e.preventDefault();
      listo.disabled = true;
      if (await guardarOpinion({ ...base, valor: "no_util", motivo, comentario: campo.value })) {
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

if __name__ == "__main__":
    print("Cargando modelos...", flush=True)
    with contextlib.redirect_stdout(sys.stderr):
        Servidor.sesiones = Sesiones(Asistente())
    try:
        servidor = ThreadingHTTPServer((DIRECCION, PUERTO), Servidor)
    except OSError as error:
        sys.exit(f"No se pudo usar el puerto {PUERTO} ({error}). "
                 f"Prueba otro: python asistente_frc/web.py {PUERTO + 1}")
    servidor.daemon_threads = True
    print(f"En esta computadora: http://127.0.0.1:{PUERTO}")
    print(f"Desde la red privada: http://{ip_local()}:{PUERTO}")
    print("Ctrl+C para terminar.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nPrograma terminado.")
