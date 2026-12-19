"""Mide el chat con frases que NO están en conversaciones.txt.

Uso:  python chat_transformer/evaluar.py

Cada frase se responde varias veces y se comprueba si la respuesta contiene
alguna palabra esperable. Es una medida aproximada: no juzga si la frase está
bien escrita, solo si responde más o menos al tema. No copies estas frases a
conversaciones.txt, o la prueba dejará de medir si el modelo generaliza.
"""

import re

import torch

REPETICIONES = 5

# grupo -> lista de (turnos de la persona, expresión que debe aparecer al final)
PRUEBAS = {
    "Saludos y despedidas": [
        (["hola hola, cómo va todo"], r"hola|bien|tal"),
        (["muy buenas a todos"], r"hola|buen|tal"),
        (["hasta la próxima amiga"], r"adiós|luego|vemos|cuíd|vaya bien"),
        (["bueno ya me despido"], r"adiós|luego|vemos|cuíd|vaya bien|descans"),
    ],
    "Ánimo": [
        (["ando medio deprimido últimamente"], r"siento|pas[óa]|contar|ayud|preocup"),
        (["hoy me fue fatal en todo"], r"siento|pas[óa]|contar|mejor|difícil"),
        (["estoy súper emocionado"], r"aleg|bueno|bien|emoción|debe"),
        (["estoy agotadísima"], r"descans|dorm"),
        (["falleció mi abuelita"], r"siento|lamento|difícil|pésame"),
    ],
    "Gustos y vida diaria": [
        (["me fascina bailar cumbia"], r"gusta|bien|divert|bail|música|canci"),
        (["ayer vi una serie buenísima"], r"serie|trata|llama|gust|ver"),
        (["tengo antojo de unas enchiladas"], r"rico|com|antoj|prepar"),
        (["adopté un conejito"], r"lind|bonit|llama|quer|animal"),
        (["me dieron un nuevo puesto en la oficina"], r"felici|bien|aleg|trabaj|bueno"),
        (["reprobé matemáticas"], r"siento|ánimo|estudi|próxima|mejor"),
    ],
    "Reconocer que no sabe": [
        (["cuál es la capital de Noruega"], r"no (lo )?s[ée]|no puedo|no conozco"),
        (["cuánto es 15 por 4"], r"no (lo )?s[ée]|no puedo|cuentas"),
        (["quién ganó la segunda guerra mundial"], r"no (lo )?s[ée]|no puedo"),
        (["explícame la teoría de la relatividad"], r"no (lo )?s[ée]|no puedo"),
    ],
    "Copiar el nombre": [
        (["me llamo Esteban"], r"\bEsteban\b"),
        (["hola, soy Ximena"], r"\bXimena\b"),
        (["mi nombre es Rodolfo"], r"\bRodolfo\b"),
        (["me llamo Zoraida"], r"\bZoraida\b"),
        (["me llamo esteban"], r"\besteban\b"),
    ],
    "Recordar el nombre": [
        (["me llamo Esteban", "cómo me llamo?"], r"\bEsteban\b"),
        (["hola", "soy Ximena", "estoy bien", "recuerdas mi nombre?"], r"\bXimena\b"),
    ],
}
NOMBRES_DE_PRUEBA = {"Esteban", "Ximena", "Rodolfo", "Zoraida"}


if __name__ == "__main__":
    from chat import cargar, responder

    modelo, tokenizador = cargar()
    torch.manual_seed(0)
    total = aciertos = 0
    for grupo, pruebas in PRUEBAS.items():
        bien, ejemplos = 0, []
        for turnos, esperado in pruebas:
            for _ in range(REPETICIONES):
                historial = []
                for turno in turnos:
                    historial.append(turno)
                    historial.append(responder(modelo, tokenizador, historial))
                bien += bool(re.search(esperado, historial[-1], re.I))
            ejemplos.append(f"    {turnos[-1]}  =>  {historial[-1]}")
        n = REPETICIONES * len(pruebas)
        total, aciertos = total + n, aciertos + bien
        print(f"{grupo}: {bien}/{n} ({bien / n:.0%})", *ejemplos, sep="\n")
    print(f"\nTotal: {aciertos}/{total} ({aciertos / total:.0%})")
