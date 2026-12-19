"""¿Sale el código de la página correcta cuando se pide un ejemplo?

Uso: python evaluar_codigo.py
"""
from buscador import Buscador

# (petición, trozos de dirección válidos)
PETICIONES = [
    ("explicame el PID con codigo", ["pidcontroller", "pid-controller", "/pid-"]),
    ("código para leer un encoder", ["encoder"]),
    ("ejemplo de solenoide", ["pneumatics", "solenoid"]),
    ("código de swerve", ["swerve"]),
    ("código para usar motion magic", ["motion-magic"]),
    ("código para configurar el límite de corriente del Kraken", ["current-limits"]),
    ("código de feedforward", ["feedforward"]),
    ("ejemplo de un comando", ["commandbased", "command-based"]),
    ("código para un filtro de ruido", ["filters"]),
    ("código para configurar AutoBuilder", ["build-an-auto"]),
    ("código para registrar named commands", ["named-commands"]),
    ("código para encender tiras de leds", ["addressable-leds"]),
    ("código para leer el giroscopio", ["gyro"]),
    ("código de perfil trapezoidal", ["trapezoid", "profiled"]),
    ("código para cambiar el pipeline de la Limelight", ["limelightlib"]),
    ("código de odometría", ["odometry", "pose-estimators"]),
]


def evaluar(buscador, mostrar=True):
    bien = 0
    for peticion, validas in PETICIONES:
        ejemplos = buscador.buscar_codigo(peticion, "java")
        url = ejemplos[0]["url"] if ejemplos else "(nada)"
        correcto = any(v in url.lower() for v in validas)
        bien += correcto
        if mostrar and not correcto:
            print(f"FALLO {peticion}\n      {url}")
    return bien


if __name__ == "__main__":
    print(f"Código de la página correcta: {evaluar(Buscador())}/{len(PETICIONES)}")
