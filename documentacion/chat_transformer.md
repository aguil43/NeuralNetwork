# chat_transformer

## Propósito

Este módulo entrena desde cero un modelo de lenguaje pequeño (mini-GPT, un Transformer de solo decodificador) que escribe en español. Aprende a predecir el siguiente token y, repitiendo esa predicción, genera respuestas. El entrenamiento va en etapas: primero aprende el idioma con subtítulos, después (opcional) aprende vocabulario técnico y al final aprende a responder con pares de diálogo y con `conversaciones.txt`. El modelo final se conversa en la terminal con `chat.py`, y `asistente_frc` lo usa para la charla.

## Archivos

| Archivo | Líneas | Rol |
|---|---|---|
| `modelo.py` | 57 | Arquitectura: `Bloque` y `MiniGPT`. No tiene bloque `__main__`. |
| `preparar_datos.py` | 205 | Descarga y limpieza de subtítulos, tokenizador BPE, pares de diálogo, nombres y generación de charlas. No tiene bloque `__main__`; lo llama `entrenar.py`. |
| `preparar_tecnico.py` | 101 | Textos técnicos (Wikipedia y WPILib) para la etapa técnica. Se ejecuta a mano. |
| `entrenar.py` | 197 | Bucle de entrenamiento por tiempo, tres modos y guardado de pesos. |
| `chat.py` | 105 | Conversación en terminal, selección de tokens y manejo del nombre de la persona. |
| `evaluar.py` | 80 | Lista de preguntas de prueba y medida de aciertos aproximada. |
| `conversaciones.txt` | 444 líneas | Diálogos escritos a mano. Ver formato abajo. |
| `salida/*.pt`, `salida/tokenizador.json`, `salida/*.log`, `salida/evaluacion*.txt` | - | Resultados generados (ver la sección de datos). |

---

## modelo.py

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `VOCABULARIO` | `6000` | Tokens distintos. Debe coincidir con el tokenizador. |
| `CONTEXTO` | `96` | Tokens que la red mira como máximo (longitud de la secuencia). |
| `DIMENSION` | `256` | Tamaño del vector de cada token. |
| `CABEZAS` | `8` | Cabezas de atención. Cada cabeza tiene dimensión `256 / 8 = 32`. |
| `CAPAS` | `4` | Bloques Transformer. |
| `DROPOUT` | `0.1` | Dropout en la salida de la atención y en la red densa. |

El comentario del archivo indica que cambiar cualquiera de estas constantes obliga a entrenar de nuevo.

### class Bloque(nn.Module)

Un bloque de atención causal y una red densa, con normalización antes de cada subcapa (pre-norma).

| Atributo | Tipo | Descripción |
|---|---|---|
| `norma1`, `norma2` | `LayerNorm(256)` | Normas antes de la atención y de la red densa. |
| `qkv` | `Linear(256, 768)` | Proyección conjunta de consulta, clave y valor. |
| `salida` | `Linear(256, 256)` | Proyección de salida de la atención. |
| `densa` | `Sequential(Linear(256, 1024), GELU, Linear(1024, 256), Dropout(0.1))` | Red densa. |

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `atencion(x)` | `x`: (B, T, 256) | (B, T, 256) | Separa q, k, v en 8 cabezas y llama a `F.scaled_dot_product_attention(..., is_causal=True)`. Cada token solo mira los anteriores. Aplica dropout. |
| `forward(x)` | `x`: (B, T, 256) | (B, T, 256) | `x = x + atencion(norma1(x))`; `x = x + densa(norma2(x))`. Conexiones residuales. |

### class MiniGPT(nn.Module)

| Atributo | Descripción |
|---|---|
| `tokens` | `Embedding(6000, 256)`. Embedding de tokens. |
| `posiciones` | `Embedding(96, 256)`. Embedding de posición. |
| `bloques` | `Sequential` de 4 `Bloque`. |
| `norma` | `LayerNorm(256)` final. |

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `__init__()` | ninguno | - | Inicializa los embeddings con normal de desviación 0.02. |
| `forward(ids)` | `ids`: tensor (B, T) de enteros, T <= 96 | tensor (B, T, 6000) | `tokens(ids) + posiciones(arange(T))`, bloques, `norma`, y después `x @ tokens.weight.T`. |

Puntos de la arquitectura:

- Pesos atados: la salida usa la matriz de embeddings transpuesta. No hay capa lineal de salida separada.
- No hay dropout sobre los embeddings de entrada.
- Parámetros: unos 4.720.128 según el cálculo a mano (embeddings 1.536.000 + 24.576; cuatro bloques de 789.760; norma final 512). El script `entrenar.py` imprime el valor exacto.

---

## preparar_datos.py

Prepara los datos de la etapa 1 (subtítulos) y de la etapa 2 (diálogos y nombres). `entrenar.py` lo llama al inicio. Si ya existen `tokens.npy`, `pares.txt` y `tokenizador.json`, no hace nada.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `CARPETA` | carpeta de `chat_transformer/` | `Path`. |
| `SALIDA` | `chat_transformer/salida/` | Carpeta de resultados. |
| `DIALOGOS` | `<raíz>/datos/dialogos/` | Datos del módulo. |
| `SUBTITULOS` | `DIALOGOS / "es_parcial.txt.gz"` | Subtítulos descargados (80 MB). |
| `URL` | `https://object.pouta.csc.fi/OPUS-OpenSubtitles/v2018/mono/es.txt.gz` | Origen de los subtítulos (OPUS / OpenSubtitles). |
| `TOKENS` | `DIALOGOS / "tokens.npy"` | Todas las líneas codificadas, separadas por `TURNO`. |
| `PARES` | `DIALOGOS / "pares.txt"` | Pares pregunta-respuesta, separados por tabulador. |
| `ARCHIVO_NOMBRES` | `DIALOGOS / "nombres.txt"` | Nombres propios extraídos de los subtítulos. |
| `ARCHIVO_CONVERSACIONES` | `CARPETA / "conversaciones.txt"` | Diálogos escritos a mano. |
| `ARCHIVO_TOKENIZADOR` | `SALIDA / "tokenizador.json"` | Tokenizador entrenado. |
| `RELLENO`, `INICIO`, `TURNO` | `0`, `1`, `2` | Tokens especiales. |
| `ESPECIALES` | `["<relleno>", "<inicio>", "<turno>"]` | Tokens especiales en el mismo orden. |
| `NOMBRES` | lista fija de nombres comunes (Ana, Luis, María...) | Valores por defecto de la lista `@nombre`. |
| `DESCARTAR` | expresión regular | Filtra líneas con URL, marcas de subtítulos, corchetes y una lista de palabras malsonantes y sexuales. |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `leer_subtitulos()` | ninguno | generador de `str` | Si falta `SUBTITULOS`, lo descarga con cabecera `Range: bytes=0-79999999`. Lee el gzip por bloques de 1 MB con `zlib.decompressobj(31)`. Así tolera el archivo cortado. |
| `limpiar(linea)` | `linea`: `str` | `str` o `None` | Quita el guion inicial de diálogo y las comillas. Descarta la línea si mide menos de 2 o más de 120 caracteres, si coincide con `DESCARTAR`, si contiene `" - "`, si no tiene letras o si está toda en mayúsculas. |
| `preparar_datos()` | ninguno | `None` | Recorre los subtítulos. Forma pares: dos líneas con guion seguidas, o una pregunta seguida de algo que no es pregunta. Un par se guarda si la pregunta mide hasta 70 caracteres y la respuesta entre 4 y 70. Entrena un `Tokenizer` BPE (byte-level) con `lineas[::4]`, `vocab_size=VOCABULARIO`. Codifica todas las líneas, añade `TURNO` después de cada una y guarda `TOKENS` como `uint16`. Guarda `PARES` sin repetidos y el tokenizador. |
| `leer_nombres()` | ninguno | `list[str]` | Si no existe `ARCHIVO_NOMBRES`, lo crea. Busca palabras con mayúscula que no empiezan frase (precedidas de minúscula o coma y espacio), con al menos 8 apariciones, y con menos del 10 % de apariciones en minúscula. Descarta las que coinciden con `DESCARTAR`. |
| `leer_conversaciones()` | ninguno | `dict` con claves `"saludo"`, `"despedida"`, `"normal"` (listas de bloques) y `"listas"` (dict de listas `@`) | Lee `conversaciones.txt`. Los bloques se separan por líneas vacías. Una línea `[tipo]` cambia el tipo del bloque. `@clave: a | b` define una lista. `p:` y `r:` son turnos de la persona y de la respuesta; cada uno admite variantes separadas por `|`. Termina con `sys.exit` si un bloque tiene un número impar de turnos o si falta una lista usada como `{clave}`. |
| `informal(texto)` | `texto`: `str` | `str` | Con probabilidad 0.5 devuelve el texto igual. Si no: quita `¿` y `¡`, pasa a minúsculas, quita `?!.` al final (50 %) y quita acentos, conservando la `ñ` (60 %). |
| `variar(texto)` | `texto` | `str` | Con probabilidad 0.15 añade al principio una muletilla de `ANTES` y pasa la primera letra a minúscula. Con probabilidad 0.10 añade una de `DESPUES` al final si el texto termina en letra o número. |
| `elegir_bloque(bloques, listas)` | lista de bloques; dict de listas | `list[str]` | Elige un bloque (los que tienen `{...}` pesan el doble), elige un valor de cada lista y rellena los huecos. Con probabilidad 0.3 cambia `nombre` por uno de `NOMBRES`. Los turnos de la persona (índice par) pasan por `variar`; los de la respuesta solo ponen mayúscula inicial. |
| `conversacion_propia(grupos)` | `grupos`: salida de `leer_conversaciones` | `list[str]` | Charla al azar: saludo (30 %), entre 1 y 3 bloques normales y despedida (20 %). |

Constantes locales `ANTES` y `DESPUES`: listas de muletillas usadas por `variar`.

### Formato de conversaciones.txt

```
[saludo]
@nombre: Ana | Luis | María
p: hola | buenas
r: Hola {nombre}, ¿cómo estás?
```

- Un bloque es un conjunto de turnos alternados (persona, respuesta, persona...). Debe tener un número par de turnos.
- El tipo por defecto es `normal`. Los otros son `[saludo]` y `[despedida]`.
- Las listas `@clave` alimentan los huecos `{clave}`. El nombre `nombre` tiene una lista propia.
- El archivo actual tiene 9 cabeceras de tipo (6 `[saludo]` y 3 `[despedida]`); el resto de bloques es `normal`. Tiene 11 listas `@`.

---

## preparar_tecnico.py

Reúne texto técnico en español para la etapa técnica. Se ejecuta a mano, antes de `entrenar.py tecnico`.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `WIKIPEDIA` | `<raíz>/datos/wikipedia/` | Carpeta de los parquet. |
| `URL` | `https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/20231101.es/` | Copia de Wikipedia en español, versión 20231101. |
| `PARTES` | `13` | Archivos parquet (`train-XXXXX-of-00013.parquet`). |
| `TOKENS_TECNICOS` | `DIALOGOS / "tokens_tecnicos.npy"` | Salida. |
| `TERMINOS` | expresión regular | Términos de ingeniería (robots, motor, sensor, circuito, torque, soldadura, etc.). |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `es_tecnico(titulo, texto)` | título y texto del artículo | `bool` | Pide más de 800 caracteres. En los primeros 6000 caracteres, al menos 5 términos distintos de `TERMINOS` y una densidad mayor de 2 % de palabras. El parámetro `titulo` no se usa. |
| `parrafos(texto)` | `texto` | generador de `str` | Parte por líneas. Conserva los párrafos de 60 a 900 caracteres que terminan en `.`, `:` o `;` y no contienen `{ } \ | =`. |
| `textos()` | ninguno | generador de `str` | Descarga las partes que falten (con archivo `.parcial` y renombrado al final). Lee por lotes de 2000 filas. Para los artículos técnicos produce sus párrafos. Después importa `leer_traducciones` de `asistente_frc/indexar.py` y produce los párrafos de WPILib en español (mínimo 40 caracteres), cinco veces cada uno. |

Bloque principal: codifica los párrafos en lotes de 20 000 con `encode_batch`, añade `TURNO` a cada uno, baraja la lista de trozos con `np.random.default_rng(0)` y guarda `TOKENS_TECNICOS` como `uint16`.

### Salida registrada

`salida/corpus_tecnico.log` registra 1.972 artículos de Wikipedia, 4.370 párrafos de WPILib y 4.707.823 tokens técnicos.

---

## entrenar.py

Es el script principal de entrenamiento. Entrena por **tiempo de reloj**, no por número de pasos.

### Uso

```bash
python chat_transformer/entrenar.py            # completo: etapa 1 y etapa 2
python chat_transformer/entrenar.py tecnico    # etapa técnica y etapa 2
python chat_transformer/entrenar.py ajustar    # solo etapa 2
```

Cualquier otro argumento, o más de uno, termina con un mensaje de uso.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `TAMANO_LOTE` | `24` | Secuencias por lote en las etapas 1 y técnica. En la etapa 2 se usan `2 * TAMANO_LOTE = 48` charlas. |
| `MINUTOS_LENGUAJE` | `60` | Duración de la etapa 1. |
| `MINUTOS_TECNICO` | `40` | Duración de la etapa técnica. |
| `MINUTOS_AJUSTE` | `25` | Duración de la etapa 2. |
| `PARTE_PROPIA` | `0.6` | Proporción de charlas generadas a partir de `conversaciones.txt` en la etapa 2. El resto son pares de `PARES`. |
| `SEMILLA` | `42` | Semilla de `torch` y `random`. Los generadores de NumPy usan `default_rng(SEMILLA)`; los de validación, `default_rng(0)`. |
| `TOKENS_TECNICOS` | `DIALOGOS / "tokens_tecnicos.npy"` | Entrada de la etapa técnica. |
| `PESOS_LENGUAJE` | `salida/lenguaje.pt` | Salida de la etapa 1. |
| `PESOS_TECNICO` | `salida/lenguaje_tecnico.pt` | Salida de la etapa técnica. |
| `PESOS_CHAT` | `salida/chat.pt` | Salida final de la etapa 2. Lo usan `chat.py` y `asistente_frc`. |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `entrenar(modelo, crear_lote, evaluar, minutos, tasa, archivo)` | modelo; función que crea un lote `(x, y)`; función de evaluación; minutos; tasa base; ruta del archivo | `None` | Bucle principal. Usa `AdamW(lr=tasa, weight_decay=0.05)`. Calentamiento lineal de 200 pasos. Después la tasa sigue un coseno desde 1 hasta 0.05 veces `tasa`, según el tiempo transcurrido. Recorta la norma del gradiente a 1.0. Pérdida: `cross_entropy` con `ignore_index=RELLENO`. Cada 10 % del tiempo evalúa y guarda si mejora. Al final carga el mejor estado. |
| `evaluador(modelo, lotes)` | modelo; lista de lotes fijos | función sin parámetros que devuelve `float` | Pérdida media sobre los lotes, en modo `eval` y sin gradientes. |
| `lector(archivo)` | ruta a un `.npy` de tokens | tupla `(entrenamiento, validación)` de funciones `(rng, n)` | Abre el archivo con `mmap_mode="r"`. Usa el 99 % inicial para entrenamiento y el 1 % final para validación. Cada función devuelve `n` trozos de longitud `CONTEXTO + 1` en `int64`. |
| `separar(v)` | tensor (B, 97) | tupla `(x, y)` de (B, 96) | `x = v[:, :-1]`, `y = v[:, 1:]`. |
| `etapa_lenguaje(modelo)` | modelo | `None` | Etapa 1: `TOKENS`, 20 lotes de validación fijos, tasa `1e-3`, `MINUTOS_LENGUAJE`, archivo `PESOS_LENGUAJE`. |
| `etapa_tecnica(modelo)` | modelo | `None` | Etapa técnica: cada lote mezcla `TAMANO_LOTE - n` trozos técnicos con `n = TAMANO_LOTE // 3 = 8` de diálogos. Tasa `7e-4`, `MINUTOS_TECNICO`, archivo `PESOS_TECNICO`. |
| `etapa_ajuste(modelo, tokenizador)` | modelo; `Tokenizer` | `None` | Etapa 2. Ver abajo. Tasa `3e-4`, `MINUTOS_AJUSTE`, archivo `PESOS_CHAT`. |

### Etapa 2 en detalle

1. Lee `PARES`, los baraja con el `random` global y aparta 500 pares para validación.
2. Lee `conversaciones.txt` con `leer_conversaciones`.
3. Toma los nombres de `leer_nombres()` sin los de `NOMBRES_DE_PRUEBA` (de `evaluar.py`). De ellos reserva 300 para validar la copia de nombres nuevos y deja el resto para entrenar.
4. Función `armar(charlas)`: cada charla empieza con `INICIO`. Cada turno se codifica, y los de la persona (índice par) pasan por `informal`. Cada turno termina en `TURNO`. Se recorta a `CONTEXTO + 1` tokens y se rellena con `RELLENO`. Devuelve `(x, y)`.
5. Lote: 48 charlas. Cada una es una charla generada (probabilidad 0.6) o un par de `PARES`.
6. Validación: 10 lotes de 50 pares y 10 lotes de 50 charlas generadas con los nombres reservados.

### Detalles del entrenamiento

- Las etapas 1 y técnica usan secuencias de longitud fija (96) tomadas al azar de los tokens. No respetan los límites de línea.
- La etapa 2 respeta los turnos, pero las charlas largas se cortan a 97 tokens sin aviso.
- La pérdida se calcula sobre los 96 tokens de cada secuencia; los que son `RELLENO` no cuentan.
- La función `evaluador` no recalcula tras cada paso, sino solo al 10 %, 20 %... del tiempo.
- `weight_decay` se aplica a todos los parámetros, incluidas las normas y los sesgos. El código no lo distingue.

### Salida de los logs (registro del entrenamiento real)

| Archivo | Último punto guardado |
|---|---|
| `salida/entrenamiento.log` | Parece una ejecución de la etapa 1 (inferido del contenido): pérdida de validación 3.653 al final. |
| `salida/entrenamiento_tecnico.log` | Etapa técnica: pérdida de validación 2.238 al final. |
| `salida/entrenamiento_ajuste.log` | Etapa 2: pérdida de validación 2.246 al final. |

`entrenamiento.log` termina con `python 06_chat.py`, un comando que ya no existe. El mensaje de `entrenar.py` actual dice `python chat_transformer/chat.py`. El log viene de una versión anterior del script.

---

## chat.py

Conversación en la terminal con `salida/chat.pt`.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `TEMPERATURA` | `0.5` | Divide los puntajes antes del softmax. Más alto, más variado y menos preciso. |
| `MEJORES` | `20` | Solo se muestrean los 20 tokens con mayor puntaje. |
| `MAX_TOKENS` | `40` | Longitud máxima de una respuesta. Si se llega al límite, la respuesta se corta sin marca. |
| `COMODIN` | `"Ricardo"` | Nombre temporal que reemplaza el nombre real de la persona. |
| `PIDE_NOMBRE` | regex | Detecta preguntas como "cómo me llamo", "mi nombre", "quién soy". |
| `NO_SON_NOMBRES` | conjunto | Palabras que no se aceptan como nombre (muy, un, una, el...). |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `cargar()` | ninguno | `(modelo, tokenizador)` | Carga `PESOS_CHAT` en `MiniGPT` en modo `eval`. Termina con `sys.exit` si falta el archivo. |
| `buscar_nombre(historial)` | `historial`: lista de `str` alternando persona y respuesta | `str` o `None` | Mira solo los turnos de la persona (`historial[::2]`). Busca "me llamo", "mi nombre es", "me dicen" y "Soy" seguido de mayúscula y puntuación. Devuelve el último nombre encontrado. |
| `responder(modelo, tokenizador, historial)` | modelo; tokenizador; historial | `str` | Si hay nombre, cambia sus apariciones por `COMODIN` antes de generar, y restaura el nombre (con mayúscula inicial) después. Si la última frase pregunta por el nombre, usa un historial mínimo de tres turnos: presentación, saludo y la pregunta. |
| `generar(modelo, tokenizador, historial)` | modelo; tokenizador; historial | `str` | Genera token a token. Ver abajo. |

### Generación (`generar`)

1. Cada turno se codifica y se le añade `TURNO`.
2. Si el historial no cabe en `CONTEXTO - MAX_TOKENS - 1 = 55` tokens, se quitan los turnos más antiguos de dos en dos. Después se recorta la lista de tokens por la izquierda.
3. Se antepone `INICIO`.
4. En cada paso se calculan los puntajes del último token. `RELLENO` e `INICIO` nunca se eligen. En el primer paso tampoco se permite `TURNO`, para no dar respuestas vacías.
5. Se toman los 20 mejores, se divide entre `TEMPERATURA`, se aplica softmax y se muestrea con `torch.multinomial`.
6. Si sale `TURNO`, se termina. Si no, se añade el token y se repite hasta `MAX_TOKENS`.

### Bucle principal

Comandos: `/nuevo` reinicia el historial, `/salir` termina. Una línea vacía no hace nada. Ctrl+D o Ctrl+C terminan.

---

## evaluar.py

Mide el chat con frases que no están en `conversaciones.txt`.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `REPETICIONES` | `5` | Cada prueba se repite 5 veces, porque el muestreo es aleatorio. |
| `PRUEBAS` | dict de 6 grupos | Cada entrada es `(turnos, expresión_regular)`. Hay 26 pruebas en total, 130 respuestas. |
| `NOMBRES_DE_PRUEBA` | `{"Esteban", "Ximena", "Rodolfo", "Zoraida"}` | Nombres que no se usan para entrenar. Los excluye `etapa_ajuste`. |

Grupos: "Saludos y despedidas", "Ánimo", "Gustos y vida diaria", "Reconocer que no sabe", "Copiar el nombre" y "Recordar el nombre".

Bloque principal: importa `cargar` y `responder` de `chat.py`, fija `torch.manual_seed(0)`, ejecuta cada prueba y cuenta las respuestas que cumplen la expresión regular. Imprime el resultado por grupo y el total.

### Resultados guardados

| Archivo | Total |
|---|---|
| `salida/evaluacion_antes.txt` | 14/130 (11 %) |
| `salida/evaluacion_despues.txt` | 81/130 (62 %) |
| `salida/evaluacion_v3.txt` | 78/130 (60 %) |
| `salida/evaluacion_v3_nombres.txt` | 110/130 (85 %) |

Estos archivos no los escribe ningún script. Probablemente se guardaron con redirección de la terminal. No dicen qué pesos ni qué versión del código se usaron, así que no se pueden comparar con certeza.

La medida es aproximada: solo mira si la respuesta contiene una palabra esperada. No evalúa la calidad del texto.

---

## Flujo de datos

```
OPUS (80 MB, subtítulos)                 Wikipedia (parquet)     WPILib (asistente_frc)
  -> leer_subtitulos -> limpiar               -> es_tecnico, parrafos   -> leer_traducciones
  -> tokenizador BPE (6000)                   -> tokens_tecnicos.npy   <-+
  -> tokens.npy, pares.txt, tokenizador.json
  -> leer_nombres -> nombres.txt
conversaciones.txt -> leer_conversaciones

entrenar.py
  etapa 1: tokens.npy            -> lenguaje.pt
  etapa técnica: tokens_tecnicos + tokens.npy -> lenguaje_tecnico.pt
  etapa 2: pares + charlas       -> chat.pt

chat.py / evaluar.py / asistente_frc: cargan chat.pt + tokenizador.json
```

Archivos que ningún script lee: `salida/chat_v2.pt` y `salida/chat_anterior.pt`. Sus nombres sugieren versiones anteriores de `chat.pt`, pero el código no lo dice.

## Cómo se ejecuta

```bash
python chat_transformer/entrenar.py               # cerca de hora y media; descarga 80 MB
python chat_transformer/preparar_tecnico.py       # opcional; descarga Wikipedia (13 parquet)
python chat_transformer/entrenar.py tecnico       # etapa técnica (40 min) y etapa 2
python chat_transformer/entrenar.py ajustar       # etapa 2 sobre lenguaje_tecnico.pt, o lenguaje.pt si no existe
python chat_transformer/chat.py
python chat_transformer/evaluar.py
```

Notas:

- `entrenar.py` llama a `preparar_datos()` antes de cualquier modo. Por eso la primera ejecución descarga los subtítulos y crea el tokenizador.
- Para `tecnico` hacen falta `lenguaje.pt` (etapa 1) y `tokens_tecnicos.npy` (de `preparar_tecnico.py`). Si falta el segundo, termina con un mensaje. Si falta el primero, también termina.
- Para `ajustar` hace falta `lenguaje.pt` o `lenguaje_tecnico.pt`.
- `chat.py` y `evaluar.py` necesitan `chat.pt`.

## Dependencias

| Biblioteca | Uso |
|---|---|
| `torch` | Modelo, entrenamiento, muestreo. |
| `tokenizers` (Hugging Face) | Entrenamiento y uso del BPE. |
| `numpy` | Tokens en disco (`.npy`), muestreo de trozos. |
| `pyarrow` | Lectura de los parquet de Wikipedia (`preparar_tecnico.py`). |

Módulos del proyecto:

- `entrenar.py` importa `evaluar` (`NOMBRES_DE_PRUEBA`), `modelo` y `preparar_datos`.
- `chat.py` importa `entrenar` (`PESOS_CHAT`), `modelo` y `preparar_datos`.
- `preparar_datos.py` importa `modelo` (`VOCABULARIO`).
- `preparar_tecnico.py` importa `preparar_datos` y, desde `asistente_frc/indexar.py`, `leer_traducciones`. Es la única dependencia de este módulo hacia `asistente_frc`. Ese archivo importa `bs4` al cargarse.
- `evaluar.py` importa `chat` solo en su bloque `__main__`.
- `asistente_frc` importa `chat` (para `cargar` y `responder`) y `preparar_datos` (para `leer_conversaciones`).

## Limitaciones y detalles

- El entrenamiento para por tiempo. Dos máquinas más lentas dan modelos distintos, porque cada una hace menos pasos.
- Las etapas tienen una tasa de aprendizaje y un número de minutos fijos en el código. No hay parada temprana.
- El modelo es pequeño (unos 4,7 millones de parámetros) y los datos son ruidosos: los subtítulos no son diálogos reales. Los resultados de `evaluar.py` (entre 60 % y 85 % según el archivo) muestran respuestas irregulares.
- En la etapa 2, el lote es de `2 * TAMANO_LOTE` charlas, no de secuencias de longitud fija.
- `informal` y `variar` son parte del aumento de datos. Cambian la forma de escribir, no el significado. Sirven para no depender de una sola escritura.
- `DESCARTAR` filtra malas palabras y contenido sexual con una lista fija. Su cobertura no está evaluada.
- Al recortar la charla de `chat.py`, la memoria del modelo es de unos 55 tokens. Las charlas largas pierden turnos antiguos.
- `responder` depende de `buscar_nombre`. Si el nombre se dice de forma distinta a las expresiones que reconoce, el modelo puede confundirlo.
- Si la persona nombra a otra persona (una mascota, un amigo), el modelo puede confundirlo. El código lo trata solo en el caso de la pregunta por el nombre.
- `es_tecnico` recibe un parámetro `titulo` que no usa.
- `preparar_tecnico.py` descarga Wikipedia completa (13 archivos); el código no revisa el tamaño total antes de empezar.
- No hay pruebas automáticas. La calidad se mide con `evaluar.py`, y sus resultados dependen de la semilla y del muestreo.
