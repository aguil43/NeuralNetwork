"""Red neuronal desde cero con NumPy que aprende la función XOR.

Arquitectura:  2 entradas -> 4 neuronas ocultas (tanh) -> 1 salida (sigmoide)

XOR devuelve 1 solo cuando las dos entradas son distintas. Una neurona sola no
puede aprenderla (no hay una recta que separe los casos), por eso hace falta
una capa oculta.
"""

import numpy as np

# --- 1. Datos: cada fila es un ejemplo ---
X = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], dtype=float)  # forma (4, 2)
y = np.array([[0], [1], [1], [0]], dtype=float)              # forma (4, 1)

# --- 2. Hiperparámetros: los eliges tú, la red no los aprende ---
NEURONAS_OCULTAS = 4
TASA_APRENDIZAJE = 0.5
EPOCAS = 5000
SEMILLA = 42


def sigmoide(z):
    """Convierte cualquier número en un valor entre 0 y 1."""
    return 1 / (1 + np.exp(-z))


def inicializar(rng):
    """Crea los pesos al azar (si fueran iguales, las neuronas aprenderían lo mismo)."""
    return {
        "W1": rng.normal(size=(2, NEURONAS_OCULTAS)),
        "b1": np.zeros((1, NEURONAS_OCULTAS)),
        "W2": rng.normal(size=(NEURONAS_OCULTAS, 1)),
        "b2": np.zeros((1, 1)),
    }


def adelante(p, X):
    """Propagación hacia adelante: de las entradas a la predicción."""
    a1 = np.tanh(X @ p["W1"] + p["b1"])      # salida de la capa oculta
    a2 = sigmoide(a1 @ p["W2"] + p["b2"])    # predicción final
    return a1, a2


def calcular_perdida(y, prediccion):
    """Entropía cruzada binaria: crece cuanto más se equivoca la red."""
    q = np.clip(prediccion, 1e-12, 1 - 1e-12)  # evita log(0)
    return -np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))


def atras(p, X, y, a1, a2):
    """Backpropagation: cuánto influye cada peso en el error (regla de la cadena)."""
    n = len(X)
    d2 = (a2 - y) / n                        # error en la salida
    d1 = (d2 @ p["W2"].T) * (1 - a1**2)      # error repartido a la capa oculta
    return {
        "W1": X.T @ d1,
        "b1": d1.sum(axis=0, keepdims=True),
        "W2": a1.T @ d2,
        "b2": d2.sum(axis=0, keepdims=True),
    }


def entrenar():
    p = inicializar(np.random.default_rng(SEMILLA))
    for epoca in range(EPOCAS + 1):
        a1, a2 = adelante(p, X)
        if epoca % 1000 == 0:
            print(f"Época {epoca:5d} | pérdida = {calcular_perdida(y, a2):.4f}")
        gradientes = atras(p, X, y, a1, a2)
        for nombre in p:  # descenso de gradiente: un paso contra el error
            p[nombre] -= TASA_APRENDIZAJE * gradientes[nombre]
    return p


if __name__ == "__main__":
    parametros = entrenar()
    _, predicciones = adelante(parametros, X)
    print("\nEntrada  Esperado  Predicción")
    for entrada, esperado, pred in zip(X, y, predicciones):
        print(f"{entrada.astype(int)}    {int(esperado[0])}         {pred[0]:.3f}")
