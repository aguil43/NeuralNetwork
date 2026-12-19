"""El mini-GPT: un Transformer pequeño que predice el siguiente token."""

import torch
from torch import nn
from torch.nn import functional as F

# --- Arquitectura (si cambias algo, hay que volver a entrenar desde cero) ---
VOCABULARIO = 6000   # cantidad de tokens distintos
CONTEXTO = 96        # cuántos tokens recuerda como máximo
DIMENSION = 256      # tamaño del vector que representa cada token
CABEZAS = 8          # "miradas" simultáneas de cada capa de atención
CAPAS = 4
DROPOUT = 0.1


class Bloque(nn.Module):
    """Atención (los tokens se consultan entre sí) y una red densa."""

    def __init__(self):
        super().__init__()
        self.norma1, self.norma2 = nn.LayerNorm(DIMENSION), nn.LayerNorm(DIMENSION)
        self.qkv = nn.Linear(DIMENSION, 3 * DIMENSION)
        self.salida = nn.Linear(DIMENSION, DIMENSION)
        self.densa = nn.Sequential(
            nn.Linear(DIMENSION, 4 * DIMENSION), nn.GELU(),
            nn.Linear(4 * DIMENSION, DIMENSION), nn.Dropout(DROPOUT),
        )

    def atencion(self, x):
        B, T, D = x.shape
        # Cada token crea una consulta (q), una clave (k) y un valor (v).
        q, k, v = (self.qkv(x).view(B, T, 3, CABEZAS, D // CABEZAS)
                   .permute(2, 0, 3, 1, 4))
        # is_causal: cada token solo mira los anteriores, nunca el futuro.
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        return F.dropout(self.salida(y.transpose(1, 2).reshape(B, T, D)),
                         DROPOUT, self.training)

    def forward(self, x):
        x = x + self.atencion(self.norma1(x))
        return x + self.densa(self.norma2(x))


class MiniGPT(nn.Module):
    def __init__(self):
        super().__init__()
        self.tokens = nn.Embedding(VOCABULARIO, DIMENSION)
        self.posiciones = nn.Embedding(CONTEXTO, DIMENSION)
        self.bloques = nn.Sequential(*[Bloque() for _ in range(CAPAS)])
        self.norma = nn.LayerNorm(DIMENSION)
        for p in (self.tokens.weight, self.posiciones.weight):
            nn.init.normal_(p, std=0.02)

    def forward(self, ids):
        x = self.tokens(ids) + self.posiciones(torch.arange(ids.shape[1]))
        x = self.norma(self.bloques(x))
        return x @ self.tokens.weight.T  # puntuación de cada token posible
