"""Dibuja un dígito y compara cómo lo reconocen la red de NumPy y la CNN.

Uso:  python redes_numpy/red_digitos.py   (una vez, entrena la red de NumPy)
      python cnn_mnist/cnn_mnist.py       (una vez, entrena la CNN; opcional)
      python app_dibujo/dibujar.py        (y abre en el navegador la dirección que muestra)

El navegador envía los trazos; Python los convierte en imágenes como las
del entrenamiento de cada red (8x8 y 28x28) y hace las predicciones. La página es accesible desde
cualquier equipo de tu red privada.
"""

import json
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

# Permite importar los módulos de las otras carpetas del proyecto
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from redes_numpy import red_digitos as red  # noqa: E402

DIRECCION = "0.0.0.0"  # todas las interfaces; "127.0.0.1" = solo esta computadora
PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
# Se dibuja al cuádruple de tamaño y luego se reduce: 32 -> 8 y 112 -> 28
GROSOR_8 = 5.0     # grosor del trazo en la imagen de 32x32
GROSOR_28 = 10.0   # grosor del trazo en la imagen de 112x112
MAX_BYTES = 1_000_000


def leer_trazos(trazos):
    trazos = [np.array(t, dtype=float).reshape(-1, 2) for t in trazos if t]
    if not trazos:
        raise ValueError("no hay trazos")
    if not np.isfinite(np.vstack(trazos)).all():
        raise ValueError("coordenadas no válidas")
    return trazos


def pintar(trazos, lado, alto_max, ancho_max, grosor):
    """Centra y escala los trazos, los pinta y reduce la imagen a la cuarta parte."""
    puntos = np.vstack(trazos)
    minimo, maximo = puntos.min(axis=0), puntos.max(axis=0)
    ancho, alto = np.maximum(maximo - minimo, 1e-6)
    escala = min((alto_max - grosor) / alto, (ancho_max - grosor) / ancho)
    centro = (minimo + maximo) / 2

    # Pinta cada píxel que esté cerca de algún segmento del trazo.
    filas, columnas = np.mgrid[0:lado, 0:lado] + 0.5
    pixeles = np.stack([columnas, filas], axis=-1)
    lienzo = np.zeros((lado, lado), dtype=bool)
    for trazo in trazos:
        t = (trazo - centro) * escala + lado / 2
        if len(t) == 1:
            t = np.vstack([t, t])
        for a, b in zip(t[:-1], t[1:]):
            ab = b - a
            avance = np.clip((pixeles - a) @ ab / max(ab @ ab, 1e-12), 0, 1)
            distancia = np.linalg.norm(pixeles - (a + avance[..., None] * ab), axis=-1)
            lienzo |= distancia <= grosor / 2

    # Cada bloque de 4x4 se vuelve un píxel: la proporción de tinta que contiene.
    return lienzo.reshape(lado // 4, 4, lado // 4, 4).mean(axis=(1, 3))


def imagen_8(trazos):
    """Como los datos de red_digitos: el dígito ocupa todo el alto."""
    return pintar(trazos, 32, 32, 24, GROSOR_8)


def imagen_28(trazos):
    """Como MNIST: dígito de 20x20 con su centro de masa en el centro."""
    imagen = pintar(trazos, 112, 80, 80, GROSOR_28)
    filas, columnas = np.mgrid[0:28, 0:28]
    mover = [round(13.5 - (eje * imagen).sum() / imagen.sum()) for eje in (filas, columnas)]
    # El margen de 4 píxeles evita que el dígito dé la vuelta por el borde.
    return np.roll(imagen, np.clip(mover, -4, 4), axis=(0, 1))


def cargar_redes():
    """Devuelve una lista de (nombre, función de imagen, función de predicción)."""
    if not red.ARCHIVO_PESOS.exists():
        sys.exit("Falta la red entrenada. Ejecuta primero: python redes_numpy/red_digitos.py")
    with np.load(red.ARCHIVO_PESOS) as archivo:
        parametros = dict(archivo)
    redes = [("Red de NumPy", imagen_8,
              lambda im: red.adelante(parametros, im.reshape(1, 64))[1][0])]

    try:
        import torch

        from cnn_mnist import cnn_mnist as mnist
    except ImportError:
        print("PyTorch no está instalado: solo se usará la red de NumPy.")
        return redes
    if not mnist.ARCHIVO_PESOS.exists():
        print("Falta la CNN. Para compararla, ejecuta: python cnn_mnist/cnn_mnist.py")
        return redes
    cnn = mnist.CNN()
    cnn.load_state_dict(torch.load(mnist.ARCHIVO_PESOS, weights_only=True))

    def predecir_cnn(im):
        entrada = torch.tensor(im, dtype=torch.float32).reshape(1, 1, 28, 28)
        return mnist.predecir(cnn, entrada).softmax(1)[0].numpy()

    return redes + [("CNN de PyTorch", imagen_28, predecir_cnn)]


def predecir(redes, trazos):
    trazos = leer_trazos(trazos)
    respuesta = []
    for nombre, crear_imagen, calcular in redes:
        imagen = crear_imagen(trazos)
        respuesta.append({"nombre": nombre, "lado": len(imagen),
                          "imagen": imagen.ravel().tolist(),
                          "probs": calcular(imagen).tolist()})
    return respuesta


def ip_local():
    """IP de esta computadora en la red privada (no envía ningún dato)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 80))  # en UDP solo elige la interfaz de salida
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


PAGINA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dibuja un dígito</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 1000px; margin: 2rem auto;
         padding: 0 1rem; color: #222; background: #fafafa; }
  main { display: flex; flex-wrap: wrap; gap: 2rem; }
  canvas { background: #fff; border: 1px solid #999; }
  #lienzo { touch-action: none; cursor: crosshair; display: block; }
  button { margin-top: .75rem; padding: .5rem 1.25rem; font-size: 1rem; }
  #estado { min-height: 1.5rem; }
  h2 { font-size: 1.1rem; margin: 0; }
  .respuesta { font-size: 1.4rem; font-weight: 600; margin: .25rem 0 .5rem; }
  #redes { display: flex; flex-wrap: wrap; gap: 2rem; }
  .fila { display: flex; align-items: center; gap: .5rem; margin: 3px 0; }
  .barra { width: 160px; height: 14px; background: #e4e4e4; }
  .barra div { height: 100%; width: 0; background: #2563a8; }
</style></head><body>
<h1>Dibuja un dígito del 0 al 9</h1>
<main>
  <div><canvas id="lienzo" width="300" height="300"></canvas>
    <button id="borrar">Borrar</button></div>
  <div><div id="estado" aria-live="polite">Esperando tu dibujo</div>
    <div id="redes"></div></div>
</main>
<script>
const lienzo = document.getElementById("lienzo"), ctx = lienzo.getContext("2d");
const estado = document.getElementById("estado"), redes = document.getElementById("redes");
let trazos = [], actual = null, pedido = 0;
ctx.lineWidth = 18; ctx.lineCap = ctx.lineJoin = "round";

function crear(tipo, clase, texto) {
  const e = document.createElement(tipo);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
function punto(e) {
  const r = lienzo.getBoundingClientRect();
  return [e.clientX - r.left - lienzo.clientLeft, e.clientY - r.top - lienzo.clientTop];
}
function linea(a, b) { ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke(); }

function panel(red) {
  const caja = crear("section");
  const mejor = red.probs.indexOf(Math.max(...red.probs));
  caja.append(crear("h2", "", red.nombre), crear("p", "respuesta", "Creo que es un " + mejor));
  red.probs.forEach((p, d) => {
    const fila = crear("div", "fila"), barra = crear("div", "barra"), relleno = crear("div");
    relleno.style.width = 100 * p + "%";
    barra.append(relleno);
    fila.append(crear("span", "", d), barra, crear("span", "", (100 * p).toFixed(1) + "%"));
    caja.append(fila);
  });
  caja.append(crear("p", "", `Lo que ve (${red.lado}x${red.lado})`));
  const vista = crear("canvas"), escala = 112 / red.lado, c = vista.getContext("2d");
  vista.width = vista.height = 112;
  red.imagen.forEach((v, i) => {
    const g = Math.round(255 * (1 - v));
    c.fillStyle = `rgb(${g},${g},${g})`;
    c.fillRect((i % red.lado) * escala, Math.floor(i / red.lado) * escala, escala, escala);
  });
  caja.append(vista);
  return caja;
}
function mostrar(datos) {
  estado.textContent = datos ? "" : "Esperando tu dibujo";
  redes.replaceChildren(...(datos || []).map(panel));
}

async function predecir() {
  const n = ++pedido;
  try {
    const r = await fetch("/predecir", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(trazos) });
    if (!r.ok) throw new Error(r.status);
    const datos = await r.json();
    if (n === pedido) mostrar(datos);  // ignora respuestas atrasadas
  } catch {
    if (n === pedido) estado.textContent = "Sin respuesta: ¿sigue abierto el programa?";
  }
}

lienzo.addEventListener("pointerdown", e => {
  if (actual || e.button !== 0) return;
  lienzo.setPointerCapture(e.pointerId);
  actual = [punto(e)]; trazos.push(actual); linea(actual[0], actual[0]);
});
lienzo.addEventListener("pointermove", e => {
  if (!actual) return;
  const p = punto(e); linea(actual[actual.length - 1], p); actual.push(p);
});
function terminar() { if (actual) { actual = null; predecir(); } }
lienzo.addEventListener("pointerup", terminar);
lienzo.addEventListener("pointercancel", terminar);
document.getElementById("borrar").addEventListener("click", () => {
  trazos = []; actual = null; pedido++;
  ctx.clearRect(0, 0, 300, 300); mostrar(null);
});
</script></body></html>
"""


class Servidor(BaseHTTPRequestHandler):
    redes = []

    def responder(self, codigo, tipo, cuerpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path == "/":
            self.responder(200, "text/html; charset=utf-8", PAGINA.encode())
        else:
            self.responder(404, "text/plain", b"No encontrado")

    def do_POST(self):
        if self.path != "/predecir":
            return self.responder(404, "text/plain", b"No encontrado")
        try:
            largo = int(self.headers.get("Content-Length", 0))
            if not 0 < largo <= MAX_BYTES:
                raise ValueError("tamaño no válido")
            datos = predecir(self.redes, json.loads(self.rfile.read(largo)))
        except (ValueError, TypeError):
            return self.responder(400, "text/plain", b"Dibujo no valido")
        self.responder(200, "application/json", json.dumps(datos).encode())

    def log_message(self, *args):
        pass  # no llena la terminal de mensajes


if __name__ == "__main__":
    Servidor.redes = cargar_redes()
    try:
        servidor = ThreadingHTTPServer((DIRECCION, PUERTO), Servidor)
    except OSError as error:
        sys.exit(f"No se pudo usar el puerto {PUERTO} ({error}). "
                 f"Prueba otro: python app_dibujo/dibujar.py {PUERTO + 1}")
    print(f"En esta computadora: http://127.0.0.1:{PUERTO}")
    print(f"Desde la red privada: http://{ip_local()}:{PUERTO}")
    print("Ctrl+C para terminar.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nPrograma terminado.")
