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
            pregunta, respuesta = str(datos["pregunta"]), str(datos["respuesta"])
            comentario = str(datos.get("comentario", ""))
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.responder_simple(400, "text/plain; charset=utf-8", "Petición no válida")
        guardada = opiniones.guardar(pregunta, respuesta, comentario)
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
<title>Asistente FRC</title>
<style>
  :root {
    --fondo: #f4f5f7; --panel: #ffffff; --texto: #1d2129; --suave: #5f6b7a;
    --borde: #dde1e6; --acento: #0b5cad; --tu: #0b5cad; --codigo: #f6f8fa; --aviso: #8a5a00;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --fondo: #15181d; --panel: #1e2228; --texto: #e6e8eb; --suave: #9aa4b1;
      --borde: #323842; --acento: #6aa9f0; --tu: #2f6db3; --codigo: #262b33; --aviso: #e0b050;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; height: 100dvh; display: flex; flex-direction: column;
    background: var(--fondo); color: var(--texto);
    font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  }
  header {
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
    padding: 10px 16px; background: var(--panel); border-bottom: 1px solid var(--borde);
  }
  header h1 { font-size: 17px; margin: 0 auto 0 0; }
  header label { font-size: 14px; color: var(--suave); display: flex; align-items: center; gap: 6px; }
  select, button {
    font: inherit; font-size: 14px; color: var(--texto); background: var(--panel);
    border: 1px solid var(--borde); border-radius: 6px; padding: 5px 10px; cursor: pointer;
  }
  button:hover:not(:disabled) { border-color: var(--acento); }
  button:disabled { opacity: .5; cursor: default; }
  button:focus-visible, select:focus-visible, textarea:focus-visible {
    outline: 2px solid var(--acento); outline-offset: 2px;
  }
  main { flex: 1; overflow-y: auto; padding: 16px; }
  .chat { max-width: 860px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
  .mensaje { padding: 10px 14px; border-radius: 10px; overflow-wrap: anywhere; }
  .tu {
    align-self: flex-end; max-width: 80%; background: var(--tu); color: #fff;
    white-space: pre-wrap;
  }
  .neurona { align-self: stretch; background: var(--panel); border: 1px solid var(--borde); }
  .neurona p { margin: 0 0 6px; white-space: pre-wrap; }
  .neurona p:last-child { margin-bottom: 0; }
  .neurona .titulo { font-weight: 600; margin-top: 10px; }
  .neurona .aviso { color: var(--aviso); }
  .neurona .tenue { color: var(--suave); font-size: 14px; }
  .neurona a { color: var(--acento); }
  pre {
    margin: 4px 0 10px; padding: 10px 12px; background: var(--codigo);
    border: 1px solid var(--borde); border-radius: 6px; overflow-x: auto;
    font: 13px/1.45 ui-monospace, "Cascadia Code", Menlo, Consolas, monospace;
  }
  .acciones { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  .escribiendo::after { content: "▍"; animation: parpadeo 1s steps(1) infinite; color: var(--suave); }
  @keyframes parpadeo { 50% { opacity: 0; } }
  .bienvenida { color: var(--suave); text-align: center; margin: 24px auto; max-width: 560px; }
  .bienvenida .ejemplos { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin-top: 12px; }
  footer { background: var(--panel); border-top: 1px solid var(--borde); padding: 10px 16px; }
  #formulario { max-width: 860px; margin: 0 auto; display: flex; gap: 8px; }
  .opinion { display: flex; gap: 8px; margin-top: 8px; }
  .opinion input {
    flex: 1; min-width: 0; font: inherit; font-size: 14px; color: var(--texto);
    background: var(--fondo); border: 1px solid var(--borde); border-radius: 6px; padding: 5px 10px;
  }
  textarea {
    flex: 1; resize: none; font: inherit; color: var(--texto); background: var(--fondo);
    border: 1px solid var(--borde); border-radius: 8px; padding: 9px 12px; max-height: 160px;
  }
  #enviar { background: var(--acento); color: #fff; border: none; padding: 0 18px; font-size: 15px; }
  .nota { max-width: 860px; margin: 6px auto 0; font-size: 12px; color: var(--suave); }
</style>
</head>
<body>
<header>
  <h1>Asistente FRC</h1>
  <label>Código
    <select id="lenguaje" aria-label="Lenguaje del código">
      <option value="java">Java</option>
      <option value="python">Python</option>
      <option value="c++">C++</option>
    </select>
  </label>
  <label><input type="checkbox" id="explicar" checked> Explicar en español</label>
  <button id="nueva" type="button">Nueva conversación</button>
</header>
<main id="desplazable">
  <div class="chat" id="chat">
    <div class="bienvenida" id="bienvenida">
      Pregunta sobre programación, electrónica o mecánica de FRC.
      <div class="ejemplos">
        <button type="button">¿Qué es un brownout?</button>
        <button type="button">Explícame el PID con código</button>
        <button type="button">¿Cuánto torque tiene un motor NEO?</button>
        <button type="button">Cómo programan los equipos su shooter</button>
      </div>
    </div>
  </div>
</main>
<footer>
  <form id="formulario">
    <textarea id="entrada" rows="1" maxlength="500" placeholder="Escribe tu pregunta…" aria-label="Pregunta"></textarea>
    <button id="enviar" type="submit">Enviar</button>
  </form>
  <div class="nota">Las explicaciones las redacta un modelo pequeño y pueden tener errores: comprueba siempre la fuente enlazada.</div>
</footer>
<script>
const chat = document.getElementById("chat");
const desplazable = document.getElementById("desplazable");
const entrada = document.getElementById("entrada");
const enviar = document.getElementById("enviar");
const lenguaje = document.getElementById("lenguaje");
const explicar = document.getElementById("explicar");
let ocupado = false;

function nuevaSesion() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const id = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
  sessionStorage.setItem("sesion", id);
  return id;
}
let sesion = sessionStorage.getItem("sesion") || nuevaSesion();

function alFinal() {
  return desplazable.scrollHeight - desplazable.scrollTop - desplazable.clientHeight < 80;
}

// Escribe un texto con sus enlaces como nodos: nunca se inserta HTML recibido.
function conEnlaces(elemento, texto) {
  const partes = texto.split(/(https?:\/\/[^\s<>"]+)/g);
  partes.forEach((parte, i) => {
    if (i % 2) {
      const a = document.createElement("a");
      a.href = parte; a.textContent = parte; a.target = "_blank"; a.rel = "noopener noreferrer";
      elemento.appendChild(a);
    } else if (parte) {
      elemento.appendChild(document.createTextNode(parte));
    }
  });
}

// Convierte la salida de texto del asistente en párrafos, código y botones.
function dibujar(caja, texto, terminado) {
  caja.replaceChildren();
  texto = texto.replace(/^Neurona: /gm, "");
  const lineas = texto.split("\n");
  let codigo = null, vacias = 0;
  const ver = new Set();
  for (const linea of lineas) {
    if (/^ {4}/.test(linea) && !/^ {4,}https?:/.test(linea)) {
      if (!codigo) { codigo = document.createElement("pre"); caja.appendChild(codigo); }
      codigo.textContent += (codigo.textContent ? "\n".repeat(vacias + 1) : "") + linea.slice(4);
      vacias = 0;
      continue;
    }
    if (!linea.trim()) { if (codigo) vacias++; continue; }
    codigo = null; vacias = 0;
    if (/^\/(ver|original)\b/.test(linea)) {
      if (linea.startsWith("/ver")) ver.add("ver");
      if (linea.startsWith("/original")) ver.add("original");
      continue;
    }
    const p = document.createElement("p");
    if (/^(Fuentes|Código en proyectos de GitHub|Código de la documentación|Datos copiados del original|También puede servirte)/.test(linea)) p.className = "titulo";
    else if (/^⚠|^No encontré ejemplos en/.test(linea)) p.className = "aviso";
    else if (/^(Buscar en|\(Entendido como|\s+https?:)/.test(linea)) p.className = "tenue";
    conEnlaces(p, linea);
    caja.appendChild(p);
  }
  if (!terminado) {
    const ultimo = caja.lastElementChild || caja.appendChild(document.createElement("p"));
    ultimo.classList.add("escribiendo");
    return;
  }
  const acciones = document.createElement("div");
  acciones.className = "acciones";
  if (ver.has("ver")) {
    const cuantos = (texto.match(/^  \d+\. /gm) || []).length;
    for (let i = 1; i <= cuantos; i++) {
      acciones.appendChild(boton(`Ver ejemplo ${i}`, `/ver ${i}`));
    }
  }
  if (ver.has("original")) acciones.appendChild(boton("Texto original", "/original"));
  if (acciones.children.length) caja.appendChild(acciones);
}

// Guarda la respuesta que no sirvió, con un comentario opcional.
function botonOpinion(caja, pregunta, respuesta) {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = "No me sirvió";
  b.addEventListener("click", () => {
    b.remove();
    const form = document.createElement("form");
    form.className = "opinion";
    const campo = document.createElement("input");
    campo.maxLength = 500; campo.placeholder = "¿Qué falló? (opcional)";
    campo.setAttribute("aria-label", "Qué falló");
    const listo = document.createElement("button");
    listo.type = "submit"; listo.textContent = "Guardar";
    form.append(campo, listo);
    form.addEventListener("submit", async e => {
      e.preventDefault();
      listo.disabled = true;
      let bien = false;
      try {
        bien = (await fetch("/opinion", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pregunta, respuesta: respuesta.slice(0, 20000), comentario: campo.value }),
        })).ok;
      } catch (error) { /* se avisa abajo */ }
      if (!bien) { listo.disabled = false; listo.textContent = "No se guardó. Reintentar"; return; }
      const p = document.createElement("p");
      p.className = "tenue"; p.textContent = "Guardada para revisarla. Gracias.";
      form.replaceWith(p);
    });
    caja.appendChild(form);
    campo.focus();
  });
  let acciones = caja.querySelector(".acciones");
  if (!acciones) {
    acciones = document.createElement("div");
    acciones.className = "acciones";
    caja.appendChild(acciones);
  }
  acciones.appendChild(b);
}

function boton(nombre, orden) {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = nombre;
  b.addEventListener("click", () => preguntar(orden, nombre));
  return b;
}

function burbuja(clase, texto) {
  document.getElementById("bienvenida")?.remove();
  const div = document.createElement("div");
  div.className = "mensaje " + clase;
  if (texto) div.textContent = texto;
  chat.appendChild(div);
  desplazable.scrollTop = desplazable.scrollHeight;
  return div;
}

async function enviarAlServidor(texto, caja) {
  const respuesta = await fetch("/preguntar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sesion, texto }),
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
  caja.classList.add("escribiendo");
  try {
    const final = await enviarAlServidor(texto, caja);
    caja.classList.remove("escribiendo");
    dibujar(caja, final.trim() || "(sin respuesta)", true);
    botonOpinion(caja, texto, final);
  } catch (error) {
    caja.classList.remove("escribiendo");
    caja.textContent = "No se pudo conectar con el asistente. ¿Sigue abierto el programa web.py?";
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
  b.addEventListener("click", () => preguntar(b.textContent)));
lenguaje.addEventListener("change", () => ajuste("/" + lenguaje.value));
explicar.addEventListener("change", () => ajuste(explicar.checked ? "/explicar si" : "/explicar no"));
document.getElementById("nueva").addEventListener("click", () => {
  if (ocupado) return;
  sesion = nuevaSesion();
  lenguaje.value = "java"; explicar.checked = true;
  chat.replaceChildren();
  burbuja("neurona", "Conversación nueva. ¿En qué te ayudo?");
});
// Una sesión guardada puede tener otros ajustes: se fijan los de la página.
ajuste("/" + lenguaje.value).then(() => ajuste("/explicar si"));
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
