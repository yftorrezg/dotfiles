---
name: decks-editor-web
description: "Desde 09/12/2026 la fuente de verdad de los decks es deck.json, editable en una web (~/Proyectos/deck-web, Netlify Blobs) y aplicada con deck-sync"
metadata:
  node_type: memory
  type: project
  originSessionId: 6bae0609-8261-4f75-9994-a57a4c366312
  modified: 2026-12-09T21:41:30.716Z
---

09/12/2026: se creó el editor web de los decks (`~/Proyectos/deck-web`). Reemplaza a MAPA-DECKS.md + TOML de [[decks-opendeck-mapa-v2]]: ahora manda `~/Documentos/StreamDeck/deck.json`. Para cambiar teclas: `deck-sync` → editar → `deck-aplicar.py --aplicar` → `deck-sync --subir` (detalle en el CLAUDE.md de esa carpeta). Decidido por el usuario: aplicar con comando y revisión (nunca automático), una sola contraseña, página IA-Antigravity.

Publicada el 09/12/2026 en https://yafer-decks.netlify.app (CLI vía `npx netlify-cli`, token de la PC en `~/.config/deck-sync/token`). Contraseña puesta por el usuario y decks subidos (versión 1).

**Cuidado con dotsync:** su timer hace `chezmoi apply --force` y pisó una edición mía hecha mientras corría; tras editar algo gestionado por chezmoi, `chezmoi re-add <ruta>` enseguida. Ver [[dotfiles-sync]].

Código en GitHub (público): https://github.com/yftorrezg/deck-web — en la laptop: clonar, `npm install`, `npx netlify-cli login` + `link --name yafer-decks` para publicar. `deck.json` y `deck-sync` viven solo en la PC (no están en el repo ni en chezmoi, y `deck.json` tiene enlaces privados de Drive: no publicarlo). Desde fuera de casa las teclas se editan en la web y se aplican en la PC al volver.

09/12: XL IA-OpenCode/IA-Claude/Shell reordenados según su uso (sin Enter/copiar/pegar: lo hace con teclado).
En `deck-tecla.py`, «…» en el texto = escribe y espera. En OpenCode undo/redo/compact van por Ctrl+X U/R/C:
en sesión vacía el slash está oculto y Enter ejecutaría `/update`.

10/12: XL dinámico (aprobado): 32 teclas por programa, mando en D6/Mirabox; entrega 1 hecha (Navegador, Editor,
Notas, Prompts, Ventas), faltan 2 (mpv, fotos, Dolphin, apuntes) y 3 (OBS, Kdenlive, GIMP, Blender) tras probar.
Los textos de Ventas (datos de contacto) solo en deck.json/web, nunca en el repo público.
El usuario quitó la página Navegador: ya se sabe esos atajos de teclado. Poner en los decks lo que no tenga memorizado.
