# app_dibujo

## Propósito

Este módulo sirve una página web en la red local para dibujar un dígito con el ratón o el dedo. El navegador envía los trazos a Python. Python los convierte en imágenes del mismo tipo que los datos de entrenamiento de cada red y pide una predicción a la red de NumPy y, si está disponible, a la CNN de PyTorch. La página muestra las dos respuestas, con barras de probabilidad y la imagen que vio cada red.

## Archivos

| Archivo | Líneas | Rol |
|---|---|---|
| `dibujar.py` | 280 | Servidor, conversión de trazos, carga de redes y la página HTML en una constante. |
| `README.md` | - | Guía para usuarios. |

---

## dibujar.py

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `DIRECCION` | `"0.0.0.0"` | Interfaz de escucha. Todas las interfaces. El comentario indica que `"127.0.0.1"` limita el acceso a esta computadora. |
| `PUERTO` | `int(sys.argv[1])` si hay argumento; si no, `8000` | Puerto HTTP. |
| `GROSOR_8` | `5.0` | Grosor del trazo, en píxeles, en la imagen de 32x32 (antes de reducirla a 8x8). |
| `GROSOR_28` | `10.0` | Grosor del trazo, en píxeles, en la imagen de 112x112 (antes de reducirla a 28x28). |
| `MAX_BYTES` | `1_000_000` | Tamaño máximo del cuerpo de una petición POST. |
| `PAGINA` | cadena HTML | Página completa con CSS y JavaScript en línea. No carga recursos externos. |

La clase `Servidor` tiene un atributo de clase `redes = []`. El bloque principal lo rellena con `cargar_redes()`.

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `leer_trazos(trazos)` | `trazos`: lista de listas de pares `[x, y]` | lista de arrays (n, 2) de `float` | Descarta los trazos vacíos. Lanza `ValueError` si no queda ninguno o si hay coordenadas que no son finitas. Un trazo con número impar de valores provoca un error de `reshape`, que también se trata como `ValueError`. |
| `pintar(trazos, lado, alto_max, ancho_max, grosor)` | trazos; `lado` (tamaño del lienzo, cuadrado); `alto_max` y `ancho_max` (tamaño máximo del dígito, incluido el trazo); `grosor` | array (lado/4, lado/4) de `float` entre 0 y 1 | Centra la caja de los trazos, la escala para que el dígito quepa en `alto_max` x `ancho_max` y dibuja cada segmento como una línea gruesa. Cada bloque de 4x4 píxeles se promedia y se convierte en un valor: la fracción de tinta que contiene. |
| `imagen_8(trazos)` | trazos | array 8x8 | `pintar(trazos, 32, 32, 24, GROSOR_8)`. El dígito ocupa todo el alto de 32 y como máximo 24 de ancho (antes de reducir). |
| `imagen_28(trazos)` | trazos | array 28x28 | `pintar(trazos, 112, 80, 80, GROSOR_28)`. Después desplaza la imagen para que el centro de masa quede en el centro. El desplazamiento se limita a ±4 píxeles con `np.clip` y se aplica con `np.roll`. El docstring dice "dígito de 20x20", que coincide con 80 píxeles de 112 dividido entre 4. |
| `cargar_redes()` | ninguno | lista de tuplas `(nombre, función_de_imagen, función_de_predicción)` | Carga la red de NumPy desde `red_digitos.ARCHIVO_PESOS`. Si no existe, termina el programa con `sys.exit`. Intenta importar `torch` y `cnn_mnist`. Si falla la importación, imprime un aviso y devuelve solo la red de NumPy. Si falta `pesos.pt`, también devuelve solo la de NumPy. |
| `predecir(redes, trazos)` | `redes`: la lista de `cargar_redes`; `trazos`: datos del POST | lista de dicts | Para cada red devuelve `{"nombre", "lado", "imagen", "probs"}`. `imagen` es la lista plana de la imagen; `probs` es la lista de 10 probabilidades. |
| `ip_local()` | ninguno | `str` | IP de la interfaz de salida, obtenida con un socket UDP hacia `192.0.2.1:80`. En UDP no se envía ningún paquete. Si falla, devuelve `"127.0.0.1"`. |

Dentro de `cargar_redes`, hay dos funciones auxiliares que no son públicas:

- Para la red de NumPy: `lambda im: red.adelante(parametros, im.reshape(1, 64))[1][0]`. Devuelve las 10 probabilidades.
- Para la CNN: `predecir_cnn(im)`. Convierte la imagen en tensor `(1, 1, 28, 28)`, llama a `mnist.predecir(...)` y aplica `softmax(1)`.

### Clase Servidor

`class Servidor(BaseHTTPRequestHandler)`:

| Método | Descripción |
|---|---|
| `responder(codigo, tipo, cuerpo)` | Envía la respuesta con `Content-Type` y `Content-Length`. |
| `do_GET(self)` | Ruta `/`: devuelve `PAGINA` (200). Cualquier otra ruta: 404 con texto plano. |
| `do_POST(self)` | Solo acepta la ruta `/predecir`. Otra ruta: 404. Lee `Content-Length`, exige `0 < largo <= MAX_BYTES`, parsea el JSON y llama a `predecir(self.redes, ...)`. Si hay `ValueError` o `TypeError` (incluye JSON no válido), responde 400 con el texto `Dibujo no valido`. Si todo va bien, responde 200 con JSON. |
| `log_message(self, *args)` | Se deja vacío para no escribir cada petición en la terminal. |

### Protocolo HTTP

| Método | Ruta | Cuerpo de la petición | Respuesta |
|---|---|---|---|
| GET | `/` | - | 200, `text/html`: la página. |
| POST | `/predecir` | JSON: lista de trazos; cada trazo es una lista de pares `[x, y]` en coordenadas del lienzo de 300x300. | 200, `application/json`: lista con una entrada por red (1 o 2). |
| POST | `/predecir` | JSON no válido, sin trazos, o tamaño fuera de rango | 400, texto `Dibujo no valido`. |
| cualquiera | otra | - | 404, texto `No encontrado`. |

Ejemplo de la forma de la respuesta (los valores son ilustrativos):

```
[{"nombre": "Red de NumPy", "lado": 8, "imagen": [0.0, ...64 valores...], "probs": [0.01, ...10 valores...]},
 {"nombre": "CNN de PyTorch", "lado": 28, "imagen": [...784 valores...], "probs": [...10 valores...]}]
```

### Página (constante PAGINA)

- Lienzo de 300x300 con `lineWidth = 18`, `lineCap` y `lineJoin` redondeados.
- Eventos de puntero: `pointerdown` empieza un trazo, `pointermove` lo extiende y `pointerup` o `pointercancel` lo cierra y llama a `predecir()`.
- Cada trazo es una lista de puntos `[x, y]`. Se acumulan en la variable `trazos`.
- `predecir()` envía todos los trazos en cada petición. Usa un contador `pedido` para ignorar respuestas atrasadas.
- `panel(red)` dibuja el resultado de cada red: el dígito más probable, una barra por dígito y la imagen de entrada escalada a 112x112 (negro sobre blanco).
- El botón "Borrar" vacía los trazos y el lienzo.

---

## Flujo de datos

```
navegador (lienzo 300x300)
  -> POST /predecir: [[[x, y], ...], ...]
  -> leer_trazos
  -> para cada red:
       imagen_8 / imagen_28 -> pintar (+ centrado en imagen_28)
       red NumPy: adelante -> probs (8x8)
       CNN: predecir -> logits -> softmax (28x28)
  -> JSON -> navegador -> panel()
```

No hay archivos de salida. Los pesos se leen una vez al arrancar: `redes_numpy/salida/digitos_pesos.npz` y, si existe, `cnn_mnist/salida/pesos.pt`.

## Cómo se ejecuta

```bash
python app_dibujo/dibujar.py          # puerto 8000
python app_dibujo/dibujar.py 8080     # otro puerto
```

Al arrancar imprime dos direcciones: `http://127.0.0.1:PUERTO` (esta computadora) y `http://IP_LOCAL:PUERTO` (red privada). Termina con Ctrl+C.

Requisitos para arrancar:

1. `python redes_numpy/red_digitos.py` debe haberse ejecutado antes. Si no, el programa termina con un mensaje.
2. `python cnn_mnist/cnn_mnist.py` es opcional. Sin él, la página muestra solo la red de NumPy.

Si el puerto está ocupado, el programa termina y sugiere `PUERTO + 1`.

## Dependencias

| Biblioteca | Uso |
|---|---|
| `numpy` | Imágenes y cálculos. |
| `http.server`, `socket`, `json` | Biblioteca estándar. |
| `matplotlib` y `scikit-learn` | Se importan indirectamente, porque `redes_numpy/red_digitos.py` las importa al cargarse. |
| `torch` y `torchvision` | Solo para la CNN. `torchvision` se importa desde `cnn_mnist.py`. |

Módulos del proyecto:

- `redes_numpy.red_digitos` (obligatorio): `ARCHIVO_PESOS` y `adelante`.
- `cnn_mnist.cnn_mnist` (opcional): `ARCHIVO_PESOS`, `CNN` y `predecir`.

El script añade la raíz del proyecto a `sys.path` para que estos imports funcionen.

## Limitaciones y detalles

- El servidor escucha en `0.0.0.0` y no tiene autenticación ni HTTPS. Cualquier equipo que llegue al puerto puede usarlo. Eso es lo que indica el docstring ("red privada"), pero el código no lo impide. Conviene usar `DIRECCION = "127.0.0.1"` si no se necesita acceso desde otros equipos.
- Cada predicción recalcula todos los trazos. No hay envío incremental.
- Si falla la importación de `torch` o de `torchvision`, el mensaje dice "PyTorch no está instalado" aunque la causa sea `torchvision`.
- Los pesos se cargan una sola vez. Si se vuelve a entrenar una red, hay que reiniciar `dibujar.py`.
- Las peticiones se atienden en hilos distintos (`ThreadingHTTPServer`) y todas usan las mismas redes. No se revisó si esto es seguro. La CNN se pone en modo de evaluación en cada predicción.
- El texto del error 400 es `Dibujo no valido`, sin acento.
- El dibujo se escala para llenar el marco (`alto_max` x `ancho_max`), pero el grosor del trazo no escala. Por eso el grosor relativo depende del tamaño del dibujo, y puede diferir de los datos de entrenamiento.
