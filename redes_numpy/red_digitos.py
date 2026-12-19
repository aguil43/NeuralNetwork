"""Red neuronal desde cero con NumPy que reconoce dígitos escritos a mano.

Arquitectura:  64 píxeles -> 32 neuronas ocultas (ReLU) -> 10 salidas (softmax)

Novedades respecto a red_xor.py:
  - Datos separados en entrenamiento, validación y prueba.
  - Softmax: una probabilidad por cada dígito, del 0 al 9.
  - Mini-lotes: los pesos se actualizan con pocos ejemplos cada vez.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # guarda las gráficas en archivo, sin abrir ventanas
import matplotlib.pyplot as plt
import numpy as np
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split

# --- Hiperparámetros ---
NEURONAS_OCULTAS = 32
TASA_APRENDIZAJE = 0.1
EPOCAS = 50
TAMANO_LOTE = 32
SEMILLA = 42

SALIDA = Path(__file__).parent / "salida"
ARCHIVO_GRAFICA = SALIDA / "digitos_resultados.png"
ARCHIVO_PESOS = SALIDA / "digitos_pesos.npz"


def cargar_datos():
    """Devuelve 60% entrenamiento, 20% validación y 20% prueba."""
    X, y = load_digits(return_X_y=True)
    X = X / 16.0  # los píxeles van de 0 a 16; los pasamos al rango 0-1
    X_ent, X_resto, y_ent, y_resto = train_test_split(
        X, y, test_size=0.4, stratify=y, random_state=SEMILLA
    )
    X_val, X_pru, y_val, y_pru = train_test_split(
        X_resto, y_resto, test_size=0.5, stratify=y_resto, random_state=SEMILLA
    )
    return (X_ent, y_ent), (X_val, y_val), (X_pru, y_pru)


def softmax(z):
    """Convierte 10 números en 10 probabilidades que suman 1."""
    e = np.exp(z - z.max(axis=1, keepdims=True))  # restar el máximo evita desbordes
    return e / e.sum(axis=1, keepdims=True)


def inicializar(rng):
    # Inicialización de He: escala los pesos para que ReLU aprenda bien.
    return {
        "W1": rng.normal(size=(64, NEURONAS_OCULTAS)) * np.sqrt(2 / 64),
        "b1": np.zeros((1, NEURONAS_OCULTAS)),
        "W2": rng.normal(size=(NEURONAS_OCULTAS, 10)) * np.sqrt(2 / NEURONAS_OCULTAS),
        "b2": np.zeros((1, 10)),
    }


def adelante(p, X):
    a1 = np.maximum(0, X @ p["W1"] + p["b1"])  # ReLU: los negativos pasan a 0
    a2 = softmax(a1 @ p["W2"] + p["b2"])
    return a1, a2


def calcular_perdida(y, probs):
    """Entropía cruzada: mira la probabilidad que se dio al dígito correcto."""
    return -np.mean(np.log(probs[np.arange(len(y)), y] + 1e-12))


def atras(p, X, y, a1, a2):
    n = len(X)
    y_onehot = np.eye(10)[y]              # 3 -> [0 0 0 1 0 0 0 0 0 0]
    d2 = (a2 - y_onehot) / n              # la misma forma que en XOR
    d1 = (d2 @ p["W2"].T) * (a1 > 0)      # derivada de ReLU: 1 si está activa
    return {
        "W1": X.T @ d1,
        "b1": d1.sum(axis=0, keepdims=True),
        "W2": a1.T @ d2,
        "b2": d2.sum(axis=0, keepdims=True),
    }


def evaluar(p, X, y):
    """Devuelve la pérdida y la exactitud (proporción de aciertos)."""
    _, probs = adelante(p, X)
    return calcular_perdida(y, probs), np.mean(probs.argmax(axis=1) == y)


def entrenar(entrenamiento, validacion):
    X, y = entrenamiento
    rng = np.random.default_rng(SEMILLA)
    p = inicializar(rng)
    historial = {"entrenamiento": [], "validación": []}

    for epoca in range(1, EPOCAS + 1):
        orden = rng.permutation(len(X))  # baraja los ejemplos en cada época
        for inicio in range(0, len(X), TAMANO_LOTE):
            lote = orden[inicio : inicio + TAMANO_LOTE]
            a1, a2 = adelante(p, X[lote])
            gradientes = atras(p, X[lote], y[lote], a1, a2)
            for nombre in p:
                p[nombre] -= TASA_APRENDIZAJE * gradientes[nombre]

        perdida_ent, exact_ent = evaluar(p, X, y)
        perdida_val, exact_val = evaluar(p, *validacion)
        historial["entrenamiento"].append(perdida_ent)
        historial["validación"].append(perdida_val)
        if epoca == 1 or epoca % 10 == 0:
            print(
                f"Época {epoca:3d} | pérdida ent. {perdida_ent:.3f}, val. {perdida_val:.3f}"
                f" | exactitud ent. {exact_ent:.1%}, val. {exact_val:.1%}"
            )
    return p, historial


def graficar(historial, X, y, predicho):
    """Curvas de pérdida a la izquierda; hasta 8 errores de la red a la derecha."""
    fig = plt.figure(figsize=(12, 4.5), layout="constrained")
    izquierda, derecha = fig.subfigures(1, 2)

    ax = izquierda.subplots()
    epocas = range(1, len(historial["entrenamiento"]) + 1)
    for nombre, valores in historial.items():
        ax.plot(epocas, valores, label=nombre)
    ax.set(title="Pérdida por época", xlabel="Época", ylabel="Pérdida")
    ax.legend()

    errores = np.flatnonzero(predicho != y)[:8]
    derecha.suptitle("Errores en los datos de prueba")
    for i, ax in enumerate(derecha.subplots(2, 4).flat):
        ax.axis("off")
        if i < len(errores):
            k = errores[i]
            ax.imshow(X[k].reshape(8, 8), cmap="gray_r")
            ax.set_title(f"Es {y[k]}, dijo {predicho[k]}", fontsize=10)

    fig.savefig(ARCHIVO_GRAFICA, dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    SALIDA.mkdir(exist_ok=True)
    entrenamiento, validacion, prueba = cargar_datos()
    print(f"Ejemplos: {len(entrenamiento[0])} entrenamiento, "
          f"{len(validacion[0])} validación, {len(prueba[0])} prueba\n")

    parametros, historial = entrenar(entrenamiento, validacion)
    np.savez(ARCHIVO_PESOS, **parametros)  # guarda lo aprendido para app_dibujo

    # Los datos de prueba se usan una sola vez, al final.
    X_pru, y_pru = prueba
    predicho = adelante(parametros, X_pru)[1].argmax(axis=1)
    aciertos = int(np.sum(predicho == y_pru))
    print(f"\nPrueba final: {aciertos} de {len(y_pru)} correctos ({aciertos / len(y_pru):.1%})")

    graficar(historial, X_pru, y_pru, predicho)
    print(f"Gráfica guardada en {ARCHIVO_GRAFICA}")
