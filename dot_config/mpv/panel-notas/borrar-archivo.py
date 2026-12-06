#!/usr/bin/env python3
"""borrar-archivo.py — borra el archivo que mpv está reproduciendo (tecla Delete de notas.lua) y su .lrc.

Uso: borrar-archivo.py RUTA [PID_DE_MPV [URL_DEL_CELULAR]]      Imprime una línea JSON: {"ok": bool, ...}

Tres casos:
  1. Abierto desde Dolphin con el celular (MTP): mpv reproduce una COPIA en ~/.cache/kioexec/...; el original
     está en el celular. La URL (mtp:/...) se saca de la línea de comando de kioexec, el proceso padre de mpv.
     Se borra el original con kioclient (MTP no tiene papelera: es DEFINITIVO en el celular) + su .lrc.
     Red de seguridad: la copia local (y el .lrc, que se baja antes) va a la papelera de la PC, así que
     se puede recuperar y volver a subir.
  2. Ruta de gvfs (/run/user/.../gvfs/...): tampoco hay papelera → borrado definitivo.
  3. Archivo normal de la PC (música o video): papelera (recuperable), junto con su .lrc.

El .lrc (letra sincronizada) es el hermano del archivo: «nombre_private.lrc» (SnapTube) o «nombre.lrc».
"""
import json
import os
import re
import subprocess
import sys
from urllib.parse import unquote

CACHE_KIO = os.path.expanduser("~/.cache/kioexec/")
CACHE_CEL = os.path.expanduser("~/.cache/mpv-celular/")  # descargas de celular.lua
SUFIJOS_LRC = ("_private.lrc", ".lrc")
ESPERA = 90  # segundos máx. por operación con el celular


def salir(d):
    print(json.dumps(d, ensure_ascii=False))
    sys.exit(0 if d.get("ok") else 1)


def padre(pid):
    """PID del proceso padre (campo 4 de /proc/PID/stat; el nombre puede traer espacios y paréntesis)."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            return int(f.read().rsplit(b")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def origen_kio(ruta, pid):
    """URL original (mtp:/…) de la copia que kioexec dejó en la caché; None si no se encuentra."""
    nombre = os.path.basename(ruta)
    for _ in range(4):  # mpv -> kioexec (por si hay un envoltorio en medio)
        pid = padre(pid)
        if pid <= 1:
            return None
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        if not args or not args[0].endswith("kioexec"):
            continue
        urls = [a for a in args[1:] if re.match(r"^[a-z][a-z0-9+.-]*:/", a) and not a.startswith("file:")]
        for u in urls:  # con varios archivos abiertos a la vez, el que tiene el mismo nombre
            if os.path.basename(u) == nombre or os.path.basename(unquote(u)) == nombre:
                return u
        return None
    return None


CARPETAS_CELULAR = [
    "mtp:/S24 Ultra de Fer/Almacenamiento interno/snaptube/download/SnapTube Audio",
    "mtp:/S24 Ultra de Fer/Almacenamiento interno/snaptube/download/SnapTube Video",
    "mtp:/S24 Ultra de Fer/Almacenamiento interno/snaptube/download/SnapTube Image",
]


def origen_por_nombre(ruta):
    """Plan B (copia de una sesión anterior, sin kioexec vivo): busca el mismo nombre en las carpetas de SnapTube
    del celular y en las carpetas de cualquier kioexec vivo. Solo si aparece UNA vez."""
    nombre = os.path.basename(ruta)
    carpetas = list(CARPETAS_CELULAR)
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            continue
        if args and args[0].endswith("kioexec"):
            carpetas += [u.rsplit("/", 1)[0] for u in args[1:] if re.match(r"^mtp:/", u)]
    hallados = []
    for c in dict.fromkeys(carpetas):
        try:
            r = kio("ls", c + "/")
        except subprocess.TimeoutExpired:
            continue
        if r.returncode == 0 and nombre in r.stdout.splitlines():
            hallados.append(c + "/" + nombre)
    return hallados[0] if len(hallados) == 1 else None


def kio(*args):
    return subprocess.run(["kioclient", "--noninteractive", *args], capture_output=True, text=True, timeout=ESPERA)


def existe_en_celular(url):
    r = kio("stat", url)
    return r.returncode == 0 and "NAME" in r.stdout


def lrc_de(base):
    """Rutas/URLs candidatas del .lrc de «base» (quita la extensión del archivo)."""
    stem = os.path.splitext(base)[0]
    return [stem + s for s in SUFIJOS_LRC]


def a_papelera_o_borrar(f):
    r = subprocess.run(["gio", "trash", f], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        try:
            os.remove(f)
        except OSError:
            pass


def borrar_celular(url, copia):
    borrados, locales = [], [copia]
    carpeta_local = os.path.dirname(copia)
    for objetivo in [url] + lrc_de(url):
        if not existe_en_celular(objetivo):
            if objetivo == url:
                return {"ok": False, "error": "el archivo ya no está en el celular (¿desconectado?)"}
            continue
        if objetivo != url:  # el .lrc pesa nada: se baja antes de borrarlo, para poder recuperarlo
            dest = os.path.join(carpeta_local, unquote(os.path.basename(objetivo)))
            if kio("copy", objetivo, dest).returncode == 0 and os.path.isfile(dest):
                locales.append(dest)
        r = kio("rm", objetivo)
        if r.returncode != 0 or existe_en_celular(objetivo):
            return {"ok": False, "error": (r.stderr.strip() or "no se pudo borrar en el celular"), "borrados": borrados}
        borrados.append(unquote(os.path.basename(objetivo)))
    for f in locales:
        a_papelera_o_borrar(f)
    return {"ok": True, "modo": "celular", "borrados": borrados}


def borrar_local(ruta, definitivo):
    borrados = []
    for f in [ruta] + [c for c in lrc_de(ruta) if os.path.isfile(c)]:
        if definitivo:
            try:
                os.remove(f)
            except OSError as e:
                return {"ok": False, "error": str(e), "borrados": borrados}
        else:
            r = subprocess.run(["gio", "trash", f], capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                return {"ok": False, "error": r.stderr.strip() or "gio trash falló", "borrados": borrados}
        borrados.append(os.path.basename(f))
    return {"ok": True, "modo": "definitivo" if definitivo else "papelera", "borrados": borrados}


def main():
    if len(sys.argv) < 2:
        salir({"ok": False, "error": "falta la ruta"})
    ruta = os.path.abspath(sys.argv[1])
    pid = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 0
    if not os.path.isfile(ruta):
        salir({"ok": False, "error": "el archivo no existe"})
    if ruta.startswith((CACHE_KIO, CACHE_CEL)):
        url = (sys.argv[3] if len(sys.argv) > 3 else "") or origen_kio(ruta, pid) or origen_por_nombre(ruta)
        if not url:
            salir({"ok": False, "error": "no encuentro el original en el celular (copia vieja: ábrelo de nuevo desde Dolphin)"})
        salir(borrar_celular(url, ruta))
    salir(borrar_local(ruta, "/gvfs/" in ruta))


if __name__ == "__main__":
    try:
        main()
    except subprocess.TimeoutExpired:
        salir({"ok": False, "error": "el celular no responde (tiempo agotado)"})
