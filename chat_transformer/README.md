# Mini-GPT que conversa en español

Transformer de 4.7 millones de parámetros, entrenado desde cero para mantener charlas cotidianas sencillas.

## Uso

```bash
python chat_transformer/entrenar.py            # las dos etapas, cerca de hora y media
python chat_transformer/preparar_tecnico.py    # opcional: corpus técnico, descarga 3.5 GB
python chat_transformer/entrenar.py tecnico    # opcional: etapa técnica y etapa 2, unos 65 minutos
python chat_transformer/entrenar.py ajustar    # solo la etapa 2, unos 25 minutos
python chat_transformer/evaluar.py             # medir la calidad
python chat_transformer/chat.py                # conversar
```

Dentro del chat, `/nuevo` empieza otra charla y `/salir` termina.

El entrenamiento dura un tiempo fijo, no un número fijo de pasos. En un equipo más lento, o con otros programas pesados abiertos, el modelo aprenderá menos.

## Archivos

| Archivo | Función |
|---|---|
| `modelo.py` | La arquitectura: atención, bloques y `MiniGPT` |
| `preparar_datos.py` | Descarga y limpia los subtítulos, crea el tokenizador y arma las charlas |
| `preparar_tecnico.py` | Reúne español técnico de Wikipedia y de WPILib |
| `entrenar.py` | Las etapas de entrenamiento |
| `chat.py` | Conversación en la terminal |
| `evaluar.py` | Prueba con frases que no están en el entrenamiento |
| `conversaciones.txt` | Charlas de ejemplo, que puedes ampliar |
| `salida/` | Tokenizador y pesos: `lenguaje.pt` (etapa 1), `lenguaje_tecnico.pt` (etapa técnica) y `chat.pt` (etapa 2) |

## Cómo aprende

El modelo solo predice el siguiente *token*, un trozo de palabra. Al repetirlo escribe frases.

1. **Aprender español (60 minutos)**: lee fragmentos de 7.5 millones de líneas de subtítulos.
2. **Español técnico (40 minutos, opcional)**: continúa con 4.7 millones de tokens de artículos de ingeniería y de la traducción de WPILib, mezclados con diálogos.
3. **Aprender a responder (25 minutos)**: practica con unos 730 000 pares de diálogo extraídos de los subtítulos y con `conversaciones.txt`, que aporta el 60% de los ejemplos. Los huecos de nombre se rellenan con unos 10 900 nombres sacados de los subtítulos.

## Añadir tus conversaciones

Agrega bloques a `conversaciones.txt`, separados por una línea vacía:

```text
p: Me gusta el café | Estoy tomando café
r: ¡Qué rico! ¿Lo tomas con azúcar? | A mucha gente le encanta.
```

`p:` es lo que escribe la persona, `r:` lo que responde el chat y `|` separa variantes. También puedes usar huecos, como `{gusto}`, que se rellenan al azar con la lista `@gusto:` del mismo archivo. Después repite solo la segunda etapa:

```bash
python chat_transformer/entrenar.py ajustar
```

## Resultados

`evaluar.py` responde 26 casos, cinco veces cada uno, y busca palabras esperables en la respuesta.

| Grupo | Primer entrenamiento | Charlas ampliadas | Etapa técnica | Con ayuda para los nombres |
|---|---|---|---|---|
| Saludos y despedidas | 25% | 100% | 100% | 100% |
| Ánimo | 0% | 84% | 72% | 72% |
| Gustos y vida diaria | 13% | 63% | 57% | 57% |
| Reconocer que no sabe | 25% | 100% | 100% | 100% |
| Copiar el nombre | 0% | 4% | 12% | 100% |
| Recordar el nombre | 0% | 0% | 0% | 100% |
| **Total** | **11%** | **62%** | **60%** | **85%** |

Cómo leer la tabla:

- **La etapa técnica no mejoró la charla general.** Repitiendo la prueba con tres semillas, los modelos de la segunda y la tercera columna empatan (79.3 de 130 de media). Se conserva el nuevo porque responde mejor sobre la vida de un equipo de FRC, tema que se añadió a `conversaciones.txt`.
- **La mejora de los nombres es de programación, no de aprendizaje.** El modelo copia bien los nombres comunes y deforma los raros. `chat.py` sustituye el nombre real por "Ricardo" antes de generar y lo restaura después.
- **La medida es aproximada.** Cuenta palabras, no juzga si la respuesta es buena. Además, la prueba y las charlas tienen el mismo autor, así que con frases de otras personas puede ir peor.

Fallos conocidos:

- **Respuestas fuera de lugar**: a "adopté un conejito" respondió "¡Qué mala suerte! Lo siento."
- **Otros nombres**: los de mascotas o amigos pueden salir mal, porque la ayuda solo cubre el de la persona.

## Limitaciones

- No sabe datos del mundo: puede inventar cualquier cosa.
- Recuerda como máximo 96 tokens, es decir, unos pocos turnos.
- Las groserías y el contenido sexual se filtran con una lista de palabras, que no lo detecta todo.
