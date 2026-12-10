#!/usr/bin/env python3
"""Ejecuta las teclas del Stream Deck que dependen del programa.

  deck-tecla.py agente <Claude|OpenCode|Codex> texto /clear     escribe el comando y Enter
  deck-tecla.py agente <Claude|OpenCode|Codex> teclas ctrl+x n  pulsa esas teclas, una tras otra
  deck-tecla.py agente <…> captura                              captura una región y la pega
  deck-tecla.py shell <comando …>                               lo escribe en una terminal sin agente
                                                                (con «…» no pulsa Enter: completas ahí)
  deck-tecla.py kitty <panel-derecha|panel-abajo|foco-izquierda|foco-derecha|ampliar|zoom-mas|zoom-menos|pestana|ventana|cerrar>
  deck-tecla.py atajo ctrl+shift+t [ctrl+s …]                  pulsa esos atajos en la ventana enfocada
  deck-tecla.py pegar <acción>                                  pega el texto de esa acción de deck.json
  deck-tecla.py xl <página|General|auto>                        página del XL a mano (queda fija) o automática
  deck-tecla.py historial | fijar | general | brillo
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from deck_comun import (CODIGOS, FIJADO, MODELO, MODIFICADORES, alternar_brillo, avisar, correr, kitten, pagina,
                        panel_de, panel_destino, ventana_activa)

SCRIPTS = Path(__file__).resolve().parent


def destino():
    panel = panel_destino()
    if not panel:
        avisar("No hay una kitty enfocada (o es anterior al cambio: ábrela de nuevo).")
        sys.exit(1)
    return panel


def teclas(p, *combos):
    for combo in combos:
        kitten(p["pid"], "send-key", "--match", f"id:{p['id']}", combo)
        time.sleep(0.06)


# señales de que el agente está preguntando algo: un Enter ahí aceptaría una opción
DIALOGO = re.compile(r"do you want|would you like|enter to (confirm|select|submit|approve)|esc to (cancel|reject)|"
                     r"[❯›] ?\d\.|allow once|permission required|\(y/n\)", re.I)


def hay_dialogo(p):
    texto = kitten(p["pid"], "get-text", "--extent", "screen", "--match", f"id:{p['id']}").stdout
    ultimas = [linea for linea in texto.splitlines() if linea.strip()][-15:]
    return bool(DIALOGO.search(" ".join(" ".join(ultimas).split())))


def escribir(p, texto):
    if hay_dialogo(p):
        avisar("Hay una pregunta en pantalla: respóndela primero. No envié nada.")
        return
    antes, falta, despues = texto.partition("…")  # «…» = escribe y espera a que completes ahí
    teclas(p, "ctrl+e", "ctrl+u")  # vacía la línea; se recupera con Ctrl+Y
    kitten(p["pid"], "send-text", "--match", f"id:{p['id']}", "--", antes + despues)
    time.sleep(0.15)  # Enter aparte: pegado al texto se toma como salto de línea
    if not falta:
        teclas(p, "enter")
    elif despues:
        teclas(p, *["left"] * len(despues))


def agente(nombre, tipo, *args):
    p = destino()
    if p["agente"] != nombre:
        avisar(f"Esa tecla es de {nombre}; en este panel hay {p['agente'] or 'una terminal'}.")
        return
    if tipo == "texto":
        escribir(p, " ".join(args))
    elif tipo == "teclas":
        teclas(p, *args)
    elif tipo == "captura":
        correr("bash", str(SCRIPTS / "captura-portapapeles.sh"), timeout=120)
        teclas(p, "ctrl+v")


def shell(*args):
    p = destino()
    if p["agente"]:
        avisar(f"Aquí está {p['agente']}: esa tecla es para la terminal.")
        return
    escribir(p, " ".join(args))


def historial():
    p = destino()
    if p["agente"]:
        avisar(f"Aquí está {p['agente']}: esa tecla es para la terminal.")
        return
    teclas(p, "ctrl+r")  # buscador de historial del shell


def atajo(*combos):
    """Pulsa los atajos con ydotool; si alguno no se entiende, no pulsa nada."""
    secuencias = []
    for combo in combos:
        *mods, tecla = combo.lower().split("+")
        if tecla not in CODIGOS or any(m not in MODIFICADORES for m in mods):
            avisar(f"No entiendo el atajo «{combo}».")
            return
        codigos = [MODIFICADORES[m] for m in mods] + [CODIGOS[tecla]]
        secuencias.append([f"{c}:1" for c in codigos] + [f"{c}:0" for c in reversed(codigos)])
    for s in secuencias:
        correr("ydotool", "key", *s)
        time.sleep(0.05)


def pegar(nombre):
    texto = json.loads(MODELO.read_text(encoding="utf-8"))["catalogo"].get(nombre, {}).get("pegar")
    if not texto:
        avisar(f"«{nombre}» no tiene texto para pegar.")
        return
    v = ventana_activa()
    if v.get("class") == "kitty":  # pegado entre corchetes: los saltos de línea no envían nada
        p = panel_de(v["pid"])
        if not p or hay_dialogo(p):
            avisar("No puedo pegar aquí (¿hay una pregunta en pantalla?).")
            return
        subprocess.run(["kitten", "@", "--to", f"unix:@kitty-{p['pid']}", "send-text", "--match", f"id:{p['id']}",
                        "--bracketed-paste=auto", "--stdin"], input=texto, text=True, timeout=10)
    else:
        subprocess.run(["wl-copy"], input=texto, text=True, stdout=subprocess.DEVNULL, timeout=10)
        time.sleep(0.15)
        atajo("ctrl+v")


def xl(destino_xl):
    if destino_xl == "auto":
        FIJADO.unlink(missing_ok=True)
        avisar("XL automático: cambia según la ventana.")
    else:
        FIJADO.touch()
        pagina("Default" if destino_xl == "General" else destino_xl)


def kitty(accion):
    p = destino()
    yo = f"id:{p['id']}"
    abrir = ("launch", "--source-window", yo, "--cwd=current")
    if accion == "panel-derecha":
        kitten(p["pid"], *abrir, "--next-to", yo, "--location=vsplit")
    elif accion == "panel-abajo":
        kitten(p["pid"], *abrir, "--next-to", yo, "--location=hsplit")
    elif accion.startswith("foco-"):
        lado = {"foco-izquierda": "left", "foco-derecha": "right"}[accion]
        kitten(p["pid"], "action", "--match", yo, "neighboring_window", lado)
    elif accion == "ampliar":
        kitten(p["pid"], "action", "--match", yo, "toggle_layout", "stack")
    elif accion.startswith("zoom-"):  # tamaño de letra, como Ctrl+Alt + = / - en kitty
        paso = {"zoom-mas": "+0.5", "zoom-menos": "-0.5"}[accion]
        kitten(p["pid"], "action", "--match", yo, "change_font_size", "all", paso)
    elif accion == "pestana":
        kitten(p["pid"], *abrir, "--type=tab")
    elif accion == "ventana":
        kitten(p["pid"], *abrir, "--type=os-window")
    elif accion == "cerrar":
        kitten(p["pid"], "close-window", "--match", yo)


def main():
    orden, *args = sys.argv[1:] or [""]
    if orden == "agente":
        agente(*args)
    elif orden == "shell":
        shell(*args)
    elif orden == "atajo":
        atajo(*args)
    elif orden == "pegar":
        pegar(" ".join(args))
    elif orden == "xl":
        xl(" ".join(args))
    elif orden == "historial":
        historial()
    elif orden == "kitty":
        kitty(*args)
    elif orden == "fijar":
        if FIJADO.exists():
            FIJADO.unlink()
            avisar("Página libre: vuelve a cambiar sola.")
        else:
            FIJADO.touch()
            avisar("📌 Página fijada.")
    elif orden == "general":
        FIJADO.unlink(missing_ok=True)
        pagina("Default")
    elif orden == "brillo":
        alternar_brillo()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
