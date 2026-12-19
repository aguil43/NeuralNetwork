# cnn_mnist

## Propósito

Este módulo entrena una red convolucional (CNN) con PyTorch para reconocer dígitos escritos a mano del conjunto MNIST (imágenes de 28x28 en escala de grises). Es el paso siguiente a `redes_numpy`: PyTorch calcula los gradientes y la red usa capas convolucionales. El módulo también ofrece la clase `CNN` y la función `predecir`, que usa `app_dibujo/dibujar.py`.

## Archivos

| Archivo | Líneas | Rol |
|---|---|---|
| `cnn_mnist.py` | 138 | Definición de la red, carga de datos, entrenamiento, evaluación y gráfica. |
| `README.md` | - | Guía para usuarios. |
| `salida/pesos.pt` | 418 KB | `state_dict` del mejor checkpoint (generado). |
| `salida/resultados.png` | 29 KB | Errores de prueba (generado). |

---

## cnn_mnist.py

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `TASA_APRENDIZAJE` | `0.001` | Tasa del optimizador Adam. |
| `EPOCAS` | `5` | Épocas de entrenamiento. |
| `TAMANO_LOTE` | `64` | Ejemplos por lote en el `DataLoader` de entrenamiento. |
| `SEMILLA` | `42` | Semilla de `torch.manual_seed` (en el bloque principal), de la división de datos y del generador de `randperm`. |
| `DATOS` | `<raíz>/datos` | Carpeta de descarga de MNIST (`Path`). |
| `SALIDA` | `cnn_mnist/salida/` | Carpeta de resultados. |
| `ARCHIVO_PESOS` | `SALIDA / "pesos.pt"` | Checkpoint guardado. Lo carga `app_dibujo`. |
| `ARCHIVO_GRAFICA` | `SALIDA / "resultados.png"` | Gráfica de errores. |

### Clase CNN

`class CNN(nn.Module)`: sin parámetros en el constructor. Tiene un atributo `capas`, un `nn.Sequential`, y `forward(x)` devuelve `self.capas(x)`.

Capas, en orden (forma de salida entre paréntesis, sin el tamaño del lote):

| # | Capa | Forma de salida | Notas |
|---|---|---|---|
| 1 | `Conv2d(1, 16, kernel_size=3, padding=1)` | 16 x 28 x 28 | 16 filtros |
| 2 | `ReLU` | 16 x 28 x 28 | |
| 3 | `MaxPool2d(2)` | 16 x 14 x 14 | |
| 4 | `Conv2d(16, 32, kernel_size=3, padding=1)` | 32 x 14 x 14 | 32 filtros |
| 5 | `ReLU` | 32 x 14 x 14 | |
| 6 | `MaxPool2d(2)` | 32 x 7 x 7 | |
| 7 | `Flatten` | 1568 | 32 x 7 x 7 |
| 8 | `Dropout(0.25)` | 1568 | Solo activo en `train()` |
| 9 | `Linear(32 * 7 * 7, 64)` | 64 | |
| 10 | `ReLU` | 64 | |
| 11 | `Linear(64, 10)` | 10 | Logits. No hay softmax: `CrossEntropyLoss` lo incluye. |

Parámetros: 105 866 (160 + 4640 + 100 416 + 650). Cálculo a mano. El script imprime el valor exacto al arrancar.

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `cargar_datos()` | ninguno | `((X_ent, y_ent), (X_val, y_val), (X_pru, y_pru))` | Descarga MNIST con `download=True`. Convierte a `float` y divide entre 255; añade el canal (`unsqueeze(1)`). Del conjunto de entrenamiento original (60 000) aparta 5000 para validación y deja 55 000 para entrenar. El conjunto de prueba son 10 000. |
| `predecir(modelo, X)` | `modelo`: `CNN`; `X`: tensor (n, 1, 28, 28) | tensor (n, 10) de logits | Pone el modelo en `eval()` (desactiva dropout). Procesa por bloques de 1000. Decorada con `@torch.no_grad()`. |
| `evaluar(modelo, X, y)` | `modelo`, `X`, `y` | `(perdida, exactitud)` | Pérdida con `cross_entropy` y proporción de aciertos. Ambos son `float`. |
| `entrenar(modelo, entrenamiento, validacion)` | `modelo`; tuplas `(X, y)` | `None` | Adam con `lr=TASA_APRENDIZAJE`. Guarda el `state_dict` cada vez que la pérdida de validación baja, y al final carga el mejor (`weights_only=True`). |
| `graficar_errores(X, y, predicho)` | tensores de prueba; predicciones | `None` | Dibuja hasta 16 errores de prueba en una cuadrícula de 2 x 8. Guarda `ARCHIVO_GRAFICA`. |

### Bloque principal

1. Crea `SALIDA`, fija `torch.manual_seed(SEMILLA)` y carga los datos.
2. Crea `CNN()` e imprime el número de parámetros.
3. Entrena con `entrenar`.
4. Predice el conjunto de prueba una sola vez y lo imprime.
5. Genera la gráfica de errores.

### Entrenamiento

- Pérdida: `nn.CrossEntropyLoss`.
- Optimizador: `torch.optim.Adam`, `lr=0.001`, sin `weight_decay`.
- `DataLoader` con `shuffle=True`.
- En cada época imprime la pérdida y la exactitud de validación, y marca `<- guardada` si el checkpoint se actualizó.
- El criterio de selección es la pérdida de validación, no la exactitud.

---

## Flujo de datos

```
torchvision MNIST (descarga a datos/MNIST/ la primera vez)
  -> cargar_datos: float, /255, canal, división 55 000 / 5 000 / 10 000
  -> entrenar: DataLoader -> CNN -> CrossEntropyLoss -> Adam
  -> mejor checkpoint -> cnn_mnist/salida/pesos.pt
  -> predecir (prueba) -> graficar_errores -> cnn_mnist/salida/resultados.png
```

`app_dibujo` lee `pesos.pt` con `torch.load(..., weights_only=True)` y `CNN().load_state_dict(...)`. Antes llama a `predecir` (logits) y aplica `softmax` fuera del módulo.

## Cómo se ejecuta

```bash
python cnn_mnist/cnn_mnist.py
```

No recibe argumentos. La primera vez descarga MNIST a `datos/MNIST/`. El README de la raíz estima alrededor de 1 minuto para todo el script.

## Dependencias

| Biblioteca | Uso |
|---|---|
| `torch` | Modelo, optimizador, tensores, guardado. |
| `torchvision` | Dataset MNIST. |
| `matplotlib` | Gráfica de errores (importada dentro de `graficar_errores`, con backend `Agg`). |

Módulos del proyecto: ninguno. Módulos que usan este: `app_dibujo/dibujar.py` (`from cnn_mnist import cnn_mnist`), que usa `CNN`, `predecir` y `ARCHIVO_PESOS`.

## Limitaciones y detalles

- La validación elige el checkpoint, pero el conjunto de prueba se usa una sola vez al final. La cifra de prueba es la que se reporta.
- La carga de `pesos.pt` depende de que la clase `CNN` tenga la misma estructura (`capas.0`, `capas.2`, ...). Si se cambia el orden de capas, hay que reentrenar o `app_dibujo` falla al cargar.
- `predecir` devuelve logits, no probabilidades. Quien la use debe aplicar `softmax` si necesita porcentajes.
- Con `EPOCAS = 5` el entrenamiento es corto. El código no tiene aumento de datos ni más épocas.
- La semilla fija la división de validación y el orden inicial. No se comprobó si dos ejecuciones dan exactamente los mismos pesos.
- `graficar_errores` muestra como máximo 16 errores; si hay menos, las celdas sobrantes quedan vacías.
