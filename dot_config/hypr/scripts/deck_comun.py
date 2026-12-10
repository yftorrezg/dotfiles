"""Lo que comparten deck-contexto.py (cambia la página del XL) y deck-tecla.py (ejecuta las teclas)."""
import json
import os
import subprocess
import time
from pathlib import Path

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
FIJADO = RUNTIME / "deck-fijado"          # existe = la página no cambia sola
ULTIMO_PANEL = RUNTIME / "deck-panel.json"  # último panel de kitty enfocado
AJUSTES = Path.home() / ".config/opendeck/settings.json"
XL = "sd-A00NA538346JSS"
MODELO = Path.home() / "Documentos/StreamDeck/deck.json"  # lo edita la web de los decks
# códigos de tecla de Linux (teclado US), para las teclas de tipo «atajo»
MODIFICADORES = {"ctrl": 29, "shift": 42, "alt": 56, "super": 125}
CODIGOS = {
    **dict(zip("1234567890", range(2, 12))), **dict(zip("qwertyuiop", range(16, 26))),
    **dict(zip("asdfghjkl", range(30, 39))), **dict(zip("zxcvbnm", range(44, 51))),
    **{f"f{i}": 58 + i for i in range(1, 11)}, "f11": 87, "f12": 88,
    "escape": 1, "-": 12, "=": 13, "backspace": 14, "tab": 15, "[": 26, "]": 27, "enter": 28, ";": 39, "'": 40,
    "`": 41, "\\": 43, ",": 51, ".": 52, "/": 53, "space": 57, "home": 102, "up": 103, "pageup": 104, "left": 105,
    "right": 106, "end": 107, "down": 108, "pagedown": 109, "insert": 110, "delete": 111,
}
# si no hay deck.json (otro equipo), estas son las páginas que aparecen solas
PROCESOS = {"claude": "IA-Claude", "opencode": "IA-OpenCode", ".opencode": "IA-OpenCode", "codex": "IA-Codex"}


def activadores():
    """Páginas del XL que aparecen solas → ({proceso: página}, {clase de ventana: página})."""
    try:
        paginas = json.loads(MODELO.read_text(encoding="utf-8"))["decks"]["Stream Deck XL"]
        procesos, clases = {}, {}
        for p in paginas:
            a = p.get("activa") or {}
            procesos.update({x: p["nombre"] for x in a.get("procesos", [])})
            if a.get("clase"):
                clases[a["clase"]] = p["nombre"]
        return procesos, clases
    except (OSError, ValueError, KeyError, TypeError):
        return PROCESOS, {}


def correr(*cmd, timeout=5):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def opendeck_pid():
    return correr("pgrep", "-ox", "opendeck").stdout.strip()


def opendeck(mensaje):
    """Manda un evento a la copia de OpenDeck abierta (si no hay ninguna, no la arranca)."""
    if opendeck_pid():
        correr("/usr/bin/opendeck", "--process-message", json.dumps(mensaje), timeout=10)


def pagina(perfil):
    opendeck({"event": "switchProfile", "device": XL, "profile": perfil})


def avisar(texto):
    correr("notify-send", "-t", "1800", "-a", "Stream Deck", "Stream Deck", texto)


def ventana_activa():
    try:
        return json.loads(correr("hyprctl", "activewindow", "-j").stdout or "{}")
    except (ValueError, subprocess.TimeoutExpired):
        return {}


def kitten(pid, *args):
    return correr("kitten", "@", "--to", f"unix:@kitty-{pid}", *args)


def agente_de(procesos):
    """'Claude' | 'OpenCode' | … | None según los procesos en primer plano de un panel.

    Es el nombre de la página sin «IA-»: coincide con el campo que usan las teclas de tipo agente.
    """
    paginas = activadores()[0]
    for p in procesos:
        for arg in p.get("cmdline", [])[:2]:  # [1] cubre «node …/codex»
            nombre = os.path.basename(arg)
            if nombre in paginas:
                return paginas[nombre].removeprefix("IA-")
    return None


def pagina_de(agente):
    """Nombre del perfil del XL para ese agente."""
    return next((pg for pg in activadores()[0].values() if pg.removeprefix("IA-") == agente), f"IA-{agente}")


def panel_de(pid, ventana=None):
    """Panel activo de la kitty `pid` → {'pid', 'id', 'agente'}; None si no tiene control remoto."""
    r = kitten(pid, "ls")
    if r.returncode:
        return None
    activos = []
    for so in json.loads(r.stdout):
        for tab in so["tabs"]:
            for w in tab["windows"]:
                if ventana is not None and w["id"] == ventana:
                    activos = [(9, w)]
                    break
                if ventana is None and w["is_active"] and tab["is_active"]:
                    activos.append((2 * so["is_focused"] + so.get("last_focused", False), w))
    if not activos:
        return None
    w = max(activos, key=lambda a: a[0])[1]
    return {"pid": pid, "id": w["id"], "agente": agente_de(w.get("foreground_processes", []))}


def guardar_panel(panel):
    ULTIMO_PANEL.write_text(json.dumps(panel))


def panel_destino():
    """El panel al que van las teclas: el enfocado; con la página fijada, el último que lo estuvo."""
    v = ventana_activa()
    if v.get("class") == "kitty":
        return panel_de(v["pid"])
    if FIJADO.exists() and ULTIMO_PANEL.exists():
        p = json.loads(ULTIMO_PANEL.read_text())
        return panel_de(p["pid"], p["id"])
    return None


def brillo_actual():
    try:
        return json.loads(AJUSTES.read_text())["brightness"]
    except (OSError, ValueError, KeyError):
        return 100


def alternar_brillo():
    opendeck({"event": "deviceBrightness", "action": "set", "value": 0 if brillo_actual() > 0 else 100})
    time.sleep(0.3)
