-- Hyprland default apps

TERMINAL     = "kitty"
FILE_MANAGER = "dolphin"
BROWSER      = "brave"
EDITOR       = "gnome-text-editor --new-window"
CALCULATOR   = "gnome-calculator"

-- Monitors
-- El nombre del puerto DisplayPort cambia segun el conector fisico (DP-2, DP-3...):
-- se detecta el que este conectado; si no se puede, cae a DP-3.
MONITOR1 = "DP-3"      -- yodoit 15.6" (horizontal, principal)
do
    local ok, mons = pcall(hl.get_monitors)
    if ok and mons then
        -- (07/12/2026) Con 2 DP conectadas (yodoit + Arzopa) ya no se toma "la primera":
        -- DP-3 (yodoit) se queda como principal si esta; si no, la primera DP que aparezca.
        local first, hasDP3
        for _, m in ipairs(mons) do
            if m.name:match("^DP%-%d+$") then
                first = first or m.name
                if m.name == "DP-3" then hasDP3 = true end
            end
        end
        if hasDP3 then MONITOR1 = "DP-3" elseif first then MONITOR1 = first end
    end
end
MONITOR2 = "HDMI-A-1"  -- yodoit 15.6" (vertical, secundario)
PRIMARY_MONITOR = MONITOR1

-- (07/12/2026) Cualquier pantalla extra conectada (3ra, 4ta...) entra al "escritorio virtual":
-- MONITORS = { MONITOR1, MONITOR2, <resto ordenado por nombre> }. Cada una recibe su rango de
-- NUM_WPM workspaces (slot k -> (k-1)*NUM_WPM+1 .. k*NUM_WPM). Lo usan workspaces.lua y binds_equipo.lua.
-- monitorList() se vuelve a llamar al cambiar de escritorio, asi un monitor enchufado en caliente
-- tambien cambia sin recargar la config.
function monitorList()
    local list, seen, extras = { MONITOR1, MONITOR2 }, { [MONITOR1] = true, [MONITOR2] = true }, {}
    local ok, mons = pcall(hl.get_monitors)
    if ok and mons then
        for _, m in ipairs(mons) do
            if not seen[m.name] then seen[m.name] = true extras[#extras + 1] = m.name end
        end
    end
    table.sort(extras)
    for _, n in ipairs(extras) do list[#list + 1] = n end
    return list
end
MONITORS = monitorList()
MONITOR3 = MONITORS[3] or ""

-- Workspaces
NUM_WPM = 5 -- Number of workspaces per monitor (Max 10)
