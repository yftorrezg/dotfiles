#!/usr/bin/env python3
"""Pone en el Stream Deck XL la página del programa enfocado.

kitty con un agente (Claude, OpenCode, Codex, Antigravity…; ver «activa» en deck.json) → su página · kitty sin agente → Shell · lo demás → General.
Solo manda el cambio cuando la página que corresponde cambia (o OpenDeck se reinicia), así que una
página elegida a mano se queda hasta que cambies de programa. Con «Fijar página» no cambia nada.
"""
import os
import select
import socket
import time

from deck_comun import (FIJADO, RUNTIME, activadores, guardar_panel, opendeck_pid, pagina, pagina_de, panel_de,
                        ventana_activa)


def pagina_actual():
    v = ventana_activa()
    if v.get("class") != "kitty":
        return activadores()[1].get(v.get("class"), "Default")
    panel = panel_de(v["pid"])
    if not panel:  # kitty abierta antes de activar el control remoto
        return "Default"
    if not FIJADO.exists():
        guardar_panel(panel)
    return pagina_de(panel["agente"]) if panel["agente"] else "Shell"


def eventos_hyprland():
    ruta = RUNTIME / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"] / ".socket2.sock"
    s = socket.socket(socket.AF_UNIX)
    s.connect(str(ruta))
    return s


def main():
    eventos = eventos_hyprland()
    enviado = None  # (página, pid de OpenDeck)
    while True:
        # un evento de ventana/título adelanta la revisión; si no, cada segundo
        if select.select([eventos], [], [], 1.0)[0]:
            if not eventos.recv(65536):
                raise SystemExit("Hyprland cerró el socket")
            time.sleep(0.15)
            while select.select([eventos], [], [], 0)[0]:
                eventos.recv(65536)
        try:
            deseado = (pagina_actual(), opendeck_pid())
            if FIJADO.exists() and enviado:  # al soltarla hay que volver a mandar la que toque
                enviado = (None, enviado[1])
            if deseado != enviado and deseado[1] and not FIJADO.exists():
                if enviado is None or deseado[1] != enviado[1]:
                    time.sleep(3)  # OpenDeck recién abierto: dejar que cargue los decks
                pagina(deseado[0])
                print(f"página: {deseado[0]}", flush=True)
                enviado = deseado
        except Exception as e:  # un fallo suelto no debe parar el servicio
            print(f"error: {e!r}", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
