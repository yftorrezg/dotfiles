-- notas.lua — notas con tiempo, título, anotación y captura, ligadas a cada video.
--
--   Ctrl+n   nueva nota en este instante: pausa, escribes título (Enter) y anotación (Enter), sigue
--            (Esc en el título cancela · Esc en la anotación guarda solo con título)
--   h        ver / ocultar el panel de notas al lado (20 % a la derecha, video 80 %)
--   i        apuntes, tarjetas Anki y resumen de este video en una ventana encima del video (pausa el video;
--            🔊 lo lee en voz alta). Esc o i la cierra y sigue el video.
--   I        (Shift+i) la misma ventana en la pestaña Capturas: la captura clave/esenciales más cercana a este minuto
--   r        recortar el principio / final de este video (misma ventana; puede detectar la intro sola)
--   Supr     (DEL) borra este video Y sus apuntes (van a la papelera), sin preguntar, y pasa al siguiente.
--            En MÚSICA o en archivos abiertos desde el celular (Dolphin/MTP) usa panel-notas/borrar-archivo.py:
--            borra también el .lrc, con UNA tecla. Del celular se borra el original (MTP no tiene papelera),
--            pero la copia que bajó Dolphin va a la papelera de la PC por si hay que recuperarla.
--
-- Las notas se guardan en ~/Documentos/Notas-cursos/<nombre del video>/ (notas.md, notas.json, capturas/).
-- El panel (panel-notas/servidor.py + panel.html) habla con mpv por un socket IPC; aquí se abre ese
-- socket. Clic en el minuto de una nota = mpv salta ahí. Detalles en GUIA-MPV.md.

local mp = require "mp"
local utils = require "mp.utils"
local input = require "mp.input"

local base = mp.command_native({ "expand-path", "~~/panel-notas" })
local servidor = base .. "/servidor.py"
local toggle = base .. "/panel-toggle.sh"
local rundir = os.getenv("XDG_RUNTIME_DIR") or "/tmp"
local sock = rundir .. "/mpv-notas.sock"

local function fmt(t)
    t = math.floor(t)
    local h, m, s = math.floor(t / 3600), math.floor(t % 3600 / 60), t % 60
    if h > 0 then return string.format("%d:%02d:%02d", h, m, s) end
    return string.format("%d:%02d", m, s)
end

local function ruta_video()
    local path = mp.get_property("path")
    if not path then return nil end
    if not path:match("^%a[%w+.-]*://") and not path:match("^/") then
        path = utils.join_path(mp.get_property("working-directory"), path)
    end
    return path
end

-- La ventana de mpv donde pulses h/Ctrl+n pasa a ser la que controla el panel.
local function abrir_socket()
    mp.set_property("input-ipc-server", "")
    mp.set_property("input-ipc-server", sock)
end
abrir_socket()

local nueva_en_curso = false

local function nueva()
    if nueva_en_curso then return end
    local t, video = mp.get_property_number("time-pos"), ruta_video()
    if not t or not video then return end
    local estaba_pausado = mp.get_property_bool("pause")
    mp.set_property_bool("pause", true)
    local tmp = string.format("%s/nota-mpv-%d.jpg", rundir, os.time())
    mp.commandv("screenshot-to-file", tmp, "video")
    nueva_en_curso = true

    local function seguir() if not estaba_pausado then mp.set_property_bool("pause", false) end end
    local function cancelar()
        os.remove(tmp)
        nueva_en_curso = false
        seguir()
        mp.osd_message("Nota cancelada")
    end
    local function guardar(titulo, texto)
        local r = mp.command_native({ name = "subprocess", playback_only = false, capture_stdout = true,
            capture_stderr = true, args = { "python3", servidor, "nota", video, tostring(t), titulo, texto, tmp } })
        nueva_en_curso = false
        seguir()
        if r.status == 0 then
            mp.osd_message(string.format("📝 Nota guardada  ⏱ %s  %s", fmt(t), titulo ~= "" and ("— " .. titulo) or ""), 2.5)
        else
            os.remove(tmp)
            mp.osd_message("No se pudo guardar la nota: " .. (r.stderr or ""), 4)
        end
    end

    local titulo_ok = false
    input.get({
        prompt = string.format("Título ⏱ %s  (? duda · ! clave · p practicar): ", fmt(t)),
        submit = function(titulo)
            titulo_ok = true
            input.terminate()
            -- pequeña espera para que la 1ª caja termine de cerrarse antes de abrir la 2ª
            mp.add_timeout(0.05, function()
                local enviado = false
                input.get({
                    prompt = "Anotación: ",
                    submit = function(texto)
                        enviado = true
                        input.terminate()
                        guardar(titulo, texto)
                    end,
                    closed = function()
                        if not enviado then guardar(titulo, "") end -- Esc = guardar solo con título
                    end,
                })
            end)
        end,
        closed = function()
            if not titulo_ok then cancelar() end
        end,
    })
end

local function panel(vista)
    abrir_socket()
    local salio = false
    if mp.get_property_bool("fullscreen") then
        mp.set_property_bool("fullscreen", false)
        salio = true
    end
    mp.add_timeout(salio and 0.5 or 0, function()
        mp.command_native_async({ name = "subprocess", playback_only = false, args = vista and { toggle, vista } or { toggle } }, function() end)
    end)
end

mp.add_forced_key_binding("Ctrl+n", "nota-nueva", nueva)
mp.add_forced_key_binding("h", "nota-panel", function() panel() end)
mp.add_forced_key_binding("H", "lista-panel", function() panel("lista") end)

-- ---------- modal (i / r) y borrado directo (Delete) ----------
local modal = base .. "/modal-toggle.sh"

local function abrir_modal(vista)
    abrir_socket()
    local salio = false
    if mp.get_property_bool("fullscreen") then
        mp.set_property_bool("fullscreen", false)
        salio = true
    end
    mp.add_timeout(salio and 0.5 or 0, function()
        mp.command_native_async({ name = "subprocess", playback_only = false,
            args = { modal, "alternar", "?v=" .. vista } }, function() end)
    end)
end
mp.add_forced_key_binding("i", "apuntes-modal", function() abrir_modal("apuntes") end)
mp.add_forced_key_binding("r", "recortar-modal", function() abrir_modal("recortar") end)
mp.add_forced_key_binding("I", "capturas-modal", function() abrir_modal("capturas") end)  -- Shift+i: capturas clave/esenciales del curso

-- POST al servidor del panel; si no está encendido lo arranca y reintenta
local function llamar(ruta, cuerpo, cb)
    local function intento(reintentar)
        mp.command_native_async({ name = "subprocess", playback_only = false, capture_stdout = true,
            args = { "curl", "-s", "--max-time", "60", "-X", "POST", "-H", "Content-Type: application/json",
                     "-d", cuerpo, "http://127.0.0.1:47831" .. ruta } }, function(_, r)
            if r and r.status == 0 and r.stdout and r.stdout ~= "" then return cb(utils.parse_json(r.stdout)) end
            if reintentar then
                mp.command_native({ name = "subprocess", playback_only = false,
                    args = { "setsid", "-f", "python3", servidor, "serve" } })
                mp.add_timeout(1.2, function() intento(false) end)
            else
                cb(nil)
            end
        end)
    end
    intento(true)
end

-- Delete en música o en archivos abiertos desde el celular (Dolphin/MTP) → borrar-archivo.py:
-- borra el archivo (+ su .lrc) con una tecla. Del celular: original borrado, copia local a la papelera.
local borrar_py = base .. "/borrar-archivo.py"
local EXT_AUDIO = { mp3 = true, m4a = true, aac = true, ogg = true, opus = true, flac = true, wav = true, wma = true, mka = true }

local function borrar_archivo(ruta, nombre)
    mp.osd_message("Borrando «" .. nombre .. "»…", 60)
    mp.command_native_async({ name = "subprocess", playback_only = false, capture_stdout = true,
        args = { "python3", borrar_py, ruta, tostring(mp.get_property_number("pid") or 0) } }, function(_, res)
        local r = res and res.stdout and utils.parse_json(res.stdout) or nil
        if not (r and r.ok) then
            mp.osd_message("No pude borrar: " .. ((r and r.error) or "falló el script"), 5)
            return
        end
        local donde = r.modo == "celular" and "del celular" or (r.modo == "papelera" and "→ papelera" or "borrado")
        local extra = #r.borrados > 1 and " y su .lrc" or ""
        mp.osd_message("🗑 «" .. nombre .. "»" .. extra .. " " .. donde, 3)
        -- ¿queda algo más para reproducir? En la caché de kioexec solo cuentan los archivos de la misma
        -- carpeta (los abiertos a la vez desde Dolphin); mpv arma una lista con carpetas vecinas viejas.
        local hay_mas = (mp.get_property_number("playlist-count") or 1) > 1
        if ruta:find("/.cache/kioexec/", 1, true) then
            local dir, n = ruta:match("^(.*)/[^/]+$"), 0
            for _, e in ipairs(mp.get_property_native("playlist") or {}) do
                if not e.current and e.filename:sub(1, #dir + 1) == dir .. "/" then n = n + 1 end
            end
            hay_mas = n > 0
        end
        if hay_mas then
            mp.commandv("playlist-remove", "current")   -- pasa al siguiente
        else
            mp.add_timeout(1.2, function() mp.commandv("quit") end)
        end
    end)
end

mp.add_forced_key_binding("DEL", "borrar-video-y-apuntes", function()
    local ruta = ruta_video()
    if ruta and not ruta:match("^%a[%w+.-]*://") then
        local ext = (ruta:match("%.([^./]+)$") or ""):lower()
        local celular = ruta:find("/.cache/kioexec/", 1, true) or ruta:find("/gvfs/", 1, true)
        if celular or EXT_AUDIO[ext] then
            local nombre = ruta:match("([^/]+)$") or "archivo"
            return borrar_archivo(ruta, nombre)
        end
    end
    local nombre = (mp.get_property("media-title") or "video")
    llamar("/api/borrar-actual", "{}", function(r)
        if r and r.ok then
            local extra = r.apuntes and " y sus apuntes" or ""
            mp.osd_message("🗑 «" .. nombre .. "»" .. extra .. " → papelera", 3)
        else
            mp.osd_message("No pude borrar: " .. ((r and r.error) or "el servidor no responde"), 4)
        end
    end)
end)

-- Archivos abiertos desde Dolphin (copia en ~/.cache/kioexec): sin lista automática de carpetas vecinas.
-- Con directory-mode=recursive mpv metía copias viejas de otras sesiones y Supr ya no sabía de dónde venían.
mp.add_hook("on_load", 10, function()
    local f = mp.get_property("stream-open-filename") or ""
    mp.set_property("autocreate-playlist", f:find("/.cache/kioexec/", 1, true) and "no" or "filter")
end)
