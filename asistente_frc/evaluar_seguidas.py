"""Mide si el asistente entiende las preguntas que dependen de la anterior.

Uso:  python asistente_frc/evaluar_seguidas.py

Cada caso tiene la pregunta anterior, la nueva y las palabras que debe contener
la pregunta completa. Con None, la nueva ya se entiende sola y no debe cambiar.
"""

import contextlib
import io
import re

from asistente import Asistente

CASOS = [
    ("explicame el PID con codigo", "¿y en python?", ["pid", "python"]),
    ("explicame el PID con codigo", "¿para qué sirve la I?", ["pid"]),
    ("¿cuánto torque tiene un motor NEO?", "¿y el Kraken?", ["torque", "kraken"]),
    ("¿cuánto torque tiene un motor NEO?", "¿y cuánto pesa?", ["pesa", "neo"]),
    ("¿qué es un brownout?", "¿cómo lo evito?", ["brownout"]),
    ("código de un elevador en github", "¿y de otros equipos?", ["elevador", "equipos"]),
    ("el SPARK MAX parpadea en naranja, ¿qué significa?", "¿y si es verde?", ["spark max", "verde"]),
    ("¿qué es swerve?", "explícalo más sencillo", ["swerve"]),
    ("¿qué es swerve?", "¿qué ventajas tiene?", ["swerve"]),
    ("¿qué es el PID?", "muéstrame el código", ["pid", "código"]),
    # Casos que no se usaron para escribir las instrucciones
    ("¿cómo conecto el Pneumatic Hub?", "¿qué cable uso para eso?", ["pneumatic hub", "cable"]),
    ("¿qué es la odometría?", "¿y cómo la programo?", ["odometría", "program"]),
    ("¿cómo hago un autónomo?", "ponme un ejemplo en c++", ["autónomo", "c++"]),
    ("¿qué es un AprilTag?", "¿qué cámara necesito?", ["apriltag", "cámara"]),
    ("¿cómo tenso una cadena?", "¿y una banda?", ["tens", "banda"]),
    ("código para leer un encoder", "ahora del equipo 1540", ["código", "encoder", "1540"]),
    ("¿para qué sirve la I en un controlador PID?", "¿y el del equipo 1540?", ["código", "pid", "1540"]),
    ("¿cómo programo la odometría?", "¿y en github?", ["código", "odometría", "github"]),
    ("¿cómo registro named commands?", "código para usar motion magic", None),
    ("código para usar motion magic", "código de limelight de fabricantes", None),
    ("¿qué es un CANcoder?", "¿cómo lo conecto al Kraken?", ["cancoder", "kraken"]),
    ("¿cómo configuro el radio?", "¿qué es feedforward?", None),
    ("¿qué es feedforward?", "¿qué calibre de cable necesito para la batería?", None),
    ("¿qué es un brownout?", "¿cómo diseño un intake?", None),
    ("¿qué es un encoder?", "cómo programan los equipos su shooter", None),
    ("¿cómo tenso una cadena?", "¿qué es la CAN bus?", None),
    ("¿qué es swerve?", "¿cómo actualizo el firmware del SPARK MAX?", None),
]


def simple(texto):
    return re.sub(r"[^\w+ ]", "", texto.lower()).strip()


if __name__ == "__main__":
    asistente, aciertos = Asistente(), 0
    for anterior, nueva, esperadas in CASOS:
        asistente.previa = anterior
        with contextlib.redirect_stdout(io.StringIO()):
            completa = asistente.completar(nueva)
        bien = (simple(completa) == simple(nueva) if esperadas is None
                else all(p in completa.lower() for p in esperadas))
        aciertos += bien
        print(f"{'bien' if bien else 'MAL '}  {anterior} | {nueva}  ->  {completa}")
    print(f"\nAciertos: {aciertos} de {len(CASOS)}")
