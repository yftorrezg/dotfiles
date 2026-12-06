#!/usr/bin/env python3
"""celular.py — ayudante de celular.lua: carpeta del celular (MTP) como lista de reproducción de mpv.

  celular.py origen RUTA PID   → {"ok":true,"url":"mtp:/…/archivo.mp3","dir":"mtp:/…"}   (de dónde vino la copia de Dolphin)
  celular.py listar DIR_URL    → {"ok":true,"nombres":[…]}   audio/video de la carpeta, en el orden de Dolphin
  celular.py bajar URL DEST    → baja URL a DEST (sale 0 si ya está); varios procesos a la vez no se pisan
"""
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
EXT_MEDIA = {"mp3", "m4a", "aac", "ogg", "opus", "flac", "wav", "wma", "mka",
             "mp4", "mkv", "webm", "mov", "avi", "3gp", "m4v", "ts", "mpg", "mpeg", "wmv", "flv"}


def borrar():
    """Reutiliza origen_kio / origen_por_nombre de borrar-archivo.py (el nombre lleva guion: no se puede importar normal)."""
    spec = importlib.util.spec_from_file_location("borrar_archivo", os.path.join(AQUI, "borrar-archivo.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clave_dolphin(nombre):
    """Orden de Dolphin: sin mayúsculas ni acentos, números por su valor (2 < 10), y signos < dígitos < letras."""
    n = unicodedata.normalize("NFKD", nombre).casefold()
    n = "".join(c for c in n if not unicodedata.combining(c))
    clave = []
    for tok in re.findall(r"\d+|\D", n):
        if tok.isdigit():
            clave.append((1, int(tok), 0))
        else:
            clave.append((2 if tok.isalpha() else 0, 0, ord(tok)))
    return clave


def salir(d, codigo=None):
    print(json.dumps(d, ensure_ascii=False))
    sys.exit((0 if d.get("ok") else 1) if codigo is None else codigo)


def main():
    if len(sys.argv) < 3:
        salir({"ok": False, "error": "faltan argumentos"})
    cmd = sys.argv[1]
    if cmd == "origen":
        b = borrar()
        ruta = os.path.abspath(sys.argv[2])
        pid = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 0
        url = b.origen_kio(ruta, pid) or b.origen_por_nombre(ruta)
        if not url:
            salir({"ok": False, "error": "sin origen"})
        salir({"ok": True, "url": url, "dir": url.rsplit("/", 1)[0]})
    if cmd == "listar":
        r = subprocess.run(["kioclient", "--noninteractive", "ls", sys.argv[2].rstrip("/") + "/"],
                           capture_output=True, text=True, timeout=90)
        if r.returncode != 0:
            salir({"ok": False, "error": r.stderr.strip() or "no pude listar la carpeta"})
        nombres = {l for l in r.stdout.splitlines()
                   if l and "." in l and l.rsplit(".", 1)[1].lower() in EXT_MEDIA}
        salir({"ok": True, "nombres": sorted(nombres, key=clave_dolphin)})
    if cmd == "bajar":
        url, dest = sys.argv[2], sys.argv[3]
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # si otro proceso ya lo está bajando, espera y luego ya existe
            if os.path.isfile(dest):
                sys.exit(0)
            parte = dest + ".part"
            r = subprocess.run(["kioclient", "--noninteractive", "--overwrite", "copy", url, parte],
                               capture_output=True, text=True, timeout=600)
            if r.returncode != 0 or not os.path.isfile(parte):
                try:
                    os.remove(parte)
                except OSError:
                    pass
                print(r.stderr.strip() or "no pude bajar el archivo", file=sys.stderr)
                sys.exit(1)
            os.replace(parte, dest)
        sys.exit(0)
    salir({"ok": False, "error": "orden desconocida"})


if __name__ == "__main__":
    try:
        main()
    except subprocess.TimeoutExpired:
        salir({"ok": False, "error": "el celular no responde (tiempo agotado)"})
