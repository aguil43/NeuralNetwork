"""Muestra explicaciones de preguntas variadas, para revisarlas a mano.

Uso:  python asistente_frc/evaluar_explicaciones.py
"""

import time

from asistente import cargar_buscador, decidir
from explicador import FRAGMENTOS_A_EXPLICAR, Explicador, filas_originales, sin_respaldo

PREGUNTAS = [
    "¿cuánto torque tiene un motor NEO?", "¿qué motor es más potente, el NEO Vortex o el Kraken X60?",
    "¿qué es feedforward?", "¿cómo filtro el ruido de un sensor?",
    "¿cómo asigno un comando a un botón del control?", "¿cómo configuro el radio?",
    "¿qué calibre de cable necesito para la batería?", "el SPARK MAX parpadea en naranja, ¿qué significa?",
    "¿a qué presión debe trabajar el sistema neumático?", "¿qué material uso para las placas del robot?",
    "¿cómo diseño un intake?", "¿cuánto debe pesar el robot como máximo?",
]

if __name__ == "__main__":
    buscador, explicador = cargar_buscador(), Explicador()
    for pregunta in PREGUNTAS:
        destino, resultados, _ = decidir(buscador, pregunta, FRAGMENTOS_A_EXPLICAR)
        inicio = time.time()
        texto = "".join(explicador(pregunta, resultados))
        print(f"\n>>> {pregunta}  [{destino}, {time.time() - inicio:.0f} s]\n{texto}")
        for i, f in enumerate(resultados, 1):
            print(f"   [{i}] {f['fuente']}: {f['ruta']}")
        for i, _, fila in filas_originales(texto, pregunta, resultados):
            print(f"   TABLA [{i}] {fila}")
        if dudosos := sin_respaldo(texto, pregunta, resultados):
            print("   AVISO:", dudosos)
