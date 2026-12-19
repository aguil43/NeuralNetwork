"""Red convolucional (CNN) con PyTorch que reconoce los dígitos de MNIST.

MNIST: 70 000 dígitos escritos a mano, en imágenes de 28x28.

Novedades respecto a redes_numpy/red_digitos.py:
  - PyTorch calcula los gradientes: ya no escribimos la función `atras`.
  - Capas convolucionales: filtros pequeños que recorren la imagen buscando
    trazos, en vez de conectar cada neurona con todos los píxeles.
  - Dropout: apaga neuronas al azar al entrenar, para reducir el sobreajuste.
"""

import time
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from torchvision.datasets import MNIST

# --- Hiperparámetros ---
TASA_APRENDIZAJE = 0.001
EPOCAS = 5
TAMANO_LOTE = 64
SEMILLA = 42

DATOS = Path(__file__).resolve().parent.parent / "datos"
SALIDA = Path(__file__).parent / "salida"
ARCHIVO_PESOS = SALIDA / "pesos.pt"
ARCHIVO_GRAFICA = SALIDA / "resultados.png"


class CNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.capas = nn.Sequential(
            # entrada: 1 canal de 28x28 (escala de grises)
            nn.Conv2d(1, 16, kernel_size=3, padding=1),   # 16 filtros -> 16x28x28
            nn.ReLU(),
            nn.MaxPool2d(2),                              # a la mitad -> 16x14x14
            nn.Conv2d(16, 32, kernel_size=3, padding=1),  # 32 filtros -> 32x14x14
            nn.ReLU(),
            nn.MaxPool2d(2),                              # a la mitad -> 32x7x7
            nn.Flatten(),                                 # a una fila -> 1568
            nn.Dropout(0.25),
            nn.Linear(32 * 7 * 7, 64),
            nn.ReLU(),
            nn.Linear(64, 10),  # sin softmax: CrossEntropyLoss ya lo incluye
        )

    def forward(self, x):
        return self.capas(x)


def cargar_datos():
    """Devuelve 55 000 ejemplos de entrenamiento, 5 000 de validación y 10 000 de prueba."""
    def preparar(entrenamiento):
        datos = MNIST(DATOS, train=entrenamiento, download=True)
        return datos.data.unsqueeze(1).float() / 255, datos.targets

    X, y = preparar(True)
    orden = torch.randperm(len(X), generator=torch.Generator().manual_seed(SEMILLA))
    val, ent = orden[:5000], orden[5000:]
    return (X[ent], y[ent]), (X[val], y[val]), preparar(False)


@torch.no_grad()  # al evaluar no hacen falta gradientes
def predecir(modelo, X):
    modelo.eval()  # desactiva dropout
    return torch.cat([modelo(lote) for lote in X.split(1000)])


def evaluar(modelo, X, y):
    salida = predecir(modelo, X)
    perdida = nn.functional.cross_entropy(salida, y).item()
    return perdida, (salida.argmax(1) == y).float().mean().item()


def entrenar(modelo, entrenamiento, validacion):
    lotes = DataLoader(TensorDataset(*entrenamiento), batch_size=TAMANO_LOTE, shuffle=True)
    criterio = nn.CrossEntropyLoss()
    optimizador = torch.optim.Adam(modelo.parameters(), lr=TASA_APRENDIZAJE)
    mejor = float("inf")

    for epoca in range(1, EPOCAS + 1):
        inicio = time.time()
        modelo.train()  # activa dropout
        for X, y in lotes:
            optimizador.zero_grad()         # limpia los gradientes anteriores
            perdida = criterio(modelo(X), y)  # predicción y error
            perdida.backward()              # backpropagation automática
            optimizador.step()              # ajusta los pesos

        perdida_val, exactitud_val = evaluar(modelo, *validacion)
        marca = ""
        if perdida_val < mejor:  # conserva la mejor versión según validación
            mejor = perdida_val
            torch.save(modelo.state_dict(), ARCHIVO_PESOS)
            marca = "  <- guardada"
        print(f"Época {epoca} | pérdida val. {perdida_val:.4f} | "
              f"exactitud val. {exactitud_val:.2%} | {time.time() - inicio:.0f} s{marca}",
              flush=True)

    modelo.load_state_dict(torch.load(ARCHIVO_PESOS, weights_only=True))


def graficar_errores(X, y, predicho):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    errores = (predicho != y).nonzero().flatten()[:16].tolist()
    fig, ejes = plt.subplots(2, 8, figsize=(12, 3.8), layout="constrained")
    fig.suptitle("Errores en los datos de prueba")
    for ax in ejes.flat:
        ax.axis("off")
    for ax, k in zip(ejes.flat, errores):
        ax.imshow(X[k, 0], cmap="gray_r")
        ax.set_title(f"Es {y[k]}, dijo {predicho[k]}", fontsize=10)
    fig.savefig(ARCHIVO_GRAFICA, dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    SALIDA.mkdir(exist_ok=True)
    torch.manual_seed(SEMILLA)
    entrenamiento, validacion, (X_pru, y_pru) = cargar_datos()
    modelo = CNN()
    print(f"Parámetros de la red: {sum(p.numel() for p in modelo.parameters()):,}")

    entrenar(modelo, entrenamiento, validacion)

    # Los datos de prueba se usan una sola vez, al final.
    predicho = predecir(modelo, X_pru).argmax(1)
    aciertos = (predicho == y_pru).sum().item()
    print(f"\nPrueba final: {aciertos} de {len(y_pru)} correctos ({aciertos / len(y_pru):.2%})")
    graficar_errores(X_pru, y_pru, predicho)
    print(f"Gráfica guardada en {ARCHIVO_GRAFICA}")
