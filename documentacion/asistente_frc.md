# asistente_frc

## Propósito

Este módulo es un asistente de consola para FIRST Robotics Competition. Cada mensaje se envía a uno de tres destinos. Una pregunta técnica se responde con fragmentos de la documentación oficial, citados con su dirección. Un mensaje de charla lo contesta el mini-GPT de `chat_transformer`. Lo que no se encuentra en la documentación se declara como desconocido. Las explicaciones en español (Gemma 4 E2B) y los ejemplos de código de GitHub son opcionales.

`web.py` (la página web) se describe al final, en "Página web".

## Mapa de archivos

| Archivo | Líneas | Rol | Se ejecuta |
|---|---|---|---|
| `fuentes.py` | 145 | Descarga la documentación (WPILib, REV, Game Manual 0, PhotonVision, CTRE, PathPlanner, Limelight) y la lee página por página. | Sí, solo por `indexar.py` |
| `indexar.py` | 303 | Convierte las páginas en fragmentos, añade traducciones oficiales y crea los vectores. | Sí: `python asistente_frc/indexar.py` |
| `buscador.py` | 334 | Búsqueda por significado, BM25 y fusión RRF. Ejemplos de código por página. | No (lo usan los demás) |
| `explicador.py` | 213 | Explicación con Gemma, comprobación de respaldo y tablas originales. | No |
| `ejemplos.py` | 282 | Descarga 18 proyectos de GitHub y busca archivos de código. | Sí: `python asistente_frc/ejemplos.py` (opcional) |
| `asistente.py` | 341 | Bucle de consola y decisión del destino. | Sí: `python asistente_frc/asistente.py` |
| `descargar_modelo.py` | 36 | Descarga el GGUF de Gemma (2,6 GB) y comprueba su SHA-256. | Sí (opcional) |
| `evaluar_buscador.py` | 119 | Preguntas de prueba con la página correcta esperada. | Sí |
| `evaluar_codigo.py` | 41 | Comprueba de qué página sale el código al pedir un ejemplo. | Sí |
| `evaluar_seguidas.py` | 61 | Casos de preguntas seguidas con la pregunta completa esperada. | Sí |
| `web.py` | 1197 | Página web para la red privada. | Sí: `python asistente_frc/web.py` |
| `verificadas.py` | 126 | Respuestas verificadas por los mentores: guardarlas, buscarlas y mostrarlas. | Sí: `python asistente_frc/verificadas.py` (comprobación) |
| `opiniones.py` | 105 | Guarda y resume las opiniones de la página: útil, no útil (con motivo) y sugerencias. | Sí |
| `evaluar_explicaciones.py` | 32 | Imprime explicaciones de 12 preguntas para revisarlas a mano. | Sí |
| `salida/` | - | Índices y vectores generados (ver la sección de datos). | - |

---

## Recorrido de una pregunta

```
Asistente.responder(texto)
 |
 |-- completar(texto): si depende de la pregunta anterior, Gemma la completa
 |
 |-- Verificadas.buscar(texto): si una respuesta de mentor es casi igual (>= 0.96), se muestra y termina
 |
 |-- ¿Menciona "github", o pide código y además menciona equipos, fabricantes, oficial, proyectos...?
 |     y existe el índice de GitHub -> responder_con_github(texto) -> BuscadorEjemplos.buscar -> ver -> explicar
 |
 |-- decidir(buscador, texto, cantidad)
 |     Buscador.buscar(texto, cantidad)
 |       1. codificar la pregunta con e5 ("query: ...")  -> similitud coseno con cada fragmento
 |       2. BM25 sobre ampliar(texto) (expresiones y glosario español -> inglés)
 |       3. BM25 solo sobre los títulos de sección
 |       4. fusión RRF: 1/(20 + puesto semántico) + 0.5/(20 + puesto BM25) + 0.45/(20 + puesto título)
 |       5. si nombra un producto: también busca sin el nombre y castiga otros productos (x0.3)
 |       6. bono 1.3 a la introducción si la pregunta es una definición
 |       7. una sección por resultado; el último puesto puede ser un vecino de la misma página
 |     reglas de destino (ver abajo)
 |
 |-- (si había una verificada parecida, 0.92-0.96, se muestra antes de lo siguiente salvo en charla)
 |-- destino "charla"        -> chat.responder (mini-GPT)
 |-- destino "desconocido"   -> mensaje fijo
 |-- pregunta de reglamento  -> remite al manual oficial (ver "Reglamento")
 |-- destino "documentos"    -> responder_con_documentos
 |        |-- si pide código y hay explicador: Buscador.buscar_codigo por lenguaje
 |        |-- si hay explicador:
 |        |      Explicador: Gemma resume los fragmentos [1], [2], ... (streaming)
 |        |      filas_originales: filas de tablas copiadas del fragmento original
 |        |      fuentes con dirección
 |        |      sin_respaldo: números, colores y nombres de código no citados
 |        |-- si no:
 |        |      muestra el fragmento 0 completo y los demás resumidos
 |        |-- si pide código y hay índice de GitHub: listar_ejemplos
 |        |-- si nombra Limelight: enlace a la búsqueda de su documentación web
 |        |-- enlace de búsqueda en Chief Delphi
```

### Reglas de destino (`decidir`)

Sea `documentos` la similitud coseno máxima con los fragmentos, y `charla` la máxima con las frases de ejemplo de la charla.

| Orden | Condición | Destino |
|---|---|---|
| 1 | La pregunta cambia al usar el glosario (`ampliar(p) != p`) y parece una pregunta (`PREGUNTA`), y `documentos >= 0.79` | `documentos` |
| 2 | `charla >= 0.90` y `charla > documentos + 0.04` | `charla` |
| 3 | `documentos >= 0.81` | `documentos` |
| 4 | Ninguna de las anteriores | `desconocido` |

Después de `decidir`, si el destino es `charla` pero el texto contiene la palabra "código", el destino pasa a `documentos`.

### Ejemplos de GitHub (`responder_con_github`)

1. Se busca con `BuscadorEjemplos.buscar` en el lenguaje actual. Si no hay resultados, se prueban los otros lenguajes de `LENGUAJES`.
2. Se muestra el primero con `ver` (código y explicación, si está activa).
3. `listar_ejemplos` lista los demás y el enlace de búsqueda en GitHub.
4. Con `/ver N` se muestra el ejemplo N. `/ver N completo` muestra el archivo entero, sin explicación.

---

## fuentes.py

Descarga solo de sitios que permiten su uso. El docstring indica la licencia y el `robots.txt` revisados en diciembre de 2026. Quedan fuera Chief Delphi y AndyMark (`ai-train=no`), FRCDesign.org, The Thrifty Bot y la documentación web de Limelight (sin licencia indicada), Onshape (sus términos prohíben el acceso automático), las lecciones de LearnFRC (los términos prohíben el scraping; se usa su glosario de GitHub) y firstinspires.org (prohíbe descargas automáticas).

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `DATOS` | `<raíz>/datos/frc` | Carpeta de descargas. |
| `PAUSA` | `0.3` | Segundos entre páginas. |
| `WPILIB` | dict: archivo -> (dirección, ZIP) | `wpilib-2027.zip` (docs.wpilib.org, software) y `frcdocs-2027.zip` (frcdocs.wpilib.org: hardware, Systemcore, primeros pasos). |
| `REV` | `https://docs.revrobotics.com/` | Documentación de REV, en Markdown. |
| `GITBOOK` | dict: nombre -> (dirección, mapa del sitio, secciones o `None`) | "REV Robotics" (solo `ion-build/`, `ion-control/`, `brushless/`, `revlib/`, `frc-kickoff-concepts/`, `rev-crossover-products/`, `docs/ion/`) y "West Coast Products" (`https://docs.wcproducts.com/welcome/`, todo). |
| `LEARNFRC` | (repositorio, commit) | Glosario de LearnFRC en un commit fijo. |
| `DOCUMENTOS` | `datos/frc/Documentos del equipo` | Archivos descargados a mano. |
| `SPHINX` | dict: nombre -> (dirección, regex de páginas que se omiten) | "Game Manual 0" (`https://gm0.org/en/latest/`) "PhotonVision" (`https://docs.photonvision.org/en/latest/`) y "CTR Electronics (CC BY-NC-ND)" (`https://v6.docs.ctr-electronics.com/en/stable/`). |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `bajar(url)` | `url` | `bytes` | Pedido con `User-Agent: proyecto-educativo-frc/1.0` y tiempo límite de 60 s. |
| `bajar_paginas(carpeta, paginas)` | carpeta; dict `{nombre: url}` | `None` | Descarga cada página que no exista. Si hay error de red, imprime un aviso y sigue. Espera `PAUSA` entre pedidos. |
| `descargar()` | ninguno | `None` | (1) Los dos ZIP de `WPILIB`. (2) `bajar_gitbook` (REV y WCP): lee el mapa del sitio, sigue los mapas y baja cada página con extensión `.md`. El nombre de archivo cambia `/` por `__`. (3) Sitios Sphinx: lee la lista `docnames` de `searchindex.js`. (4) `bajar_pathplanner`: Markdown del repositorio, en un commit fijo. (5) `bajar_limelight`: `LimelightHelpers.java`, en un commit fijo. (6) `bajar_learnfrc`: `glossary-data.ts`. Cada fuente terminada deja un archivo `.completa` en su carpeta, así que añadir una no obliga a repetir las demás. |
| `leer()` | ninguno | generador de `(fuente, dirección, formato, contenido)` | WPILib: entradas `.html` de `docs/` excepto `docs/contributing/`, `docs/legal/` y `docs/beta/`; omite las páginas de redirección (`http-equiv="refresh"`) y las rutas ya leídas del primer ZIP. REV, WCP y PathPlanner: `.md` (omite las "Page Not Found" de GitBook). LearnFRC: un fragmento de formato `"texto"` por término, con `glosario_learnfrc`. Al final, `leer_documentos()`. Sitios Sphinx: `.html`. Limelight: `LimelightHelpers.java`, formato `"java"`. El orden es alfabético. |

| `leer_documentos()` | ninguno | generador | Lee `DOCUMENTOS`: PDF (con `pypdf`, una entrada por página, dirección `#page=N`), HTML (sin menús ni scripts), Markdown y texto. `fuentes.txt` da título y dirección: `archivo | título | url`. Sin dirección usa `documento:<archivo>`. |

Bloque principal: llama a `descargar()`.

---

## indexar.py

Convierte cada página en fragmentos de búsqueda y calcula los vectores. Se ejecuta una vez y de nuevo cada vez que cambian las fuentes.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `VERSION` | `"2027"` | Alguna página de WPILib debe decir "2027 Overview" (en el menú). Si ninguna lo dice, termina con error. |
| `MAX_PALABRAS` | `180` | Tamaño máximo de un fragmento, en palabras. |
| `OMITIR` | regex | Omite páginas de error, índices, búsqueda, el "game-breakdown" de temporadas anteriores y las listas de piezas de WCP (`kit-contents`). |
| `AMBIGUOS` | conjunto de `(url, ruta)` | Un caso concreto (motores NEO) cuyos datos no dicen de qué motor son. Se descarta. |
| `TRADUCCIONES` | `https://codeload.github.com/wpilibsuite/wpilib-docs-translations/tar.gz/refs/heads/main` | Traducciones oficiales de WPILib (archivos `.po`). |

### Funciones de extracción

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `limpio(nodo)` | nodo HTML | `str` | Texto del nodo con espacios normalizados y sin espacio antes de `.,;:)]` ni después de `([`. |
| `leer_tabla(tabla)` | `<table>` | `list[list[str]]` | Filas con celdas `td` y `th`. |
| `filas_de_tabla(filas)` | lista de filas | generador de `str` | Rellena celdas vacías iniciales con la fila de arriba (celdas combinadas). Si la tabla tiene más de 2 columnas, escribe cada valor como `"Título: valor"`. Así "Stall Torque 3.6 4.21" dice a qué motor corresponde cada valor. |
| `bloques(nodo, lenguaje="")` | nodo HTML | generador de `(tipo, contenido, lenguaje)` | Recorre una sección. Tipo `"codigo"` para `<pre>`; `"texto"` para párrafos, listas, tablas y términos. Las pestañas de Sphinx (`sphinx-tabs`, `sd-tab-set`) guardan el nombre de la pestaña como lenguaje. Las subsecciones se procesan aparte. |
| `fragmentar_html(fuente, url, html)` | fuente; dirección; HTML | generador de fragmentos | Usa `articleBody`, `role=main` o `<article>`. Para cada `<section>`, la ruta es la cadena de títulos. La URL lleva el `#id` de la sección. |
| `fragmentar_md(fuente, url, md)` | fuente; dirección; Markdown | generador de fragmentos | Lee los encabezados `#` a `#####` para la ruta. Pasa las tablas HTML a formato de barras. Los bloques de código van a `codigo`. |
| `fragmentar_texto(fuente, url, (título, texto))` | texto plano | generador de fragmentos | Para PDF, HTML guardado y el glosario. Junta las líneas cortadas hasta un signo final y agrupa los párrafos. |
| `fragmentar_java(...)` | código de LimelightHelpers | generador de fragmentos | Un fragmento por método público estático, con su Javadoc o su nombre separado en palabras. Omite las funciones internas. |
| `agrupar(base, partes)` | dict base; partes `(tipo, contenido, lenguaje)` | generador de fragmentos | Junta texto hasta `MAX_PALABRAS`. Un párrafo más largo se corta por frases. Descarta secciones con menos de 10 palabras y sin código. |
| `limpiar_md(linea)` | `str` | `str` | Quita imágenes, enlaces (deja el texto), etiquetas HTML y negritas. |
| `normal(texto)` | `str` | `str` | Solo letras y números en minúscula. Se usa para comparar textos con la traducción. |
| `marcas_fuera(texto)` | `str` | `str` | Quita las marcas de reStructuredText de la traducción. |
| `leer_traducciones()` | ninguno | `dict` `{texto inglés normalizado: texto en español}` | Descarga el `.tar.gz` de traducciones si falta. Lee los `.po` de `/locale/es/`. Ignora entradas `fuzzy` y las que son iguales en ambos idiomas. Es la función que importa `preparar_tecnico.py`. |

### Fragmento

Cada fragmento es un dict con:

| Clave | Contenido |
|---|---|
| `fuente` | `"WPILib"`, `"REV Robotics"`, `"Game Manual 0"`, `"PhotonVision"`, `"CTR Electronics (CC BY-NC-ND)"`, `"PathPlanner"` o `"Limelight"`. |
| `ruta` | Títulos de la sección separados por `" > "`. |
| `url` | Dirección de la página, con `#id` si es HTML. |
| `texto` | Párrafos separados por saltos de línea. Las listas empiezan con `- `. |
| `codigo` | Lista de `[lenguaje, contenido]`. |
| `espanol` | Solo en WPILib, si al menos el 80 % de los caracteres tiene traducción oficial. Es el texto con esas traducciones. |

### Bloque principal

1. `fuentes.descargar()` y `leer_traducciones()`.
2. Para cada página de `fuentes.leer()`: descarta lo que `OMITIR` marque y verifica la versión 2027. Fragmenta según el formato. Añade `espanol` cuando corresponde.
3. Quita duplicados por `(ruta, texto, codigo)`.
4. Calcula el vector de `texto_indexable` (ruta y texto, sin código) para cada fragmento. Reutiliza los vectores de la última ejecución cuando el texto no cambió.
5. Calcula los vectores de `frases_de_charla()` con prefijo `query`.
6. Guarda `vectores.npy`, `vectores_charla.npy` y `fragmentos.json`.

---

## buscador.py

Es la parte de búsqueda. Tiene dos ideas: búsqueda por significado con e5 y búsqueda por palabras con BM25. Las combina con RRF.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `SALIDA` | `asistente_frc/salida/` | Carpeta de índices. |
| `FRAGMENTOS` | `SALIDA / "fragmentos.json"` | Fragmentos. |
| `VECTORES` | `SALIDA / "vectores.npy"` | Un vector por fragmento. |
| `VECTORES_CHARLA` | `SALIDA / "vectores_charla.npy"` | Un vector por frase de charla. |
| `MODELO` | `"intfloat/multilingual-e5-small"` | Modelo de embeddings multilingüe, licencia MIT. |
| `REVISION` | `"614241f622f53c4eeff9890bdc4f31cfecc418b3"` | Revisión fija del modelo. |
| `GLOSARIO` | dict español -> términos en inglés | Por ejemplo "engran" -> "gear gears gearbox ratio", "naranja" -> "orange". |
| `LENGUAJES` | `{"java": ("java",), "python": ("python", "py"), "c++": ("c++", "cpp")}` | Prefijos con los que la documentación nombra cada lenguaje. |
| `PIDE_CODIGO` | regex | Detecta "código", "ejemplo", "implementar", "sintaxis", "programar"... Excluye "código de luz/color/error/parpadeo". |
| `RELLENO` | regex | Palabras de la pregunta que no dicen de qué tema se trata ("explica", "muéstrame", "usar", "código", etc.). |
| `EXPRESIONES` | dict regex -> inglés | Expresiones que no se traducen palabra por palabra: "límite de corriente" -> "stator supply current limits", "fin de carrera" -> "limit switch". |
| `PRODUCTOS` | dict nombre -> regex | Productos que es fácil confundir (Talon FX y Kraken, Talon SRX, SPARK MAX, NEO, CANcoder, Pigeon, Limelight, PathPlanner...). |
| `DE_CTRE`, `DE_REV` | conjuntos | Productos de cada marca, para no mezclar su documentación. |
| `PESO_TITULO` | `0.45` | Peso del BM25 de títulos en la fusión. Se eligió probando 0, 0.3, 0.45 y 0.6 con `evaluar_buscador.py`. |

### Funciones y clases

| Elemento | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `palabras(texto)` | `str` | `list[str]` | Palabras en minúscula. Además separa identificadores: `PIDController` da `pidcontroller`, `pid` y `controller`. |
| `ampliar(consulta)` | `str` | `str` | Quita acentos. Traduce `EXPRESIONES`. Por cada palabra con entrada en `GLOSARIO`, añade los términos en inglés. Las claves cortas (4 letras o menos) exigen palabra exacta o plural; "red" no coincide con "reducir". |
| `texto_indexable(f)` | fragmento | `str` | `ruta + "\n" + texto`. |
| `productos(texto)` | `str` | `set` | Claves de `PRODUCTOS` que aparecen en el texto. |
| `es_de_otro(f, pedidos)` | fragmento; productos de la pregunta | `bool` | El fragmento no menciona ningún producto pedido y, o bien su título nombra otro producto, o bien es de la otra marca (REV frente a CTRE). |
| `frases_de_charla()` | ninguno | `list[str]` | Frases de ejemplo de `chat_transformer/conversaciones.txt`, tres veces cada una, con los huecos rellenados con semilla 0. Importa `preparar_datos` desde `chat_transformer`. |
| `codigo_en(f, lenguaje)` | fragmento; clave de `LENGUAJES` | `list[str]` | Bloques de código del fragmento cuyo nombre empieza con un prefijo del lenguaje. |

#### class Codificador

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `__init__()` | ninguno | - | Carga el tokenizador y el modelo de `MODELO` con `REVISION`. Silencia el progreso de `transformers`. |
| `__call__(textos, tipo, lote=16)` | lista de `str`; `"query"` o `"passage"`; tamaño de lote | `np.ndarray` (n, d), normalizado | Antepone `"query: "` o `"passage: "`. Trunca a 512 tokens. Promedio de la última capa con máscara de atención y normalización L2. Ordena por longitud para reducir relleno y devuelve el orden original. |

#### class BM25

`BM25(textos, k=1.5, b=0.75)`. Precalcula, por palabra, los índices de los textos donde aparece y su peso. Peso = `rareza * veces * (k + 1) / (veces + k * (1 - b + b * largo / largo_medio))`, con `rareza = log(1 + (N - n + 0.5) / (n + 0.5))`.

| Método | Parámetros | Devuelve |
|---|---|---|
| `__call__(consulta)` | `str` | `np.ndarray` (N,) de puntajes |

#### class Buscador

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `__init__()` | ninguno | - | Carga fragmentos, vectores y el codificador. Si falta un índice, termina con `sys.exit`. Marca la "introducción" de cada fragmento (los que no tienen `" > "` en la ruta). |
| `puntuar(pregunta)` | `str` | `(puntos, vector, parecido, por_palabras)` | `parecido` = coseno con cada fragmento. `puntos` = `1/(20 + puesto semántico)` + `0.5/(20 + puesto BM25)` si BM25 > 0. BM25 se calcula sobre `ampliar(pregunta)`. Se suma `PESO_TITULO/(20 + puesto)` de un BM25 solo con los títulos (`ruta`). Si la pregunta nombra un producto (`PRODUCTOS`), el parecido se promedia con el de la pregunta sin ese nombre, y los fragmentos de otro producto o marca (`es_de_otro`) se multiplican por 0.3. |
| `buscar(pregunta, cantidad=3)` | `str`; cantidad | `(elegidos, max_parecido, max_charla)` | Ordena por `puntos` y no repite una sección (`url + ruta`). Cada resultado es el fragmento con un campo extra `parecido` (similitud coseno). Para definiciones ("qué es", "para qué sirve") multiplica la introducción por 1.3. Si `cantidad > 3`, el último puesto se reemplaza por el fragmento de mayor BM25 de otra sección de las mismas páginas, si existe. En preguntas "¿cómo...?" prefiere un vecino con código, ordenado por puntos. Excluye vecinos de otro producto. |
| `buscar_codigo(pregunta, lenguaje, cantidad=4)` | `str`; clave de `LENGUAJES`; máximo de ejemplos | `list[dict]` o `[]` | Toma las páginas de los 12 fragmentos más relevantes para el tema y elige la que tenga más puntaje en su mejor sección y en la media de sus 3 mejores ejemplos. De esa página toma hasta `cantidad` fragmentos con código en el lenguaje, en su orden. Añade al final el fragmento más relevante para "qué es <tema>" si su sección no está ya. Devuelve `[]` si ninguna página tiene código en ese lenguaje. |

---

## explicador.py

Pide a un modelo local que resuma los fragmentos en español. Tiene dos comprobaciones para detectar errores.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `ARCHIVO_MODELO` | `<raíz>/datos/modelos/gemma-4-E2B-it-qat-UD-Q4_K_XL.gguf` | Modelo cuantizado a 4 bits. |
| `FRAGMENTOS_A_EXPLICAR` | `5` | Fragmentos que se pasan al modelo cuando las explicaciones están activas. |
| `PALABRAS_POR_FRAGMENTO` | `220` | Palabras por fragmento; el corte es por líneas completas (`recortar`). |
| `MAX_TOKENS` | `800` | Límite de tokens de salida. |
| `INSTRUCCIONES` | texto | Reglas: usar solo los fragmentos, citar `[n]`, sin LaTeX, máximo 150 palabras. Si responden en parte, explicar lo que dicen y aclarar qué falta; si no dicen nada, frase exacta. |
| `INSTRUCCIONES_SEGUIDA` | texto | Para completar preguntas seguidas, con cinco ejemplos. |
| `INSTRUCCIONES_CODIGO` | texto | Se añade si hay ejemplos de código: no repetir el código, explicar cada ejemplo en orden. |
| `INSTRUCCIONES_PROYECTO` | texto | Para un ejemplo de GitHub: una frase, 3 a 5 puntos, máximo 130 palabras. No recitar constantes. |
| `COLORES` | dict español -> inglés | Colores de FRC para la comprobación de respaldo. |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `recortar(texto, palabras)` | `str`; número | `str` | Corta por líneas completas al llegar al límite de palabras. |
| `texto_fuente(f, lenguaje=None)` | fragmento; prefijo de lenguaje | `str` | Usa `espanol` si existe, o `texto`. Añade hasta 12 líneas del primer bloque de código del lenguaje. |
| `encargo_de_codigo(fragmentos, lenguaje)` | fragmentos; tupla de prefijos | `str` | Pide un párrafo por cada fragmento con código, para que el modelo no se quede en el primero. |
| `construir_mensajes(pregunta, fragmentos, lenguaje=None, con_codigo=False)` | pregunta; fragmentos; lenguaje; bandera | `list[dict]` (formato de chat) | Si el primer fragmento tiene `proyecto`, usa `INSTRUCCIONES_PROYECTO` con el primer bloque de código. Si no, `INSTRUCCIONES` (+ `INSTRUCCIONES_CODIGO` si `con_codigo`) y los fragmentos numerados `[1]`, `[2]`... Si la pregunta nombra Kraken, Falcon o Talon FX, recuerda al modelo que esos motores llevan un Talon FX y que Phoenix 6 vale para todos. |
| `colores(texto)` | `str` | `set` de `(palabra, inglés)` | Colores en español del texto, por raíz y terminación. |
| `filas_originales(explicacion, pregunta, fragmentos, maximo=8)` | explicación; pregunta; fragmentos | lista de `(índice, ruta, fila)` | Filas de tablas (con `" | "`) que comparten palabras con la pregunta (peso 3 si están en la primera celda), con números de la explicación (peso 2) o con palabras de la pregunta (peso 1). Devuelve las que suman 2 o más, hasta `maximo`. Las copia sin cambios. |
| `numeros(texto)` | `str` | `set` de `str` | Números. Convierte la coma decimal en punto. |
| `nombres_de_codigo(texto)` | `str` | `set` de `str` | Identificadores en camelCase o PascalCase. |
| `sin_respaldo(explicacion, pregunta, fragmentos)` | explicación; pregunta; fragmentos | `list[str]` | Divide cada párrafo en frases y toma los fragmentos que cita cada una; una frase sin cita usa la siguiente cita del párrafo o, si no hay, la anterior. Busca sus números, colores y nombres de código en esos fragmentos. Sin ninguna cita en el párrafo, compara con todos. Devuelve los datos que no aparecen en la fuente citada, sin repetidos. |

#### class Explicador

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `__init__()` | ninguno | - | Carga el GGUF con `llama_cpp.Llama(ARCHIVO_MODELO, n_ctx=6144, n_threads=4, verbose=False)`. |
| `__call__(pregunta, fragmentos, lenguaje=None, con_codigo=False)` | igual que `construir_mensajes` | generador de `str` | `create_chat_completion` con `temperature=0.2`, `top_p=0.9`, `max_tokens=800`, `stream=True`. Quita los signos `$` que a veces escribe. Si termina por longitud, añade un aviso de respuesta recortada. |
| `completar(anterior, pregunta)` | dos `str` | `str` | Completa una pregunta seguida con `INSTRUCCIONES_SEGUIDA` y `temperature=0`. Ante una respuesta rara, devuelve la pregunta original. |

---

## ejemplos.py

Busca código en proyectos de GitHub, de forma local. Es opcional.

### Proyectos

`PROYECTOS` es una lista de tuplas `(tipo, autor, repositorio, commit, licencia, carpetas)`. Cada proyecto está fijado a un commit. Hay 18 proyectos:

| Tipo | Autor | Repositorio | Licencia | Carpetas descargadas |
|---|---|---|---|---|
| oficial | WPILib | `wpilibsuite/allwpilib` | BSD-3-Clause | `wpilibjExamples/src/main`, `wpilibcExamples/src/main` |
| oficial | RobotPy | `robotpy/examples` | BSD-3-Clause | todo |
| fabricante | REV Robotics | `REVrobotics/REVLib-Examples` | BSD-3-Clause | `Java`, `C++` |
| fabricante | REV Robotics | `REVrobotics/MAXSwerve-Java-Template` | BSD-3-Clause | `src` |
| fabricante | Limelight | `LimelightVision/limelightlib-wpijava` y `limelightlib-wpicpp` | MIT | todo |
| fabricante | PhotonVision | `PhotonVision/photonvision` | MIT | tres carpetas `photonlib-*-examples` |
| equipo | Equipo 6328 | `Mechanical-Advantage/RobotCode2026Public` | MIT | `src` |
| equipo | Equipo 5000 | `hammerheads5000/2026Rebuilt` | MIT | `src` |
| equipo | Equipo 694 | `StuyPulse/StuyPlus-2026` | MIT | `src` |
| equipo | Equipo 4915 | `Spartronics4915/2026-Rebuilt` | MIT | `src` |
| equipo | Equipo 2910 | `FRCTeam2910/2026CompetitionRobot-Public` | MIT | `src` |
| equipo | CurtinFRC | `CurtinFRC/2026-Rebuilt` | MIT | `src` |
| equipo | Equipo 1540 | `flamingchickens1540/robot2026` | MIT | `src` |
| equipo | Equipo 4533 | `4533-phoenix/frc-2026-robot` | BSD-3-Clause | `src` |
| equipo | Equipo 4593 | `RapidAcceleration-4593/2026RapidAcceleration` | BSD-3-Clause | `src` |
| equipo | Equipo 6622 | `stan-robotix-6622/2026-StanRobotix-FRC` | MIT | todo |
| equipo | Equipo 6722 | `LED-Robotics/Rebuilt-6722` | MIT | `src` |


### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `DATOS` | `<raíz>/datos/frc/github` | Un clon por repositorio (nombre con `/` cambiado por `__`). |
| `EJEMPLOS` | `SALIDA / "ejemplos.json"` | Índice de archivos. |
| `VECTORES_EJEMPLOS` | `SALIDA / "vectores_ejemplos.npy"` | Vector por archivo. |
| `EXTENSIONES` | `.java`, `.py`, `.cpp`, `.h` | Lenguaje de cada extensión. |
| `OMITIR` | regex | Omite carpetas `tests`, `build`, `generated`, `lib`, y archivos `Main`, `BuildConstants`, `LimelightHelpers`, etc. |
| `OTRA_LICENCIA` | regex | Archivos con GPL, "All rights reserved", etc. Se descartan. |
| `MINIMO_LINEAS` | `15` | Archivos más cortos se descartan. |
| `MAX_LINEAS` | `90` | Archivos más largos se muestran en un fragmento de esa longitud. |
| `PIDE_GITHUB` | regex | Palabras que piden ejemplos de GitHub ("equipos", "fabricantes", "oficial", "proyectos", "código completo"). |
| `PIDE_TIPO` | dict tipo -> regex | Filtra por tipo cuando se pide "equipos", "fabricantes" u "oficial". |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `tema_de(pregunta)` | `str` | `str` | Quita las palabras de `RELLENO` y `RELLENO_GITHUB`. |
| `enlace_github(pregunta, lenguaje)` | pregunta; lenguaje | `str` (URL) | Búsqueda de código en GitHub, con `edu.wpi.first` (Java) o `frc`, y `language:`. GitHub pide iniciar sesión para ver los resultados. |
| `git(carpeta, *orden)` | carpeta; argumentos de git | `None` | Ejecuta `git -C carpeta ...` con `check=True`. Usa un entorno mínimo: `PATH=/usr/bin:/bin`, `HOME` igual a la carpeta, sin proxies ni otras variables. |
| `descargar()` | ninguno | `None` | Por cada proyecto: `init`, sparse checkout (si hay carpetas), `fetch --depth 1 --filter=blob:limit=300k` del commit y `checkout`. Marca el trabajo con `.git/descargado`. Configura `promisor` para traer los blobs que faltan. No ejecuta el código descargado. |
| `descripciones(carpeta)` | carpeta | `dict` | WPILib describe sus ejemplos en JSON (`examples.json`, `templates.json`, `snippets.json`). Devuelve `{carpeta: "nombre. descripción tags"}`. |
| `quitar_cabecera(codigo)` | `str` | `(nota, codigo)` | Separa la nota de licencia inicial si menciona copyright o license. |
| `leer_proyectos()` | ninguno | generador de `dict` | Recorre los archivos de cada proyecto. Campos: `tipo`, `fuente`, `repo`, `licencia`, `ruta`, `tema`, `lenguaje`, `texto`, `url` (con el commit fijado). Descarta archivos fuera de `EXTENSIONES`, los que cumplen `OMITIR`, los que tienen otra licencia en la cabecera y los que tienen menos de 15 líneas. En `robotpy/examples` solo acepta los archivos que mencionan "WPILib BSD license". |
| `resumen(e)` | ejemplo | `str` | Texto que representa el archivo en la búsqueda: tema, últimas tres partes de la ruta, comentarios (hasta 700 caracteres) y nombres de funciones (hasta 400). |
| `fragmento_util(e, buscadas, maximo=90)` | ejemplo; palabras; máximo | `(primera_línea, líneas)` | Si el archivo es largo, elige la ventana de `maximo` líneas con más palabras del tema, empezando después de una línea vacía. |
| `para_explicar(e)` | ejemplo | `dict` | Convierte un ejemplo en fragmento para el explicador, con `"proyecto": True`. |

#### class BuscadorEjemplos

`BuscadorEjemplos(codificar)`: recibe la función `Codificador.__call__` del buscador. Carga `ejemplos.json` y `vectores_ejemplos.npy`. Crea dos índices BM25: uno sobre título (tema y últimas tres partes de la ruta) y otro sobre el código. Calcula un factor de interés: 0.8 para archivos de menos de 30 líneas, 0.6 para simuladores (`Sim`, `simul`) y 0.6 para interfaces.

| Método | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `buscar(pregunta, lenguaje, cantidad=3)` | pregunta; lenguaje; cantidad | `list[dict]` | Suma tres rankings con pesos 1 (significado), 1 (título BM25) y 0.7 (código BM25), con la fórmula `peso / (20 + puesto)`. Si la consulta (`ampliar(tema)`) no contiene "simul", aplica el factor de interés. Solo acepta archivos del lenguaje pedido con al menos una palabra del tema en título o código. Si pide un equipo ("equipo 6328"), solo ese equipo. Si pide un tipo, solo ese tipo. Sin tipo, trae uno de cada tipo. Cada resultado incluye `primera`, `total` y `codigo` con el fragmento elegido. |

Bloque principal: llama a `descargar()`, lee los proyectos, calcula los vectores de `resumen(e)` con prefijo `passage` y guarda `ejemplos.json` y `vectores_ejemplos.npy`.

---

## asistente.py

Es el punto de entrada. Une todo el flujo anterior.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `MINIMO_CHARLA` | `0.90` | Similitud mínima con las frases de charla. |
| `MINIMO_DOCUMENTOS` | `0.81` | Similitud mínima con la documentación. |
| `MINIMO_TECNICO` | `0.79` | Similitud mínima si la pregunta usa términos técnicos. |
| `PREGUNTA` | regex | Detecta preguntas por signo "?" o palabras como "qué", "cómo", "cuál". |
| `MAX_LINEAS_CODIGO` | `40` | Líneas de código que muestra `mostrar_codigo`. |
| `COLOR` | regex | Colores; solos no hacen técnica una pregunta ("lavar una camisa blanca"). |
| `REGLAMENTO` | regex | Preguntas de reglamento: peso o medidas máximas del robot, "reglas del juego", "es legal", penalizaciones. |
| `CONTINUA`, `ALUDE`, `CAMBIA_ORIGEN` | regex | Señales de pregunta seguida: "¿y...?", "lo", "eso", "¿y de otros equipos?". |

El código no explica cómo se eligieron los umbrales.

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `cargar_buscador()` | ninguno | `Buscador` | Crea el buscador (carga el índice y e5). |
| `decidir(buscador, pregunta, cantidad=3)` | buscador; pregunta; cantidad | `(destino, resultados, (documentos, charla))` | Aplica las reglas de destino. |
| `ajustar(texto, sangria="  ")` | `str` | `str` | Ajusta cada párrafo a 92 columnas. |
| `mostrar_fragmento(f, lenguaje, completo=True)` | fragmento; lenguaje; bandera | `None` | Imprime fuente, ruta, texto (o traducción), código del lenguaje (hasta 40 líneas) y URL. |
| `mostrar_codigo(resultados, lenguaje)` | fragmentos; lenguaje | `None` | Imprime el código de cada fragmento tal cual, con el número. |
| `explicar(explicador, pregunta, resultados, lenguaje, con_codigo=False)` | explicador; pregunta; fragmentos; lenguaje; bandera | `None` | Imprime la explicación mientras se genera. Después imprime las filas originales, las fuentes y el aviso de `sin_respaldo`. |
| `enlace_foro(pregunta)` | `str` | `str` | Enlace a la búsqueda de Chief Delphi. No copia contenido del foro. |
| `mostrar_ejemplo(e, completo=False)` | ejemplo | `None` | Muestra archivo de GitHub con autor, tipo y licencia, y el rango de líneas si es parcial. |
| `listar_ejemplos(ejemplos, pregunta, lenguaje)` | ejemplos; pregunta; lenguaje | `None` | Lista los ejemplos y el enlace de GitHub. |

### class Asistente

| Atributo | Descripción |
|---|---|
| `buscador` | `Buscador` (siempre). |
| `chat`, `modelo`, `tokenizador` | Módulo `chat` y su modelo. |
| `github` | `BuscadorEjemplos` si existe `ejemplos.json`; si no, `None`. |
| `explicador` | `Explicador` si existe el GGUF; si no, `None`. |
| `con_explicacion` | `True` si hay explicador. Lo cambia `/explicar`. |
| `lenguaje` | Lenguaje actual. Empieza en `"java"`. |
| `historial` | Turnos de la charla (persona y respuesta). |
| `anterior`, `ejemplos`, `pregunta` | Último resultado, último listado de GitHub y pregunta asociada. |

| Método | Descripción |
|---|---|
| `orden(texto)` | Órdenes que empiezan con `/`. `/java`, `/python`, `/c++` cambian el lenguaje. `/explicar` alterna las explicaciones; `/explicar si` y `/explicar no` las fijan (solo si hay explicador). `/original` muestra los fragmentos de la última respuesta. `/ver N` y `/ver N completo` muestran un ejemplo de GitHub. |
| `ver(ejemplo, completo=False)` | Muestra un ejemplo y, si hay explicaciones y no es completo, lo explica con `con_codigo=True`. |
| `en_otros_lenguajes(buscar)` | Prueba `buscar(lenguaje)` con el lenguaje actual y después con los demás. Devuelve `(resultados, lenguaje_usado)`. |
| `responder(texto)` | Punto de entrada para una pregunta. Ver el recorrido al inicio. |
| `responder_con_github(texto)` | Búsqueda de GitHub. Si no hay resultados, da el enlace de búsqueda y los autores disponibles. |
| `responder_con_documentos(texto, resultados, pide_codigo)` | Respuesta con documentación. Con código y explicaciones, busca ejemplos de código. Si hay explicaciones, indica que `/original` muestra el texto de la documentación. |

En el bloque principal: crea `Asistente()`, muestra avisos si faltan el modelo o el índice de GitHub, y entra en el bucle de `input`. Terminan con `/salir`, Ctrl+D o Ctrl+C.

---

## descargar_modelo.py

| Constante | Descripción |
|---|---|
| `URL` | Archivo `gemma-4-E2B-it-qat-UD-Q4_K_XL.gguf` de `unsloth/gemma-4-E2B-it-qat-GGUF`, en una revisión fija. |
| `SHA256` | Suma esperada del archivo. |

Si el archivo ya existe, termina con un aviso. Si no, lo baja a un `.parcial`, calcula el SHA-256 mientras baja, y si coincide renombra el archivo. Si no coincide, borra el archivo y termina con error. Muestra el progreso en GB.

---

## evaluar_buscador.py

Sin funciones. Tiene tres listas:

| Lista | Cantidad | Uso |
|---|---|---|
| `PREGUNTAS` | 30 | Preguntas de ajuste. Se usaron para ajustar el buscador. |
| `NUEVAS` | 16 | Escritas después del primer ajuste; dieron 12/16 la primera vez. Después también se usaron para ajustar. |
| `PRODUCTOS` | 16 | Phoenix 6, PathPlanner y Limelight. También se usaron para ajustar. |
| `FUERA` | 10 | Preguntas fuera de tema. Deben ir a `desconocido` o a `charla`. |
| `CHARLA` | 10 | Mensajes de charla. Deben ir a `charla`. |

Cada pregunta de `PREGUNTAS` y `NUEVAS` tiene una lista de fragmentos de la página correcta (parte de la dirección). El bloque principal llama a `decidir` y cuenta:

- "Página correcta la primera" (el primer resultado es correcto).
- "entre las tres primeras".
- Aciertos por área (programación, electrónica, mecánica).

Imprime los fallos con las direcciones que encontró.

### Resultados guardados (`salida/evaluacion.txt`)

| Conjunto | Primera | Tres primeras | Por área |
|---|---|---|---|
| Ajuste (30) | 26/30 | 29/30 | programación 14/14, electrónica 10/11, mecánica 5/5 |
| Segundo grupo (16) | 11/16 | 16/16 | programación 6/6, electrónica 5/5, mecánica 5/5 |
| Productos (16) | 11/16 | 15/16 | CTRE 8/9, PathPlanner 4/4, Limelight 3/3 |
| Fuera de tema (10) | - | - | 10/10 reconocidas |
| Charla (10) | - | - | 10/10 reconocidas |

El archivo no contiene fecha ni commit. Se regeneró el 19 de diciembre de 2026, con el commit `a70144b`.

---

## evaluar_explicaciones.py

Sin funciones. Lista `PREGUNTAS` con 12 preguntas. Para cada una, llama a `decidir` con `FRAGMENTOS_A_EXPLICAR`, genera la explicación completa, la imprime con el tiempo de respuesta, las fuentes, las filas de tabla originales y el aviso de `sin_respaldo`. Sirve para revisar a mano. No calcula ninguna métrica.

`salida/explicaciones.txt` guarda la última ejecución (redirigida a mano, el código no lo escribe). En ella, "¿a qué presión debe trabajar el sistema neumático?" respondió que la documentación no lo dice.

---

## Datos y salidas

| Ruta | Lo escribe | Lo lee | Formato |
|---|---|---|---|
| `datos/frc/wpilib-2027.zip`, `datos/frc/frcdocs-2027.zip` | `fuentes.py` | `fuentes.leer` | ZIP con HTML de WPILib |
| `datos/frc/REV Robotics/*.md`, `datos/frc/West Coast Products/*.md` | `fuentes.bajar_gitbook` | `fuentes.leer` | Markdown |
| `datos/frc/LearnFRC (CC BY-NC-SA)/glossary-data.ts` | `fuentes.bajar_learnfrc` | `fuentes.leer` | TypeScript |
| `datos/frc/Documentos del equipo/` | el equipo, a mano | `fuentes.leer_documentos` | PDF, HTML, Markdown, texto |
| `datos/frc/Game Manual 0/`, `datos/frc/PhotonVision/`, `datos/frc/CTR Electronics (CC BY-NC-ND)/` | `fuentes.py` | `fuentes.leer` | HTML |
| `datos/frc/PathPlanner/` | `fuentes.bajar_pathplanner` | `fuentes.leer` | Markdown |
| `datos/frc/Limelight/` | `fuentes.bajar_limelight` | `fuentes.leer` | Java |
| `datos/frc/traducciones.tar.gz` | `indexar.leer_traducciones` | `indexar.leer_traducciones` | `.po` |
| `datos/frc/github/<repo>/` | `ejemplos.descargar` | `ejemplos.leer_proyectos` | Repositorios git |
| `datos/modelos/*.gguf` | `descargar_modelo.py` | `explicador.py` | GGUF |
| `salida/fragmentos.json` (5,1 MB) | `indexar.py` | `buscador.py` | Lista de fragmentos (JSON) |
| `salida/vectores.npy` (8,1 MB) | `indexar.py` | `buscador.py` | Matriz (N, d) float32 |
| `salida/vectores_charla.npy` (1,4 MB) | `indexar.py` | `buscador.py` | Matriz (M, d) |
| `salida/ejemplos.json` (6,2 MB) | `ejemplos.py` | `ejemplos.py` | Lista de archivos (JSON) |
| `salida/vectores_ejemplos.npy` (2,2 MB) | `ejemplos.py` | `ejemplos.py` | Matriz (K, d) |
| `salida/evaluacion.txt` | (no lo escribe el código) | - | Salida de `evaluar_buscador.py` |
| `salida/explicaciones.txt`, `seguidas.txt`, `codigo.txt` | (redirigidos a mano) | - | Salidas de `evaluar_explicaciones.py`, `evaluar_seguidas.py` y `evaluar_codigo.py` |
| `equipo/opiniones.jsonl` | `opiniones.guardar` | `opiniones.py`, panel de mentores | Una opinión por línea (JSON) |
| `equipo/estados.json` | `opiniones.marcar` | `opiniones.leer` | Estado de revisión de cada opinión |
| `equipo/verificadas.json` | `Verificadas.guardar` | `verificadas.py` | Respuestas verificadas (JSON) |
| `equipo/clave_mentores.txt` | `web.clave_mentores` | `web.py` | Clave del panel de mentores |
| `salida/web.log` | (redirigido a mano) | - | Mensajes de `web.py` |

Los tamaños son los que muestra `ls -lh`. No se abrieron los archivos JSON ni NPY.

## Modelos usados

| Modelo | Uso | Dónde se carga | Notas |
|---|---|---|---|
| `intfloat/multilingual-e5-small` (revisión fija) | Vectores de fragmentos, preguntas y ejemplos. | `buscador.Codificador` | Sin entrenamiento en este proyecto. Se descarga de Hugging Face la primera vez. La dimensión la fija el modelo; el código no la indica. |
| Gemma 4 E2B IT QAT, GGUF Q4_K_XL (Unsloth) | Explicaciones en español. | `explicador.Explicador` | Ejecutado con `llama_cpp`. |
| `chat_transformer/salida/chat.pt` | Charla. | `chat.cargar()` | Mini-GPT del módulo `chat_transformer`. |

No hay entrenamiento de redes en este módulo. El índice se calcula una vez y se reutiliza.

### Parámetros de búsqueda

| Parámetro | Valor | Dónde |
|---|---|---|
| Fragmento | hasta 180 palabras, por sección | `indexar.MAX_PALABRAS` |
| Entrada del modelo de embeddings | hasta 512 tokens | `Codificador.__call__` |
| RRF | constante 20; peso de BM25 0,5 | `Buscador.puntuar` |
| BM25 | k = 1,5; b = 0,75 | `BM25.__init__` |
| Bono de introducción | 1,3 | `Buscador.buscar` |
| Búsqueda de código | 12 páginas candidatas; hasta 4 ejemplos | `Buscador.buscar_codigo` |
| Explicador | `n_ctx=6144`, `n_threads=4`, `temperature=0.2`, `top_p=0.9`, `max_tokens=800` | `explicador.py` |

## Cómo se ejecuta

```bash
python asistente_frc/indexar.py          # descarga la documentación (unos 100 MB) y crea el índice
python asistente_frc/descargar_modelo.py # opcional: explicaciones (2,6 GB)
python asistente_frc/ejemplos.py         # opcional: código de GitHub (77 MB según el README)
python asistente_frc/asistente.py        # conversación
python asistente_frc/evaluar_buscador.py
python asistente_frc/evaluar_explicaciones.py
```

`indexar.py` necesita `chat_transformer/conversaciones.txt` (para `frases_de_charla`), pero no el modelo de chat. El README de la raíz estima unos 15 minutos para el índice.

Órdenes dentro de `asistente.py`: `/java`, `/python`, `/c++`, `/explicar`, `/original`, `/ver N`, `/ver N completo`, `/salir`.

## Dependencias

| Biblioteca | Uso |
|---|---|
| `numpy` | Vectores, BM25, RRF. |
| `torch` y `transformers` | Codificador e5 (`buscador.py`). |
| `beautifulsoup4` (`bs4`) | Lectura de HTML en `indexar.py`. |
| `llama-cpp-python` | Gemma (`explicador.py`). Se compila al instalar; necesita `gcc`, `g++` y `make`. |
| `zipfile`, `tarfile`, `urllib`, `subprocess` | Biblioteca estándar. `subprocess` ejecuta `git`. |

Módulos del proyecto:

- `buscador.py` importa `chat_transformer/preparar_datos.py` (desde `frases_de_charla`) mediante `sys.path`.
- `asistente.py` importa `chat` (de `chat_transformer`), `buscador`, `ejemplos` y `explicador`.
- `indexar.py` importa `fuentes` y `buscador`.
- `ejemplos.py` importa `buscador`.
- `explicador.py` importa `buscador` solo dentro de `filas_originales`.
- `descargar_modelo.py` importa `ARCHIVO_MODELO` de `explicador`.
- `evaluar_*.py` importan `asistente` o `explicador`.
- `chat_transformer/preparar_tecnico.py` importa `indexar.leer_traducciones`.

## Limitaciones y detalles

- La decisión de destino depende de tres umbrales fijos. Son sensibles al modelo de embeddings y al contenido del índice. Cambiar uno de ellos obliga a revisar `evaluar_buscador.py`.
- Las preguntas de `PREGUNTAS` se usaron para ajustar el buscador, y después también las de `NUEVAS` y `PRODUCTOS`. Ninguna cifra actual es una medida con preguntas nuevas. La única independiente fue 12 de 16 entre las tres primeras, con una versión anterior.
- `explicador.py` comprueba números, colores y nombres de código. No comprueba frases sin datos concretos ni ideas mal atribuidas. Sus propias notas dicen que puede leer mal una tabla sin que se detecte. Por eso `filas_originales` copia las filas.
- `ejemplos.py` ejecuta `git` con `PATH=/usr/bin:/bin`. Si `git` está instalado en otra ruta, la descarga falla.
- `ejemplos.py` usa un entorno mínimo (sin proxy, sin variables de usuario). En una red con proxy, puede fallar.
- `explicador.py` fija `n_threads=4`. En una máquina con otro número de núcleos, el valor no se adapta.
- El texto del fragmento se corta a 220 palabras antes de enviarlo al modelo. Una sección larga puede perder su parte final.
- El texto que se vectoriza y se indexa con BM25 es `ruta + texto` (`texto_indexable`). El código de los fragmentos no entra en la búsqueda por significado ni por palabras. Por eso `buscar_codigo` depende del texto explicativo que rodea al código: un ejemplo sin texto cerca puede no aparecer.
- `buscar_codigo` y `ejemplos.buscar` solo aceptan los lenguajes de `LENGUAJES` o `EXTENSIONES`. Otros lenguajes no se buscan.
- `enlace_github` y `enlace_foro` abren búsquedas en la web. No se comprueba que la página siga existiendo.
- Las respuestas de charla usan el mismo modelo que `chat_transformer`, con sus limitaciones.
- Este asistente no tiene pruebas automáticas. `evaluar_*.py` no falla si la métrica baja.

## Página web (`web.py`)

Servidor HTTP de la biblioteca estándar (`ThreadingHTTPServer`) que da el asistente en el navegador.

```
python asistente_frc/web.py [puerto]      # 8001 si no se indica
```

| Constante | Valor | Significado |
|---|---|---|
| `DIRECCION` | `"0.0.0.0"` | Escucha en todas las interfaces (red privada). |
| `PUERTO` | `8001` | Puerto por defecto; el primer argumento lo cambia. |
| `MAX_CARACTERES` | `500` | Largo máximo de una pregunta. |
| `MAX_SESIONES` | `50` | Conversaciones simultáneas; al llegar al límite se olvida la menos usada. |
| `DURACION_SESION` | `7200` s | Tiempo sin uso tras el que se olvida una conversación. |

Funcionamiento:

- Se crea un solo `Asistente` al arrancar, con todos los modelos. `Sesiones.obtener(clave)` da a cada navegador una copia superficial (`copy.copy`) con su propio `historial`, `anterior` y `ejemplos`, que comparte los modelos.
- `GET /` devuelve la página (`PAGINA`, HTML, CSS y JavaScript en un solo texto).
- `POST /preguntar` recibe JSON `{"sesion": 32 hexadecimales, "texto": ...}`. Si el texto empieza con `/` llama a `Asistente.orden`; si no, a `Asistente.responder`.
- La respuesta es texto plano enviado por partes: `contextlib.redirect_stdout` manda lo que el asistente imprime a `Flujo`, que lo escribe en la conexión al instante.
- El cerrojo `Servidor.turno` atiende una pregunta a la vez; quien espera recibe "Esperando turno". Si el navegador cierra la conexión, la generación se detiene (`BrokenPipeError`).
- La página guarda el identificador de sesión en `sessionStorage`. `dibujar` convierte la salida de texto del asistente en elementos: las líneas con 4 espacios de sangría en bloques de código con botón de copiar (con `execCommand` como alternativa, porque sin HTTPS no existe `navigator.clipboard`), la sección "Fuentes" en tarjetas con enlace, la lista de GitHub en tarjetas que envían `/ver N`, y las filas de "Datos copiados del original" en celdas. Todo el texto recibido se inserta como texto (`el`, `textContent`), nunca como HTML; solo los iconos SVG, fijos en la página, usan `innerHTML`.
- No carga nada de internet (ni fuentes ni bibliotecas). Los iconos son de Feather (MIT).

Limitaciones: no tiene autenticación, así que cualquiera en la red puede usarla; las conversaciones viven en memoria y se pierden al cerrar el programa.

### Opiniones (`opiniones.py`)

`POST /opinion` recibe JSON `{"valor", "pregunta", "respuesta", "motivo", "comentario"}`. `valor` es `util`, `no_util` o `sugerencia` (`opiniones.VALORES`); `motivo`, vacío o uno de `opiniones.MOTIVOS`, que debe coincidir con `MOTIVOS` de la página. Una sugerencia exige comentario; las otras, pregunta. Si algo no cumple, responde 400.

Además acepta `esperada` (2000 caracteres) y `fuente` (500). `opiniones.guardar` añade una línea a `equipo/opiniones.jsonl`, con un `id` al azar; de una respuesta útil no guarda el texto. `MAX_RESPUESTA` (20 000 caracteres) y `MAX_ARCHIVO` (20 MB) limitan el tamaño. `leer()` acepta también las líneas antiguas, sin `valor` ni `id`, y añade el `estado` de `equipo/estados.json` (`marcar(id, estado)` lo cambia). Ejecutado como programa, muestra las respuestas malas y las sugerencias (con `--todas`, también las útiles) y un resumen con el porcentaje de útiles y los motivos más frecuentes.

## Preguntas seguidas

`Asistente.completar(texto)` se llama al principio de `responder` y devuelve la pregunta completa. `Asistente.previa` guarda la última pregunta técnica, ya completa.

1. Si el texto solo cambia el origen del código (`CAMBIA_ORIGEN` y `PIDE_GITHUB`: "¿y de otros equipos?"), se construye "código de TEMA ORIGEN" sin usar el modelo.
2. Si no hay pregunta previa, no hay explicador o el texto supera `MAX_PALABRAS_SEGUIDA` (12), no cambia.
3. Si parece charla y no empieza como una continuación (`CONTINUA`) ni pide código, no cambia.
4. En los demás casos, `Explicador.completar(anterior, pregunta)` pide a Gemma la pregunta completa (`INSTRUCCIONES_SEGUIDA`, `temperature=0`). Una pregunta que ya se entiende sola debe volver igual.

Si el texto ya nombra un producto o pide código de un tema concreto, no se completa (salvo que aluda a lo anterior: "¿cómo lo conecto?").

`evaluar_seguidas.py` comprueba 27 casos.

## verificadas.py

Respuestas escritas por los mentores. Se guardan en `equipo/verificadas.json` (lista JSON, escrita a un `.tmp` y renombrada para no dejarla a medias).

| Elemento | Descripción |
|---|---|
| `SEGURA = 0.96`, `PARECIDA = 0.92` | Umbrales de parecido coseno entre preguntas (e5, prefijo `query` en ambas). Medidos con 17 pares: las paráfrasis dieron 0.84-0.99 y las preguntas distintas 0.83-0.94. |
| `Verificadas(codificar)` | Carga el archivo y vectoriza cada forma de preguntar. `indice` = `(vectores, dueños, textos)`, que se reemplaza de una vez al cambiar. |
| `agregar(preguntas, respuesta, fuente, autor, opinion="")` | Añade una entrada con `id` al azar y fecha. `opinion` es la opinión que resuelve. |
| `eliminar(id)` | `True` si existía. |
| `buscar(pregunta)` | `(entrada, pregunta parecida, parecido, segura)` o `None`. Recorre de mayor a menor parecido desde `PARECIDA` y salta las de otro conjunto de `productos()`. |
| `mostrar(entrada, pregunta_parecida=None)` | Imprime la respuesta tal cual, el autor, la fecha y la fuente con el formato de "Fuentes" (la página lo convierte en tarjeta). |

Ejecutado como programa, lista las respuestas y comprueba que cada forma de preguntar encuentre la suya.

## Panel de mentores (`/mentores`)

`GET /mentores` da `PAGINA_MENTORES`. `POST /mentores` recibe JSON `{"accion": ...}` con la cabecera `X-Clave`; se compara con `hmac.compare_digest` y, si no coincide, espera 1 s y responde 403. La clave está en `equipo/clave_mentores.txt` (`clave_mentores()` la crea al azar con permisos 600).

| Acción | Datos | Respuesta |
|---|---|---|
| `listar` | - | Opiniones no útiles y sugerencias con su `estado`, número de útiles y respuestas verificadas |
| `estado` | `id`, `estado` (`pendiente`, `resuelta`, `descartada`) | Guarda en `equipo/estados.json` |
| `agregar` | `preguntas` (hasta 10), `respuesta` (4000), `fuente` (500), `autor` (80), `opinion` | La entrada creada; marca la opinión como resuelta |
| `eliminar` | `id` | 200 o 404 |
| `probar` | `pregunta` | Qué respuesta verificada encuentra, su parecido y si es segura |

La página guarda la clave en `sessionStorage` y el nombre del mentor en `localStorage`.

## Reglamento

Si la pregunta cumple `REGLAMENTO` (peso o medidas máximas del robot, reglas del juego) y no hay una respuesta verificada, `responder` remite al manual oficial sin generar una explicación. Otras fuentes dan valores típicos que se podrían confundir con el límite. La regla se desactiva sola (`self.hay_manual`) cuando entre los documentos del equipo hay uno cuyo título incluye "manual".

## evaluar_codigo.py

Comprueba, con 16 peticiones en Java, que `buscar_codigo` elige la página correcta: 16 de 16 con la documentación de 2027.
