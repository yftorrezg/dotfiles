-- celular.lua — limpiar el celular (MTP) desde mpv con el teclado.
--
-- Abres un archivo desde Dolphin (carpeta del celular) y mpv arma la lista con TODA esa carpeta, en el orden
-- de Dolphin. N / P (o los botones laterales) pasan al siguiente / anterior; el siguiente se baja por adelantado.
--   Supr (DEL)   borra del celular el archivo que suena y su .lrc, y pasa al siguiente SIN esperar.
--                La copia local va a la papelera de la PC (por si hay que recuperarlo). Si es el último, mpv se cierra.
--   (notas.lua manda aquí la tecla con script-message-to celular borrar)
--
-- Ayudante: panel-notas/celular.py (listar / bajar) y panel-notas/borrar-archivo.py (borrar).
local mp = require "mp"
local utils = require "mp.utils"

local base = mp.command_native({ "expand-path", "~~/panel-notas" })
local celular_py = base .. "/celular.py"
local borrar_py = base .. "/borrar-archivo.py"
local HOME = os.getenv("HOME") or ""
local KIO = HOME .. "/.cache/kioexec/"
local CACHE = HOME .. "/.cache/mpv-celular/" .. tostring(mp.get_property_number("pid") or os.time()) .. "/"

local carpeta = nil        -- URL mtp:/… de la carpeta del celular (sin / final)
local armado = false       -- la lista ya se armó (una sola vez por mpv)
local PRECARGA = 2         -- cuántos archivos siguientes se bajan por adelantado

local function ejecutar(args)
    local r = mp.command_native({ name = "subprocess", playback_only = false, capture_stdout = true, args = args })
    return r, (r and r.stdout and r.stdout ~= "" and utils.parse_json(r.stdout)) or nil
end

local function nombre_de(ruta) return ruta and ruta:match("([^/]+)$") or "" end
local function en(ruta, dir) return ruta and ruta:sub(1, #dir) == dir end

local function ruta_actual()
    local p = mp.get_property("path")
    if not p or p:match("^%a[%w+.-]*://") then return nil end
    if p:sub(1, 1) ~= "/" then p = utils.join_path(mp.get_property("working-directory") or "", p) end
    return p
end

-- Lista = carpeta entera del celular; el archivo abierto queda en su sitio y el resto se baja cuando toca.
local function armar_lista(actual)
    local _, o = ejecutar({ "python3", celular_py, "origen", actual, tostring(mp.get_property_number("pid") or 0) })
    if not (o and o.ok) then return end
    carpeta = o.dir
    local _, l = ejecutar({ "python3", celular_py, "listar", carpeta })
    if not (l and l.ok and #l.nombres > 1) then return end
    local propio = nombre_de(actual)
    local pos
    mp.commandv("playlist-clear")                      -- deja solo el archivo actual
    for i, n in ipairs(l.nombres) do
        if n == propio then pos = i - 1 else mp.commandv("loadfile", CACHE .. n, "append") end
    end
    if pos then mp.commandv("playlist-move", 0, pos + 1) end
    mp.osd_message(string.format("📱 %d archivos en la carpeta del celular", #l.nombres), 3)
end

mp.register_event("file-loaded", function()
    local p = ruta_actual()
    if not armado and en(p, KIO) then
        armado = true
        armar_lista(p)
    end
    -- bajar por adelantado los siguientes y soltar los que ya quedaron atrás
    if not carpeta then return end
    local pl = mp.get_property_native("playlist") or {}
    local pos = mp.get_property_number("playlist-pos", 0) or 0
    for k = 1, PRECARGA do
        local e = pl[pos + 1 + k]
        if e and en(e.filename, CACHE) and not utils.file_info(e.filename) then
            mp.command_native_async({ name = "subprocess", playback_only = false,
                args = { "python3", celular_py, "bajar", carpeta .. "/" .. nombre_de(e.filename), e.filename } },
                function() end)
        end
    end
    for k = 2, 3 do
        local e = pl[pos + 1 - k]
        if e and en(e.filename, CACHE) then os.remove(e.filename) end
    end
end)

-- Si el archivo de la lista aún no está en la PC, se baja aquí (espera si ya lo está bajando la precarga).
mp.add_hook("on_load", 10, function()
    local f = mp.get_property("stream-open-filename") or ""
    if carpeta and en(f, CACHE) and not utils.file_info(f) then
        mp.osd_message("⏬ Bajando «" .. nombre_de(f) .. "»…", 60)
        local r = ejecutar({ "python3", celular_py, "bajar", carpeta .. "/" .. nombre_de(f), f })
        if r and r.status ~= 0 then mp.osd_message("No pude bajar «" .. nombre_de(f) .. "» del celular", 4) end
    end
end)

-- ---------- borrar (una tecla) ----------
-- Los borrados se hacen de uno en uno; mientras tanto mpv ya sigue con el siguiente archivo.
local cola, trabajando = {}, false

local function siguiente_trabajo()
    local t = table.remove(cola, 1)
    if not t then trabajando = false; return end
    trabajando = true
    mp.command_native_async({ name = "subprocess", playback_only = false, capture_stdout = true,
        args = { "python3", borrar_py, t.ruta, tostring(mp.get_property_number("pid") or 0), t.url or "" } },
        function(_, res)
            local r = res and res.stdout and res.stdout ~= "" and utils.parse_json(res.stdout) or nil
            if r and r.ok then
                local extra = #r.borrados > 1 and " y su .lrc" or ""
                mp.osd_message("🗑 «" .. t.nombre .. "»" .. extra .. " borrado del celular", 2)
            else
                mp.osd_message("⚠ NO se borró «" .. t.nombre .. "»: " .. ((r and r.error) or "falló el script"), 6)
            end
            if t.al_terminar then t.al_terminar() end
            siguiente_trabajo()
        end)
end

local function borrar()
    local ruta = ruta_actual()
    if not ruta then return end
    local nombre = nombre_de(ruta)
    local url = carpeta and (carpeta .. "/" .. nombre) or nil   -- sin lista: el script lo averigua por el kioexec
    local pl = mp.get_property_native("playlist") or {}
    local pos = mp.get_property_number("playlist-pos", 0) or 0
    local trabajo = { ruta = ruta, nombre = nombre, url = url }
    if #pl > 1 then
        table.insert(cola, trabajo)
        mp.commandv("playlist-remove", "current")           -- pasa al siguiente ya
        if pos >= #pl - 1 then mp.set_property_number("playlist-pos", math.max(0, #pl - 2)) end
        mp.osd_message("Borrando «" .. nombre .. "»…", 2)
        if not trabajando then siguiente_trabajo() end
    else
        mp.osd_message("Borrando «" .. nombre .. "»…", 60)  -- era el último: cierra al terminar
        trabajo.al_terminar = function() mp.add_timeout(1, function() mp.commandv("quit") end) end
        table.insert(cola, trabajo)
        if not trabajando then siguiente_trabajo() end
    end
end
mp.register_script_message("borrar", borrar)

-- al salir, fuera las descargas de esta sesión
mp.register_event("shutdown", function()
    os.execute('rm -rf "' .. CACHE .. '"')
end)
