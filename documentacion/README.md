# Documentación técnica del proyecto

Esta carpeta describe el código del proyecto tal como está ahora. Está pensada para quien vaya a leer o modificar el código. Para uso general, cada carpeta tiene su propio `README.md`.

La documentación no sustituye al código. Si algo aquí no coincide con un archivo, manda el archivo.

## Índice

| Documento | Carpeta | Contenido |
|---|---|---|
| [redes_numpy.md](redes_numpy.md) | `redes_numpy/` | Dos redes con NumPy y backpropagation escrito a mano |
| [cnn_mnist.md](cnn_mnist.md) | `cnn_mnist/` | Red convolucional con PyTorch para MNIST |
| [app_dibujo.md](app_dibujo.md) | `app_dibujo/` | Servidor HTTP y página para dibujar dígitos |
| [chat_transformer.md](chat_transformer.md) | `chat_transformer/` | Mini-GPT, sus datos de entrenamiento y el chat |
| [asistente_frc.md](asistente_frc.md) | `asistente_frc/` | Asistente que responde con documentación de FRC |

## Módulos

### redes_numpy

Contiene dos redes neuronales escritas solo con NumPy. `red_xor.py` aprende la función XOR con una red 2-4-1. `red_digitos.py` reconoce dígitos de 8x8 (conjunto `load_digits` de scikit-learn) con una red 64-32-10. `red_digitos.py` guarda sus pesos en `redes_numpy/salida/digitos_pesos.npz`, y `app_dibujo` los usa.

### cnn_mnist

Contiene una red convolucional (`CNN`) en PyTorch que reconoce dígitos de MNIST (28x28). El script entrena 5 épocas y guarda el mejor estado por pérdida de validación en `cnn_mnist/salida/pesos.pt`. `app_dibujo` usa la clase `CNN` y la función `predecir`.

### app_dibujo

Es un servidor HTTP de la biblioteca estándar (`http.server`) con una página para dibujar. Recibe los trazos del navegador, los convierte en imágenes de 8x8 y de 28x28 y pide la predicción a la red de NumPy y, si está disponible, a la CNN.

### chat_transformer

Contiene un mini-GPT (`MiniGPT`, 4 bloques, dimensión 256) que predice el siguiente token. Se entrena en etapas con subtítulos de películas, con textos técnicos opcionales y con diálogos escritos a mano (`conversaciones.txt`). Después conversa en la terminal (`chat.py`). Su modelo de charla también lo usa `asistente_frc`.

### asistente_frc

Responde preguntas sobre FIRST Robotics Competition. Decide si una pregunta es de documentación, de charla o desconocida. Para la documentación combina búsqueda por significado (`intfloat/multilingual-e5-small`) con BM25 y RRF. Opcionalmente, explica los fragmentos en español con Gemma 4 E2B y busca ejemplos de código en proyectos de GitHub con licencia permisiva. Usa documentación de WPILib, REV, Game Manual 0, PhotonVision, CTRE (Phoenix 6), PathPlanner y LimelightHelpers. `web.py` lo sirve como página para la red privada, con un panel donde los mentores revisan opiniones y escriben respuestas verificadas (`verificadas.py`).

## Relaciones entre módulos

```mermaid
flowchart LR
    subgraph RN[redes_numpy]
        XOR[red_xor.py]
        DIG[red_digitos.py]
    end
    subgraph CNN[cnn_mnist]
        C[cnn_mnist.py]
    end
    subgraph AD[app_dibujo]
        D[dibujar.py]
    end
    subgraph CT[chat_transformer]
        MOD[modelo.py]
        PD[preparar_datos.py]
        PT[preparar_tecnico.py]
        ENT[entrenar.py]
        CHAT[chat.py]
        EVA[evaluar.py]
    end
    subgraph AF[asistente_frc]
        IDX[indexar.py]
        BUS[buscador.py]
        EXP[explicador.py]
        EJE[ejemplos.py]
        ASI[asistente.py]
        WEB[web.py]
    end

    DIG -- "digitos_pesos.npz" --> D
    C -- "pesos.pt, CNN, predecir (opcional)" --> D
    ENT --> MOD
    ENT --> PD
    ENT --> EVA
    CHAT --> ENT
    CHAT --> MOD
    PT -- "tokens_tecnicos.npy" --> ENT
    PT -- "leer_traducciones()" --> IDX
    PD -- "leer_conversaciones()" --> BUS
    IDX --> BUS
    BUS --> ASI
    ASI --> WEB
    EXP --> ASI
    EJE --> ASI
    CHAT -- "cargar(), responder()" --> ASI
    EJE --> BUS
```

Puntos clave:

- `app_dibujo` depende de `redes_numpy` (obligatorio) y de `cnn_mnist` (opcional).
- `asistente_frc` depende de `chat_transformer` en dos sitios: el modelo de charla (`chat.py`) y las frases de ejemplo (`preparar_datos.leer_conversaciones`).
- La dependencia inversa existe: `chat_transformer/preparar_tecnico.py` importa `leer_traducciones` de `asistente_frc/indexar.py`. Así se reutilizan las traducciones oficiales de WPILib como texto de entrenamiento.
- `redes_numpy` y `cnn_mnist` no importan nada del proyecto.
- `chat_transformer/evaluar.py` importa `chat` solo dentro de su bloque `__main__`.

## Orden de ejecución

Los comandos se ejecutan desde la raíz del proyecto. Algunos tardan horas o descargan gigas (ver el README de la raíz).

| Paso | Comando | Produce | Necesita |
|---|---|---|---|
| 1 | `python redes_numpy/red_xor.py` | nada (imprime) | numpy |
| 2 | `python redes_numpy/red_digitos.py` | `redes_numpy/salida/digitos_pesos.npz` | numpy, matplotlib, scikit-learn |
| 3 | `python cnn_mnist/cnn_mnist.py` | `cnn_mnist/salida/pesos.pt` | torch, torchvision |
| 4 | `python app_dibujo/dibujar.py` | servidor web | paso 2; paso 3 opcional |
| 5 | `python chat_transformer/entrenar.py` | `chat_transformer/salida/chat.pt` | torch, tokenizers, numpy; descarga 80 MB |
| 6 | `python chat_transformer/chat.py` | nada (conversa) | paso 5 |
| 7 | `python asistente_frc/indexar.py` | `asistente_frc/salida/*.json`, `*.npy` | `chat_transformer/conversaciones.txt` (archivo del repo), transformers, bs4; descarga WPILib (unos 100 MB) |
| 8 | `python asistente_frc/descargar_modelo.py` | `datos/modelos/*.gguf` | opcional |
| 9 | `python asistente_frc/ejemplos.py` | `salida/ejemplos.json`, `vectores_ejemplos.npy` | opcional; usa git |
| 10 | `python asistente_frc/asistente.py` | nada (conversa) | pasos 5 y 7; 8 y 9 opcionales |

`chat_transformer/preparar_tecnico.py` es opcional. Se ejecuta antes de `python chat_transformer/entrenar.py tecnico`. Necesita `chat_transformer/salida/tokenizador.json`, que crea `preparar_datos.py` durante el paso 5. Para las traducciones de WPILib descarga por su cuenta un archivo, así que no necesita el índice del paso 7.

## Carpetas de datos y salidas

Las carpetas `datos/` y `salida/` están en `.gitignore`. `datos/` se llena al ejecutar los scripts; `salida/` tiene los resultados de cada módulo.

| Ruta | Lo escribe | Lo lee |
|---|---|---|
| `datos/MNIST/` | `cnn_mnist.py` (descarga de torchvision) | `cnn_mnist.py` |
| `datos/dialogos/es_parcial.txt.gz` | `preparar_datos.leer_subtitulos` | `preparar_datos.py` |
| `datos/dialogos/tokens.npy`, `pares.txt`, `nombres.txt` | `preparar_datos.py` | `entrenar.py` |
| `datos/dialogos/tokens_tecnicos.npy` | `preparar_tecnico.py` | `entrenar.py` |
| `datos/wikipedia/*.parquet` | `preparar_tecnico.py` | `preparar_tecnico.py` |
| `datos/frc/` (documentación, GitHub, traducciones) | `asistente_frc/fuentes.py`, `indexar.py`, `ejemplos.py` | `indexar.py`, `ejemplos.py` |
| `datos/modelos/*.gguf` | `descargar_modelo.py` | `explicador.py` |
| `chat_transformer/salida/tokenizador.json` | `preparar_datos.py` | `entrenar.py`, `chat.py`, `preparar_tecnico.py`, `asistente_frc` |
| `chat_transformer/salida/lenguaje.pt`, `lenguaje_tecnico.pt` | `entrenar.py` | `entrenar.py` |
| `chat_transformer/salida/chat.pt` | `entrenar.py` | `chat.py`, `evaluar.py`, `asistente_frc` |
| `asistente_frc/salida/fragmentos.json`, `vectores.npy`, `vectores_charla.npy` | `indexar.py` | `buscador.py` |
| `asistente_frc/salida/ejemplos.json`, `vectores_ejemplos.npy` | `ejemplos.py` | `ejemplos.py` |
| `redes_numpy/salida/digitos_pesos.npz` | `red_digitos.py` | `red_digitos.py`, `app_dibujo` |
| `cnn_mnist/salida/pesos.pt` | `cnn_mnist.py` | `cnn_mnist.py`, `app_dibujo` |

## Convenciones del código

- Las constantes van en mayúsculas al inicio del archivo. Los hiperparámetros se marcan con el comentario `# --- Hiperparámetros ---`.
- Las rutas se calculan con `Path(__file__)`, así que los scripts no dependen del directorio de trabajo.
- Casi todo usa la semilla `SEMILLA = 42`.
- Los comentarios, los mensajes y los nombres de funciones están en español. Las bibliotecas usan sus nombres originales.
- Cada script ejecutable tiene un bloque `if __name__ == "__main__":`.
- El proyecto no tiene pruebas automatizadas. Los scripts `evaluar*.py` miden calidad con listas de preguntas fijas.
