# Dibuja un dígito

Página web local para dibujar un dígito con el ratón o el dedo, y comparar la respuesta de la red de NumPy con la de la CNN.

## Uso

Entrena primero las redes. La segunda es opcional:

```bash
python redes_numpy/red_digitos.py
python cnn_mnist/cnn_mnist.py
```

Después inicia la página:

```bash
python app_dibujo/dibujar.py          # puerto 8000
python app_dibujo/dibujar.py 8080     # otro puerto
```

El programa muestra las direcciones para abrirla desde el mismo equipo o desde otro de la red privada. Se cierra con `Ctrl+C`.

## Cómo funciona

1. El navegador envía a Python los puntos de cada trazo.
2. Python los centra, los escala y los pinta como las imágenes con las que aprendió cada red: 8x8 para la de NumPy y 28x28 para la CNN.
3. Cada red devuelve diez probabilidades, y la página muestra también la imagen que recibió.

El paso 2 importa mucho: con un trazo demasiado fino, la red de NumPy confundía el 1 con el 3.

## Limitaciones

- Siempre responde un dígito, aunque dibujes una letra.
- **Seguridad**: escucha en `0.0.0.0`, sin contraseña ni cifrado, así que puede usarla cualquiera que tenga acceso a tu red. No abras el puerto a internet. Para limitarla a tu equipo, cambia `DIRECCION` a `"127.0.0.1"` en `dibujar.py`.
