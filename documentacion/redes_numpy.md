# redes_numpy

## Propósito

Este módulo implementa redes neuronales de una capa oculta con NumPy, sin frameworks. El forward pass, la función de pérdida y el backpropagation están escritos a mano, para que se vea cada paso. Hay dos scripts: `red_xor.py` (problema XOR) y `red_digitos.py` (dígitos de 8x8).

## Archivos

| Archivo | Líneas | Rol |
|---|---|---|
| `red_xor.py` | 81 | Red 2-4-1 que aprende XOR. Sin archivos de salida. |
| `red_digitos.py` | 160 | Red 64-32-10 para dígitos. Guarda pesos y una gráfica. Lo importa `app_dibujo/dibujar.py`. |
| `README.md` | - | Guía para usuarios. |
| `salida/digitos_pesos.npz` | 20 KB | Pesos entrenados (generado). |
| `salida/digitos_resultados.png` | 56 KB | Curvas de pérdida y errores (generado). |

---

## red_xor.py

Entrena con descenso de gradiente sobre los 4 casos de XOR, en lote completo (todos los ejemplos en cada paso).

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `X` | `[[0,0],[0,1],[1,0],[1,1]]`, forma (4, 2), `float` | Entradas. |
| `y` | `[[0],[1],[1],[0]]`, forma (4, 1), `float` | Salidas esperadas. |
| `NEURONAS_OCULTAS` | `4` | Neuronas de la capa oculta. |
| `TASA_APRENDIZAJE` | `0.5` | Paso del descenso de gradiente. |
| `EPOCAS` | `5000` | Pasos de entrenamiento. El bucle recorre `range(EPOCAS + 1)`, es decir, 5001 iteraciones. |
| `SEMILLA` | `42` | Semilla de `np.random.default_rng`. |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `sigmoide(z)` | `z`: array | array con valores en (0, 1) | `1 / (1 + exp(-z))`. |
| `inicializar(rng)` | `rng`: `Generator` de NumPy | `dict` con `W1` (2, 4), `b1` (1, 4), `W2` (4, 1), `b2` (1, 1) | `W1` y `W2` son normales estándar; los sesgos empiezan en cero. |
| `adelante(p, X)` | `p`: dict de parámetros; `X`: array (n, 2) | `(a1, a2)` | `a1 = tanh(X @ W1 + b1)`; `a2 = sigmoide(a1 @ W2 + b2)`. |
| `calcular_perdida(y, prediccion)` | `y`: (n, 1); `prediccion`: (n, 1) | `float` | Entropía cruzada binaria media. Recorta la predicción a `[1e-12, 1 - 1e-12]`. |
| `atras(p, X, y, a1, a2)` | `p`, `X`, `y`, `a1`, `a2` | `dict` con los gradientes de `W1`, `b1`, `W2`, `b2` | Backpropagation. Usa `d2 = (a2 - y) / n` y `d1 = (d2 @ W2.T) * (1 - a1**2)`. |
| `entrenar()` | ninguno | `dict` con los parámetros aprendidos | Usa las constantes del módulo. Imprime la pérdida cada 1000 épocas. |

### Ejecución del bloque principal

Después de entrenar, imprime una tabla con la entrada, el valor esperado y la predicción con tres decimales. No guarda nada en disco.

### Arquitectura

- Entrada: 2 valores.
- Capa oculta: 4 neuronas, activación `tanh`.
- Salida: 1 neurona, activación sigmoide.
- Parámetros: 17 (8 + 4 + 4 + 1). Cálculo a mano.
- Pérdida: entropía cruzada binaria.
- Inicialización: normal estándar sin escalar. Los sesgos empiezan en cero.

### Notas técnicas

- El valor de la pérdida se imprime, pero el código no comprueba que la red haya aprendido XOR. Eso se ve en la última tabla.
- La función `entrenar()` no recibe parámetros. Para cambiar un hiperparámetro hay que editar la constante.

---

## red_digitos.py

Entrena una red con mini-lotes sobre `sklearn.datasets.load_digits`. Tiene separación en entrenamiento, validación y prueba.

### Constantes

| Constante | Valor | Descripción |
|---|---|---|
| `NEURONAS_OCULTAS` | `32` | Neuronas de la capa oculta. |
| `TASA_APRENDIZAJE` | `0.1` | Paso del descenso de gradiente. |
| `EPOCAS` | `50` | Épocas de entrenamiento. |
| `TAMANO_LOTE` | `32` | Ejemplos por actualización de pesos. |
| `SEMILLA` | `42` | Semilla para la separación de datos, la inicialización y el orden de los lotes. |
| `SALIDA` | `redes_numpy/salida/` | Carpeta de resultados (`Path`). |
| `ARCHIVO_GRAFICA` | `SALIDA / "digitos_resultados.png"` | Gráfica generada. |
| `ARCHIVO_PESOS` | `SALIDA / "digitos_pesos.npz"` | Pesos generados. Lo usan `app_dibujo/dibujar.py` y este mismo archivo. |

### Funciones

| Función | Parámetros | Devuelve | Descripción |
|---|---|---|---|
| `cargar_datos()` | ninguno | `((X_ent, y_ent), (X_val, y_val), (X_pru, y_pru))` | Carga `load_digits`, divide `X` entre 16 (rango 0 a 1) y separa en 60 % entrenamiento, 20 % validación y 20 % prueba. Estratificado y con `random_state=SEMILLA`. |
| `softmax(z)` | `z`: (n, 10) | (n, 10) | Resta el máximo por fila antes de exponenciar. |
| `inicializar(rng)` | `rng`: `Generator` | `dict` con `W1` (64, 32), `b1` (1, 32), `W2` (32, 10), `b2` (1, 10) | Inicialización de He: `W1 * sqrt(2/64)` y `W2 * sqrt(2/32)`. Sesgos en cero. |
| `adelante(p, X)` | `p`: dict; `X`: (n, 64) | `(a1, a2)` | `a1 = max(0, X @ W1 + b1)` (ReLU). `a2 = softmax(a1 @ W2 + b2)`. |
| `calcular_perdida(y, probs)` | `y`: (n,) enteros; `probs`: (n, 10) | `float` | Entropía cruzada: `-mean(log(probs[i, y_i] + 1e-12))`. |
| `atras(p, X, y, a1, a2)` | `p`, `X` (lote), `y` (lote), `a1`, `a2` | `dict` con gradientes | Usa `y` en codificación one-hot. `d2 = (a2 - onehot) / n`; `d1 = (d2 @ W2.T) * (a1 > 0)`. |
| `evaluar(p, X, y)` | `p`, `X`, `y` | `(perdida, exactitud)` | Exactitud = proporción de `argmax` igual a `y`. |
| `entrenar(entrenamiento, validacion)` | tuplas `(X, y)` | `(p, historial)` | Entrena `EPOCAS` épocas. Baraja en cada época. Imprime en la época 1 y cada 10. `historial` es un dict con las claves `"entrenamiento"` y `"validación"`, con la pérdida de cada época. |
| `graficar(historial, X, y, predicho)` | historial; datos de prueba; predicciones | `None` | Guarda `ARCHIVO_GRAFICA`. A la izquierda, curvas de pérdida. A la derecha, hasta 8 errores de prueba. |

### Bloque principal

1. Crea `SALIDA` si no existe.
2. Carga los datos e imprime los tamaños.
3. Entrena con `entrenar`.
4. Guarda los pesos con `np.savez(ARCHIVO_PESOS, **parametros)`. Las claves son `W1`, `b1`, `W2` y `b2`.
5. Evalúa el conjunto de prueba una sola vez y lo imprime.
6. Genera la gráfica.

### Arquitectura

- Entrada: 64 valores (imagen de 8x8 aplanada, valores entre 0 y 1).
- Capa oculta: 32 neuronas, ReLU.
- Salida: 10 neuronas, softmax (una probabilidad por dígito).
- Parámetros: 2410 (2080 + 330). Cálculo a mano.
- Pérdida: entropía cruzada.
- Optimizador: SGD con mini-lotes, sin momento ni regularización.

### Notas técnicas

- Los pesos que se guardan son los de la última época. No hay selección por validación en este script, aunque el conjunto de validación se calcula y se muestra.
- El conjunto de prueba se usa una sola vez, al final.
- El módulo importa `matplotlib` (con backend `Agg`) y `sklearn` al cargarse. Por eso `app_dibujo` necesita esas bibliotecas aunque solo haga predicciones.
- La división 60/20/20 viene de dos llamadas a `train_test_split`. Los tamaños exactos los imprime el script.

---

## Flujo de datos

```
load_digits (sklearn, en memoria)
  -> cargar_datos: X / 16, división 60/20/20
  -> entrenar: mini-lotes -> adelante -> atras -> actualización
  -> evaluar (validación en cada época; prueba al final)
  -> np.savez -> salida/digitos_pesos.npz
  -> graficar -> salida/digitos_resultados.png
```

Para `red_xor.py` no hay archivos de entrada ni de salida. Los datos están en el código.

## Cómo se ejecuta

```bash
python redes_numpy/red_xor.py       # imprime la pérdida cada 1000 épocas y la tabla final
python redes_numpy/red_digitos.py   # imprime los tamaños, el progreso y la exactitud de prueba
```

Ninguno recibe argumentos. Los dos tardan segundos en una CPU.

## Dependencias

| Biblioteca | Usada por |
|---|---|
| `numpy` | ambos |
| `matplotlib` (backend `Agg`) | `red_digitos.py` |
| `scikit-learn` (`load_digits`, `train_test_split`) | `red_digitos.py` |

Módulos del proyecto: ninguno. Módulos que usan este: `app_dibujo/dibujar.py` (importa `redes_numpy.red_digitos` y usa `ARCHIVO_PESOS` y `adelante`).

## Limitaciones y detalles

- Todo el entrenamiento se hace en CPU, sin GPU. Es intencional para el aprendizaje.
- `red_xor.py` usa una sola semilla fija (`SEMILLA = 42`). El código no prueba otras semillas, así que no se sabe si el resultado es estable.
- `red_xor.py` hace 5001 actualizaciones (`range(EPOCAS + 1)`), una más de lo que sugiere el nombre de la constante.
- No hay parada temprana ni guardado del mejor modelo en `red_digitos.py`.
- Los datos de `load_digits` son de 8x8 y con valores de 0 a 16. El dibujo de `app_dibujo` produce imágenes de la misma forma, pero la distribución de píxeles de un dibujo no es igual a la de esos datos. La precisión con dibujos reales puede ser menor que en prueba.
- `salida/digitos_resultados.png` no se analizó en esta documentación. Muestra los errores de prueba del último entrenamiento guardado.
