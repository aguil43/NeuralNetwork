# Redes neuronales con NumPy

Dos redes escritas sin librerías de redes neuronales. La propagación hacia adelante, el *backpropagation* y la actualización de los pesos están a la vista.

## `red_xor.py`

Aprende la función XOR: devuelve 1 solo si sus dos entradas son distintas.

- **Arquitectura**: 2 entradas → 4 neuronas (tanh) → 1 salida (sigmoide)
- **Resultado**: acierta los cuatro casos

```bash
python redes_numpy/red_xor.py
```

## `red_digitos.py`

Reconoce dígitos escritos a mano en imágenes de 8x8.

- **Arquitectura**: 64 píxeles → 32 neuronas (ReLU) → 10 salidas (softmax)
- **Datos**: 1078 imágenes de entrenamiento, 359 de validación y 360 de prueba
- **Resultado**: 342 de 360 aciertos en prueba (95.0%)

```bash
python redes_numpy/red_digitos.py
```

Genera en `salida/`:

- `digitos_pesos.npz`: la red entrenada, que usa [`app_dibujo`](../app_dibujo/README.md)
- `digitos_resultados.png`: curvas de pérdida y ejemplos de errores

## Para experimentar

Los hiperparámetros están al inicio de cada archivo. Cambia uno cada vez:

- `NEURONAS_OCULTAS = 1` en XOR: la red no tiene capacidad para resolverlo.
- `TASA_APRENDIZAJE = 0.01`: aprende mucho más despacio.
- `NEURONAS_OCULTAS = 4` o `256` en dígitos: compara la exactitud de validación, no la de prueba.
