"""Descarga el modelo que redacta las explicaciones (2.6 GB, una sola vez).

Uso:  python asistente_frc/descargar_modelo.py

Es Gemma 4 E2B, de Google, con licencia Apache 2.0, comprimido a 4 bits por
Unsloth para que funcione en una CPU.
"""

import hashlib
import sys
import urllib.request

from explicador import ARCHIVO_MODELO

URL = ("https://huggingface.co/unsloth/gemma-4-E2B-it-qat-GGUF/resolve/"
       "66a399f68ddd113b06dff02fca9523e55465d11d/" + ARCHIVO_MODELO.name)
SHA256 = "e531007218dfab990486a5de7676a6932d6ea8dea233d1f698d7c21cf8a16889"

if __name__ == "__main__":
    if ARCHIVO_MODELO.exists():
        sys.exit(f"El modelo ya está en {ARCHIVO_MODELO}")
    ARCHIVO_MODELO.parent.mkdir(parents=True, exist_ok=True)
    temporal = ARCHIVO_MODELO.with_suffix(".parcial")
    suma, total = hashlib.sha256(), 0
    with urllib.request.urlopen(URL) as origen, open(temporal, "wb") as destino:
        while trozo := origen.read(1 << 20):
            destino.write(trozo)
            suma.update(trozo)
            total += len(trozo)
            print(f"\r{total / 1e9:.2f} GB", end="", flush=True)
    print()
    if suma.hexdigest() != SHA256:
        temporal.unlink()
        sys.exit("La descarga llegó dañada. Vuelve a intentarlo.")
    temporal.rename(ARCHIVO_MODELO)
    print("Modelo listo.")
