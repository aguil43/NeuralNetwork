# Redes neuronales en Python, paso a paso

Proyecto de aprendizaje que va desde una red de cuatro neuronas escrita con NumPy hasta un pequeño Transformer que conversa en español. Las redes del proyecto se entrenan desde cero en una CPU. La única excepción es el asistente de FRC, que usa dos modelos ya entrenados: uno para buscar en la documentación y otro para explicarla en español.

## Contenido

| Orden | Directorio | Qué contiene | Herramienta |
|---|---|---|---|
| 1 | [`redes_numpy/`](redes_numpy/README.md) | Red que aprende XOR y red que reconoce dígitos de 8x8 | NumPy |
| 2 | [`cnn_mnist/`](cnn_mnist/README.md) | Red convolucional que reconoce dígitos de 28x28 | PyTorch |
| 3 | [`app_dibujo/`](app_dibujo/README.md) | Página web para dibujar un dígito y comparar las dos redes | Python y navegador |
| 4 | [`chat_transformer/`](chat_transformer/README.md) | Mini-GPT en español y chat en la terminal | PyTorch |
| 5 | [`asistente_frc/`](asistente_frc/README.md) | Asistente de FIRST Robotics que responde con la documentación | Búsqueda semántica y el mini-GPT |

Cada directorio guarda en `salida/` sus modelos entrenados y gráficas. Los conjuntos de datos descargados van a `datos/`. Ninguno de los dos se incluye en Git, porque se generan al ejecutar los programas.

## Documentación técnica

Para leer o modificar el código: [documentacion/README.md](documentacion/README.md) describe cada módulo, sus funciones y cómo se conectan.

## Instalación

Probado con Python 3.12 en Linux, sin GPU.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Si en Ubuntu o Debian falla el primer comando, instala antes `python3-venv`:

```bash
sudo apt install python3-venv
```

## Uso rápido

Ejecuta los comandos desde la raíz del proyecto, con el entorno activado:

```bash
python redes_numpy/red_xor.py          # segundos
python redes_numpy/red_digitos.py      # segundos
python cnn_mnist/cnn_mnist.py          # alrededor de 1 minuto; descarga MNIST
python app_dibujo/dibujar.py           # necesita la red de dígitos; la CNN es opcional
python chat_transformer/entrenar.py    # cerca de hora y media; descarga 80 MB
python chat_transformer/chat.py        # necesita el entrenamiento anterior
python asistente_frc/indexar.py        # unos 15 minutos; descarga la documentación
python asistente_frc/descargar_modelo.py   # opcional: explicaciones; descarga 2.6 GB
python asistente_frc/ejemplos.py       # opcional: código de GitHub; descarga 77 MB
python asistente_frc/web.py            # el asistente en el navegador (puerto 8001)
python asistente_frc/asistente.py      # necesita el índice y el chat
```

Los tiempos se midieron en un Intel Core i5-6500 de 4 núcleos.

## Resultados

| Modelo | Datos de prueba | Resultado |
|---|---|---|
| Red de NumPy | 360 dígitos de 8x8 | 95.0% de aciertos |
| CNN | 10 000 dígitos de MNIST | 98.97% de aciertos |
| Mini-GPT | 26 casos de conversación | 85% de respuestas al tema, con una ayuda programada para los nombres (60% sin ella); ver [su README](chat_transformer/README.md#resultados) |
| Asistente de FRC | 16 preguntas nuevas (primera versión) | 12 con una página correcta entre las tres primeras; ver [su README](asistente_frc/README.md#resultados) |

Los dos primeros porcentajes no son directamente comparables, porque usan conjuntos de datos distintos.

## Datos y créditos

- **Dígitos de 8x8**: *Optical Recognition of Handwritten Digits*, de E. Alpaydin y C. Kaynak (UCI), incluido en scikit-learn.
- **MNIST**: Y. LeCun, C. Cortes y C. Burges, descargado con torchvision.
- **Subtítulos en español**: [OpenSubtitles](http://www.opensubtitles.org), a través de [OPUS](https://opus.nlpl.eu). P. Lison y J. Tiedemann, *OpenSubtitles2016*, LREC 2016.
- **Wikipedia en español** (CC BY-SA 3.0): copia `wikimedia/wikipedia` de Hugging Face, versión 20231101. Solo se usan artículos de ingeniería.
- **Documentación de FRC**: WPILib, REV Robotics, Game Manual 0, PhotonVision, CTR Electronics (Phoenix 6), PathPlanner y la biblioteca de Limelight. Las licencias están en [`asistente_frc/`](asistente_frc/README.md#fuentes).
- **Modelo de búsqueda**: [`intfloat/multilingual-e5-small`](https://huggingface.co/intfloat/multilingual-e5-small) (MIT).
- **Código de ejemplo**: proyectos oficiales, de fabricantes y de equipos de FRC, con licencia MIT o BSD. La lista está en [asistente_frc/README.md](asistente_frc/README.md).
- **Modelo de explicaciones**: [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-qat-GGUF), de Google (Apache 2.0).

Los subtítulos proceden de películas y series. Revisa sus condiciones de uso antes de redistribuirlos, o de publicar un modelo entrenado con ellos.

## Licencia

El código y la documentación de este repositorio se publican con la [licencia MIT](LICENSE).

Esa licencia no cubre lo que descargan los programas: conjuntos de datos, documentación de FRC, proyectos de GitHub y modelos ya entrenados. Cada uno conserva la suya (ver "Datos y créditos" y [las fuentes del asistente](asistente_frc/README.md#fuentes)). En particular, la documentación de CTRE no permite uso comercial ni publicar adaptaciones, así que no publiques el índice del asistente (`asistente_frc/salida/`) ni lo ofrezcas en internet.

## Declaración de uso de IA

Este proyecto se desarrolló con ayuda de inteligencia artificial generativa.

- **Herramienta**: Claude Code, de Anthropic, con el modelo Claude Opus 5.5. La documentación técnica de `documentacion/` la escribió un agente con Claude Haiku, y Claude Opus revisó parte de ella.
- **Generado por la IA**: el código, la documentación (incluida esta declaración) y los diálogos de ejemplo de `chat_transformer/conversaciones.txt`. También escribió las preguntas de evaluación y el glosario del asistente.
- **Aporte humano**: los objetivos, las decisiones sobre qué construir y en qué orden, y las peticiones de cambios.
- **Pruebas**: la IA ejecutó los programas y obtuvo las cifras de este documento en el equipo del proyecto. No hay pruebas automatizadas, y la IA no probó en un navegador ni la interfaz de dibujo ni la página web del asistente.
- **Modelos entrenados**: aprendieron de los datos citados arriba. Los textos de `conversaciones.txt`, escritos por la IA, también forman parte del entrenamiento del chat.
- **Explicaciones del asistente de FRC**: las redacta Gemma 4 E2B a partir de la documentación. Pueden contener errores; la referencia válida es siempre la fuente enlazada.
- **Textos del chat**: los genera un modelo muy pequeño. Pueden ser falsos, incoherentes o inapropiados, y no deben usarse como fuente de información ni de consejo.

La IA puede cometer errores. Revisa el código antes de reutilizarlo y, si lo entregas en un curso o una publicación, comprueba sus normas sobre el uso de IA.
