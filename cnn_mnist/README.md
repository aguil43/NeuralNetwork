# Red convolucional con PyTorch

Reconoce los dígitos de MNIST: 70 000 imágenes de 28x28. PyTorch calcula los gradientes, así que no hace falta escribir el *backpropagation*.

```bash
python cnn_mnist/cnn_mnist.py
```

La primera vez descarga MNIST en `datos/` (unos 64 MB en disco).

## Arquitectura

| Capa | Salida |
|---|---|
| Entrada | 1x28x28 |
| Convolución de 16 filtros 3x3, ReLU y MaxPool | 16x14x14 |
| Convolución de 32 filtros 3x3, ReLU y MaxPool | 32x7x7 |
| Dropout 25% y capa densa con ReLU | 64 |
| Capa densa | 10 |

En total tiene 105 866 parámetros.

## Resultados

Con 5 épocas de unos 9 segundos cada una, acierta **9897 de 10 000** imágenes de prueba (98.97%). Se usan 55 000 imágenes para entrenar y 5000 para validar.

Genera en `salida/`:

- `pesos.pt`: la versión con menor pérdida de validación, que usa [`app_dibujo`](../app_dibujo/README.md)
- `resultados.png`: 16 de los errores en los datos de prueba
