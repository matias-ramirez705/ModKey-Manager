"""
================================================================================
ModKey Manager — Gestor de conflictos de teclas para Mod Organizer 2
================================================================================

Plugin construido sobre la plantilla de plugin para MO2 (estructura de
Modlist Manager v6.1.1 + extension Traduction v3.2).

Que hace este plugin:
  - Escanea los mods activos (incluida Overwrite) buscando atajos de teclado,
    boton de raton y boton de mando en archivos de configuracion
    (.ini/.cfg/.toml/.txt/.xml/.yaml), MCM (.json con controles de tipo
    keymap/hotkey) y scripts Papyrus (.psc, incluyendo valores fijados
    "hardcoded" en propiedades y RegisterForKey/RegisterForControl, con
    el comentario del autor del script como tooltip del binding).
  - Tres vistas visuales estilo neon:
      * Teclado completo (ANSI o ISO, detectado de Windows).
      * Raton con botones laterales y rueda (arriba/abajo).
      * Mando generico conmutable entre simbolos Xbox y PlayStation
        (misma disposicion, solo cambian los simbolos).
    Cada control se colorea segun sus asignaciones:
      * Verde  -> 1 asignacion (en uso)
      * Amarillo -> 2 asignaciones (advertencia)
      * Rojo   -> >= umbral de conflicto (por defecto 3)
      * Morado -> control marcado como "ignorado" por el usuario
  - Al hacer clic en un control se abre una ventana flotante con los mods que
    lo usan, la accion asociada y el archivo de origen, con botones para:
      * Editar el control desde el propio plugin (capturando la pulsacion de
        teclado, raton o mando, o eligiendo de una lista) con backup .bak.
      * Abrir el archivo con el editor del sistema.
      * Abrir la ubicacion del archivo en el Explorador.
      * Ignorar / dejar de ignorar el conflicto (control en morado).
      * Ignorar una entrada concreta o el mod entero (v3.2.0): dejan
        de contar como conflicto y desaparecen de las teclas; se gestionan
        y restauran desde la pestana "Ignorados".
  - Pestana "Conflictos": tabla ordenada por numero de asignaciones.
  - Pestana "Ignorados" (v3.2.0): lista de entradas y mods ignorados con
    una columna de tipo (entrada / mod entero), cuantos atajos esta
    ocultando cada regla y restauracion individual o masiva.
  - Pestana "Duplicados" (v3.2.0): teclas asignadas en MAS DE UN archivo
    de configuracion (de mods distintos o del mismo mod). Una fila por
    archivo con el mod (carpeta), su numero de prioridad, las variables
    que usan esa tecla en ese archivo y cual copia gana el conflicto (la
    del mod con mayor prioridad) y cuales quedan sombreadas.
  - Seccion "Combinaciones detectadas" (v3.3.0, EXPERIMENTAL): bajo el
    teclado, pares modificador+tecla (patron de variable de modificador:
    iModifierKey y familia) con su mod, archivo y variables implicadas;
    registro extensible de detectores (COMBO_DETECTORS) para anadir
    futuras formas de deteccion de otros mods que guarden combos de
    otra manera.
  - Servidor web en 127.0.0.1: puerto por defecto 9088 (v3.3.0), fuera
    del rango 8765-8775 que otros plugins web de MO2 usan de serie (el
    autor tenia el choque real: al abrir este plugin se le cargaba el
    otro que tenia ese puerto); configurable (ajuste web_server_port de
    MO2) y bind exclusivo en Windows (SO_EXCLUSIVEADDRUSE) para que
    ningun plugin pueda robarle el puerto.
  - Engranaje (Ajustes): selector de idioma + personalizacion completa de
    colores (neon, fondo, texto, estados, brillo, layout, umbral) y opciones
    de escaneo.

NOTA sobre el escaner: la logica de deteccion esta escrita desde cero para
este plugin (heuristica propia de tokens camelCase/snake_case, edicion con
span de linea y ruta JSON, normalizacion VK->DX, ids de binding para no
exponer rutas al cliente). Se uso ultimate_hotkey_analyzer solo como
referencia conceptual del ecosistema MCM/SKSE.

Instalacion:
  - modkeymanager.py          -> <MO2>/plugins/
  - modkeymanager_en.json     -> <MO2>/translations/
  - modkeymanager_es.json     -> <MO2>/translations/

Autor: Krou705
Version: 3.3.0   (mantener sincronizado con PLUGIN_VERSION; lo valida
                   scripts/validate_plugin.py — bug reportado por subirs
                   en 2.0.0: el docstring se quedo en 1.1.0)
================================================================================
"""

# ==================== IMPORTS ====================

import os
import sys
import re
import json
import copy
import time
import shutil
import threading
import datetime
import webbrowser
import subprocess
import urllib.parse
import configparser
from pathlib import Path, PurePosixPath
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# mobase se carga de forma tolerante: si se ejecuta fuera de MO2 (para
# pruebas), mobase sera None y el plugin aun podra importarse sin crashear.
try:
    import mobase
except ImportError:
    mobase = None


# ==================== CONFIGURACION GLOBAL ====================

PLUGIN_NAME = "ModKey Manager"
PLUGIN_AUTHOR = "Krou705"
PLUGIN_VERSION = mobase.VersionInfo(3, 3, 0, mobase.ReleaseType.final) if mobase else None
PLUGIN_DESCRIPTION = (
    "Visual hotkey conflict manager for MO2: scans mod configs (MCM/SKSE/ini/psc), "
    "highlights conflicts on a visual keyboard, mouse and gamepad and lets you fix them."
)

# Prefijo para archivos de traduccion, debug y configuracion.
# Traducciones: modkeymanager_en.json, modkeymanager_es.json, ...
# Debug: modkeymanager_debug.txt   Config del usuario: modkeymanager_config.json
PLUGIN_PREFIX = "modkeymanager"

# Puerto del servidor web. v3.3.0: antes 0 (auto-seleccion 8765-8775), un
# rango que otros plugins de MO2 con servidor propio tambien usan de serie,
# con el resultado de que al abrir este plugin podia cargarse el OTRO que
# ya tenia ese puerto (reportado por el autor con su otro plugin). Ahora
# el puerto por defecto es 9088, lejos de ese rango, y sigue siendo
# configurable desde Ajustes de MO2 > Plugins (setting web_server_port).
# El 0 conserva el sentido de "auto": probar 9088, 9089... hasta 9098.
DEFAULT_PORT = 9088
# Rango de auto-seleccion (web_server_port=0) y de respaldo (puerto fijo
# ocupado): 9088-9098. El rango viejo 8765-8775 se abandona por lo de arriba.
AUTO_PORT_RANGE = range(9088, 9099)


class _ExclusiveHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer con bind exclusivo del puerto (v3.3.0).

    Historia: el bug "abro ModKey Manager y me carga OTRO plugin". En
    Windows, un socket con SO_REUSEADDR (que http.server activa por
    defecto: HTTPServer.allow_reuse_address = 1) puede bindarse sobre un
    puerto que otro socket YA tiene abierto, y a partir de ahi se queda
    con (parte de) las conexiones entrantes. Dos plugins de MO2 con
    servidor web propio en el mismo puerto = ruleta rusa sobre quien le
    atiende al navegador. SO_EXCLUSIVEADDRUSE (solo Windows) cierra esa
    puerta: mientras tengamos el puerto, nadie mas puede bindarlo, y si
    alguien (nosotros incluidos) lo intenta estando ocupado, recibe un
    error en lugar de robar.

    En Linux/macOS esa re-uso peligroso no existe (REUSEADDR solo afecta
    a sockets en TIME_WAIT), asi que se mantiene el comportamiento
    estandar de siempre (allow_reuse_address activo, que ademas evita
    fallos de bind en los tests al reiniciar rapido el servidor).
    """
    allow_reuse_address = (os.name != "nt")

    def server_bind(self):
        try:
            import socket as _socket
            if os.name == "nt" and hasattr(_socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(_socket.SOL_SOCKET,
                                       _socket.SO_EXCLUSIVEADDRUSE, 1)
        except Exception:
            pass
        ThreadingHTTPServer.server_bind(self)

# Tamano maximo de archivo a escanear (bytes) para no bloquear el hilo.
MAX_SCAN_FILE_SIZE = 2 * 1024 * 1024

# Nombre del header que debe enviar el JS en los POST. Sirve como defensa
# anti-CSRF: un sitio malicioso no puede enviar peticiones POST "simple"
# con headers custom sin pasar por un preflight CORS que no aprobamos.
CLIENT_HEADER = "X-ModKeyManager-Client"

# Valores minimos/maximos que puede tomar un codigo DX de teclado/raton/gamepad.
MIN_KEY_CODE = 1
MAX_KEY_CODE = 281


# ==================== TABLAS DE CODIGOS ====================
# DX = DirectInput scancodes (los que usan MCM/SkyUI/SKSE en juegos Bethesda).
# VK = Virtual Keys de Windows (los que usan algunas herramientas ImGui).
# Tabla propia y completa: incluye Esc(1), la tecla ISO(86), Win/Menu(219-221)
# y toda la zona de raton(256-265) y gamepad(266-281).

DX_CODES = {
    1: "Esc", 2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8",
    10: "9", 11: "0", 12: "Minus (-)", 13: "Equals (=)", 14: "Backspace",
    15: "Tab", 16: "Q", 17: "W", 18: "E", 19: "R", 20: "T", 21: "Y", 22: "U",
    23: "I", 24: "O", 25: "P", 26: "LBracket ([)", 27: "RBracket (])",
    28: "Enter", 29: "Left Ctrl", 30: "A", 31: "S", 32: "D", 33: "F",
    34: "G", 35: "H", 36: "J", 37: "K", 38: "L", 39: "Semicolon (;)",
    40: "Apostrophe (')", 41: "Grave (`)", 42: "Left Shift", 43: "Backslash (\\)",
    44: "Z", 45: "X", 46: "C", 47: "V", 48: "B", 49: "N", 50: "M",
    51: "Comma (,)", 52: "Period (.)", 53: "Slash (/)", 54: "Right Shift",
    55: "Numpad *", 56: "Left Alt", 57: "Space", 58: "Caps Lock", 59: "F1",
    60: "F2", 61: "F3", 62: "F4", 63: "F5", 64: "F6", 65: "F7", 66: "F8",
    67: "F9", 68: "F10", 69: "Num Lock", 70: "Scroll Lock", 71: "Numpad 7",
    72: "Numpad 8", 73: "Numpad 9", 74: "Numpad (-)", 75: "Numpad 4",
    76: "Numpad 5", 77: "Numpad 6", 78: "Numpad (+)", 79: "Numpad 1",
    80: "Numpad 2", 81: "Numpad 3", 82: "Numpad 0", 83: "Numpad (.)",
    86: "ISO (<> \\)", 87: "F11", 88: "F12", 156: "Numpad Enter",
    157: "Right Ctrl", 181: "Numpad /", 183: "SysRq / PrintScreen",
    184: "Right Alt (AltGr)", 197: "Pause", 199: "Home", 200: "Up Arrow",
    201: "Page Up", 203: "Left Arrow", 205: "Right Arrow", 207: "End",
    208: "Down Arrow", 209: "Page Down", 210: "Insert", 211: "Delete",
    219: "Left Win", 220: "Right Win", 221: "Menu",
    256: "Mouse Left", 257: "Mouse Right", 258: "Mouse Middle",
    259: "Mouse Button 3", 260: "Mouse Button 4", 261: "Mouse Button 5",
    262: "Mouse Button 6", 263: "Mouse Button 7", 264: "Mouse Wheel Up",
    265: "Mouse Wheel Down",
    266: "Gamepad D-Pad Up", 267: "Gamepad D-Pad Down",
    268: "Gamepad D-Pad Left", 269: "Gamepad D-Pad Right",
    270: "Gamepad Start", 271: "Gamepad Back", 272: "Gamepad Left Stick",
    273: "Gamepad Right Stick", 274: "Gamepad Left Bumper",
    275: "Gamepad Right Bumper", 276: "Gamepad A", 277: "Gamepad B",
    278: "Gamepad X", 279: "Gamepad Y", 280: "Gamepad Left Trigger",
    281: "Gamepad Right Trigger",
}

# Virtual Keys de Windows (referencia para el usuario; el escaner normaliza
# a DX cuando el nombre de la variable contiene el token "vk").
VK_CODES = {
    1: "VK Mouse Left", 2: "VK Mouse Right", 4: "VK Mouse Middle",
    5: "VK Mouse X1", 6: "VK Mouse X2", 8: "VK Backspace", 9: "VK Tab",
    13: "VK Enter", 16: "VK Shift", 17: "VK Ctrl", 18: "VK Alt",
    19: "VK Pause", 20: "VK Caps Lock", 27: "VK Esc", 32: "VK Space",
    33: "VK Page Up", 34: "VK Page Down", 35: "VK End", 36: "VK Home",
    37: "VK Left Arrow", 38: "VK Up Arrow", 39: "VK Right Arrow",
    40: "VK Down Arrow", 45: "VK Insert", 46: "VK Delete",
    48: "VK 0", 49: "VK 1", 50: "VK 2", 51: "VK 3", 52: "VK 4", 53: "VK 5",
    54: "VK 6", 55: "VK 7", 56: "VK 8", 57: "VK 9",
    65: "VK A", 66: "VK B", 67: "VK C", 68: "VK D", 69: "VK E", 70: "VK F",
    71: "VK G", 72: "VK H", 73: "VK I", 74: "VK J", 75: "VK K", 76: "VK L",
    77: "VK M", 78: "VK N", 79: "VK O", 80: "VK P", 81: "VK Q", 82: "VK R",
    83: "VK S", 84: "VK T", 85: "VK U", 86: "VK V", 87: "VK W", 88: "VK X",
    89: "VK Y", 90: "VK Z",
    96: "VK Numpad 0", 97: "VK Numpad 1", 98: "VK Numpad 2", 99: "VK Numpad 3",
    100: "VK Numpad 4", 101: "VK Numpad 5", 102: "VK Numpad 6",
    103: "VK Numpad 7", 104: "VK Numpad 8", 105: "VK Numpad 9",
    106: "VK Numpad *", 107: "VK Numpad +", 109: "VK Numpad -",
    110: "VK Numpad .", 111: "VK Numpad /",
    112: "VK F1", 113: "VK F2", 114: "VK F3", 115: "VK F4", 116: "VK F5",
    117: "VK F6", 118: "VK F7", 119: "VK F8", 120: "VK F9", 121: "VK F10",
    122: "VK F11", 123: "VK F12", 124: "VK F13", 125: "VK F14", 126: "VK F15",
    127: "VK F16", 128: "VK F17", 129: "VK F18", 130: "VK F19", 131: "VK F20",
    132: "VK F21", 133: "VK F22", 134: "VK F23", 135: "VK F24",
    144: "VK Num Lock", 145: "VK Scroll Lock", 186: "VK Semicolon",
    187: "VK Equals", 188: "VK Comma", 189: "VK Minus", 190: "VK Period",
    191: "VK Slash", 192: "VK Grave", 219: "VK LBracket", 220: "VK Backslash",
    221: "VK RBracket", 222: "VK Apostrophe",
}

# Normalizacion VK -> DX para unificar ambos espacios de codigos en la
# matriz de teclas (ej: VK 65 'A' -> DX 30 'A').
VK_TO_DX = {
    1: 256, 2: 257, 4: 258, 5: 259, 6: 260,
    8: 14, 9: 15, 13: 28, 16: 42, 17: 29, 18: 56, 19: 197, 20: 58, 27: 1,
    32: 57, 33: 201, 34: 209, 35: 207, 36: 199, 37: 203, 38: 200, 39: 205,
    40: 208, 45: 210, 46: 211,
    48: 2, 49: 3, 50: 4, 51: 5, 52: 6, 53: 7, 54: 8, 55: 9, 56: 10, 57: 11,
    65: 30, 66: 48, 67: 46, 68: 32, 69: 18, 70: 33, 71: 34, 72: 35, 73: 23,
    74: 36, 75: 37, 76: 38, 77: 50, 78: 49, 79: 24, 80: 25, 81: 16, 82: 19,
    83: 31, 84: 20, 85: 21, 86: 47, 87: 17, 88: 45, 89: 21, 90: 44,
    96: 82, 97: 79, 98: 80, 99: 81, 100: 75, 101: 76, 102: 77, 103: 71,
    104: 72, 105: 73, 106: 55, 107: 78, 109: 74, 110: 83, 111: 181,
    112: 59, 113: 60, 114: 61, 115: 62, 116: 63, 117: 64, 118: 65, 119: 66,
    120: 67, 121: 68, 122: 87, 123: 88,
    144: 69, 145: 70, 186: 39, 187: 13, 188: 51, 189: 12, 190: 52, 191: 53,
    192: 41, 219: 26, 220: 43, 221: 27, 222: 40,
}

# Codigos considerados "de teclado fisico" (los que se pintan en el layout).
KEYBOARD_CODES = set(DX_CODES.keys())

# Configuracion por defecto del usuario (se guarda en modkeymanager_config.json
# en la raiz de MO2). Los colores son personalizables desde el engranaje.
DEFAULT_CONFIG = {
    "colors": {
        "neon":     "#00E5FF",   # borde neon de teclas sin uso
        "key_bg":   "#14171D",   # negro mate tirando a gris
        "key_text": "#C9D4E3",   # texto de tecla sin uso
        "used":     "#3DDC84",   # verde: 1 asignacion
        "warn":     "#FFB020",   # amarillo: 2 asignaciones
        "conflict": "#FF5C7A",   # rojo: >= umbral
        "ignored":  "#A87BFF",   # morado: ignorada por el usuario
    },
    "glow": True,                # brillo neon on/off
    "layout_override": "auto",   # "auto" | id del catalogo universal de layouts
    "red_threshold": 3,          # rojo cuando asignaciones >= este numero
    "deep_scan": False,          # escanear todas las carpetas (no solo hints)
    "include_psc": True,         # incluir scripts .psc (solo lectura)
    "backups": True,             # crear .bak antes de editar
    "ignored_keys": [],          # lista de codigos DX marcados como ignorados
    "ignored_entries": [],      # huellas de entradas ignoradas (v3.2.0)
    "ignored_mods": [],         # mods ignorados por completo (v3.2.0)
    "gamepad_style": "xbox",     # simbolos del mando: "xbox" | "ps"
    "update_skip": "",           # version de Nexus omitida con "Skip this version"
}

# Separador de la huella de una entrada ignorada (v3.2.0). U+001F (UNIT
# SEPARATOR) no puede aparecer en rutas Windows ni en nombres de carpeta de
# mods, asi que la huella "mod<US>archivo<US>accion" es inequivoca.
FP_SEP = "\x1f"


def binding_fingerprint(mod, file, action):
    """Huella estable de una entrada entre escaneos (v3.2.0).

    Los ids internos de binding cambian en cada escaneo, asi que las
    entradas ignoradas se identifican por (mod, archivo, accion) SIN la
    tecla: si el usuario reasigna la tecla, la entrada sigue ignorada
    (lo que se ignora es el ajuste del mod, no la tecla concreta). El
    archivo se normaliza (barras / y minusculas) porque Windows no
    distingue mayusculas en rutas.
    """
    return FP_SEP.join([
        str(mod or ""),
        str(file or "").replace("\\", "/").lower(),
        str(action or ""),
    ])


# ==================== Deteccion de combinaciones (v3.3.0, EXPERIMENTAL) ====================
# Un "combo" es una tecla + un modificador (Shift/Ctrl/Alt u otra tecla que
# el mod exige mantener pulsada): el "Shift+F1" de toda la vida. Cada mod lo
# guarda a su manera, asi que la deteccion va por PATRONES y cada patron
# vive en su propia funcion-detector. Hoy solo hay uno (variable de
# modificador estilo iModifierKey); para soportar en el futuro otra forma de
# guardar combinaciones (acordes de dos teclas de STB Hotkey System, JSON de
# Modifier Key Framework, combos "42,29" de MCM, ...) basta escribir una
# funcion nueva con el mismo contrato que las de abajo y anadirla al
# registro COMBO_DETECTORS: la vista junta los resultados de todas.

# Codigos de las teclas modificadoras clasicas (solo para documentacion /
# referencia; la deteccion en si es por nombre de variable, y la UI nombra
# el modificador con la tabla VK para 16/17/18 y con la DX para el resto):
#   VK de Windows : 16 Shift, 17 Ctrl, 18 Alt
#   DX DirectInput: 42/54 Shift izq/der, 29/157 Ctrl izq/der, 56/184 Alt izq/der


def _name_tokens(name):
    """Tokens de un identificador camelCase / snake_case / hungaro.
    'iDAKModifierKey' -> ['i', 'dak', 'modifier', 'key']; la deteccion de
    variables de modificador solo mira si estan los tokens 'modifier' y
    'key'/'button'/'bind'/'hotkey', asi que los prefijos hungareses no
    importan."""
    raw = re.findall(r'[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+', str(name))
    return [t.lower() for t in raw if t]


def _is_modifier_var(name):
    """True si el nombre de la variable es una de modificador (patron 1).

    Cubre iModifierKey (Mark and Summon NPC Friends), iDAKModifierKey,
    uModifierKey...: token 'modifier' + token de tecla/boton/enlace."""
    toks = _name_tokens(name)
    return ("modifier" in toks
            and any(t in ("key", "button", "bind", "hotkey") for t in toks))


def _detect_combos_modifier_var(by_file):
    """PATRON 1 (v3.3.0, experimental): variable de modificador en el
    mismo archivo que los atajos.

    Mods como "Mark and Summon NPC Friends" o la familia iDAKModifierKey
    guardan el modificador en una variable propia del archivo de ajustes:

        iModifierKey=16    ; 16=Shift, 17=Ctrl, 18=Alt, 0=ninguno
        iDodgeKey=35

    La accion real es "mantener el modificador Y pulsar la tecla", asi que
    la variable de modificador se empareja con cada atajo del MISMO archivo
    (la mayoria de estos mods aplica su modificador a todos sus atajos).

    Reglas del detector:
      - variable con tokens 'modifier' + 'key'/'button'/'bind'/'hotkey'
        (ver _is_modifier_var) y valor >= 2 (0/1 = modificador desactivado).
      - se empareja con todos los demas bindings del mismo archivo, de
        cualquier dispositivo (un mod puede pedir modificador + boton de
        mando); nunca consigo misma ni con otra variable de modificador.
      - un binding nunca aparece dos veces (ids internos unicos).
    """
    rows = []
    for (mod, file), binds in by_file.items():
        mod_vars = [b for b in binds
                    if _is_modifier_var(b.get("action")) and
                    isinstance(b.get("code"), int) and b["code"] >= 2]
        if not mod_vars:
            continue
        mids = {id(b) for b in mod_vars}
        bases = [b for b in binds if id(b) not in mids]
        for mb in mod_vars:
            for base in bases:
                rows.append({
                    "mod": mod, "file": file,
                    "modifier_var": str(mb.get("action") or ""),
                    "modifier_code": mb.get("code"),
                    "base_var": str(base.get("action") or ""),
                    "base_code": base.get("code"),
                    # Candado si cualquiera de las dos variables esta fija
                    # en un script compilado .psc.
                    "hardcoded": bool(mb.get("hardcoded") or
                                      base.get("hardcoded")),
                })
    rows.sort(key=lambda r: (str(r["mod"]).lower(), str(r["file"]).lower(),
                             r["base_code"] or 0, str(r["base_var"]).lower()))
    return rows


# Registro de detectores de combinaciones. Contrato comun (respetalo al
# anadir patrones nuevos):
#   - ENTRADA: {(mod, archivo): [bindings EFECTIVOS, ya filtrados por las
#     reglas de ignorar y por el sombreado VFS]}.
#   - SALIDA: lista de filas {mod, file, modifier_var, modifier_code,
#     base_var, base_code, hardcoded} (JSON-serializables).
#   - Solo lectura: nunca mutar los bindings ni tocar el teclado/estadisticas
#     (los combos hoy son una vista informativa; los conflictos siguen
#     contando cada tecla por separado hasta que haya logica de combos).
COMBO_DETECTORS = (
    _detect_combos_modifier_var,
)


# ==================== MOTOR DE ESCANEO ====================
# Escaner propio: recorre los mods activos, decide que archivos mirar y
# extrae los atajos con los metadatos necesarios para poder editarlos luego
# (numero de linea + rango de caracteres del valor, o ruta JSON).

class HotkeyScanner:
    """Extrae atajos de teclado de los archivos de configuracion de los mods."""

    # Carpetas (por nombre, en cualquier nivel) que tipicamente contienen
    # configuraciones con atajos. Con deep_scan=True se ignora este filtro.
    FOLDER_HINTS = (
        "mcm", "skse", "f4se", "nvse", "obse", "mwse", "netscriptframework",
        "config", "configs", "settings", "interface", "menus", "scripts",
        "source", "plugins", "plugin", "hotkey", "keybind", "keymap",
        "engine", "dlls",
    )

    JSON_EXTS = {".json"}
    TEXT_EXTS = {".ini", ".txt", ".toml", ".cfg", ".xml", ".yaml", ".yml"}
    SCRIPT_EXTS = {".psc"}
    # Extensiones donde aplica el sombreado por VARIABLE entre pares
    # defaultX.ini / X.ini (v3.1.0). El .xml y el .json quedan fuera: el
    # patron defaultsettings.ini + settings.ini es de ini/texto.
    INI_LIKE_EXTS = {".ini", ".txt", ".cfg", ".toml"}

    # Nombres de variable que casi seguro son un atajoo. Se comprueban como
    # subcadena sobre el nombre completo en minusculas.
    STRONG_HINTS = (
        "hotkey", "keycode", "key_code", "keymap", "keybind", "key_bind",
        "bindkey", "bind_key", "scancode", "scan_code", "codekey", "keycombo",
    )

    # Tokens debiles: el nombre debe contener alguno de estos tokens
    # (separando camelCase / snake_case) para considerarse candidato.
    # 'button'/'btn' es clave para bindings de mando/raton (iAButton, gamepadButton).
    WEAK_TOKENS = {"key", "bind", "kbd", "shortcut", "hotk", "button", "btn", "pad"}

    # Tokens que descartan un candidato debil: casi siempre son ajustes
    # numericos que no son teclas (uKeyCount=3, iMaxBinds=2, ...).
    # Solo se aplican a candidatos debiles, no a los fuertes.
    BLOCK_TOKENS = {
        "enabled", "disabled", "enable", "disable", "chance", "speed",
        "mult", "sensitivity", "color", "index", "count", "time", "duration",
        "delay", "width", "height", "offset", "scale", "weight", "max",
        "min", "step", "state", "volume", "alpha", "opacity", "position",
        "limit", "rank", "distance", "stage", "slot", "fade", "size",
        "padding", "margin", "angle", "length", "radius", "zoom", "fov",
        "horizontal", "vertical", "pitch", "yaw", "roll", "amount", "level",
        "frame", "toggle", "combo", "priority", "version", "cooldown",
        "threshold", "mode", "type", "num", "total", "current", "display",
        "sound", "file", "path", "quest", "actor", "spell", "item", "gold",
        "perk", "skill", "timeout", "interval", "updates", "seconds",
        "minutes", "hours", "days", "percent", "probability",
    }

    # Prefijos húngaros tipicos que se pegan al nombre (iKey, uDodgeKey...).
    # Se eliminan antes de trocear en tokens.
    HUNGARIAN_PREFIXES = ("i", "u", "b", "f", "s", "k")

    # Tokens de codificacion: si aparece, el valor es un VK y se normaliza.
    VK_TOKENS = {"vk", "virtualkey", "virtual_key"}

    # Regex de asignacion en archivos de texto:  nombre = 42  |  nombre: 0x2A
    # Acepta prefijos de propiedad Papyrus (int Property X = 5).
    ASSIGN_RE = re.compile(
        r'(?i)^\s*(?:int|uint|u?int(?:8|16|32|64)|float|bool)?\s*(?:property\s+)?'
        r'([A-Za-z_][A-Za-z0-9_\.\-]*)\s*[=:]\s*(0[xX][0-9a-fA-F]+|-?\d+)'
    )

    # Regex de atributo XML:  nombre="42"
    XML_ATTR_RE = re.compile(
        r'([A-Za-z_][A-Za-z0-9_\.\-]*)\s*=\s*"(0[xX][0-9a-fA-F]+|\d+)"'
    )

    # Regex de registro en scripts:  RegisterForKey(42) / RegisterForControl(276)
    # Captura el nombre de la funcion para mostrarla como accion.
    REGISTER_RE = re.compile(
        r'(?i)(RegisterFor(?:Key|Control|MouseKey|Keycode|InputKey))\s*\(\s*(\d+)'
    )

    # Regex de ajustes de usuario de MCM Helper / FO4 MCM:
    #   idDeControl:Value = 42     (tambien :Text, :State, ...)
    # El ASSIGN_RE clasico no puede con estas lineas (los ":" del sufijo
    # rompen el match). Los combos "42,29" se filtran aparte en el parseo.
    MCM_ASSIGN_RE = re.compile(
        r'(?i)^\s*([A-Za-z_][A-Za-z0-9_\.\-]*)\s*:\s*[A-Za-z][A-Za-z0-9_]*\s*=\s*'
        r'(0[xX][0-9a-fA-F]+|\d+)'
    )

    # Separadores de comentario en archivos de texto.
    COMMENT_PREFIXES = (";", "#", "//", "--", "*", "/*")

    # Longitud maxima del comentario de un .psc entregado como tooltip
    # (evita tooltips gigantes con bloques de documentacion enteros).
    MAX_SCRIPT_COMMENT = 240

    def __init__(self, deep_scan=False, include_psc=True, progress_cb=None):
        self.deep_scan = bool(deep_scan)
        self.include_psc = bool(include_psc)
        self.progress_cb = progress_cb   # callback(idx, total, mod_name)
        self.files_scanned = 0
        # Ids de controles keymap/hotkey encontrados en config.json de MCM.
        # Se usan despues para interpretar los ajustes de usuario MCM
        # (Overwrite: MCM/Settings/*.ini de MCM Helper / FO4 MCM, y la carpeta
        # clasica mcm_settings), cuyas claves son los ids de control
        # (ej: "openMenu" o "openMenu:Value") y no llevan pistas de nombre.
        self.mcm_ids = set()
        # id de control -> texto descriptivo (para mostrar acciones amables
        # en los ajustes de usuario: "Open menu" en vez de "openMenu").
        self.mcm_id_text = {}
        # Archivos mcm_settings diferidos al final del escaneo (cuando ya se
        # conoce el indice completo de ids).
        self.deferred_files = []

    @staticmethod
    def is_mcm_settings_path(parts):
        """True si la ruta relativa corresponde a ajustes de usuario MCM:
          - carpeta 'mcm_settings' (convencion clasica), o
          - carpeta 'MCM/Settings' (MCM Helper, FO4 MCM, SkyUI) en cualquier
            nivel de la ruta (ej: SKSE/Plugins/MCM/Settings/x.json o
            MCM/Settings/mod.ini).
        `parts` son las partes de la ruta (PurePosixPath(...).parts)."""
        low = [str(p).lower() for p in parts]
        for i, p in enumerate(low):
            if p == "mcm_settings":
                return True
            if p == "settings" and i > 0 and low[i - 1] == "mcm":
                return True
        return False

    @staticmethod
    def default_sibling_name(filename):
        """Si `filename` es la variante 'default' de otro archivo del mismo
        directorio, devuelve el nombre del hermano; si no, None.
        Ejemplos: defaultsettings.ini -> settings.ini,
                  Default_Config.cfg  -> config.cfg,
                  defaults.ini        -> s.ini (hermano inexistente: no pasa
                  nada, la busqueda simplemente no encuentra pareja).
        Se usa para el sombreado por VARIABLE (v3.1.0): algunos mods SKSE
        traen un defaultsettings.ini con los valores de fabrica y un
        settings.ini que su plugin lee ENCIMA, variable a variable."""
        stem, dot, ext = str(filename).rpartition(".")
        low = stem.lower()
        if low.startswith("default") and len(low) > len("default"):
            real = low[len("default"):].lstrip("_-")
            if real:
                return real + (("." + ext.lower()) if dot else "")
        return None

    @staticmethod
    def collect_ini_names(abs_path):
        """Conjunto de (seccion, nombre) definidos en un ini/texto, en
        minusculas. Se usa para el sombreado por variable: si el
        settings.ini efectivo redefine una variable (misma seccion y
        nombre) que tambien existe en defaultsettings.ini, el juego usa
        el valor del settings.ini y el default queda invalidado."""
        out = set()
        section = ""
        try:
            with open(abs_path, "r", encoding="utf-8",
                      errors="surrogateescape") as f:
                for raw in f:
                    s = raw.strip()
                    if not s or s[0] in ";#":
                        continue
                    if s[0] == "[" and "]" in s:
                        section = s[1:s.index("]")].strip().lower()
                        continue
                    m = re.match(r"^([^=;]+?)\s*=", s)
                    if m:
                        out.add((section, m.group(1).strip().lower()))
        except Exception:
            pass
        return out

    @staticmethod
    def ini_section_at_lines(abs_path):
        """Mapa numero_de_linea -> seccion vigente (en minusculas) para
        ubicar en que seccion vive cada binding de un ini."""
        out = {}
        section = ""
        try:
            with open(abs_path, "r", encoding="utf-8",
                      errors="surrogateescape") as f:
                for i, raw in enumerate(f, 1):
                    s = raw.strip()
                    if s.startswith("[") and "]" in s:
                        section = s[1:s.index("]")].strip().lower()
                    out[i] = section
        except Exception:
            return {}
        return out

    # ---------- utilidades de heuristica ----------

    @staticmethod
    def _tokenize(name):
        """Trocea un identificador en tokens camelCase / snake_case / kebab.
        Ej: 'uDodgeKey' -> ['u','Dodge','Key'] -> ['dodge','key']"""
        raw = re.findall(r'[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+', str(name))
        return [t.lower() for t in raw if t]

    def _classify_name(self, name):
        """Clasifica un nombre de variable.
        Devuelve None si no es un atajo, o una tupla
        (fuerza, es_vk) donde fuerza es 2 (fuerte) o 1 (debil)."""
        low = str(name).lower()
        tokens = self._tokenize(name)
        if not tokens:
            return None
        # 0) Tokens de bloqueo SIEMPRE (se aplican tambien a pistas fuertes):
        #    evita falsos positivos tipicos como 'bHotkeyEnabled', 'uKeyCount',
        #    'iHotkeyDelay', 'fKeySpeed'...
        for t in tokens:
            if t in self.BLOCK_TOKENS:
                return None
        # 1) Token VK -> el valor esta codificado como Virtual Key.
        for t in tokens:
            if t in self.VK_TOKENS:
                return (2, True)
        # 2) Fuertes: subcadena directa (keycode, hotkey, keymap, ...).
        for hint in self.STRONG_HINTS:
            if hint in low:
                return (2, False)
        # 3) Debiles: token suelto 'key'/'bind'/... o subcadena simple.
        if any(t in self.WEAK_TOKENS for t in tokens):
            return (1, False)
        if "key" in low or "bind" in low or "kbd" in low:
            return (1, False)
        return None

    @staticmethod
    def _parse_int_value(text):
        """Convierte '42', '0x2A' o ' 42 ' a int. Devuelve None si no se puede."""
        try:
            s = str(text).strip()
            if s.lower().startswith("0x"):
                return int(s, 16)
            return int(s)
        except (ValueError, TypeError):
            return None

    def _normalize_code(self, value, is_vk):
        """Normaliza un valor crudo a codigo DX (o None si es invalido).
        Los VK se convierten con VK_TO_DX; si no tienen equivalente,
        se devuelven tal cual con kind='vk_only'."""
        if is_vk:
            dx = VK_TO_DX.get(value)
            if dx is not None:
                return dx, "vk"
            return value, "vk_only"
        return value, "dx"

    # ---------- parsers por formato ----------

    def parse_json_file(self, abs_path, rel_path, mod_name, extra_ids=None):
        """Parsea un .json: detecta controles MCM (type keymap/hotkey) y
        aplica heuristica generica sobre claves numericas. Si extra_ids trae
        ids de control MCM conocidos, esas claves cuentan como binding aunque
        el nombre no tenga pistas (caso mcm_settings)."""
        results = []
        try:
            with open(abs_path, "r", encoding="utf-8", errors="surrogateescape") as f:
                data = json.load(f)
        except Exception:
            return results

        def walk(node, path):
            if isinstance(node, dict):
                # --- Caso estructurado MCM (SkyUI / MCM Helper / FO4 MCM) ---
                ntype = node.get("type")
                if isinstance(ntype, str) and ntype.lower() in ("keymap", "hotkey"):
                    val = node.get("value")
                    if isinstance(val, str):
                        val = self._parse_int_value(val)
                    if isinstance(val, int) and 1 <= val <= MAX_KEY_CODE:
                        action = node.get("id") or node.get("text") \
                            or node.get("name") or "MCM Binding"
                        # Registrar el id (y su texto) para interpretar
                        # despues los ajustes de usuario MCM.
                        if node.get("id") is not None:
                            self.mcm_ids.add(str(node["id"]))
                            txt = node.get("text") or node.get("name")
                            if txt:
                                self.mcm_id_text[str(node["id"])] = str(txt)
                        results.append({
                            "raw_value": val, "is_vk": False,
                            "action": str(action),
                            "json_path": path + ["value"],
                            "source": "mcm",
                            "editable": True,
                        })
                        # No seguir bajando por este nodo: ya lo contamos.
                        return
                # --- Caso generico: claves numericas con nombre sospechoso ---
                for key, val in list(node.items()):
                    if isinstance(val, int) and not isinstance(val, bool):
                        raw_val = val
                        known = bool(extra_ids and str(key) in extra_ids)
                        cls = self._classify_name(key)
                        if known or cls is not None:
                            strength, is_vk = (2, False) if known else cls
                            # En JSON estructurado se admite 1 (Esc); en
                            # heuristica generica exigimos >= 2 (evita bools).
                            if (strength == 2 and 1 <= raw_val <= MAX_KEY_CODE) or \
                               (strength == 1 and 2 <= raw_val <= MAX_KEY_CODE):
                                results.append({
                                    "raw_value": raw_val, "is_vk": is_vk,
                                    "action": self.mcm_id_text.get(str(key), str(key)),
                                    "json_path": path + [key],
                                    "source": "mcm_settings" if known else "json",
                                    "editable": True,
                                })
                    walk(val, path + [key])
            elif isinstance(node, list):
                for i, item in enumerate(node):
                    walk(item, path + [i])

        walk(data, [])
        for r in results:
            raw = r.pop("raw_value")
            is_vk = r.pop("is_vk")
            r["code"], r["kind"] = self._normalize_code(raw, is_vk)
            r["raw_value"] = raw
            r["file"] = rel_path
            r["abs"] = str(abs_path)
            r["mod"] = mod_name
        return results

    def parse_text_file(self, abs_path, rel_path, mod_name, is_xml=False,
                        extra_ids=None):
        """Parsea .ini/.txt/.toml/.cfg/.yaml/.xml linea a linea.

        Si extra_ids trae ids de control MCM conocidos (ajustes de usuario de
        MCM Helper / FO4 MCM), las claves que sean ids de controles keymap/
        hotkey cuentan como binding aunque su nombre no tenga pistas. Cubre
        el formato 'idDeControl:Value=42' (sufijo :Prop) y el plano
        'idDeControl=42'. Los combos "42,29" y los valores de texto ("F5")
        se ignoran: no son un solo codigo DX."""
        results = []
        try:
            with open(abs_path, "r", encoding="utf-8", errors="surrogateescape") as f:
                raw_lines = f.readlines()
        except Exception:
            return results

        line_re = self.XML_ATTR_RE if is_xml else self.ASSIGN_RE
        for idx, raw in enumerate(raw_lines):
            line = raw.rstrip("\r\n")
            stripped = line.strip()
            if not stripped or stripped.startswith(self.COMMENT_PREFIXES):
                continue
            matches = list(line_re.finditer(line if not is_xml else stripped))
            if not is_xml:
                # Lineas estilo MCM Helper: idDeControl:Value=42
                matches.extend(self.MCM_ASSIGN_RE.finditer(line))
            for m in matches:
                name, val_text = m.group(1), m.group(2)
                # Combos de teclas ("42,29"): el valor que sigue a la coma
                # descarta el match parcial (no es un DX unico).
                if line[m.end(2):].lstrip().startswith(","):
                    continue
                value = self._parse_int_value(val_text)
                if value is None:
                    continue
                # Ajuste de usuario MCM: la clave es el id de un control
                # keymap/hotkey conocido ("openMenu", "toggleCape:Value", ...).
                known_id = None
                if extra_ids:
                    base = name.split(":", 1)[0].strip()
                    if base and base in extra_ids:
                        known_id = base
                if known_id is not None:
                    if 1 <= value <= MAX_KEY_CODE:
                        code, kind = self._normalize_code(value, False)
                        results.append({
                            "code": code, "kind": kind, "raw_value": value,
                            "action": self.mcm_id_text.get(known_id, known_id),
                            "file": rel_path, "abs": str(abs_path), "mod": mod_name,
                            "line": idx + 1, "span": [m.start(2), m.end(2)],
                            "source": "mcm_settings", "editable": True,
                        })
                    continue
                cls = self._classify_name(name)
                if cls is None:
                    continue
                strength, is_vk = cls
                if strength == 1 and value < 2:
                    continue  # candidatos debiles: descartar 0/1 (booleanos)
                if not (MIN_KEY_CODE <= value <= MAX_KEY_CODE):
                    continue
                code, kind = self._normalize_code(value, is_vk)
                span = (m.start(2), m.end(2))
                results.append({
                    "code": code, "kind": kind, "raw_value": value,
                    "action": str(name),
                    "file": rel_path, "abs": str(abs_path), "mod": mod_name,
                    "line": idx + 1, "span": list(span),
                    "source": "xml" if is_xml else "text",
                    "editable": True,
                })
        return results

    def _script_author_comment(self, raw_lines, idx, line):
        """Comentario del autor para la linea idx (0-based) de un .psc, para
        mostrarlo como tooltip del binding (sugerencia de subirs). Junta:
          - el bloque de lineas de comentario ('; ...') contiguo justo
            ENCIMA de la sentencia (doc-comment estilo Papyrus), y
          - el comentario inline al final de la propia linea.
        Devuelve None si no hay nada cerca. Limitado a MAX_SCRIPT_COMMENT
        caracteres para no generar tooltips gigantes."""
        parts = []
        block = []
        j = idx - 1
        while j >= 0:
            s = raw_lines[j].strip()
            if not s.startswith(";"):
                break
            block.append(s.lstrip(";").strip())
            j -= 1
        if block:
            parts.extend(reversed(block))
        if ";" in line:
            inline = line.split(";", 1)[1].strip()
            if inline:
                parts.append(inline)
        seen = set()
        merged = []
        for p in parts:
            if p and p.lower() not in seen:
                seen.add(p.lower())
                merged.append(p)
        text = " ".join(merged).strip()
        if len(text) > self.MAX_SCRIPT_COMMENT:
            text = text[:self.MAX_SCRIPT_COMMENT - 1].rstrip() + "…"
        return text or None

    def parse_script_file(self, abs_path, rel_path, mod_name):
        """Parsea .psc (Papyrus). Dos fuentes de bindings, ambas de solo
        lectura (el .psc es codigo fuente compilado; cambiarlo requiere
        recompilar):
          1. RegisterForKey(N) / RegisterForControl(N) / ...  (llamadas API)
          2. Asignaciones de propiedades/variables con nombre de atajo
             (int Property iActivateKey = 276 ...) -> "hardcoded": el valor
             por defecto esta fijado dentro del script compilado, igual que
             hace ultimate_hotkey_analyzer con su etiqueta [HARDCODED].
        Ambos tipos llevan en "comment" el comentario del autor del script
        (bloque ';' encima y/o inline) para el tooltip de la UI.
        """
        results = []
        try:
            with open(abs_path, "r", encoding="utf-8", errors="surrogateescape") as f:
                raw_lines = f.readlines()
        except Exception:
            return results
        seen = set()   # (linea, codigo) para no duplicar
        for idx, raw in enumerate(raw_lines):
            line = raw.rstrip("\r\n")
            stripped = line.strip()
            if not stripped or stripped.startswith(self.COMMENT_PREFIXES):
                continue
            # --- 1) Llamadas RegisterFor*(N) ---
            for m in self.REGISTER_RE.finditer(line):
                func_name, val_text = m.group(1), m.group(2)
                value = self._parse_int_value(val_text)
                if value is None or not (MIN_KEY_CODE <= value <= MAX_KEY_CODE):
                    continue
                key = (idx + 1, value)
                if key in seen:
                    continue
                seen.add(key)
                results.append({
                    "code": value, "kind": "dx", "raw_value": value,
                    "action": func_name + "()",
                    "file": rel_path, "abs": str(abs_path), "mod": mod_name,
                    "line": idx + 1, "span": [m.start(2), m.end(2)],
                    "source": "papyrus", "hardcoded": True,
                    "comment": self._script_author_comment(raw_lines, idx, line),
                    "editable": False,   # requeriria recompilar el script
                })
            # --- 2) Propiedades / variables con valor de atajo (hardcoded) ---
            for m in self.ASSIGN_RE.finditer(line):
                name, val_text = m.group(1), m.group(2)
                value = self._parse_int_value(val_text)
                if value is None:
                    continue
                cls = self._classify_name(name)
                if cls is None:
                    continue
                strength, is_vk = cls
                if strength == 1 and value < 2:
                    continue
                if not (MIN_KEY_CODE <= value <= MAX_KEY_CODE):
                    continue
                key = (idx + 1, value)
                if key in seen:
                    continue
                seen.add(key)
                code, kind = self._normalize_code(value, is_vk)
                results.append({
                    "code": code, "kind": kind, "raw_value": value,
                    "action": str(name),
                    "file": rel_path, "abs": str(abs_path), "mod": mod_name,
                    "line": idx + 1, "span": [m.start(2), m.end(2)],
                    "source": "papyrus", "hardcoded": True,
                    "comment": self._script_author_comment(raw_lines, idx, line),
                    "editable": False,
                })
        return results

    # ---------- seleccion de archivos ----------

    def _should_scan_file(self, rel_path, ext):
        """Decide si un archivo merece escaneo segun carpeta/nombre."""
        if self.deep_scan:
            return True
        parts = [p.lower() for p in PurePosixPath(rel_path.replace("\\", "/")).parts]
        filename = parts[-1] if parts else ""
        stem = filename.rsplit(".", 1)[0].lower()
        for part in parts:
            for hint in self.FOLDER_HINTS:
                if hint in part:
                    return True
        # Nombres de archivo tipicos aunque la carpeta no encaje.
        name_hits = ("mcm", "skse", "hotkey", "keybind", "keymap", "settings",
                     "config", "control", "input", "bindings", "shortcut")
        for h in name_hits:
            if h in stem:
                return True
        return False

    def parse_file(self, abs_path, rel_path, mod_name, extra_ids=None):
        """Parsea un archivo segun su extension. Devuelve lista de bindings."""
        ext = os.path.splitext(abs_path)[1].lower()
        try:
            if os.path.getsize(abs_path) > MAX_SCAN_FILE_SIZE:
                return []
        except OSError:
            return []
        if ext in self.JSON_EXTS:
            out = self.parse_json_file(abs_path, rel_path, mod_name, extra_ids=extra_ids)
        elif ext in self.TEXT_EXTS:
            out = self.parse_text_file(abs_path, rel_path, mod_name,
                                       is_xml=(ext == ".xml"), extra_ids=extra_ids)
        elif ext in self.SCRIPT_EXTS:
            if not self.include_psc:
                return []
            out = self.parse_script_file(abs_path, rel_path, mod_name)
        else:
            return []
        if out:
            self.files_scanned += 1
        return out

    def process_deferred_files(self):
        """Procesa los ajustes de usuario MCM diferidos usando el indice de
        ids de control recogido durante el escaneo de todos los mods
        (config.json). Cubre .json (mcm_settings clasico) y .ini/.cfg/...
        (MCM Helper y FO4 MCM escriben MCM/Settings/<mod>.ini con claves
        'idDeControl:Value=DX'). Devuelve bindings."""
        out = []
        for abs_p, rel_p, mod in self.deferred_files:
            try:
                if os.path.getsize(abs_p) > MAX_SCAN_FILE_SIZE:
                    continue
            except OSError:
                continue
            ext = os.path.splitext(abs_p)[1].lower()
            if ext in self.JSON_EXTS:
                out.extend(self.parse_json_file(abs_p, rel_p, mod,
                                                extra_ids=self.mcm_ids))
            elif ext in self.TEXT_EXTS:
                out.extend(self.parse_text_file(abs_p, rel_p, mod,
                                                is_xml=(ext == ".xml"),
                                                extra_ids=self.mcm_ids))
        self.deferred_files = []
        return out

    # ---------- escaneo de un mod ----------

    def collect_scan_files(self, mod_path):
        """Inventario de archivos candidatos de un mod, SIN parsear nada.

        Devuelve [(ruta_absoluta, ruta_relativa, diferido)] aplicando los
        MISMOS filtros que el escaneo real: mismas extensiones, mismas
        carpetas irrelevantes que se saltan, mismos nombres candidatos
        (_should_scan_file) y los ajustes de usuario MCM marcados como
        diferidos (is_mcm_settings_path).

        Para que sirve: para aplicar el sombreado del sistema de archivos
        virtual de MO2. Si el mismo archivo (misma ruta relativa) existe en
        varios mods activos, el juego solo ve la copia del mod con MAYOR
        prioridad (el mas abajo en la lista de mods de MO2; Overwrite esta
        por encima de todos). Con el inventario de todos los mods en la
        mano se decide que copia es la efectiva y solo esa se parsea
        (v2.3.0, reportado por Arvaetar: mods vacios al final de la lista
        para conservar ajustes propios sin perderlos al actualizar)."""
        out = []
        try:
            for root, dirs, files in os.walk(mod_path):
                # Optimizacion: no bajar en carpetas claramente irrelevantes
                # (SKSE/MCM/config SI se escanean: no estan en esta lista).
                skip_dirs = {
                    "textures", "meshes", "sound", "sounds", "music",
                    "video", "videos", "lod", "facegen", "voices",
                    "strings", "actors", "architecture", "landscape",
                    "clutter", "effects",
                }
                dirs[:] = [d for d in dirs if d.lower() not in skip_dirs]
                for fname in files:
                    ext = os.path.splitext(fname)[1].lower()
                    if ext not in (self.JSON_EXTS | self.TEXT_EXTS | self.SCRIPT_EXTS):
                        continue
                    abs_p = os.path.join(root, fname)
                    rel_p = os.path.relpath(abs_p, mod_path)
                    # Ajustes de usuario MCM (mcm_settings y MCM/Settings de
                    # MCM Helper / FO4 MCM, .json o .ini): diferidos, se
                    # procesan al final, cuando ya se conocen todos los ids
                    # de control MCM de todos los mods.
                    rel_parts = PurePosixPath(rel_p.replace("\\", "/")).parts
                    if ext in (self.JSON_EXTS | self.TEXT_EXTS) \
                            and self.is_mcm_settings_path(rel_parts):
                        out.append((abs_p, rel_p, True))
                        continue
                    if self._should_scan_file(rel_p, ext):
                        out.append((abs_p, rel_p, False))
        except Exception:
            pass
        return out

    def scan_files(self, mod_name, files):
        """Parsea una lista de archivos de un mod y devuelve los bindings.

        `files` son tuplas (abs, rel, diferido) de collect_scan_files();
        los diferidos se apuntan a self.deferred_files para procesarlos al
        final del escaneo completo (igual que hacia scan_mod_folder)."""
        bindings = []
        for abs_p, rel_p, deferred in files:
            if deferred:
                self.deferred_files.append((abs_p, rel_p, mod_name))
                continue
            bindings.extend(self.parse_file(abs_p, rel_p, mod_name))
        return bindings

    def scan_mod_folder(self, mod_name, mod_path):
        """Escanea la carpeta de un mod y devuelve la lista de bindings.

        Mantiene la firma historica (inventario + parseo del mod entero,
        sin sombreado entre mods). El escaneo completo de la modlist, que
        si aplica la prioridad de MO2 para decidir que copia de cada
        archivo es la efectiva, vive en _run_scan()."""
        return self.scan_files(mod_name, self.collect_scan_files(mod_path))


# ==================== HTML EMBEBIDO ====================
# El HTML, CSS y JS van todos embebidos en una sola string.
# __LANG__ se reemplaza al servir el HTML con el idioma detectado.
# __PLUGIN_NAME__ se reemplaza con PLUGIN_NAME.

HTML_CONTENT = r'''<!DOCTYPE html>
<html lang="__LANG__" translate="no">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- Evita que el navegador ofrezca traducir la pagina: el plugin gestiona
     su propio idioma via i18n. -->
<meta name="google" content="notranslate">
<title>__PLUGIN_NAME__</title>
<style>
/* ==================== CSS base (estetica de la plantilla) ==================== */
:root {
  --bg: #0f1419;
  --bg-elevated: #1a2332;
  --border: #2a3441;
  --border-light: #3a4451;
  --text: #e0e0e0;
  --text-dim: #a0a0a0;
  --text-muted: #707070;
  --accent: #0982f3;
  --green: #4caf50;
  --orange: #ff9800;
  --red: #f44336;
  --purple: #9c27b0;
  --radius: 8px;
  --radius-sm: 4px;
  /* ---- Variables del teclado (las setea el JS desde la config) ---- */
  --u: 42px;              /* tamano de 1u (una tecla) */
  --kb-gap: 5px;          /* separacion entre teclas */
  --neon: #00E5FF;        /* color neon base */
  --kb-bg: #14171D;       /* fondo de tecla: negro mate tirando a gris */
  --kb-txt: #C9D4E3;      /* texto de tecla sin uso */
  --kb-border-c: #00E5FF; /* borde neon de tecla sin uso */
  --kb-glow-idle: 0 0 6px rgba(0,229,255,.22);
  --c-used: #3DDC84;  --c-used-bg: rgba(61,220,132,.10);  --c-used-glow: 0 0 10px rgba(61,220,132,.35);
  --c-warn: #FFB020;  --c-warn-bg: rgba(255,176,32,.10);  --c-warn-glow: 0 0 10px rgba(255,176,32,.35);
  --c-conflict: #FF5C7A; --c-conflict-bg: rgba(255,92,122,.10); --c-conflict-glow: 0 0 12px rgba(255,92,122,.45);
  --c-ignored: #A87BFF; --c-ignored-bg: rgba(168,123,255,.10); --c-ignored-glow: 0 0 10px rgba(168,123,255,.35);
}

* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  font-size: 14px;
  overflow: hidden;
  height: 100vh;
}

/* ==================== Topbar ==================== */
.topbar {
  display: flex;
  align-items: center;
  padding: 8px 16px;
  background: var(--bg-elevated);
  border-bottom: 1px solid var(--border);
  gap: 12px;
}
.brand { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 15px; }
.brand .logo {
  display: inline-flex; align-items: center; justify-content: center;
  width: 24px; height: 24px;
  background: transparent; color: var(--neon);
  border: 1px solid var(--neon);
  border-radius: 4px; font-weight: 700; font-size: 13px;
  box-shadow: 0 0 6px rgba(0,229,255,.35);
}
.layout-tag { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-dim); }
.layout-tag b { color: var(--text); font-weight: 600; }
.layout-tag .chip {
  border: 1px solid var(--border); border-radius: 10px; padding: 2px 8px;
  background: var(--bg); color: var(--text-dim); font-size: 11px;
}
.spacer { flex: 1; }
.actions { display: flex; align-items: center; gap: 8px; }

/* ==================== Botones ==================== */
.btn {
  background: var(--bg-elevated);
  border: 1px solid var(--border);
  color: var(--text);
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 13px;
  transition: background 0.15s, border-color 0.15s;
}
.btn:hover { background: var(--border); border-color: var(--border-light); }
.btn:active { transform: translateY(1px); }
.btn-primary { background: var(--accent); border-color: var(--accent); color: white; }
.btn-primary:hover { background: #0872d4; }
.btn-sm { padding: 4px 8px; font-size: 12px; }
.btn-danger { background: transparent; border-color: var(--red); color: var(--red); }
.btn-danger:hover { background: rgba(244,67,54,.12); }
.btn-neon {
  background: rgba(0,229,255,.08); border-color: var(--neon); color: var(--neon);
}
.btn-neon:hover { background: rgba(0,229,255,.18); }

/* ==================== Tabs ==================== */
.tabs {
  display: flex;
  background: var(--bg-elevated);
  border-bottom: 1px solid var(--border);
  padding: 0 16px;
  gap: 4px;
}
.tab {
  background: transparent; border: none; color: var(--text-dim);
  padding: 10px 16px; cursor: pointer; font-size: 13px;
  border-bottom: 2px solid transparent;
  transition: color 0.15s, border-color 0.15s;
}
.tab:hover { color: var(--text); }
.tab.active { color: var(--neon); border-bottom-color: var(--neon); }

/* ==================== Content ==================== */
.content { padding: 16px; overflow-y: auto; height: calc(100vh - 90px); }
.tab-panel { display: none; }
.tab-panel.active { display: block; }

/* ==================== Stats ==================== */
.stats-grid { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.stat-box {
  background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 10px 16px; min-width: 110px;
}
.stat-label {
  font-size: 11px; color: var(--text-dim); text-transform: uppercase;
  letter-spacing: 0.5px; margin-bottom: 4px;
}
.stat-value { font-size: 22px; font-weight: 600; }
.stat-value.blue { color: var(--accent); }
.stat-value.green { color: var(--c-used); }
.stat-value.orange { color: var(--c-warn); }
.stat-value.red { color: var(--c-conflict); }
.stat-value.purple { color: var(--c-ignored); }

/* ==================== Controls ==================== */
.controls { display: flex; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.search-input, .select {
  background: var(--bg-elevated); border: 1px solid var(--border); color: var(--text);
  border-radius: var(--radius-sm); padding: 6px 10px; font-size: 13px;
}
.search-input { flex: 1; min-width: 180px; }
.search-input:focus, .select:focus { outline: none; border-color: var(--neon); }
.select { cursor: pointer; }
.check-line { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text); cursor: pointer; }
.check-line input { accent-color: var(--accent); }

/* ==================== Progreso de escaneo ==================== */
.scan-box {
  background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 10px 14px; margin-bottom: 14px;
}
.scan-label { font-size: 12px; color: var(--text-dim); display: flex; justify-content: space-between; gap: 10px; }
.scan-bar { height: 6px; background: var(--bg); border-radius: 3px; overflow: hidden; margin-top: 7px; }
.scan-fill {
  height: 100%; width: 0%;
  background: linear-gradient(90deg, var(--accent), #00E5FF);
  transition: width 0.3s;
  box-shadow: 0 0 8px rgba(0,229,255,.6);
}
/* Barra indeterminada: el escaneo arranco pero aun no se sabe cuantos
   mods hay que recorrer (fase de preparacion). */
.scan-fill.indeterminate {
  width: 40% !important;
  animation: scan-slide 1.1s ease-in-out infinite;
}
@keyframes scan-slide {
  0% { margin-left: -40%; }
  100% { margin-left: 100%; }
}

/* ==================== Teclado neon ==================== */
.kb-scroll { overflow-x: auto; padding: 4px 2px 10px; }
.kb-stage {
  display: flex; gap: calc(var(--u) * 0.55);
  justify-content: flex-start; margin: 8px auto 4px;
  width: max-content; min-width: 100%;
  padding: 14px;
  background: radial-gradient(ellipse at center, rgba(0,229,255,.03), transparent 70%);
}
.kb-block { display: grid; gap: var(--kb-gap); grid-auto-rows: var(--u); }
/* Los tres bloques usan la misma unidad de cuartos (4 = 1u):
   principal 15u = 60, navegacion 3u = 12, numpad 4u = 16. */
#kb-main   { grid-template-columns: repeat(60, calc(var(--u) / 4)); }
#kb-nav    { grid-template-columns: repeat(12, calc(var(--u) / 4)); }
#kb-numpad { grid-template-columns: repeat(16, calc(var(--u) / 4)); }

.key {
  position: relative;
  display: flex; align-items: center; justify-content: center;
  border-radius: calc(var(--u) * 0.16);
  background: var(--kb-bg);
  border: 1px solid var(--kb-border-c);
  color: var(--kb-txt);
  font-size: calc(var(--u) * 0.28);
  font-weight: 500;
  cursor: pointer;
  box-shadow: var(--kb-glow-idle);
  transition: transform .08s, box-shadow .15s, border-color .15s, color .15s, background .15s;
  user-select: none; white-space: nowrap; overflow: hidden;
}
.key:hover { transform: translateY(-1px); filter: brightness(1.25); }
.key.spacer { visibility: hidden; pointer-events: none; box-shadow: none; background: transparent; border: none; }
.key.dim { opacity: .15; }

.key.st-used     { border-color: var(--c-used);     color: var(--c-used);     background: var(--c-used-bg);     box-shadow: var(--c-used-glow);     font-weight: 700; }
.key.st-warn     { border-color: var(--c-warn);     color: var(--c-warn);     background: var(--c-warn-bg);     box-shadow: var(--c-warn-glow);     font-weight: 700; }
.key.st-conflict { border-color: var(--c-conflict); color: var(--c-conflict); background: var(--c-conflict-bg); box-shadow: var(--c-conflict-glow); font-weight: 700; }
.key.st-ignored  { border-color: var(--c-ignored);  color: var(--c-ignored);  background: var(--c-ignored-bg);  box-shadow: var(--c-ignored-glow);  font-weight: 700; }

.kb-badge {
  position: absolute; top: 1px; right: 3px;
  font-size: calc(var(--u) * 0.24); font-weight: 700; line-height: 1;
  padding: 2px 5px; border-radius: 6px; color: #0b0e13;
}
.key.st-used .kb-badge     { background: var(--c-used); }
.key.st-warn .kb-badge     { background: var(--c-warn); }
.key.st-conflict .kb-badge { background: var(--c-conflict); }
.key.st-ignored .kb-badge  { background: var(--c-ignored); }

/* ==================== Leyenda ==================== */
.legend { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 2px; justify-content: center; }
.lg-chip {
  display: inline-flex; align-items: center; gap: 6px; font-size: 12px;
  color: var(--text-dim); background: var(--bg-elevated);
  border: 1px solid var(--border); padding: 4px 10px; border-radius: 12px;
}
.lg-dot { width: 10px; height: 10px; border-radius: 3px; border: 1px solid; }
.lg-dot.d-used     { background: var(--c-used-bg);     border-color: var(--c-used); }
.lg-dot.d-warn     { background: var(--c-warn-bg);     border-color: var(--c-warn); }
.lg-dot.d-conflict { background: var(--c-conflict-bg); border-color: var(--c-conflict); }
.lg-dot.d-ignored  { background: var(--c-ignored-bg);  border-color: var(--c-ignored); }
.lg-dot.d-idle     { background: var(--kb-bg);         border-color: var(--neon); }

/* ==================== Otros controles (VK sin mapear) ==================== */
.others-title { font-size: 12px; color: var(--text-dim); margin: 16px 0 6px; text-transform: uppercase; letter-spacing: .5px; }
.others-row { display: flex; flex-wrap: wrap; gap: 8px; }
.other-chip {
  background: var(--kb-bg); border: 1px solid var(--kb-border-c); color: var(--kb-txt);
  border-radius: 8px; padding: 5px 10px; font-size: 12px; cursor: pointer;
  box-shadow: var(--kb-glow-idle); transition: all .15s;
  display: inline-flex; align-items: center; gap: 6px;
}
.other-chip:hover { filter: brightness(1.3); transform: translateY(-1px); }
.other-chip .cnt { font-weight: 700; padding: 0 5px; border-radius: 8px; color: #0b0e13; }
.other-chip.st-used .cnt     { background: var(--c-used); }
.other-chip.st-warn .cnt     { background: var(--c-warn); }
.other-chip.st-conflict .cnt { background: var(--c-conflict); }
.other-chip.st-ignored { border-color: var(--c-ignored); color: var(--c-ignored); }
.other-chip.st-ignored .cnt { background: var(--c-ignored); }

.hint-line { text-align: center; color: var(--text-muted); font-size: 12px; margin-top: 14px; }

/* ==================== Vista de raton ==================== */
/* Geometria pensada para que NINGUN botón se salga de la silueta:
   hombros superiores poco redondeados (58px, caben los clics izq/der)
   y solo la parte inferior es eliptica (el afilado tipico). Los
   botones laterales van pegados al borde izquierdo RECTO. */
.mouse-stage {
  display: flex; flex-direction: column; align-items: center; gap: 26px;
  padding: 30px 10px 10px;
}
.mouse-body {
  position: relative; width: min(320px, 82vw); aspect-ratio: 4 / 5.4; height: auto;
  background: radial-gradient(ellipse at 50% 24%, rgba(0,229,255,.05), transparent 72%);
  border: 2px solid var(--kb-border-c);
  border-radius: 58px 58px 46% 46% / 58px 58px 52% 52%;
  box-shadow: var(--kb-glow-idle);
}
/* Linea divisoria central del raton (separa clic izq/der) */
.mouse-body::after {
  content: ""; position: absolute; left: 50%; top: 4.5%; height: 21%;
  width: 1px; background: var(--kb-border-c); opacity: .5;
}
.mouse-body .key { position: absolute; font-size: 12.5px; }
/* Botones principales: caben dentro de los hombros superiores */
.m-left  { left: 7.5%;  top: 7%;    width: 35.5%; height: 18.5%; border-radius: 20px 8px 8px 10px; }
.m-right { right: 7.5%; top: 7%;    width: 35.5%; height: 18.5%; border-radius: 8px 20px 10px 8px; }
.m-mid   { left: 44%;   top: 7%;    width: 12%;   height: 18.5%; border-radius: 7px; font-size: 10px; }
/* Rueda: subir y bajar, apiladas bajo el boton central */
.m-wup   { left: 45%;   top: 29.5%; width: 10%;  height: 9.5%; border-radius: 7px 7px 0 0; font-size: 11px; }
.m-wdn   { left: 45%;   top: 39.5%; width: 10%;  height: 9.5%; border-radius: 0 0 7px 7px; font-size: 11px; }
/* Decoracion: guia de la rueda en el cuerpo */
.m-scroll-dot {
  position: absolute; left: 50%; top: 53%; transform: translateX(-50%);
  width: 4.5%; height: 19%; border-radius: 99px;
  background: var(--kb-bg); border: 1px solid var(--kb-border-c); opacity: .4;
  pointer-events: none;
}
/* Botones laterales (pulgar): sobre el tramo recto del borde izquierdo,
   a la altura donde reposa el pulgar (justo bajo el boton izquierdo). */
.m-b3    { left: 1.5%; top: 34%; width: 15.5%; height: 8.5%; border-radius: 5px 9px 9px 5px; font-size: 11px; }
.m-b4    { left: 1.5%; top: 45%; width: 15.5%; height: 8.5%; border-radius: 5px 9px 9px 5px; font-size: 11px; }
/* Botones extra debajo del raton, con aire entre ellos */
.mouse-extra { display: flex; gap: 14px; justify-content: center; flex-wrap: wrap; }
.mouse-extra .key { min-width: 108px; height: 46px; font-size: 12px; padding: 0 12px; }

/* ==================== Vista de mando ==================== */
.gp-toolbar {
  display: flex; align-items: center; justify-content: center; gap: 10px;
  flex-wrap: wrap; margin-bottom: 6px;
}
.gp-style-label { font-size: 12px; color: var(--text-dim); }
.gp-style-switch {
  display: inline-flex; border: 1px solid var(--kb-border-c); border-radius: 8px;
  overflow: hidden; background: var(--kb-bg); box-shadow: var(--kb-glow-idle);
}
.gp-style-btn {
  background: transparent; border: none; color: var(--kb-txt);
  padding: 6px 16px; cursor: pointer; font-size: 12.5px; font-weight: 600;
  transition: all .15s;
}
.gp-style-btn:hover { color: var(--text); background: rgba(0,229,255,.06); }
.gp-style-btn.active {
  background: rgba(0,229,255,.16); color: var(--neon);
  box-shadow: inset 0 0 12px rgba(0,229,255,.18);
}
.gp-stage { display: flex; justify-content: center; padding: 8px 6px 4px; }
/* Escenario completo: zona de gatillos (arriba) + cuerpo del mando. */
.gp-wrap {
  position: relative; width: min(700px, 96%);
  aspect-ratio: 900 / 800;
}
/* Gatillos y bumpers apilados sobre el mando, donde van fisicamente:
   rectangulo grande (LT/L2 o RT/R2) arriba y pequeño (LB/R1 o RB/R1) debajo. */
.gp-wrap .key { position: absolute; font-size: 13px; }
.g-lt { left: 8.5%;  top: 1%;    width: 15%; height: 10.5%; border-radius: 14px; }
.g-rt { right: 8.5%; top: 1%;    width: 15%; height: 10.5%; border-radius: 14px; }
.g-lb { left: 10%;   top: 13.5%; width: 12%; height: 7.5%;  border-radius: 11px; font-size: 12px; }
.g-rb { right: 10%;  top: 13.5%; width: 12%; height: 7.5%;  border-radius: 11px; font-size: 12px; }
/* Cuerpo: silueta SVG distinta para Xbox y PlayStation. */
.gp-body { position: absolute; left: 1%; right: 1%; top: 22.5%; bottom: 0; }
.gp-svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.gp-path {
  fill: rgba(11, 14, 20, 0.92);
  stroke: var(--kb-border-c); stroke-width: 3;
  filter: drop-shadow(0 0 6px rgba(0,229,255,.18));
}
.gp-body.xbox .gp-path-ps { display: none; }
.gp-body.ps .gp-path-xbox { display: none; }
.gp-keys { position: absolute; inset: 0; }
.gp-keys .key { position: absolute; font-size: 13px; }

/* --- Posiciones Xbox (stick izq. arriba, ABXY a la derecha) ---
   Rejilla 2x2 simetrica y centrada: sticks al 16%, cruceta 15.5%,
   ABXY 21%; todos con aire entre si y respecto a los bordes. */
.gp-body.xbox .gp-guide {
  position: absolute; left: 50%; top: 13.5%; transform: translateX(-50%);
  width: 11%; aspect-ratio: 1 / 1; height: auto; border-radius: 50%;
  background: var(--kb-bg); border: 1px solid var(--kb-border-c); opacity: .55;
  display: flex; align-items: center; justify-content: center;
  color: var(--kb-txt); font-size: 13px; pointer-events: none;
}
.gp-body.xbox .c-left  { left: 34%;   top: 13.5%; width: 8.8%; height: 10.5%; border-radius: 8px; font-size: 11.5px; }
.gp-body.xbox .c-right { left: 57.2%; top: 13.5%; width: 8.8%; height: 10.5%; border-radius: 8px; font-size: 11.5px; }
.gp-body.xbox .g-lstick { left: 21%;   top: 28.5%; }
.gp-body.xbox .g-rstick { left: 63%;   top: 60%; }
.gp-body.xbox .g-dpad   { left: 21.3%; top: 60%; }
.gp-body.xbox .g-face   { left: 60.5%; top: 25%; }

/* --- Posiciones PlayStation (cruceta y botones arriba, sticks abajo) ---
   Elementos alineados al eje vertical con margen sobre la curva superior
   de la silueta: touchpad y Share/Options bajados para no cortar el borde,
   cruceta/△○✕□ centrados al 42% y sticks simetricos al 71%. */
.gp-body.ps .gp-touchpad {
  position: absolute; left: 38%; top: 13.5%; width: 24%; height: 13.5%;
  border-radius: 12px; border: 1px solid var(--kb-border-c);
  background: rgba(0,229,255,.04); pointer-events: none;
}
/* Tira de luz azul del DualSense */
.gp-body.ps .gp-lightbar {
  position: absolute; top: 5px; left: 12%; right: 12%; height: 4px; border-radius: 2px;
  background: linear-gradient(90deg, #2E6BFF, #37C6FF);
  box-shadow: 0 0 8px rgba(55,198,255,.8);
}
.gp-body.ps .gp-psbtn {
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
  width: 6.5%; aspect-ratio: 1 / 1; height: auto; border-radius: 50%;
  background: var(--kb-bg); border: 1px solid var(--kb-border-c); opacity: .55;
  display: flex; align-items: center; justify-content: center;
  color: var(--kb-txt); font-size: 10px; pointer-events: none;
}
.gp-body.ps .c-left  { left: 27%;   top: 15%;   width: 7.4%; height: 11%; border-radius: 999px; font-size: 10.5px; }
.gp-body.ps .c-right { left: 65.6%; top: 15%;   width: 7.4%; height: 11%; border-radius: 999px; font-size: 10.5px; }
.gp-body.ps .g-dpad   { left: 21.8%; top: 31.45%; }
.gp-body.ps .g-face   { left: 60%;   top: 27.5%; }
.gp-body.ps .g-lstick { left: 22%;   top: 59.5%; }
.gp-body.ps .g-rstick { left: 62%;   top: 59.5%; }

/* Sticks analogicos (circulares) */
.g-stick {
  border-radius: 50% !important; aspect-ratio: 1 / 1; height: auto; width: 16%;
  display: flex; align-items: center; justify-content: center;
}
.g-stick::after {
  content: ""; position: absolute; inset: 22%; border-radius: 50%;
  border: 1px solid currentColor; opacity: .45; pointer-events: none;
}
/* Cruceta: rejilla 3x3 con los 4 brazos */
.g-dpad {
  position: absolute; width: 14%; aspect-ratio: 1 / 1; height: auto;
  display: grid; grid-template-columns: repeat(3, 1fr); grid-template-rows: repeat(3, 1fr);
  gap: 3px; background: transparent; border: none; box-shadow: none;
}
.g-dpad .key { position: relative; font-size: 13px; width: auto; height: auto; }
.g-dpad .d-up    { grid-area: 1 / 2; border-radius: 8px 8px 2px 2px; }
.g-dpad .d-left  { grid-area: 2 / 1; border-radius: 8px 2px 2px 8px; }
.g-dpad .d-right { grid-area: 2 / 3; border-radius: 2px 8px 8px 2px; }
.g-dpad .d-down  { grid-area: 3 / 2; border-radius: 2px 2px 8px 8px; }
.g-dpad .d-center {
  grid-area: 2 / 2; background: var(--kb-bg); border: 1px solid var(--kb-border-c);
  opacity: .5; border-radius: 3px;
}
/* Botones de cara en diamante */
.g-face {
  position: absolute; width: 20%; aspect-ratio: 1 / 1; height: auto;
  display: grid; grid-template-columns: repeat(3, 1fr); grid-template-rows: repeat(3, 1fr);
  gap: 4px; background: transparent; border: none; box-shadow: none;
}
.g-face .key { position: relative; width: auto; height: auto; border-radius: 50% !important; font-weight: 700; font-size: 15px; }
/* En botones redondos el badge cuelga FUERA del circulo (así no tapa el
   símbolo) — hace falta overflow visible porque .key lo recorta. */
.g-face .key { overflow: visible; }
.g-face .key .kb-badge { top: -5px; right: -5px; }
.g-stick { overflow: visible; }
.g-stick .kb-badge { top: -5px; right: -5px; }
.g-face .f-top   { grid-area: 1 / 2; }
.g-face .f-left  { grid-area: 2 / 1; }
.g-face .f-right { grid-area: 2 / 3; }
.g-face .f-bot   { grid-area: 3 / 2; }
.g-face .f-empty { grid-area: auto; visibility: hidden; }
.gp-note { text-align: center; color: var(--text-muted); font-size: 11.5px; margin-top: 10px; }

/* ==================== Tablas ==================== */
.table-wrap {
  background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: var(--radius); overflow: auto;
  max-height: calc(100vh - 250px);
}
.mod-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.mod-table th {
  background: var(--bg); padding: 8px 10px; text-align: left; font-weight: 600;
  font-size: 12px; color: var(--text-dim); border-bottom: 1px solid var(--border);
  position: sticky; top: 0; z-index: 1;
}
.mod-table td { padding: 6px 10px; border-bottom: 1px solid var(--border); vertical-align: middle; }
.mod-table tr:hover td { background: var(--bg); }
.col-key { min-width: 170px; }
.col-count { width: 90px; text-align: center; }
.col-mods { min-width: 280px; }
.col-state { width: 110px; text-align: center; }
.col-actions { width: 180px; text-align: center; white-space: nowrap; }
.col-detail { min-width: 240px; }
.col-file { min-width: 220px; font-size: 12px; color: var(--text-muted); }
.conf-badge {
  display: inline-block; min-width: 24px; text-align: center;
  border-radius: 10px; padding: 2px 7px; font-weight: 700; font-size: 12px; color: #0b0e13;
}
.mini-mod {
  display: inline-block; background: var(--bg); border: 1px solid var(--border);
  border-radius: 10px; padding: 1px 8px; font-size: 11px; margin: 1px 2px;
  color: var(--text-dim); max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: middle;
}
.state-chip {
  display: inline-block; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600; border: 1px solid;
  white-space: nowrap;
}
/* Pestana Duplicados (v3.2.0): teclas asignadas en 2+ archivos */
.col-prio { width: 84px; text-align: center; }
.col-keys { min-width: 110px; }
#dup-table .col-mods { min-width: 140px; }
.col-vars { min-width: 160px; }
.dup-file { word-break: break-all; color: var(--text-muted); font-size: 12px; }
.dup-winner { background: var(--c-used-bg); }
.dup-key {
  display: inline-block; background: var(--bg); border: 1px solid var(--border);
  border-radius: 6px; padding: 0 6px; font-size: 11px; margin: 1px 2px;
  color: var(--text-dim); white-space: nowrap; vertical-align: middle;
}
.dup-key.click { color: var(--c-used); border-color: var(--c-used); cursor: pointer; }
.dup-key.click:hover { background: var(--c-used-bg); }
/* v3.2.0: boton "Abrir ubicacion" por archivo en Duplicados */
.col-open { width: 64px; text-align: center; }

/* v3.2.0: lista de atajos ocultos desplegable en la pestana Ignorados */
.ig-toggle {
  color: var(--c-ignored); cursor: pointer; border-bottom: 1px dashed transparent;
}
.ig-toggle:hover { border-bottom-color: var(--c-ignored); }
.ig-toggle.open { color: var(--text); font-weight: 600; }
.ig-detail td { background: rgba(0,0,0,0.18); padding: 8px 14px 12px; }
.ig-detail-title {
  font-size: 11px; font-weight: 700; text-transform: uppercase;
  letter-spacing: .6px; color: var(--text-dim); margin-bottom: 6px;
}
.ig-hb { display: flex; gap: 10px; align-items: baseline; padding: 2px 0; flex-wrap: wrap; }
.ig-hb-action { font-size: 12px; color: var(--text); }
.ig-hb-file { font-size: 11px; color: var(--text-dim); word-break: break-all; }

/* ==================== Modal ==================== */
.modal { position: fixed; inset: 0; z-index: 100; display: flex; align-items: center; justify-content: center; }
.modal.hidden { display: none; }
.modal-backdrop { position: absolute; inset: 0; background: rgba(0,0,0,0.6); }
.modal-content {
  position: relative; background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: var(--radius); width: 90%; max-width: 620px; max-height: 90vh; overflow-y: auto;
  box-shadow: 0 0 30px rgba(0,0,0,.5);
}
.modal-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 16px; border-bottom: 1px solid var(--border);
}
.modal-header h2 { font-size: 16px; }
.modal-close { background: transparent; border: none; color: var(--text-dim); font-size: 18px; cursor: pointer; }
.modal-close:hover { color: var(--text); }
.modal-body { padding: 16px; }
.form-row { margin-bottom: 12px; }
.form-row label { display: block; font-size: 12px; color: var(--text-dim); margin-bottom: 4px; }
.form-row input, .form-row textarea, .form-row select {
  width: 100%; background: var(--bg); border: 1px solid var(--border); color: var(--text);
  border-radius: var(--radius-sm); padding: 6px 8px; font-size: 13px;
}
.form-row input:focus, .form-row select:focus { outline: none; border-color: var(--neon); }
.section-title {
  font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .6px;
  color: var(--neon); margin: 4px 0 10px;
}
.settings-section { margin-bottom: 18px; padding-bottom: 14px; border-bottom: 1px solid var(--border); }

/* ---- Modal de tecla ---- */
.km-subtitle { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.km-codes { font-size: 12px; color: var(--text-dim); }
.km-entries { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
.km-entry { background: var(--bg); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 8px 10px; }
.km-entry-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.km-mod { color: var(--accent); font-weight: 600; font-size: 13px; }
.km-action { color: var(--text); font-size: 13px; }
.km-keyname { color: var(--c-used); font-size: 12px; font-weight: 600; }
.km-file { color: var(--text-dim); font-size: 11px; margin-top: 3px; word-break: break-all; }
/* v3.1.0: contador de copias del mismo archivo entre mods activos */
.km-copies { color: var(--orange); font-weight: 600; cursor: help; }
.km-actions { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
.km-footer { display: flex; gap: 8px; justify-content: flex-end; margin-top: 16px; flex-wrap: wrap; }
.lock-note { font-size: 11px; color: var(--orange); }
/* v2.1: tarjetas agrupadas por mod (nota hardcoded 1 vez por mod) +
   icono/tooltip con el comentario del autor del script .psc */
.km-group { display: flex; flex-direction: column; gap: 6px; border-left: 2px solid var(--border); padding-left: 8px; }
.km-group-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.km-group-notes { display: flex; gap: 10px; flex-wrap: wrap; }
.km-cmt { font-size: 11px; opacity: .7; cursor: help; }

/* ---- Modal de edicion ---- */
.capture-box {
  width: 100%; padding: 20px; text-align: center; cursor: pointer;
  border: 2px dashed var(--border-light); border-radius: var(--radius);
  font-size: 15px; color: var(--text-dim); background: var(--bg);
  transition: all .15s; user-select: none;
}
.capture-box:hover { border-color: var(--neon); }
.capture-box.listening {
  border-color: var(--neon); color: #fff;
  box-shadow: inset 0 0 28px rgba(0,229,255,.14), 0 0 12px rgba(0,229,255,.25);
  animation: pulse 1.1s infinite alternate;
}
@keyframes pulse { from { box-shadow: inset 0 0 18px rgba(0,229,255,.10); } to { box-shadow: inset 0 0 34px rgba(0,229,255,.22); } }
.capture-box .big-key { font-size: 20px; font-weight: 700; color: var(--neon); display: block; margin-top: 4px; }
.warn-box {
  background: rgba(255,92,122,.08); border: 1px solid var(--c-conflict); color: var(--c-conflict);
  border-radius: var(--radius-sm); padding: 8px 10px; font-size: 12px; margin-top: 10px; display: none;
  line-height: 1.5;
}
.info-box {
  background: var(--bg); border: 1px solid var(--border); border-radius: var(--radius-sm);
  padding: 8px 10px; font-size: 12px; color: var(--text-dim); line-height: 1.6; margin-bottom: 12px;
  word-break: break-all;
}
.info-box b { color: var(--text); }

/* ---- Modal de edicion: vistas de referencia en miniatura ---- */
/* Layout de dos columnas: teclado a la izquierda (es lo mas ancho) y
   a la derecha el formulario de captura con el raton y el mando debajo,
   como pide la distribucion clasica "inputs a la izquierda". */
.em-content { max-width: 1150px; width: 96%; }
.em-body { display: flex; gap: 16px; align-items: stretch; }
.em-left { flex: 1 1 58%; min-width: 0; display: flex; flex-direction: column; justify-content: center; }
.em-right { flex: 1 1 42%; min-width: 350px; display: flex; flex-direction: column; gap: 12px; }
.em-panel-title {
  font-size: 11px; font-weight: 700; text-transform: uppercase;
  letter-spacing: .6px; color: var(--text-dim); margin: 2px 0 6px;
}
.em-hint { font-size: 11px; color: var(--text-muted); margin-top: 8px; line-height: 1.5; }

/* Teclado mini: la misma maquinaria de grid del tab de teclado, pero con
   la unidad base reducida (todas las medidas dependen de --u). */
.em-kb-scroll { overflow-x: auto; padding: 2px; }
.em-kb-stage {
  --u: 19px; --kb-gap: 2px;
  display: flex; gap: calc(var(--u) * 0.55); justify-content: flex-start;
  width: max-content; min-width: 100%; padding: 10px;
  background: radial-gradient(ellipse at center, rgba(0,229,255,.03), transparent 70%);
}
#em-kb-main   { grid-template-columns: repeat(60, calc(var(--u) / 4)); }
#em-kb-nav    { grid-template-columns: repeat(12, calc(var(--u) / 4)); }
#em-kb-numpad { grid-template-columns: repeat(16, calc(var(--u) / 4)); }
/* Las etiquetas largas llevan font-size inline en funcion de --u:
   en la miniatura quedarian ilegibles, se pisan con !important. */
.em-kb-stage .key { font-size: 8.5px !important; }
.em-kb-stage .kb-badge { font-size: 7px !important; padding: 1px 3px; }

/* Raton y mando en miniatura (las posiciones son % y escalan solas).
   Los extras del raton se hacen compactos para que la caja del raton
   no crezca por debajo y mouse+mando quepan JUNTOS en una fila. */
.em-devices { display: flex; gap: 14px; align-items: flex-start; justify-content: center; flex-wrap: wrap; }
.em-mouse .mouse-stage { padding: 2px 0 0; gap: 12px; }
.em-mouse .mouse-body { width: 150px; }
.em-mouse .mouse-body .key { font-size: 9px; }
.em-mouse .m-mid { font-size: 8px; }
.em-mouse .m-wup, .em-mouse .m-wdn { font-size: 8.5px; }
.em-mouse .mouse-extra { gap: 7px; }
.em-mouse .mouse-extra .key { min-width: 0; width: 44px; height: 24px; font-size: 8.5px; padding: 0 4px; }
.em-gp .gp-wrap { width: 240px; }
.em-gp .gp-wrap .key { font-size: 9.5px; }
.em-gp .g-lb, .em-gp .g-rb { font-size: 8.5px; }
.em-gp .g-face .key { font-size: 11px; }
.em-gp .gp-guide { font-size: 9px !important; }
.em-gp .gp-psbtn { font-size: 7px !important; }
.em-gp .gp-stage { padding: 2px 0 0; }

/* Marcadores sobre las vistas mini:
   - .em-current : tecla que se esta editando (contorno discontinuo)
   - .em-selected: nueva tecla elegida (contorno blanco brillante)   */
.em-views .key { cursor: pointer; }
.em-current { outline: 2px dashed rgba(255,255,255,.85); outline-offset: 1px; }
.em-selected {
  outline: 3px solid #fff; outline-offset: 1px;
  box-shadow: 0 0 14px rgba(255,255,255,.55) !important; z-index: 2;
}
@media (max-width: 920px) {
  .em-body { flex-direction: column; }
  .em-right { min-width: 0; width: 100%; }
}

/* ---- Grid de colores en ajustes ---- */
.color-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(125px, 1fr)); gap: 10px; }
.color-item { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--text-dim); }
.color-item input[type=color] {
  width: 100%; height: 34px; border: 1px solid var(--border); border-radius: 6px;
  background: var(--bg); padding: 2px; cursor: pointer;
}
.color-preview {
  height: 30px; border-radius: 6px; border: 1px solid var(--kb-border-c);
  background: var(--kb-bg); color: var(--kb-txt);
  display: flex; align-items: center; justify-content: center; font-size: 12px;
  margin-bottom: 12px; box-shadow: var(--kb-glow-idle);
}

/* ==================== Toast ==================== */
.toast {
  position: fixed; bottom: 20px; right: 20px; padding: 10px 16px;
  background: var(--bg-elevated); border: 1px solid var(--border);
  border-radius: var(--radius-sm); font-size: 13px; z-index: 200;
  opacity: 0; transition: opacity 0.2s; max-width: 420px;
}
.toast.show { opacity: 1; }
.toast.success { border-color: var(--green); color: var(--green); }
.toast.error { border-color: var(--red); color: var(--red); }
.toast.info { border-color: var(--neon); color: var(--neon); }

/* ==================== Indicador de refresh ==================== */
.refresh-indicator { display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 12px; color: var(--text-dim); }
.refresh-indicator .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); }
.refresh-indicator .dot.off { background: var(--orange); }

/* ==================== Scrollbar ==================== */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: var(--bg); }
::-webkit-scrollbar-thumb { background: var(--border-light); border-radius: 5px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }
</style>
</head>
<body>

<!-- ==================== Topbar ==================== -->
<div class="topbar">
  <div class="brand">
    <span class="logo">M</span>
    <span id="brand-name">__PLUGIN_NAME__</span>
  </div>
  <div class="layout-tag" id="layout-tag" data-i18n-title="topbar.layout_title" title="Keyboard layout">
    <span>⌨</span><b id="layout-name">—</b><span class="chip" id="layout-variant">—</span>
  </div>
  <div class="spacer"></div>
  <div class="actions">
    <div class="refresh-indicator" id="refresh-toggle" data-i18n-title="topbar.autorefresh_toggle_title" title="Click to pause/resume auto-refresh">
      <span class="dot" id="refresh-dot"></span>
      <span id="refresh-label" data-i18n="topbar.autorefresh_on">On</span>
    </div>
    <button class="btn btn-sm btn-neon" id="btn-rescan" data-i18n="topbar.rescan">Rescan</button>
    <button class="btn btn-sm" id="btn-settings" data-i18n-title="topbar.settings_title" title="Settings" style="font-size:14px;line-height:1;padding:4px 8px;">⚙</button>
  </div>
</div>

<!-- ==================== Modal de Ajustes ==================== -->
<div id="settings-modal" class="modal hidden">
  <div class="modal-backdrop" onclick="SettingsUI.close();"></div>
  <div class="modal-content" style="max-width:580px;">
    <div class="modal-header">
      <h2 data-i18n="settings.title">Settings</h2>
      <button class="modal-close" onclick="SettingsUI.close();">x</button>
    </div>
    <div class="modal-body" style="padding:16px;">
      <!-- Idioma: siempre arriba -->
      <div class="settings-section" style="margin-top:0;">
        <label style="display:block;font-weight:600;margin-bottom:6px;" data-i18n="settings.ui_language">Interface language</label>
        <select id="settings-ui-language" style="width:100%;background:var(--bg);border:1px solid var(--border);color:var(--text);border-radius:4px;padding:6px 8px;font-size:13px;">
          <option value="auto" data-i18n="settings.lang_auto">Automatic (follow MO2)</option>
        </select>
      </div>

      <!-- Personalizacion del teclado -->
      <div class="settings-section">
        <div class="section-title" data-i18n="settings.kb_title">Keyboard customization</div>
        <div class="form-row">
          <label data-i18n="settings.layout">Physical keyboard layout</label>
          <select id="settings-layout" class="select" style="width:100%;">
            <option value="auto" data-i18n="settings.layout_auto">Automatic (detected from Windows)</option>
            <optgroup label="América" data-i18n-label="settings.grp_americas">
              <option value="us">US (ANSI 104)</option>
              <option value="latam">Español (Latinoamérica) — ISO 105</option>
              <option value="es">Español (España) — ISO 105</option>
              <option value="pt">Português (Portugal) — ISO 105</option>
              <option value="br">Português (Brasil) — ABNT2</option>
            </optgroup>
            <optgroup label="Europa" data-i18n-label="settings.grp_europe">
              <option value="iso">ISO 105 (international / US legends)</option>
              <option value="uk">United Kingdom — ISO 105</option>
              <option value="de">Deutsch (QWERTZ) — ISO 105</option>
              <option value="ch">Schweiz (QWERTZ) — ISO 105</option>
              <option value="fr">Français (AZERTY) — ISO 105</option>
              <option value="it">Italiano — ISO 105</option>
              <option value="nl">Nederlands — ISO 105</option>
              <option value="pl">Polski (programisty) — ISO 105</option>
              <option value="sv">Svenska / Suomi — ISO 105</option>
              <option value="da">Dansk — ISO 105</option>
              <option value="no">Norsk — ISO 105</option>
              <option value="ru">Русская (ЙЦУКЕН) — ISO 105</option>
              <option value="ua">Українська — ISO 105</option>
            </optgroup>
            <optgroup label="Asia" data-i18n-label="settings.grp_asia">
              <option value="jp">日本語 (JIS 106/109)</option>
              <option value="kr">한국어 (Hangul)</option>
            </optgroup>
          </select>
          <div id="layout-detected" class="hint" style="font-size:11px;color:var(--text-dim);margin-top:4px;"></div>
        </div>
        <div class="form-row">
          <label data-i18n="settings.colors">Key colors</label>
          <div class="color-grid">
            <div class="color-item"><label data-i18n="settings.c_neon">Neon border</label><input type="color" id="settings-c-neon"></div>
            <div class="color-item"><label data-i18n="settings.c_keybg">Key background</label><input type="color" id="settings-c-keybg"></div>
            <div class="color-item"><label data-i18n="settings.c_keytext">Key text</label><input type="color" id="settings-c-keytext"></div>
            <div class="color-item"><label data-i18n="settings.c_used">In use (1)</label><input type="color" id="settings-c-used"></div>
            <div class="color-item"><label data-i18n="settings.c_warn">Warning (2)</label><input type="color" id="settings-c-warn"></div>
            <div class="color-item"><label data-i18n="settings.c_conflict">Conflict</label><input type="color" id="settings-c-conflict"></div>
            <div class="color-item"><label data-i18n="settings.c_ignored">Ignored</label><input type="color" id="settings-c-ignored"></div>
          </div>
          <div class="color-preview" id="color-preview">Aa ⌨</div>
        </div>
        <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:10px;">
          <label class="check-line"><input type="checkbox" id="settings-glow"> <span data-i18n="settings.glow">Neon glow</span></label>
        </div>
        <div class="form-row" style="max-width:220px;">
          <label data-i18n="settings.threshold">Red threshold (assignments)</label>
          <input type="number" id="settings-threshold" min="2" max="20" step="1">
        </div>
        <button class="btn btn-sm" id="btn-reset-colors" data-i18n="settings.reset_colors">Reset colors</button>
      </div>

      <!-- Opciones de escaneo -->
      <div class="settings-section" style="border-bottom:none;padding-bottom:0;">
        <div class="section-title" data-i18n="settings.scan_title">Scanning</div>
        <label class="check-line" style="margin-bottom:8px;">
          <input type="checkbox" id="settings-deep-scan"> <span data-i18n="settings.deep_scan">Deep scan (all folders)</span>
        </label>
        <label class="check-line" style="margin-bottom:8px;">
          <input type="checkbox" id="settings-include-psc"> <span data-i18n="settings.include_psc">Include .psc scripts (read-only)</span>
        </label>
        <label class="check-line">
          <input type="checkbox" id="settings-backups"> <span data-i18n="settings.backups">Create .bak backup before editing</span>
        </label>
      </div>

      <div style="display:flex;gap:8px;justify-content:flex-end;">
        <button class="btn" onclick="SettingsUI.close();" data-i18n="settings.cancel">Cancel</button>
        <button class="btn btn-primary" id="btn-save-settings" data-i18n="settings.apply">Apply</button>
      </div>
    </div>
  </div>
</div>

<!-- ==================== Tabs principales ==================== -->
<div class="tabs">
  <button class="tab active" data-tab="keyboard" data-i18n="tabs.keyboard">Keyboard</button>
  <button class="tab" data-tab="mouse" data-i18n="tabs.mouse">Mouse</button>
  <button class="tab" data-tab="gamepad" data-i18n="tabs.gamepad">Gamepad</button>
  <button class="tab" data-tab="conflicts" data-i18n="tabs.conflicts">Conflicts</button>
  <button class="tab" data-tab="duplicates" data-i18n="tabs.duplicates">Duplicates</button>
  <button class="tab" data-tab="ignored" data-i18n="tabs.ignored">Ignored</button>
</div>

<!-- ==================== Content ==================== -->
<div class="content">

  <!-- ====== Estadisticas y progreso (comunes a todas las pestanas) ====== -->
  <div class="stats-grid">
    <div class="stat-box"><div class="stat-label" data-i18n="kb.stat_used">In use</div><div class="stat-value green" id="stat-used">0</div></div>
    <div class="stat-box"><div class="stat-label" data-i18n="kb.stat_warn">Warnings</div><div class="stat-value orange" id="stat-warn">0</div></div>
    <div class="stat-box"><div class="stat-label" data-i18n="kb.stat_conflict">Conflicts</div><div class="stat-value red" id="stat-conflict">0</div></div>
    <div class="stat-box"><div class="stat-label" data-i18n="kb.stat_ignored">Ignored</div><div class="stat-value purple" id="stat-ignored">0</div></div>
    <div class="stat-box"><div class="stat-label" data-i18n="kb.stat_mods">Mods w/ binds</div><div class="stat-value blue" id="stat-mods">0</div></div>
  </div>

  <div class="scan-box" id="scan-box" style="display:none;">
    <div class="scan-label"><span id="scan-text">Scanning...</span><span id="scan-pct">0%</span></div>
    <div class="scan-bar"><div class="scan-fill" id="scan-fill"></div></div>
  </div>

  <!-- ====== Barra de filtros comun para las vistas de dispositivo ====== -->
  <div class="controls" id="device-controls">
    <input type="text" class="search-input" id="dev-search" data-i18n-placeholder="kb.search_placeholder" placeholder="Search key, action or mod...">
    <select class="select" id="dev-filter-mod"><option value="" data-i18n="kb.filter_all_mods">All mods</option></select>
    <select class="select" id="dev-filter-state">
      <option value="" data-i18n="kb.filter_all_states">All states</option>
      <option value="used" data-i18n="kb.state_used">In use</option>
      <option value="warn" data-i18n="kb.state_warn">Warning</option>
      <option value="conflict" data-i18n="kb.state_conflict">Conflict</option>
      <option value="ignored" data-i18n="kb.state_ignored">Ignored</option>
      <option value="idle" data-i18n="kb.state_idle">Unused</option>
    </select>
    <button class="btn btn-sm btn-danger" id="btn-clear-ignored" data-i18n="kb.clear_ignored">Clear ignored</button>
  </div>

  <!-- ====== Tab: Teclado ====== -->
  <section id="tab-keyboard" class="tab-panel active">
    <div class="kb-scroll">
      <div class="kb-stage" id="kb-stage">
        <div class="kb-block kb-main" id="kb-main"></div>
        <div class="kb-block kb-nav" id="kb-nav"></div>
        <div class="kb-block kb-numpad" id="kb-numpad"></div>
      </div>
    </div>
    <div class="hint-line" data-i18n="kb.hint">Click a key to see which mods use it, edit its binding or ignore the conflict.</div>
    <div id="others-wrap" style="display:none;">
      <div class="others-title" data-i18n="kb.others_title">Other controls (unmapped)</div>
      <div style="font-size:11px;color:var(--text-dim);margin:-3px 0 6px;" data-i18n="settings.others_hint">Keys with assignments that don't exist in the selected layout are shown as chips below the keyboard.</div>
      <div class="others-row" id="others-row"></div>
    </div>
    <!-- ====== Combinaciones detectadas (v3.3.0, experimental) ====== -->
    <div id="combos-wrap" style="display:none;">
      <div class="others-title">
        <span data-i18n="combos.title">Detected key combos</span>
        <span id="combos-count" style="font-size:11px;color:var(--text-dim);margin-left:8px;"></span>
        <span class="state-chip" style="border-color:var(--c-warn);color:var(--c-warn);margin-left:8px;white-space:nowrap;" data-i18n="combos.exp">Experimental</span>
      </div>
      <div style="font-size:11px;color:var(--text-dim);margin:-3px 0 6px;" data-i18n="combos.hint">Experimental detection: only the modifier-variable pattern (iModifierKey and friends) is recognized for now.</div>
      <div class="table-wrap">
        <table class="mod-table" id="combos-table">
          <thead>
            <tr>
              <th class="col-keys" data-i18n="combos.col_combo">Combo</th>
              <th class="col-mods" data-i18n="dup.col_mod">Mod (folder)</th>
              <th class="col-file" data-i18n="dup.col_file">File</th>
              <th class="col-vars" data-i18n="dup.col_vars">Variables</th>
            </tr>
          </thead>
          <tbody id="combos-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <!-- ====== Tab: Raton ====== -->
  <section id="tab-mouse" class="tab-panel">
    <div class="mouse-stage">
      <div class="mouse-body" id="mouse-body">
        <div class="key m-left" data-code="256"></div>
        <div class="key m-right" data-code="257"></div>
        <div class="key m-mid" data-code="258"></div>
        <div class="key m-wup" data-code="264"></div>
        <div class="key m-wdn" data-code="265"></div>
        <div class="key m-b3" data-code="259"></div>
        <div class="key m-b4" data-code="260"></div>
        <div class="m-scroll-dot"></div>
      </div>
      <div class="mouse-extra" id="mouse-extra">
        <div class="key" data-code="261"></div>
        <div class="key" data-code="262"></div>
        <div class="key" data-code="263"></div>
      </div>
    </div>
    <div class="hint-line" data-i18n="mouse.hint">Click a mouse button to see which mods use it, edit its binding or ignore the conflict.</div>
  </section>

  <!-- ====== Tab: Mando ====== -->
  <section id="tab-gamepad" class="tab-panel">
    <div class="gp-toolbar">
      <span class="gp-style-label" data-i18n="gp.style_label">Button symbols:</span>
      <div class="gp-style-switch">
        <button class="gp-style-btn active" id="gp-style-xbox">Xbox</button>
        <button class="gp-style-btn" id="gp-style-ps">PlayStation</button>
      </div>
    </div>
    <div class="gp-stage">
      <div class="gp-wrap" id="gp-wrap">
        <!-- Gatillos y bumpers sobre el mando: grande (LT/RT) arriba, pequeño (LB/RB) debajo -->
        <div class="key g-lt" data-code="280"></div>
        <div class="key g-rt" data-code="281"></div>
        <div class="key g-lb" data-code="274"></div>
        <div class="key g-rb" data-code="275"></div>
        <!-- Cuerpo: silueta SVG (Xbox o PS) + botones generados por JS -->
        <div class="gp-body xbox" id="gp-body">
          <svg class="gp-svg" viewBox="0 0 900 620" preserveAspectRatio="none" aria-hidden="true">
            <path class="gp-path gp-path-xbox" d="M 205,100 C 285,60 615,60 695,100 C 762,130 815,182 840,258 C 866,338 860,428 816,498 C 774,564 690,595 622,575 C 562,557 526,506 504,452 C 488,412 470,390 450,390 C 430,390 412,412 396,452 C 374,506 338,557 278,575 C 210,595 126,564 84,498 C 40,428 34,338 60,258 C 85,182 138,130 205,100 Z"/>
            <path class="gp-path gp-path-ps" d="M 195,100 C 295,62 605,62 705,100 C 782,132 838,205 860,298 C 880,378 870,468 818,532 C 766,594 676,614 612,588 C 556,566 522,512 500,456 C 484,414 466,392 450,392 C 434,392 416,414 400,456 C 378,512 344,566 288,588 C 224,614 134,594 82,532 C 30,468 20,378 40,298 C 62,205 118,132 195,100 Z"/>
          </svg>
          <div class="gp-keys" id="gp-keys"></div>
        </div>
      </div>
    </div>
    <div class="gp-note" data-i18n="gp.note">The design follows the selected style: Xbox (asymmetric sticks) or PlayStation (touchpad and symmetric sticks). Codes are the DX codes used by MCM/SkyUI.</div>
    <div class="hint-line" data-i18n="gp.hint">Click a gamepad button to see which mods use it, edit its binding or ignore the conflict.</div>
  </section>

  <!-- ====== Leyenda comun de dispositivos ====== -->
  <div id="device-legend-wrap">
    <div class="legend" id="kb-legend"></div>
  </div>

  <!-- ====== Tab: Conflictos ====== -->
  <section id="tab-conflicts" class="tab-panel">
    <div class="controls">
      <input type="text" class="search-input" id="conflicts-search" data-i18n-placeholder="conflicts.search_placeholder" placeholder="Search key or mod...">
      <span style="align-self:center;font-size:12px;color:var(--text-dim);" id="conflicts-count"></span>
    </div>
    <div class="table-wrap">
      <table class="mod-table" id="conflicts-table">
        <thead>
          <tr>
            <th class="col-key" data-i18n="conflicts.col_key">Key</th>
            <th class="col-count" data-i18n="conflicts.col_count">Assignments</th>
            <th class="col-mods" data-i18n="conflicts.col_mods">Mods</th>
            <th class="col-state" data-i18n="conflicts.col_state">State</th>
            <th class="col-actions" data-i18n="conflicts.col_actions">Actions</th>
          </tr>
        </thead>
        <tbody id="conflicts-tbody">
          <tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:20px;" data-i18n="conflicts.empty">No conflicts.</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- ====== Tab: Duplicados (v3.2.0): teclas en 2+ archivos ====== -->
  <section id="tab-duplicates" class="tab-panel">
    <div class="controls">
      <input type="text" class="search-input" id="dup-search" data-i18n-placeholder="dup.search_placeholder" placeholder="Search key, mod, file or variable...">
      <span style="align-self:center;font-size:12px;color:var(--text-dim);" id="dup-count"></span>
      <span style="flex:1;"></span>
    </div>
    <div class="table-wrap">
      <table class="mod-table" id="dup-table">
        <thead>
          <tr>
            <th class="col-keys" data-i18n="dup.col_key">Key</th>
            <th class="col-mods" data-i18n="dup.col_mod">Mod (folder)</th>
            <th class="col-file" data-i18n="dup.col_file">File</th>
            <th class="col-prio" data-i18n="dup.col_priority">Priority</th>
            <th class="col-vars" data-i18n="dup.col_vars">Variables</th>
            <th class="col-state" data-i18n="dup.col_state">State</th>
            <th class="col-open" data-i18n="dup.col_open">Open</th>
          </tr>
        </thead>
        <tbody id="dup-tbody">
          <tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:20px;" data-i18n="dup.empty">No key is bound in more than one file.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="hint-line" data-i18n="dup.hint">These keys are assigned in more than one config file; the copy that wins the conflict is the one from the highest-priority mod.</div>
  </section>

  <!-- ====== Tab: Ignorados (v3.2.0, peticion de Arvaetar) ====== -->
  <section id="tab-ignored" class="tab-panel">
    <div class="controls">
      <input type="text" class="search-input" id="ignored-search" data-i18n-placeholder="ig.search_placeholder" placeholder="Search mod, action or file...">
      <span style="align-self:center;font-size:12px;color:var(--text-dim);" id="ignored-count"></span>
      <span style="flex:1;"></span>
      <button class="btn btn-sm" id="btn-restore-all" data-i18n="ig.restore_all">Restore all</button>
    </div>
    <div class="table-wrap">
      <table class="mod-table" id="ignored-table">
        <thead>
          <tr>
            <th class="col-state" data-i18n="ig.col_type">Type</th>
            <th class="col-key" data-i18n="ig.col_mod">Mod</th>
            <th class="col-detail" data-i18n="ig.col_detail">Detail</th>
            <th class="col-file" data-i18n="ig.col_file">File</th>
            <th class="col-actions" data-i18n="conflicts.col_actions">Actions</th>
          </tr>
        </thead>
        <tbody id="ignored-tbody">
          <tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:20px;" data-i18n="ig.empty">Nothing ignored.</td></tr>
        </tbody>
      </table>
    </div>
    <div class="hint-line" data-i18n="ig.hint">Ignored entries and mods don't light up keys and don't count as conflicts.</div>
  </section>
</div>

<!-- ==================== Modal de tecla ==================== -->
<div id="key-modal" class="modal hidden">
  <div class="modal-backdrop" onclick="KeyModal.close();"></div>
  <div class="modal-content" style="max-width:680px;">
    <div class="modal-header">
      <h2 id="km-title">Key</h2>
      <button class="modal-close" onclick="KeyModal.close();">x</button>
    </div>
    <div class="modal-body">
      <div class="km-subtitle">
        <span id="km-status"></span>
        <span class="km-codes" id="km-codes"></span>
      </div>
      <div class="km-entries" id="km-entries"></div>
      <div class="km-footer">
        <button class="btn" onclick="KeyModal.close();" data-i18n="common.close">Close</button>
        <button class="btn btn-danger" id="km-ignore-btn"></button>
      </div>
    </div>
  </div>
</div>

<!-- ==================== Modal de edicion de tecla ==================== -->
<!-- Layout ampliado: teclado de referencia a la izquierda (clic = asignar)
     y a la derecha el formulario con el raton y el mando en miniatura. -->
<div id="edit-modal" class="modal hidden">
  <div class="modal-backdrop" onclick="EditModal.close();"></div>
  <div class="modal-content em-content">
    <div class="modal-header">
      <h2 data-i18n="edit.title">Change key binding</h2>
      <button class="modal-close" onclick="EditModal.close();">x</button>
    </div>
    <div class="modal-body em-body">
      <div class="em-left em-views">
        <div class="em-panel-title" id="em-kb-title" data-i18n="edit.ref_keyboard">Keyboard — click a key to assign it</div>
        <div class="kb-scroll em-kb-scroll">
          <div class="kb-stage em-kb-stage" id="em-kb-stage">
            <div class="kb-block kb-main" id="em-kb-main"></div>
            <div class="kb-block kb-nav" id="em-kb-nav"></div>
            <div class="kb-block kb-numpad" id="em-kb-numpad"></div>
          </div>
        </div>
        <div class="em-hint" data-i18n="edit.ref_hint">Gray = free · Green = in use · Yellow = 2 · Red = conflict. The dashed key is the current binding; click any key to assign it.</div>
      </div>
      <div class="em-right">
        <div class="em-form">
          <div class="info-box" id="em-info"></div>
          <div class="form-row">
            <label data-i18n="edit.new_key">New key</label>
            <div class="capture-box" id="em-capture" data-i18n="edit.capture_hint">Click here and press any key…</div>
          </div>
          <div class="form-row">
            <label data-i18n="edit.or_pick">…or pick it from a list</label>
            <select id="em-key-select" class="select" style="width:100%;"></select>
          </div>
          <div class="warn-box" id="em-warn"></div>
          <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px;">
            <button class="btn" onclick="EditModal.close();" data-i18n="edit.cancel">Cancel</button>
            <button class="btn btn-primary" id="em-save" data-i18n="edit.save">Save changes</button>
          </div>
        </div>
        <div class="em-devices em-views">
          <div class="em-device em-mouse">
            <div class="em-panel-title" data-i18n="edit.ref_mouse">Mouse</div>
            <div class="mouse-stage" id="em-mouse-stage">
              <div class="mouse-body" id="em-mouse-body">
                <div class="key m-left" data-code="256"></div>
                <div class="key m-right" data-code="257"></div>
                <div class="key m-mid" data-code="258"></div>
                <div class="key m-wup" data-code="264"></div>
                <div class="key m-wdn" data-code="265"></div>
                <div class="key m-b3" data-code="259"></div>
                <div class="key m-b4" data-code="260"></div>
                <div class="m-scroll-dot"></div>
              </div>
              <div class="mouse-extra" id="em-mouse-extra">
                <div class="key" data-code="261"></div>
                <div class="key" data-code="262"></div>
                <div class="key" data-code="263"></div>
              </div>
            </div>
          </div>
          <div class="em-device em-gp">
            <div class="em-panel-title" data-i18n="edit.ref_gamepad">Gamepad</div>
            <div class="gp-stage">
              <div class="gp-wrap" id="em-gp-wrap">
                <div class="key g-lt" data-code="280"></div>
                <div class="key g-rt" data-code="281"></div>
                <div class="key g-lb" data-code="274"></div>
                <div class="key g-rb" data-code="275"></div>
                <div class="gp-body xbox" id="em-gp-body">
                  <svg class="gp-svg" viewBox="0 0 900 620" preserveAspectRatio="none" aria-hidden="true">
                    <path class="gp-path gp-path-xbox" d="M 205,100 C 285,60 615,60 695,100 C 762,130 815,182 840,258 C 866,338 860,428 816,498 C 774,564 690,595 622,575 C 562,557 526,506 504,452 C 488,412 470,390 450,390 C 430,390 412,412 396,452 C 374,506 338,557 278,575 C 210,595 126,564 84,498 C 40,428 34,338 60,258 C 85,182 138,130 205,100 Z"/>
                    <path class="gp-path gp-path-ps" d="M 195,100 C 295,62 605,62 705,100 C 782,132 838,205 860,298 C 880,378 870,468 818,532 C 766,594 676,614 612,588 C 556,566 522,512 500,456 C 484,414 466,392 450,392 C 434,392 416,414 400,456 C 378,512 344,566 288,588 C 224,614 134,594 82,532 C 30,468 20,378 40,298 C 62,205 118,132 195,100 Z"/>
                  </svg>
                  <div class="gp-keys" id="em-gp-keys"></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- Toast container -->
<div class="toast" id="toast"></div>

<script>
// ==================== JAVASCRIPT ====================
// Organizado en "modulos" virtuales (objetos JS).

// ==================== utils ====================
function escapeHtml(s){
  if(s===null||s===undefined)return"";
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#039;");
}
function showToast(m,t="info",d=3000){
  const e=document.getElementById("toast");
  e.textContent=m;
  e.className="toast show "+t;
  clearTimeout(e._t);
  e._t=setTimeout(()=>{e.className="toast "+t;},d);
}
function debounce(fn,ms){
  let t=null;
  return function(...a){
    clearTimeout(t);
    t=setTimeout(()=>fn.apply(this,a),ms);
  };
}
function hexToRgb(hex){
  const h=(hex||"").replace("#","");
  if(h.length!==6)return[0,229,255];
  return[parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];
}
function rgba(hex,a){
  const[r,g,b]=hexToRgb(hex);
  return`rgba(${r},${g},${b},${a})`;
}

// Estado global de la app.
window.AppState={
  state:null,          // ultimo estado recibido del servidor
  paused:false,        // auto-refresh en pausa?
  lastLayout:"",       // ultimo layout renderizado (id del catalogo)
  keyTables:null,      // tablas de codigos DX/VK del servidor
};

// ==================== i18n ====================
const I18n={
  current:"en",
  translations:{},
  async init(){ await this.load(); },
  async load(){
    try{
      const r=await fetch("/i18n.json");
      if(!r.ok) throw 0;
      const d=await r.json();
      // El servidor responde {ok, data:{language, strings}}; aceptamos
      // tambien el formato plano {language, strings} por compatibilidad.
      const payload=d.data||d;
      this.translations=payload.strings||{};
      this.current=payload.language||"en";
      this.apply();
      document.documentElement.lang=this.current;
      document.dispatchEvent(new CustomEvent("i18n:changed",{detail:{lang:this.current}}));
    }catch(e){
      console.error("i18n load error",e);
    }
  },
  t(k){ return this.translations[k]||k; },
  apply(){
    document.querySelectorAll("[data-i18n]").forEach(e=>{
      const translated=this.t(e.getAttribute("data-i18n"));
      const hasElementChildren=Array.from(e.childNodes).some(n=>n.nodeType===1);
      if(hasElementChildren){
        let firstText=null;
        for(const n of e.childNodes){
          if(n.nodeType===3){ firstText=n; break; }
        }
        if(firstText){ firstText.nodeValue=translated; }
        else{ e.insertBefore(document.createTextNode(translated),e.firstChild); }
      }else{
        e.textContent=translated;
      }
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(e=>{
      e.placeholder=this.t(e.getAttribute("data-i18n-placeholder"));
    });
    document.querySelectorAll("[data-i18n-title]").forEach(e=>{
      e.title=this.t(e.getAttribute("data-i18n-title"));
    });
    document.querySelectorAll("[data-i18n-label]").forEach(e=>{
      e.label=this.t(e.getAttribute("data-i18n-label"));
    });
    document.title=this.t("app.title")||document.title;
  }
};
window.I18n=I18n;

// ==================== api ====================
// Todas las llamadas POST incluyen el header custom X-ModKeyManager-Client
// (defensa anti-CSRF: un sitio de terceros no puede enviarlo sin un
// preflight CORS que el servidor nunca aprueba).
const Api={
  async _post(path,data){
    const r=await fetch(path,{
      method:"POST",
      headers:{"Content-Type":"application/json","X-ModKeyManager-Client":"1"},
      body:JSON.stringify(data||{})
    });
    const d=await r.json();
    if(!d.ok) throw new Error(d.error||("HTTP "+r.status));
    return d.data;
  },
  async getState(){
    const r=await fetch("/api/state");
    const d=await r.json();
    if(!d.ok) throw new Error(d.error);
    return d.data;
  },
  async getKeyTables(){
    const r=await fetch("/api/key_tables");
    const d=await r.json();
    if(!d.ok) throw new Error(d.error);
    return d.data;
  },
  startScan(){ return this._post("/api/scan"); },
  setIgnore(code,ignored){ return this._post("/api/ignore",{code:code,ignored:ignored}); },
  unignoreAll(){ return this._post("/api/unignore_all"); },
  ignoreEntry(fp,ignored){ return this._post("/api/ignore_entry",{fp:fp,ignored:ignored}); },
  ignoreMod(mod,ignored){ return this._post("/api/ignore_mod",{mod:mod,ignored:ignored}); },
  clearIgnoredList(){ return this._post("/api/clear_ignored_list"); },
  openFile(id){ return this._post("/api/open_file",{id:id}); },
  openLocation(id){ return this._post("/api/open_location",{id:id}); },
  dupOpenLocation(path){ return this._post("/api/dup_open_location",{path:path}); },
  getBinding(id){ return this._post("/api/binding",{id:id}); },
  editBinding(id,newCode){ return this._post("/api/edit_binding",{id:id,new_code:newCode}); },
  setConfig(cfg){ return this._post("/api/set_config",cfg); },
  resetColors(){ return this._post("/api/reset_colors"); },
  async availableLanguages(){
    const r=await fetch("/api/available_languages");
    const d=await r.json();
    if(!d.ok) throw new Error(d.error);
    return d.data;
  },
  async setLanguage(lang){
    return this._post("/api/set_language",{lang:lang});
  },
};
window.Api=Api;

// ==================== Tablas de teclas ====================
// Se rellenan desde /api/key_tables (fuente unica de verdad: el servidor).
const KeyTables={
  dx:{},       // codigo DX -> nombre
  vk:{},       // codigo VK -> nombre
  vkToDx:{},
  categories:{ // codigo -> id de categoria (para agrupar el dropdown)
    letters:new Set(), digits:new Set(), fn:new Set(), numpad:new Set(),
    nav:new Set(), mods:new Set(), symbols:new Set(), mouse:new Set(), gamepad:new Set(),
  },
  loaded:false,
  async load(){
    try{
      const d=await Api.getKeyTables();
      this.dx=d.dx||{};
      this.vk=d.vk||{};
      this.vkToDx=d.vk_to_dx||{};
      this._buildCategories();
      this.loaded=true;
    }catch(e){ console.error("key tables error",e); }
  },
  _buildCategories(){
    const c=this.categories;
    for(const codeStr of Object.keys(this.dx)){
      const c2=parseInt(codeStr,10);
      if(c2>=266){ c.gamepad.add(c2); }
      else if(c2>=256){ c.mouse.add(c2); }
      else if((c2>=16&&c2<=25)||(c2>=30&&c2<=38)||(c2>=44&&c2<=50)){ c.letters.add(c2); }
      else if(c2>=2&&c2<=11){ c.digits.add(c2); }
      else if((c2>=59&&c2<=68)||c2===87||c2===88){ c.fn.add(c2); }
      else if([55,69,71,72,73,74,75,76,77,78,79,80,81,82,83,156,181].includes(c2)){ c.numpad.add(c2); }
      else if([183,197,199,200,201,203,205,207,208,209,210,211,70].includes(c2)){ c.nav.add(c2); }
      else if([29,42,54,56,57,58,157,184,219,220,221,15].includes(c2)){ c.mods.add(c2); }
      else { c.symbols.add(c2); }
    }
  },
  name(code){
    // Nombre localizado si existe (key.<codigo> en el JSON de i18n);
    // si no, el nombre canonico DX del servidor.
    const localized=I18n.translations["key."+code];
    return localized||this.dx[String(code)]||("DX "+code);
  },
  vkName(code){
    return this.vk[String(code)]||null;
  }
};
window.KeyTables=KeyTables;

// ==================== Busqueda de teclas por dispositivo ====================
// Busca un codigo en los cuatro buckets del estado (teclado, raton, mando y
// "otros" = VK sin mapear). Corrige el bug por el que los bindings de
// raton/mando no aparecian al hacer clic en su boton.
function lookupKeyInfo(state,code){
  if(!state) return null;
  const cs=String(code);
  const kb=(state.keyboard&&state.keyboard.keys)||{};
  const ms=(state.mouse&&state.mouse.keys)||{};
  const gp=(state.gamepad&&state.gamepad.keys)||{};
  const ot=(state.keyboard&&state.keyboard.others)||{};
  return kb[cs]||ms[cs]||gp[cs]||ot[cs]||null;
}
window.lookupKeyInfo=lookupKeyInfo;

// Todos los buckets fusionados (para la tabla de conflictos).
function allKeyBuckets(state){
  if(!state) return {};
  const kb=(state.keyboard&&state.keyboard.keys)||{};
  const ms=(state.mouse&&state.mouse.keys)||{};
  const gp=(state.gamepad&&state.gamepad.keys)||{};
  const ot=(state.keyboard&&state.keyboard.others)||{};
  return Object.assign({},kb,ms,gp,ot);
}
window.allKeyBuckets=allKeyBuckets;

// ==================== Catalogo universal de layouts ====================
// Sistema en dos capas:
//   1) KB_SHAPES: formas fisicas (geometria) con leyendas base US/ISO:
//      ansi (104 teclas), iso (105), abnt (ABNT2 brasileno, tecla /? extra
//      junto al Shift derecho) y jis (japones 106/109: ¥ junto al
//      Retroceso, 無変換/変換/かな junto a la barra, sin tecla 86).
//   2) KB_LAYOUT_CATALOG: cada idioma define su forma + que leyendas cambian
//      respecto de la base. Los codigos DX son POSICIONES FISICAS: la Ñ es
//      el DX 39 en cualquier teclado (en un ANSI esa posicion se dibuja ";").
// La composicion final (KB_LAYOUTS) se calcula al cargar, y el usuario puede
// forzar cualquiera desde Ajustes -> Distribucion fisica del teclado.
// Cada tecla: [codigoDX, etiqueta, ancho(4=1u), alto(4=1u)]
const KB_SHAPES={
  ansi:[
    // --- Fila F ---
    [[1,"Esc",4],[null,null,4],[59,"F1",4],[60,"F2",4],[61,"F3",4],[62,"F4",4],[null,null,2],
     [63,"F5",4],[64,"F6",4],[65,"F7",4],[66,"F8",4],[null,null,2],
     [67,"F9",4],[68,"F10",4],[87,"F11",4],[88,"F12",4]],
    // --- Fila 1 ---
    [[41,"`",4],[2,"1",4],[3,"2",4],[4,"3",4],[5,"4",4],[6,"5",4],[7,"6",4],[8,"7",4],[9,"8",4],[10,"9",4],[11,"0",4],[12,"-",4],[13,"=",4],[14,"Bksp",8]],
    // --- Fila 2 ---
    [[15,"Tab",6],[16,"Q",4],[17,"W",4],[18,"E",4],[19,"R",4],[20,"T",4],[21,"Y",4],[22,"U",4],[23,"I",4],[24,"O",4],[25,"P",4],[26,"[",4],[27,"]",4],[43,"\\",6]],
    // --- Fila 3 ---
    [[58,"Caps",7],[30,"A",4],[31,"S",4],[32,"D",4],[33,"F",4],[34,"G",4],[35,"H",4],[36,"J",4],[37,"K",4],[38,"L",4],[39,";",4],[40,"'",4],[28,"Enter",9]],
    // --- Fila 4 ---
    [[42,"Shift",9],[44,"Z",4],[45,"X",4],[46,"C",4],[47,"V",4],[48,"B",4],[49,"N",4],[50,"M",4],[51,",",4],[52,".",4],[53,"/",4],[54,"Shift",11]],
    // --- Fila 5 ---
    [[29,"Ctrl",5],[219,"Win",5],[56,"Alt",5],[57,"Space",25],[184,"Alt",5],[220,"Win",5],[221,"Menu",5],[157,"Ctrl",5]],
  ],
  // ISO 105: Enter vertical (1.5u de ancho, 2 filas de alto). Al ocupar las
  // celdas de las filas 2-3 el propio Enter bloquea el hueco bajo el, y la
  // siguiente tecla (Shift izq.) arranca correctamente en la fila 4.
  iso:[
    [[1,"Esc",4],[null,null,4],[59,"F1",4],[60,"F2",4],[61,"F3",4],[62,"F4",4],[null,null,2],
     [63,"F5",4],[64,"F6",4],[65,"F7",4],[66,"F8",4],[null,null,2],
     [67,"F9",4],[68,"F10",4],[87,"F11",4],[88,"F12",4]],
    [[41,"`",4],[2,"1",4],[3,"2",4],[4,"3",4],[5,"4",4],[6,"5",4],[7,"6",4],[8,"7",4],[9,"8",4],[10,"9",4],[11,"0",4],[12,"-",4],[13,"=",4],[14,"Bksp",8]],
    [[15,"Tab",6],[16,"Q",4],[17,"W",4],[18,"E",4],[19,"R",4],[20,"T",4],[21,"Y",4],[22,"U",4],[23,"I",4],[24,"O",4],[25,"P",4],[26,"[",4],[27,"]",4],[28,"Enter",6,8]],
    // Caps 1.25u + tecla extra (43). Sin espaciador final (lo cubre el Enter).
    [[58,"Caps",5],[30,"A",4],[31,"S",4],[32,"D",4],[33,"F",4],[34,"G",4],[35,"H",4],[36,"J",4],[37,"K",4],[38,"L",4],[39,";",4],[40,"'",4],[43,"#",4]],
    // Shift izq 1.25u + tecla ISO (86) <>  + Shift der 2.5u
    [[42,"Shift",5],[86,"<>",5],[44,"Z",4],[45,"X",4],[46,"C",4],[47,"V",4],[48,"B",4],[49,"N",4],[50,"M",4],[51,",",4],[52,".",4],[53,"/",4],[54,"Shift",10]],
    [[29,"Ctrl",5],[219,"Win",5],[56,"Alt",5],[57,"Space",25],[184,"AltGr",5],[220,"Win",5],[221,"Menu",5],[157,"Ctrl",5]],
  ],
  // ABNT2 (Brasil): base ISO con la tecla 86 (\\|) junto al Shift izq y una
  // tecla EXTRA 115 (/?) junto al Shift derecho, que por eso es mas corto.
  abnt:[
    [[1,"Esc",4],[null,null,4],[59,"F1",4],[60,"F2",4],[61,"F3",4],[62,"F4",4],[null,null,2],
     [63,"F5",4],[64,"F6",4],[65,"F7",4],[66,"F8",4],[null,null,2],
     [67,"F9",4],[68,"F10",4],[87,"F11",4],[88,"F12",4]],
    [[41,"'",4],[2,"1",4],[3,"2",4],[4,"3",4],[5,"4",4],[6,"5",4],[7,"6",4],[8,"7",4],[9,"8",4],[10,"9",4],[11,"0",4],[12,"-",4],[13,"=",4],[14,"Bksp",8]],
    [[15,"Tab",6],[16,"Q",4],[17,"W",4],[18,"E",4],[19,"R",4],[20,"T",4],[21,"Y",4],[22,"U",4],[23,"I",4],[24,"O",4],[25,"P",4],[26,"[",4],[27,"]",4],[28,"Enter",6,8]],
    [[58,"Caps",5],[30,"A",4],[31,"S",4],[32,"D",4],[33,"F",4],[34,"G",4],[35,"H",4],[36,"J",4],[37,"K",4],[38,"L",4],[39,";",4],[40,"'",4],[43,"#",4]],
    [[42,"Shift",5],[86,"<>",5],[44,"Z",4],[45,"X",4],[46,"C",4],[47,"V",4],[48,"B",4],[49,"N",4],[50,"M",4],[51,",",4],[52,".",4],[53,";",4],[115,"/",4],[54,"Shift",6]],
    [[29,"Ctrl",5],[219,"Win",5],[56,"Alt",5],[57,"Space",25],[184,"AltGr",5],[220,"Win",5],[221,"Menu",5],[157,"Ctrl",5]],
  ],
  // JIS 106/109 (Japon): ¥ (125) a la izquierda del Retroceso, Retroceso 1u,
  // Enter vertical ISO, barra mas corta con 無変換(123)/変換(121)/かな(112),
  // y SIN tecla 86 (Shift izquierdo ancho como en ANSI).
  jis:[
    [[1,"Esc",4],[null,null,4],[59,"F1",4],[60,"F2",4],[61,"F3",4],[62,"F4",4],[null,null,2],
     [63,"F5",4],[64,"F6",4],[65,"F7",4],[66,"F8",4],[null,null,2],
     [67,"F9",4],[68,"F10",4],[87,"F11",4],[88,"F12",4]],
    [[41,"`",4],[2,"1",4],[3,"2",4],[4,"3",4],[5,"4",4],[6,"5",4],[7,"6",4],[8,"7",4],[9,"8",4],[10,"9",4],[11,"0",4],[12,"-",4],[13,"=",4],[125,"¥",4],[14,"Bksp",4]],
    [[15,"Tab",6],[16,"Q",4],[17,"W",4],[18,"E",4],[19,"R",4],[20,"T",4],[21,"Y",4],[22,"U",4],[23,"I",4],[24,"O",4],[25,"P",4],[26,"[",4],[27,"]",4],[28,"Enter",6,8]],
    [[58,"Caps",5],[30,"A",4],[31,"S",4],[32,"D",4],[33,"F",4],[34,"G",4],[35,"H",4],[36,"J",4],[37,"K",4],[38,"L",4],[39,";",4],[40,"'",4],[43,"#",4]],
    [[42,"Shift",9],[44,"Z",4],[45,"X",4],[46,"C",4],[47,"V",4],[48,"B",4],[49,"N",4],[50,"M",4],[51,",",4],[52,".",4],[53,"/",4],[54,"Shift",11]],
    [[29,"Ctrl",5],[219,"Win",5],[56,"Alt",5],[123,"無変換",4],[57,"Space",23],[121,"変換",4],[112,"かな",4],[221,"Menu",5],[157,"Ctrl",5]],
  ],
};

// Catalogo de distribuciones. "labels" sobreescribe la leyenda de la
// posicion DX indicada. name = nombre que se muestra (lenguaje neutro).
const KB_LAYOUT_CATALOG={
  us:   {shape:"ansi",name:"US (ANSI 104)",labels:{}},
  iso:  {shape:"iso",name:"ISO 105 (international)",labels:{}},
  uk:   {shape:"iso",name:"United Kingdom",labels:{41:"¬",40:"'@",43:"#~",86:"\\|",51:",<",52:".>",53:"/?"}},
  de:   {shape:"iso",name:"Deutsch (QWERTZ)",labels:{41:"^°",12:"ß?",13:"´`",26:"ü",27:"+*",39:"ö",40:"ä",43:"#",86:"<>",21:"z",44:"y",51:",;",52:".:",53:"-_"}},
  ch:   {shape:"iso",name:"Schweiz (QWERTZ)",labels:{41:"§°",12:"'?",13:"`^",26:"ü",27:"è",39:"ö",40:"ä",43:"$",86:"<>",21:"z",44:"y",51:",;",52:".:",53:"-_"}},
  fr:   {shape:"iso",name:"Français (AZERTY)",labels:{41:"²",2:"&",3:"é",4:"\"",5:"'",6:"(",7:"-",8:"è",9:"_",10:"ç",11:"à",12:")°",13:"=+",16:"a",17:"z",26:"^¨",27:"$£",30:"q",39:"m",40:"ù",43:"*µ",86:"<>",44:"w",45:"x",50:",",51:";",52:":",53:"!"}},
  it:   {shape:"iso",name:"Italiano",labels:{41:"\\|",12:"'?",13:"ì^",26:"èé",27:"+*",39:"òç",40:"à°",43:"ù§",86:"<>",51:",;",52:".:",53:"-_"}},
  es:   {shape:"iso",name:"Español (España)",labels:{41:"ºª",12:"'?",13:"¡¿",26:"`^",27:"+*",39:"Ñ",40:"´¨",43:"çÇ",86:"<>",51:",;",52:".:",53:"-_"}},
  latam:{shape:"iso",name:"Español (Latinoamérica)",labels:{41:"°|",12:"'?",13:"¡¿",26:"´¨",27:"+*",39:"Ñ",40:"[{",43:"]}",86:"<>",51:",;",52:".:",53:"-_"}},
  pt:   {shape:"iso",name:"Português (Portugal)",labels:{41:"\\*",12:"'?",13:"«»",26:"+*",27:"´`",39:"ç",40:"ºª",43:"~^",86:"<>",51:",;",52:".:",53:"-_"}},
  br:   {shape:"abnt",name:"Português (Brasil) — ABNT2",labels:{41:"'\"",26:"´`",27:"[{",39:"ç",40:"~^",51:",<",52:".>",53:";:",86:"\\|",115:"/?"},numpad:"br"},
  nl:   {shape:"iso",name:"Nederlands",labels:{}},
  pl:   {shape:"iso",name:"Polski (programisty)",labels:{}},
  sv:   {shape:"iso",name:"Svenska / Suomi",labels:{41:"§½",12:"+?",13:"´`",26:"å",27:"¨^",39:"ö",40:"ä",43:"'*",51:",;",52:".:",53:"-_"}},
  da:   {shape:"iso",name:"Dansk",labels:{41:"½§",12:"+?",13:"´`",26:"å",27:"¨^",39:"æ",40:"ø",43:"'*",51:",;",52:".:",53:"-_"}},
  no:   {shape:"iso",name:"Norsk",labels:{41:"§½",12:"+?",13:"´`",26:"å",27:"¨^",39:"ø",40:"æ",43:"'*",51:",;",52:".:",53:"-_"}},
  ru:   {shape:"iso",name:"Русская (ЙЦУКЕН)",labels:{41:"ё",12:"-_",13:"=+",16:"й",17:"ц",18:"у",19:"к",20:"е",21:"н",22:"г",23:"ш",24:"щ",25:"з",26:"х",27:"ъ",30:"ф",31:"ы",32:"в",33:"а",34:"п",35:"р",36:"о",37:"л",38:"д",39:"ж",40:"э",43:"\\/",44:"я",45:"ч",46:"с",47:"м",48:"и",49:"т",50:"ь",51:"б",52:"ю",53:".",86:"/|"}},
  ua:   {shape:"iso",name:"Українська",labels:{41:"'",12:"-_",13:"=+",16:"й",17:"ц",18:"у",19:"к",20:"е",21:"н",22:"г",23:"ш",24:"щ",25:"з",26:"х",27:"ї",30:"ф",31:"і",32:"в",33:"а",34:"п",35:"р",36:"о",37:"л",38:"д",39:"ж",40:"є",43:"ґ",44:"я",45:"ч",46:"с",47:"м",48:"и",49:"т",50:"ь",51:"б",52:"ю",53:".",86:"/|"}},
  jp:   {shape:"jis",name:"日本語 (JIS)",labels:{41:"半/全",12:"-_",13:"^~",125:"¥|",26:"@`",27:"[{",39:";+",40:":*",43:"]}",51:",",52:".",53:"/?"}},
  kr:   {shape:"ansi",name:"한국어 (Hangul)",labels:{184:"한/영",157:"한자"}},
};

// Composicion: KB_LAYOUTS[id] = filas de la forma con las leyendas aplicadas.
const KB_LAYOUTS={};
for(const _id in KB_LAYOUT_CATALOG){
  const _def=KB_LAYOUT_CATALOG[_id];
  KB_LAYOUTS[_id]=KB_SHAPES[_def.shape].map(row=>row.map(k=>{
    if(k[0]===null) return k;
    const lbl=(_def.labels&&Object.prototype.hasOwnProperty.call(_def.labels,k[0]))?_def.labels[k[0]]:k[1];
    return [k[0],lbl,k[2],k[3]];
  }));
}
// (El numpad por layout se resuelve en KeyboardWidget.build; el ABNT2 usa
// la coma brasilena 126 como tecla decimal.)
const KB_NAV=[
  [[183,"PrtSc",4],[70,"ScrLk",4],[197,"Pause",4]],
  [[210,"Ins",4],[199,"Home",4],[201,"PgUp",4]],
  [[211,"Del",4],[207,"End",4],[209,"PgDn",4]],
  [[null,null,4],[null,null,4],[null,null,4]],
  [[null,null,4],[200,"↑",4],[null,null,4]],
  [[203,"←",4],[208,"↓",4],[205,"→",4]],
];
const KB_NUMPAD=[
  [[null,null,4],[null,null,4],[null,null,4],[null,null,4]],
  [[69,"NumLk",4],[181,"/",4],[55,"*",4],[74,"-",4]],
  [[71,"7",4],[72,"8",4],[73,"9",4],[78,"+",4,8]],
  [[75,"4",4],[76,"5",4],[77,"6",4]],
  [[79,"1",4],[80,"2",4],[81,"3",4],[156,"Enter",4,8]],
  [[82,"0",8,4],[83,".",4]],
];
// Numpad del ABNT2 (Brasil): la tecla decimal es la coma brasilena (126)
// en vez del punto estandar (83).
const KB_NUMPADS={
  default:KB_NUMPAD,
  br:[
    [[null,null,4],[null,null,4],[null,null,4],[null,null,4]],
    [[69,"NumLk",4],[181,"/",4],[55,"*",4],[74,"-",4]],
    [[71,"7",4],[72,"8",4],[73,"9",4],[78,"+",4,8]],
    [[75,"4",4],[76,"5",4],[77,"6",4]],
    [[79,"1",4],[80,"2",4],[81,"3",4],[156,"Enter",4,8]],
    [[82,"0",8,4],[126,",",4]],
  ],
};

// Mapa KeyboardEvent.code (estandar del navegador) -> codigo DX.
// Se usa para capturar la pulsacion en el editor de teclas.
const EVENT_CODE_TO_DX={
  "Escape":1,"Backspace":14,"Tab":15,"Enter":28,"Space":57,
  "Digit1":2,"Digit2":3,"Digit3":4,"Digit4":5,"Digit5":6,"Digit6":7,"Digit7":8,"Digit8":9,"Digit9":10,"Digit0":11,
  "Minus":12,"Equal":13,"BracketLeft":26,"BracketRight":27,"Backslash":43,"IntlBackslash":86,
  "CapsLock":58,"Semicolon":39,"Quote":40,"Backquote":41,"Comma":51,"Period":52,"Slash":53,
  "KeyQ":16,"KeyW":17,"KeyE":18,"KeyR":19,"KeyT":20,"KeyY":21,"KeyU":22,"KeyI":23,"KeyO":24,"KeyP":25,
  "KeyA":30,"KeyS":31,"KeyD":32,"KeyF":33,"KeyG":34,"KeyH":35,"KeyJ":36,"KeyK":37,"KeyL":38,
  "KeyZ":44,"KeyX":45,"KeyC":46,"KeyV":47,"KeyB":48,"KeyN":49,"KeyM":50,
  "ShiftLeft":42,"ShiftRight":54,"ControlLeft":29,"ControlRight":157,
  "AltLeft":56,"AltRight":184,"MetaLeft":219,"MetaRight":220,"ContextMenu":221,
  "F1":59,"F2":60,"F3":61,"F4":62,"F5":63,"F6":64,"F7":65,"F8":66,"F9":67,"F10":68,"F11":87,"F12":88,
  "PrintScreen":183,"ScrollLock":70,"Pause":197,"IntlYen":125,"IntlRo":13,
  "PageUp":201,"PageDown":209,"End":207,"Home":199,
  "ArrowLeft":203,"ArrowUp":200,"ArrowRight":205,"ArrowDown":208,"Insert":210,"Delete":211,
  "NumLock":69,"NumpadDivide":181,"NumpadMultiply":55,"NumpadSubtract":74,"NumpadAdd":78,
  "NumpadEnter":156,"NumpadDecimal":83,
  "Numpad0":82,"Numpad1":79,"Numpad2":80,"Numpad3":81,
  "Numpad4":75,"Numpad5":76,"Numpad6":77,"Numpad7":71,"Numpad8":72,"Numpad9":73,
};

// ==================== Estado / filtros compartidos ====================
// Un mismo motor de estado para las tres vistas (teclado, raton, mando):
// colorear segun numero de asignaciones, badge, tooltip y filtros.
function activeFilters(){
  const q=(document.getElementById("dev-search").value||"").toLowerCase().trim();
  const modFilter=document.getElementById("dev-filter-mod").value;
  const stateFilter=document.getElementById("dev-filter-state").value;
  return {q:q,modFilter:modFilter,stateFilter:stateFilter};
}

function applyStatesToSelector(selector, opts){
  const st=AppState.state;
  if(!st) return;
  // opts.noFilters: true para las vistas mini del modal de edicion (ahi no
  // aplican los filtros de busqueda/mod/estado de la barra superior).
  const noFilters=!!(opts&&opts.noFilters);
  const threshold=(st.config&&st.config.red_threshold)||3;
  const ignoredSet=new Set((st.config&&st.config.ignored_keys)||[]);
  const f=noFilters?{q:"",modFilter:"",stateFilter:""}:activeFilters();
  document.querySelectorAll(selector).forEach(el=>{
    if(el.classList.contains("spacer")) return;
    if(!el.dataset.code) return;
    const code=parseInt(el.dataset.code,10);
    const info=lookupKeyInfo(st,code);
    const count=info?info.count:0;
    const ignored=ignoredSet.has(code);
    const state=KeyboardWidget.stateOf(count,ignored,threshold);
    // Preservar las clases de posicion (m-left, g-stick...): solo tocar st-*.
    el.classList.remove("st-used","st-warn","st-conflict","st-ignored");
    if(state!=="idle") el.classList.add("st-"+state);
    // Badge con el numero de asignaciones (solo si hay 2+).
    let badge=el.querySelector(".kb-badge");
    if(count>=2){
      if(!badge){ badge=document.createElement("span"); badge.className="kb-badge"; el.appendChild(badge); }
      badge.textContent=String(count);
    }else if(badge){ badge.remove(); }
    // Tooltip.
    el.title=KeyTables.name(code)+" — "+count+" "+I18n.t(count===1?"kb.tt_binding":"kb.tt_bindings");
    // Filtros.
    let visible=true;
    if(f.stateFilter){ visible=(state===f.stateFilter); }
    if(visible&&f.modFilter){
      visible=!!(info&&info.entries&&info.entries.some(e=>e.mod===f.modFilter));
    }
    if(visible&&f.q){
      const hay=(KeyTables.name(code)+" "+el.textContent+" "+code+" "+
        (info&&info.entries?info.entries.map(e=>(e.mod||"")+" "+(e.action||"")+" "+(e.file||"")).join(" "):"")).toLowerCase();
      visible=hay.includes(f.q);
    }
    el.classList.toggle("dim",!visible);
  });
}
window.applyStatesToSelector=applyStatesToSelector;

// Chips para bindings "otros": codigos VK sin equivalente DX y, ademas,
// cualquier tecla con asignaciones que NO este dibujada en el layout actual
// (p. ej. la tecla ISO <> en un teclado ANSI, o las teclas japonesas/ABNT
// en layouts que no las tienen). Asi ninguna asignacion queda invisible.
function renderOthersChips(){
  const st=AppState.state;
  if(!st) return;
  const threshold=(st.config&&st.config.red_threshold)||3;
  const ignoredSet=new Set((st.config&&st.config.ignored_keys)||[]);
  const others=Object.assign({},(st.keyboard&&st.keyboard.others)||{});
  // Codigos dibujados en el layout actual (bloque principal + nav + numpad).
  const drawn=new Set();
  document.querySelectorAll("#kb-stage .key[data-code]").forEach(el=>{
    drawn.add(parseInt(el.dataset.code,10));
  });
  const kbKeys=(st.keyboard&&st.keyboard.keys)||{};
  for(const cs in kbKeys){
    if(!drawn.has(parseInt(cs,10)) && !(cs in others)) others[cs]=kbKeys[cs];
  }
  const wrap=document.getElementById("others-wrap");
  const row=document.getElementById("others-row");
  const codes=Object.keys(others);
  if(codes.length){
    wrap.style.display="";
    codes.sort((a,b)=>others[b].count-others[a].count);
    row.innerHTML=codes.map(cs=>{
      const o=others[cs];
      const state=KeyboardWidget.stateOf(o.count,ignoredSet.has(parseInt(cs,10)),threshold);
      return`<button class="other-chip ${state!=="idle"?"st-"+state:""}" data-code="${cs}">
        ${escapeHtml(KeyTables.name(parseInt(cs,10)))}
        <span class="cnt">${o.count}</span></button>`;
    }).join("");
    row.querySelectorAll(".other-chip").forEach(ch=>{
      ch.addEventListener("click",()=>KeyModal.open(parseInt(ch.dataset.code,10)));
    });
  }else{
    wrap.style.display="none";
    row.innerHTML="";
  }
}
window.renderOthersChips=renderOthersChips;

// ==================== Combinaciones detectadas (v3.3.0, experimental) ====================
// Vista bajo el teclado: los pares modificador+tecla que los detectores del
// backend han reconocido (hoy solo el patron de variable iModifierKey;
// mas patrones en futuras versiones). Es informativa: NO cambia el estado
// de las teclas ni los conflictos, y cada tecla sigue contandose por
// separado (la logica de conflictos entre combos llegara en una version
// futura).
function renderCombos(){
  const st=AppState.state;
  const wrap=document.getElementById("combos-wrap");
  const tb=document.getElementById("combos-tbody");
  if(!st||!wrap||!tb) return;
  const combos=st.combos||[];
  if(!combos.length){
    wrap.style.display="none";
    tb.innerHTML="";
    return;
  }
  wrap.style.display="";
  document.getElementById("combos-count").textContent=
    I18n.t("combos.count").replace("{n}",combos.length);
  tb.innerHTML=combos.map(c=>{
    // Nombre del modificador: los VK clasicos (16/17/18: Shift/Ctrl/Alt,
    // como los guarda p. ej. Mark and Summon NPC Friends) se nombran con
    // la tabla VK (quitando el prefijo "VK " de la tabla, que ahi distingue
    // codigos VK de DX); cualquier otra tecla (modificador compartido
    // arbitrario, estilo Modifier Key Framework) con la tabla DX normal.
    const vkN=KeyTables.vkName(c.modifier_code);
    const mn=vkN?String(vkN).replace(/^VK\s+/,""):KeyTables.name(c.modifier_code);
    const bn=KeyTables.name(c.base_code);
    // El chip del combo abre el detalle de la tecla base: ahi salen las
    // asignaciones del archivo, incluida la propia variable del modificador.
    const chipTt=escapeHtml(I18n.t("combos.open_tt"));
    const comboChip=`<span class="dup-key click" title="${chipTt}" onclick="KeyModal.open(${c.base_code})">${escapeHtml(mn)} + ${escapeHtml(bn)}</span>`;
    const vars=`<span style="color:var(--c-used);">${escapeHtml(c.modifier_var)}</span> + ${escapeHtml(c.base_var)}`+
      (c.hardcoded?` <span class="lock-note" title="${escapeHtml(I18n.t("km.hardcoded"))}">🔒</span>`:"");
    return`<tr>
      <td class="col-keys">${comboChip}</td>
      <td class="col-mods"><span class="mini-mod" title="${escapeHtml(c.mod||"")}">${escapeHtml(c.mod||"?")}</span></td>
      <td class="col-file"><span class="dup-file" title="${escapeHtml(c.mod||"")} — ${escapeHtml(c.file||"")}">${escapeHtml(c.file||"?")}</span></td>
      <td class="col-vars">${vars}</td>
    </tr>`;
  }).join("");
}
window.renderCombos=renderCombos;

// ==================== Widget del teclado ====================
const KeyboardWidget={
  built:false,
  builtLayout:"",

  // Construye el DOM del teclado para el layout dado (id del catalogo:
  // us, latam, de, jp...). El numpad puede cambiar por layout (ABNT2).
  build(layout){
    // Vista principal: clic -> modal de tecla.
    this.buildInto("#kb-stage", layout, (code)=>KeyModal.open(code));
  },

  // Version parametrizable: pinta el teclado dentro del selector dado y
  // conecta el clic al callback (la vista principal abre el modal de tecla;
  // la miniatura del modal de edicion asigna la tecla directamente).
  buildInto(rootSel, layout, onClick){
    const root=document.querySelector(rootSel);
    if(!root) return;
    const main=root.querySelector(".kb-main");
    const nav=root.querySelector(".kb-nav");
    const numpad=root.querySelector(".kb-numpad");
    if(!main||!nav||!numpad) return;
    const rows=KB_LAYOUTS[layout]||KB_LAYOUTS.us;
    const def=KB_LAYOUT_CATALOG[layout]||{};
    main.innerHTML=this._renderBlock(rows);
    nav.innerHTML=this._renderBlock(KB_NAV);
    numpad.innerHTML=this._renderBlock(KB_NUMPADS[def.numpad]||KB_NUMPADS.default);
    // Click en cualquier tecla -> callback del llamador.
    root.querySelectorAll(".key[data-code]").forEach(el=>{
      el.addEventListener("click",()=>{
        const c=parseInt(el.dataset.code,10);
        if(!isNaN(c)) onClick(c);
      });
    });
    if(rootSel==="#kb-stage"){
      this.built=true;
      this.builtLayout=layout;
      AppState.lastLayout=layout;
    }
  },

  _renderBlock(rows){
    let html="";
    for(const row of rows){
      for(const k of row){
        const[c,label,w,h]=k;
        if(c===null){
          html+=`<div class="key spacer" style="grid-column:span ${w};"></div>`;
          continue;
        }
        const hh=h||4;
        const rowSpan=hh>4?`grid-row:span ${hh/4};`:"";
        // Etiquetas largas: reducir fuente para que no roce el borde.
        const small=(label.length>=5)?`font-size:calc(var(--u) * 0.22);`:"";
        html+=`<div class="key" data-code="${c}" style="grid-column:span ${w};${rowSpan}${small}" title="${escapeHtml(label)}">${escapeHtml(label)}</div>`;
      }
    }
    return html;
  },

  // Estado de una tecla segun conteo/ignorado/umbral.
  stateOf(count,ignored,threshold){
    if(ignored&&count>0) return"ignored";
    if(count<=0) return"idle";
    if(count===1) return"used";
    if(count>=threshold) return"conflict";
    return"warn";
  },

  // Aplica clases/colores/badges a todas las teclas segun el estado.
  applyStates(){
    if(!this.built) return;
    applyStatesToSelector("#kb-stage .key");
    renderOthersChips();
  },

  // Aplica los colores de la config a las variables CSS.
  applyColors(colors,glow){
    if(!colors) return;
    const r=document.documentElement.style;
    const g=(c,a)=>glow?`0 0 ${a>=0.3?12:6}px ${rgba(c,Math.min(a,0.5))}`:"none";
    r.setProperty("--neon",colors.neon);
    r.setProperty("--kb-bg",colors.key_bg);
    r.setProperty("--kb-txt",colors.key_text);
    r.setProperty("--kb-border-c",colors.neon);
    r.setProperty("--kb-glow-idle",g(colors.neon,0.25));
    r.setProperty("--c-used",colors.used);
    r.setProperty("--c-used-bg",rgba(colors.used,0.14));
    r.setProperty("--c-used-glow",g(colors.used,0.38));
    r.setProperty("--c-warn",colors.warn);
    r.setProperty("--c-warn-bg",rgba(colors.warn,0.14));
    r.setProperty("--c-warn-glow",g(colors.warn,0.38));
    r.setProperty("--c-conflict",colors.conflict);
    r.setProperty("--c-conflict-bg",rgba(colors.conflict,0.14));
    r.setProperty("--c-conflict-glow",g(colors.conflict,0.45));
    r.setProperty("--c-ignored",colors.ignored);
    r.setProperty("--c-ignored-bg",rgba(colors.ignored,0.16));
    r.setProperty("--c-ignored-glow",g(colors.ignored,0.40));
    // Tamano de tecla adaptativo.
    const u=Math.max(26,Math.min(44,Math.floor(window.innerWidth*0.026)));
    r.setProperty("--u",u+"px");
    r.setProperty("--kb-gap",Math.max(3,Math.round(u*0.12))+"px");
  },
};
window.KeyboardWidget=KeyboardWidget;

// ==================== Widget del raton ====================
// Etiquetas cortas localizadas; el nombre completo va en el tooltip.
const MOUSE_LABELS={
  256:"mouse.lmb",257:"mouse.rmb",258:"mouse.mmb",
  264:"mouse.wheel_up",265:"mouse.wheel_down",
  261:"mouse.btn5",262:"mouse.btn6",263:"mouse.btn7",
};
const MouseWidget={
  built:false,
  build(){
    // Vista principal: clic -> modal de tecla.
    this.buildInto("#tab-mouse", (code)=>KeyModal.open(code));
    this.built=true;
  },

  // Version parametrizable para la miniatura del modal de edicion: pinta
  // etiquetas/tooltips dentro del selector dado y conecta el clic.
  // El DOM es estatico, asi que el listener se ata una sola vez por
  // elemento (dataset.wired) para poder reutilizarlo sin duplicar.
  buildInto(rootSel, onClick){
    document.querySelectorAll(rootSel+" .key[data-code]").forEach(el=>{
      const code=parseInt(el.dataset.code,10);
      if(code===259){ el.textContent="B3"; }
      else if(code===260){ el.textContent="B4"; }
      else if(code===264){ el.textContent="▲"; }
      else if(code===265){ el.textContent="▼"; }
      else{ el.textContent=I18n.t(MOUSE_LABELS[code]||("key."+code)); }
      el.title=KeyTables.name(code);
      if(!el.dataset.wired){
        el.dataset.wired="1";
        el.addEventListener("click",()=>onClick(parseInt(el.dataset.code,10)));
      }
    });
  },
  applyStates(){ applyStatesToSelector("#tab-mouse .key"); },
};
window.MouseWidget=MouseWidget;

// ==================== Widget del mando ====================
// Mismo layout espacial para ambos estilos: solo cambian los simbolos.
// Los codigos DX son los mismos que usa MCM/SkyUI (266-281).
const GAMEPAD_STYLES={
  xbox:{
    face:{276:"A",277:"B",278:"X",279:"Y"},
    bumpers:{274:"LB",275:"RB"}, triggers:{280:"LT",281:"RT"},
    sticks:{272:"LS",273:"RS"}, center:{270:"Menu",271:"View"},
  },
  ps:{
    face:{276:"✕",277:"○",278:"□",279:"△"},
    bumpers:{274:"L1",275:"R1"}, triggers:{280:"L2",281:"R2"},
    sticks:{272:"L3",273:"R3"}, center:{270:"Options",271:"Share"},
  },
};
const GAMEPAD_DPAD_LABELS={266:"▲",267:"▼",268:"◀",269:"▶"};
const GamepadWidget={
  style:"xbox",
  builtStyle:"",

  // Simbolo del boton de cara segun el estilo activo (o null).
  symbolFor(code){
    const s=GAMEPAD_STYLES[this.style];
    return (s&&s.face[code])||null;
  },

  setStyle(style){
    const newStyle=(style==="ps")?"ps":"xbox";
    if(newStyle===this.style&&this.builtStyle===newStyle) return;
    this.style=newStyle;
    this.build();
    // Persistir en la config del usuario.
    Api.setConfig({gamepad_style:this.style}).catch(()=>{});
  },

  // Vista principal: clic -> modal de tecla.
  build(){
    this.buildInto("#tab-gamepad", (code)=>KeyModal.open(code));
    const xb=document.getElementById("gp-style-xbox");
    const ps=document.getElementById("gp-style-ps");
    if(xb) xb.classList.toggle("active",this.style==="xbox");
    if(ps) ps.classList.toggle("active",this.style==="ps");
    this.builtStyle=this.style;
  },

  // Version parametrizable para la miniatura del modal de edicion. El DOM
  // de botones se regenera al cambiar de estilo, asi que el clic se delega
  // en la raiz y se ata una sola vez por contenedor (dataset.gpWired).
  buildInto(rootSel, onClick){
    const s=GAMEPAD_STYLES[this.style]||GAMEPAD_STYLES.xbox;
    const rootEl=document.querySelector(rootSel);
    const body=rootEl?rootEl.querySelector(".gp-body"):null;
    const wrap=rootEl?rootEl.querySelector(".gp-keys"):null;
    if(!rootEl||!body||!wrap) return;
    const isPs=(this.style==="ps");
    body.classList.toggle("ps",isPs);
    body.classList.toggle("xbox",!isPs);
    // --- DOM del cuerpo (posiciones por CSS segun xbox/ps) ---
    let html="";
    if(isPs){
      html+=`<div class="gp-touchpad"><div class="gp-lightbar"></div></div>`;
      html+=`<div class="gp-psbtn">PS</div>`;
    }else{
      html+=`<div class="gp-guide">◈</div>`;
    }
    // Botones centrales: View/Share (271) y Menu/Options (270).
    html+=`<div class="key gp-pill c-left" data-code="271"></div>`;
    html+=`<div class="key gp-pill c-right" data-code="270"></div>`;
    // Sticks.
    html+=`<div class="key g-stick g-lstick" data-code="272"></div>`;
    html+=`<div class="key g-stick g-rstick" data-code="273"></div>`;
    // Cruceta.
    html+=`<div class="g-dpad">`+
      `<div class="key d-up" data-code="266"></div>`+
      `<div class="key d-left" data-code="268"></div>`+
      `<div class="d-center"></div>`+
      `<div class="key d-right" data-code="269"></div>`+
      `<div class="key d-down" data-code="267"></div></div>`;
    // Botones de cara en diamante.
    html+=`<div class="g-face">`+
      `<div class="f-empty"></div><div class="key f-top" data-code="279"></div><div class="f-empty"></div>`+
      `<div class="key f-left" data-code="278"></div><div class="f-empty"></div><div class="key f-right" data-code="277"></div>`+
      `<div class="f-empty"></div><div class="key f-bot" data-code="276"></div><div class="f-empty"></div></div>`;
    wrap.innerHTML=html;
    // --- Etiquetas (cuerpo + gatillos/bumpers estaticos) ---
    rootEl.querySelectorAll(".key[data-code]").forEach(el=>{
      const code=parseInt(el.dataset.code,10);
      let label=null;
      if(s.face[code]!==undefined) label=s.face[code];
      else if(s.bumpers[code]!==undefined) label=s.bumpers[code];
      else if(s.triggers[code]!==undefined) label=s.triggers[code];
      else if(s.sticks[code]!==undefined) label=s.sticks[code];
      else if(s.center[code]!==undefined) label=s.center[code];
      else if(GAMEPAD_DPAD_LABELS[code]!==undefined) label=GAMEPAD_DPAD_LABELS[code];
      if(label===null) label=KeyTables.name(code);
      el.textContent=label;
      el.title=KeyTables.name(code);
    });
    if(!rootEl.dataset.gpWired){
      rootEl.dataset.gpWired="1";
      rootEl.addEventListener("click",(e)=>{
        const k=e.target.closest(".key[data-code]");
        if(k) onClick(parseInt(k.dataset.code,10));
      });
    }
  },

  applyStates(){ applyStatesToSelector("#tab-gamepad .key"); },
};
window.GamepadWidget=GamepadWidget;

// ==================== Pestanas de dispositivo (teclado/raton/mando) ====================
const DevicesTab={
  _modOptionsKey:"",
  _renderLang:"",

  init(){
    document.getElementById("dev-search").addEventListener("input",debounce(()=>{
      this.applyAllStates();
    },200));
    document.getElementById("dev-filter-mod").addEventListener("change",()=>this.applyAllStates());
    document.getElementById("dev-filter-state").addEventListener("change",()=>this.applyAllStates());
    document.getElementById("gp-style-xbox").addEventListener("click",()=>GamepadWidget.setStyle("xbox"));
    document.getElementById("gp-style-ps").addEventListener("click",()=>GamepadWidget.setStyle("ps"));
    document.getElementById("btn-clear-ignored").addEventListener("click",async()=>{
      try{
        await Api.unignoreAll();
        showToast(I18n.t("kb.ignored_cleared"),"success");
        await App.refreshAll(true);
      }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
    });
    window.addEventListener("resize",debounce(()=>{
      const st=AppState.state;
      if(st&&st.config) KeyboardWidget.applyColors(st.config.colors,st.config.glow!==false);
    },200));
  },

  applyAllStates(){
    KeyboardWidget.applyStates();
    MouseWidget.applyStates();
    GamepadWidget.applyStates();
  },

  render(state){
    if(!state) return;
    // --- Layout (teclado) ---
    const layout=state.layout||{};
    const eff=layout.effective||"us";
    if(!KeyboardWidget.built||AppState.lastLayout!==eff){
      KeyboardWidget.build(eff);
    }
    // Nombre visible: si hay override manual usa el nombre del catalogo;
    // si no, el nombre que reporta Windows y, como fallback, el del catalogo.
    const catName=(id)=>((KB_LAYOUT_CATALOG[id]||{}).name)||id.toUpperCase();
    const autoName=layout.name||catName(layout.detected||eff);
    const ovName=(layout.override&&layout.override!=="auto")?catName(layout.override):null;
    document.getElementById("layout-name").textContent=ovName||autoName;
    const variant=(layout.override&&layout.override!=="auto")?
      ((layout.override||"").toUpperCase()+" *"):
      ((layout.detected||"us").toUpperCase());
    document.getElementById("layout-variant").textContent=variant;
    // --- Colores ---
    const cfg=state.config||{};
    KeyboardWidget.applyColors(cfg.colors,cfg.glow!==false);
    // --- Stats ---
    const s=state.stats||{used:0,warn:0,conflict:0,ignored:0,mods:0};
    document.getElementById("stat-used").textContent=s.used||0;
    document.getElementById("stat-warn").textContent=s.warn||0;
    document.getElementById("stat-conflict").textContent=s.conflict||0;
    document.getElementById("stat-ignored").textContent=s.ignored||0;
    document.getElementById("stat-mods").textContent=s.mods||0;
    // --- Progreso de escaneo ---
    // Tres fases visibles: preparando la lista de mods (barra indeterminada),
    // escaneando mod a mod (porcentaje real) y resolviendo ajustes MCM.
    const scan=state.scan||{};
    const box=document.getElementById("scan-box");
    const btn=document.getElementById("btn-rescan");
    if(scan.running){
      box.style.display="";
      const fill=document.getElementById("scan-fill");
      const txt=document.getElementById("scan-text");
      const pctEl=document.getElementById("scan-pct");
      fill.classList.remove("indeterminate");
      if(scan.phase==="resolving"){
        txt.textContent=I18n.t("kb.resolving");
        pctEl.textContent="100%";
        fill.style.width="100%";
      }else if(!scan.total){
        txt.textContent=I18n.t("kb.scanning_prep");
        pctEl.textContent="";
        fill.style.width="";
        fill.classList.add("indeterminate");
      }else{
        const pct=Math.round((scan.index/scan.total)*100);
        const shown=Math.min(scan.index+1,scan.total);
        txt.textContent=I18n.t("kb.scanning")+" "+shown+" / "+scan.total+" — "+(scan.current||"");
        pctEl.textContent=pct+"%";
        fill.style.width=pct+"%";
      }
      btn.disabled=true;
    }else{
      box.style.display="none";
      btn.disabled=false;
    }
    // --- Filtro por mod (repoblar solo si cambio) ---
    const mods=(state.mods||[]).map(m=>m.name);
    const key=mods.join("|");
    if(key!==this._modOptionsKey){
      this._modOptionsKey=key;
      const sel=document.getElementById("dev-filter-mod");
      const cur=sel.value;
      sel.innerHTML=`<option value="">${escapeHtml(I18n.t("kb.filter_all_mods"))}</option>`+
        mods.map(m=>`<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
      sel.value=cur;
    }
    // --- Leyenda ---
    const th=cfg.red_threshold||3;
    document.getElementById("kb-legend").innerHTML=`
      <span class="lg-chip"><span class="lg-dot d-used"></span>${escapeHtml(I18n.t("kb.lg_used"))}</span>
      <span class="lg-chip"><span class="lg-dot d-warn"></span>${escapeHtml(I18n.t("kb.lg_warn"))}</span>
      <span class="lg-chip"><span class="lg-dot d-conflict"></span>${escapeHtml(I18n.t("kb.lg_conflict")).replace("{n}",th)}</span>
      <span class="lg-chip"><span class="lg-dot d-ignored"></span>${escapeHtml(I18n.t("kb.lg_ignored"))}</span>
      <span class="lg-chip"><span class="lg-dot d-idle"></span>${escapeHtml(I18n.t("kb.lg_idle"))}</span>`;
    // --- Widgets de raton y mando (rebuild solo si cambia estilo/idioma) ---
    const gpStyle=(cfg.gamepad_style==="ps")?"ps":"xbox";
    if(GamepadWidget.style!==gpStyle) GamepadWidget.style=gpStyle;
    if(!MouseWidget.built||this._renderLang!==I18n.current){ MouseWidget.build(); }
    if(GamepadWidget.builtStyle!==GamepadWidget.style||this._renderLang!==I18n.current){
      GamepadWidget.build();
    }
    this._renderLang=I18n.current;
    // --- Estados de las tres vistas ---
    this.applyAllStates();
    // --- Combinaciones detectadas (v3.3.0, experimental, bajo el teclado) ---
    renderCombos();
  },
};
window.DevicesTab=DevicesTab;

// ==================== Tab: Conflictos ====================
const ConflictsTab={
  init(){
    document.getElementById("conflicts-search").addEventListener("input",debounce(()=>{
      this.render(AppState.state);
    },200));
  },
  render(state){
    if(!state) return;
    const tb=document.getElementById("conflicts-tbody");
    // Tabla global: fusiona teclado + raton + mando + otros (VK sin mapear).
    const keys=allKeyBuckets(state);
    const threshold=(state.config&&state.config.red_threshold)||3;
    const ignoredSet=new Set((state.config&&state.config.ignored_keys)||[]);
    const q=(document.getElementById("conflicts-search").value||"").toLowerCase().trim();
    let rows=[];
    for(const cs of Object.keys(keys)){
      const k=keys[cs];
      if(!k||!k.count||k.count<2) continue;
      rows.push({code:parseInt(cs,10),count:k.count,entries:k.entries||[],
        ignored:ignoredSet.has(parseInt(cs,10))});
    }
    rows.sort((a,b)=>b.count-a.count||a.code-b.code);
    const total=rows.length;
    if(q){
      rows=rows.filter(r=>{
        const hay=(KeyTables.name(r.code)+" "+r.code+" "+
          r.entries.map(e=>(e.mod||"")+" "+(e.action||"")).join(" ")).toLowerCase();
        return hay.includes(q);
      });
    }
    document.getElementById("conflicts-count").textContent=
      (total===0?I18n.t("conflicts.none"):I18n.t("conflicts.count").replace("{n}",total));
    if(!rows.length){
      tb.innerHTML=`<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:20px;">${escapeHtml(total===0?I18n.t("conflicts.none"):I18n.t("conflicts.no_match"))}</td></tr>`;
      return;
    }
    const stateLabel=(r)=>{
      if(r.ignored) return`<span class="state-chip" style="border-color:var(--c-ignored);color:var(--c-ignored);">${escapeHtml(I18n.t("kb.state_ignored"))}</span>`;
      if(r.count>=threshold) return`<span class="state-chip" style="border-color:var(--c-conflict);color:var(--c-conflict);">${escapeHtml(I18n.t("kb.state_conflict"))}</span>`;
      return`<span class="state-chip" style="border-color:var(--c-warn);color:var(--c-warn);">${escapeHtml(I18n.t("kb.state_warn"))}</span>`;
    };
    const badgeColor=(r)=>r.ignored?"var(--c-ignored)":(r.count>=threshold?"var(--c-conflict)":"var(--c-warn)");
    tb.innerHTML=rows.map(r=>{
      const mods=[...new Set(r.entries.map(e=>e.mod||"?"))];
      return`<tr>
        <td class="col-key"><b>${escapeHtml(KeyTables.name(r.code))}</b> <span style="color:var(--text-muted);font-size:11px;">[${r.code}]</span></td>
        <td class="col-count"><span class="conf-badge" style="background:${badgeColor(r)};">${r.count}</span></td>
        <td class="col-mods">${mods.map(m=>`<span class="mini-mod" title="${escapeHtml(m)}">${escapeHtml(m)}</span>`).join("")}</td>
        <td class="col-state">${stateLabel(r)}</td>
        <td class="col-actions">
          <button class="btn btn-sm" onclick="KeyModal.open(${r.code})">${escapeHtml(I18n.t("conflicts.view"))}</button>
          <button class="btn btn-sm ${r.ignored?"":"btn-danger"}" onclick="KeyModal.toggleIgnore(${r.code},${r.ignored?"false":"true"})">
            ${escapeHtml(r.ignored?I18n.t("conflicts.unignore"):I18n.t("conflicts.ignore"))}
          </button>
        </td>
      </tr>`;
    }).join("");
  },
};
window.ConflictsTab=ConflictsTab;

// ==================== Pestana Ignorados (v3.2.0) ====================
const IgnoredTab={
  _rows:[],
  _expanded:new Set(),   // claves de reglas con la lista de atajos ocultos desplegada
  init(){
    document.getElementById("ignored-search").addEventListener("input",debounce(()=>{
      this.render(AppState.state);
    },200));
    document.getElementById("btn-restore-all").addEventListener("click",async()=>{
      try{
        await Api.clearIgnoredList();
        showToast(I18n.t("ig.all_restored"),"success");
        await App.refreshAll(true);
      }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
    });
  },
  _ruleKey(r){
    // Clave estable de la regla: sobrevive a reordenaciones y busquedas
    // (los indices de fila no).
    return r.type+"\u001f"+(r.type==="mod"?r.mod:r.fp);
  },
  render(state){
    if(!state) return;
    const tb=document.getElementById("ignored-tbody");
    const list=state.ignored_list||[];
    const q=(document.getElementById("ignored-search").value||"").toLowerCase().trim();
    document.getElementById("ignored-count").textContent=I18n.t("ig.count").replace("{n}",list.length);
    let rows=list;
    if(q){
      rows=rows.filter(r=>{
        const keyName=(r.code!=null)?KeyTables.name(r.code):"";
        // La busqueda tambien mira dentro de las teclas ocultas: localizar
        // "esa tecla que ya no veo" aunque la tape un mod entero.
        const hidden=(r.hidden_list||[]).map(b=>(b.code!=null?KeyTables.name(b.code):"")).join(" ");
        const hay=((r.mod||"")+" "+(r.action||"")+" "+(r.file||"")+" "+keyName+" "+hidden).toLowerCase();
        return hay.includes(q);
      });
    }
    this._rows=rows;
    if(!rows.length){
      tb.innerHTML=`<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:20px;">${escapeHtml(list.length===0?I18n.t("ig.empty"):I18n.t("ig.no_match"))}</td></tr>`;
      return;
    }
    tb.innerHTML=rows.map((r,i)=>{
      const isMod=r.type==="mod";
      const key=this._ruleKey(r);
      const open=this._expanded.has(key);
      // Desplegable disponible cuando hay algo que desplegar: los mods
      // siempre que oculten algo, y las entradas cuando ocultan mas de una
      // tecla (con una sola, la propia fila ya la muestra).
      const expandable=(r.hidden>0)&&(isMod||r.hidden>1);
      // Columna Tipo: entrada (morado) o mod entero (naranja).
      const typeChip=isMod
        ?`<span class="state-chip" style="border-color:var(--c-warn);color:var(--c-warn);">📦 ${escapeHtml(I18n.t("ig.type_mod"))}</span>`
        :`<span class="state-chip" style="border-color:var(--c-ignored);color:var(--c-ignored);">🔕 ${escapeHtml(I18n.t("ig.type_entry"))}</span>`;
      let detail,file;
      if(isMod){
        detail=(r.hidden>0)
          ?(expandable
            ?`<span class="ig-toggle${open?" open":""}" title="${escapeHtml(I18n.t("ig.hidden_tt"))}" onclick="IgnoredTab.toggle(${i})">${open?"▾":"▸"} ${escapeHtml(I18n.t("ig.hidden_bindings").replace("{n}",r.hidden))}</span>`
            :escapeHtml(I18n.t("ig.hidden_bindings").replace("{n}",r.hidden)))
          :`<span style="color:var(--text-muted);">${escapeHtml(I18n.t("ig.not_in_scan"))}</span>`;
        file="—";
      }else{
        const keyName=(r.code!=null)?` · <b>${escapeHtml(KeyTables.name(r.code))}</b>`:"";
        detail=`${escapeHtml(r.action||"?")}${keyName}`+
          ((r.hidden>0)?"":` <span style="color:var(--text-muted);font-size:11px;">(${escapeHtml(I18n.t("ig.not_in_scan"))})</span>`);
        file=escapeHtml(r.file||"");
      }
      let row=`<tr>
        <td class="col-state">${typeChip}</td>
        <td class="col-key"><span class="mini-mod" title="${escapeHtml(r.mod||"")}">${escapeHtml(r.mod||"?")}</span></td>
        <td class="col-detail">${detail}</td>
        <td class="col-file">${file}</td>
        <td class="col-actions">
          <button class="btn btn-sm" onclick="IgnoredTab.restore(${i})">↩ ${escapeHtml(I18n.t("ig.restore"))}</button>
        </td>
      </tr>`;
      // Fila desplegada: la lista de atajos que esta regla esta ocultando
      // (v3.2.0, peticion del autor): tecla, accion y archivo de cada uno.
      if(open&&(r.hidden_list||[]).length){
        const items=r.hidden_list.map(b=>{
          const nm=(b.kind==="vk_only"&&KeyTables.vkName(b.code))
            ?escapeHtml(KeyTables.vkName(b.code))
            :(b.code!=null?escapeHtml(KeyTables.name(b.code)):"—");
          const raw=(b.kind==="vk_only"&&b.raw)?` <span style="color:var(--text-dim);font-size:10px;">(${escapeHtml(String(b.raw))})</span>`:"";
          return`<div class="ig-hb">
            <span class="dup-key" style="color:var(--c-used);border-color:var(--c-used);">${nm}${raw}</span>
            <span class="ig-hb-action">${escapeHtml(b.action||"?")}</span>
            <span class="ig-hb-file">${escapeHtml(b.file||"")}</span>
          </div>`;
        }).join("");
        row+=`<tr class="ig-detail">
          <td colspan="5">
            <div class="ig-detail-title">${escapeHtml(I18n.t("ig.hidden_list_title"))}</div>
            ${items}
          </td>
        </tr>`;
      }
      return row;
    }).join("");
  },
  toggle(i){
    // Desplegar/plegar la lista de atajos ocultos de la regla i.
    const r=this._rows[i];
    if(!r) return;
    const key=this._ruleKey(r);
    if(this._expanded.has(key)) this._expanded.delete(key);
    else this._expanded.add(key);
    this.render(AppState.state);
  },
  async restore(i){
    // Restaurar por indice de la lista renderizada: evita incrustar
    // huellas ni nombres de mod (con posibles comillas) en el onclick.
    const r=this._rows[i];
    if(!r) return;
    try{
      if(r.type==="mod") await Api.ignoreMod(r.mod,false);
      else await Api.ignoreEntry(r.fp,false);
      showToast(I18n.t(r.type==="mod"?"ig.mod_restored":"ig.entry_restored"),"success");
      await App.refreshAll(true);
    }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
  },
};
window.IgnoredTab=IgnoredTab;

// ==================== Pestana Duplicados (v3.2.0) ====================
// Teclas asignadas en MAS DE UN archivo de configuracion: una fila por
// archivo que usa la tecla, con el mod (carpeta), su prioridad MO2, las
// variables que en ese archivo la asignan y cual copia gana el conflicto
// (la del mod con mayor prioridad; el resto quedan sombreadas).
const DuplicatesTab={
  init(){
    document.getElementById("dup-search").addEventListener("input",debounce(()=>{
      this.render(AppState.state);
    },200));
  },
  render(state){
    if(!state) return;
    const tb=document.getElementById("dup-tbody");
    const groups=state.duplicates||[];
    const q=(document.getElementById("dup-search").value||"").toLowerCase().trim();
    document.getElementById("dup-count").textContent=I18n.t("dup.count").replace("{n}",groups.length);
    let vis=groups;
    if(q){
      vis=groups.filter(g=>{
        const rows=g.rows||[];
        const hay=(KeyTables.name(g.code)+" "+rows.map(r=>
          ((r.mod||"")+" "+(r.file||"")+" "+(r.actions||[]).join(" "))).join(" ")).toLowerCase();
        return hay.includes(q);
      });
    }
    if(!vis.length){
      tb.innerHTML=`<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:20px;">${escapeHtml(groups.length===0?I18n.t("dup.empty"):I18n.t("dup.no_match"))}</td></tr>`;
      return;
    }
    let html="";
    // v3.2.0: se guardan los grupos visibles para que los botones
    // "Abrir ubicacion" pasen indices (gi, ri) en el onclick, sin
    // incrustar rutas absolutas (con posibles comillas) en el HTML.
    this._vis=vis;
    vis.forEach((g,gi)=>{
      const keyTt=escapeHtml(I18n.t("dup.key_files_tt").replace("{n}",g.count));
      (g.rows||[]).forEach((r,i)=>{
        const first=(i===0);
        // Tecla: chip clicable (abre su detalle) en la primera fila del
        // grupo + badge "xN archivos"; el resto, indizador a la misma.
        const keyCell=first
          ?`<span class="dup-key click" title="${keyTt}" onclick="DuplicatesTab.openKey(${g.code})">${escapeHtml(KeyTables.name(g.code))}</span> <span class="km-copies" title="${keyTt}">×${g.count}</span>`
          :`<span style="color:var(--text-dim);cursor:help;" title="${keyTt}">↳</span>`;
        // Prioridad: numero de la columna izquierda de MO2; Overwrite no
        // tiene numero (esta por encima de todos).
        const prioCell=(r.priority==null)
          ?`<span class="state-chip" style="border-color:var(--orange);color:var(--orange);">${escapeHtml(I18n.t("dup.priority_top"))}</span>`
          :String(r.priority);
        // Variables de ESE archivo que asignan la tecla (+ candado si el
        // valor esta fijo en un script compilado .psc).
        const acts=r.actions||[];
        let varsHtml;
        if(!acts.length){
          varsHtml=`<span style="color:var(--text-dim);">—</span>`;
        }else{
          varsHtml=acts.slice(0,3).map(a=>escapeHtml(a)).join(", ");
          if(acts.length>3) varsHtml+=` <span style="color:var(--text-dim);cursor:help;" title="${escapeHtml(acts.join(", "))}">+${acts.length-3}</span>`;
        }
        if(r.hardcoded) varsHtml+=` <span class="lock-note" title="${escapeHtml(I18n.t("km.hardcoded"))}">🔒</span>`;
        // Estado: gana (la copia que se aplica en el juego) o sombreada.
        const stHtml=r.winner
          ?`<span class="state-chip" style="border-color:var(--c-used);color:var(--c-used);" title="${escapeHtml(I18n.t("dup.winner_tt"))}">✓ ${escapeHtml(I18n.t("dup.state_winner"))}</span>`
          :`<span class="state-chip" style="border-color:var(--border);color:var(--text-muted);" title="${escapeHtml(I18n.t("dup.shadowed_tt"))}">${escapeHtml(I18n.t("dup.state_shadowed"))}</span>`;
        // Boton "Abrir ubicacion" (v3.2.0): cada archivo vive en la
        // carpeta de un mod distinto; el servidor valida la ruta contra
        // el inventario de duplicados del ultimo escaneo.
        const openBtn=(r.path)
          ?`<button class="btn btn-sm" title="${escapeHtml(I18n.t("dup.open_tt"))}" onclick="DuplicatesTab.openLocation(${gi},${i})">📂</button>`
          :"";
        html+=`<tr${r.winner?' class="dup-winner"':''}>
          <td class="col-keys">${keyCell}</td>
          <td class="col-mods"><span class="mini-mod" title="${escapeHtml(r.mod||"")}">${escapeHtml(r.mod||"?")}</span></td>
          <td class="col-file"><span class="dup-file" title="${escapeHtml(r.mod||"")} — ${escapeHtml(r.file||"")}">${escapeHtml(r.file||"?")}</span></td>
          <td class="col-prio">${prioCell}</td>
          <td class="col-vars">${varsHtml}</td>
          <td class="col-state">${stHtml}</td>
          <td class="col-open">${openBtn}</td>
        </tr>`;
      });
    });
    tb.innerHTML=html;
  },
  openKey(code){
    // Abrir el detalle de esa tecla: como los duplicados se calculan sobre
    // los bindings EFECTIVOS, el modal muestra todas las copias implicadas
    // (la ganadora y las sombreadas por prioridad de tecla).
    KeyModal.open(code);
  },
  async openLocation(gi,ri){
    // v3.2.0: abrir en el explorador la carpeta de ESTA copia (la
    // ganadora o cualquiera de las sombreadas). Por indice: nunca se
    // incrusta la ruta absoluta en el onclick.
    const g=this._vis&&this._vis[gi];
    const r=g&&(g.rows||[])[ri];
    if(!r||!r.path) return;
    try{
      await Api.dupOpenLocation(r.path);
      showToast(I18n.t("km.opening_location"),"info");
    }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
  },
};
window.DuplicatesTab=DuplicatesTab;

// ==================== Modal de tecla/boton ====================
const KeyModal={
  code:null,
  open(code){
    const st=AppState.state;
    if(!st) return;
    this.code=code;
    // Buscar en todos los dispositivos (teclado, raton, mando y otros).
    const info=lookupKeyInfo(st,code);
    const count=info?info.count:0;
    const entries=(info&&info.entries)||[];
    const threshold=(st.config&&st.config.red_threshold)||3;
    const ignored=((st.config&&st.config.ignored_keys)||[]).includes(code);
    const state=KeyboardWidget.stateOf(count,ignored,threshold);
    // Titulo y codigos (con el simbolo del boton de cara si es mando).
    let title=KeyTables.name(code);
    const sym=GamepadWidget.symbolFor(code);
    if(sym) title+=" ("+sym+")";
    document.getElementById("km-title").textContent=title+"  ["+code+"]";
    const vkName=Object.keys(KeyTables.vkToDx||{}).find(v=>KeyTables.vkToDx[v]===code);
    document.getElementById("km-codes").textContent="DX "+code+(vkName?(" · "+KeyTables.vkName(vkName)+" ("+vkName+")"):"");
    // Chip de estado.
    const stateTexts={used:["kb.state_used","var(--c-used)"],warn:["kb.state_warn","var(--c-warn)"],
      conflict:["kb.state_conflict","var(--c-conflict)"],ignored:["kb.state_ignored","var(--c-ignored)"],
      idle:["kb.state_idle","var(--text-dim)"]};
    const[txtKey,color]=stateTexts[state]||stateTexts.idle;
    let label=I18n.t(txtKey);
    if(count>0) label+=" ("+count+")";
    document.getElementById("km-status").innerHTML=
      `<span class="state-chip" style="border-color:${color};color:${color};">${escapeHtml(label)}</span>`;
    // Entradas.
    const box=document.getElementById("km-entries");
    if(!entries.length){
      box.innerHTML=`<p style="color:var(--text-muted);padding:8px 2px;">${escapeHtml(I18n.t("km.no_bindings"))}</p>`;
    }else{
      // v2.1 (sugerencia de subirs): agrupar por mod para que la nota
      // "hardcoded en script compilado" aparezca UNA vez por mod y las
      // tarjetas queden mas compactas.
      const groups=[];const byMod={};
      for(const e of entries){
        const m=e.mod||"?";
        if(!byMod[m]){byMod[m]=[];groups.push(m);}
        byMod[m].push(e);
      }
      box.innerHTML=groups.map(m=>{
        const items=byMod[m];
        const hasHc=items.some(e=>e.hardcoded);
        const hasRo=items.some(e=>!e.editable&&!e.hardcoded);
        return`<div class="km-group">
          <div class="km-group-head">
            <span class="km-mod">${escapeHtml(m)}</span>
            <span class="km-group-notes">
              ${hasHc?`<span class="lock-note">🔒 ${escapeHtml(I18n.t("km.hardcoded"))}</span>`:""}
              ${hasRo?`<span class="lock-note">🔒 ${escapeHtml(I18n.t("km.readonly"))}</span>`:""}
            </span>
          </div>
          ${items.map(e=>{
            const lock=!e.editable;
            // v2.1 (sugerencia de subirs): tooltip con el comentario del
            // autor del script .psc junto al binding.
            const tt=e.comment?` title="${escapeHtml(e.comment)}"`:"";
            return`<div class="km-entry">
            <div class="km-entry-head">
              <span class="km-action"${tt}>${escapeHtml(e.action||"")}${e.comment?` <span class="km-cmt">💬</span>`:""}</span>
            </div>
            <div class="km-file">${e.hardcoded?"🔒":"📝"} ${escapeHtml(e.file||"")}${e.line?(":"+e.line):""}${(e.copies&&e.copies>1)?` <span class="km-copies" title="${escapeHtml(I18n.t("km.copies_tooltip").replace("{n}",e.copies))}">×${e.copies}</span>`:""}</div>
            <div class="km-actions">
              ${lock?"":`<button class="btn btn-sm btn-primary" onclick="EditModal.open('${escapeHtml(e.id)}')">✏ ${escapeHtml(I18n.t("km.edit"))}</button>`}
              <button class="btn btn-sm" onclick="KeyModal.openFile('${escapeHtml(e.id)}')">📄 ${escapeHtml(I18n.t("km.open_file"))}</button>
              <button class="btn btn-sm" onclick="KeyModal.openLocation('${escapeHtml(e.id)}')">📂 ${escapeHtml(I18n.t("km.open_location"))}</button>
              <button class="btn btn-sm" onclick="KeyModal.ignoreEntry('${escapeHtml(e.id)}')" title="${escapeHtml(I18n.t("km.ignore_entry_tt"))}">🔕 ${escapeHtml(I18n.t("km.ignore_entry"))}</button>
              <button class="btn btn-sm" onclick="KeyModal.ignoreMod('${escapeHtml(e.id)}')" title="${escapeHtml(I18n.t("km.ignore_mod_tt"))}">📦 ${escapeHtml(I18n.t("km.ignore_mod"))}</button>
            </div>
          </div>`;}).join("")}
        </div>`;
      }).join("");
    }
    // Boton ignorar.
    const ib=document.getElementById("km-ignore-btn");
    if(count>0){
      ib.style.display="";
      ib.textContent=ignored?("↩ "+I18n.t("km.unignore")):("🚫 "+I18n.t("km.ignore"));
      ib.onclick=()=>this.toggleIgnore(code,!ignored);
    }else{
      ib.style.display="none";
    }
    document.getElementById("key-modal").classList.remove("hidden");
  },
  close(){
    document.getElementById("key-modal").classList.add("hidden");
  },
  async toggleIgnore(code,ignored){
    try{
      await Api.setIgnore(code,ignored);
      showToast(ignored?I18n.t("km.ignored_ok"):I18n.t("km.unignored_ok"),"success");
      await App.refreshAll(true);
      // Refrescar el modal con el nuevo estado.
      if(!document.getElementById("key-modal").classList.contains("hidden")) this.open(code);
    }catch(e){
      showToast(I18n.t("topbar.error")+": "+e.message,"error");
    }
  },
  async openFile(id){
    try{
      await Api.openFile(id);
      showToast(I18n.t("km.opening_file"),"info");
    }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
  },
  async openLocation(id){
    try{
      await Api.openLocation(id);
      showToast(I18n.t("km.opening_location"),"info");
    }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
  },
  _findEntry(id){
    // Busca la entrada por id entre las del control abierto. Los ids son
    // unicos por escaneo, asi se evita incrustar nombres de mod ni huellas
    // (que pueden llevar comillas) dentro del onclick de los botones.
    const st=AppState.state;
    const info=st?lookupKeyInfo(st,this.code):null;
    const entries=(info&&info.entries)||[];
    return entries.find(x=>String(x.id)===String(id))||null;
  },
  async ignoreEntry(id){
    // v3.2.0: ignorar SOLO esta entrada (peticion de Arvaetar).
    const e=this._findEntry(id);
    if(!e||!e.fp) return;
    try{
      await Api.ignoreEntry(e.fp,true);
      showToast(I18n.t("km.entry_ignored_ok"),"success");
      await App.refreshAll(true);
      if(!document.getElementById("key-modal").classList.contains("hidden")) this.open(this.code);
    }catch(err){ showToast(I18n.t("topbar.error")+": "+err.message,"error"); }
  },
  async ignoreMod(id){
    // v3.2.0: ignorar el mod ENTERO (todas sus entradas, en cualquier tecla).
    const e=this._findEntry(id);
    if(!e||!e.mod) return;
    try{
      await Api.ignoreMod(e.mod,true);
      showToast(I18n.t("km.mod_ignored_ok"),"success");
      await App.refreshAll(true);
      if(!document.getElementById("key-modal").classList.contains("hidden")) this.open(this.code);
    }catch(err){ showToast(I18n.t("topbar.error")+": "+err.message,"error"); }
  },
};
window.KeyModal=KeyModal;

// ==================== Modal de edicion ====================
const EditModal={
  binding:null,
  newCode:null,
  capturing:false,
  _padTimer:null,

  // Mapa del estandar Gamepad API (boton 0..15) -> codigo DX de MCM/SkyUI.
  GAMEPAD_API_TO_DX:[276,277,278,279,274,275,280,281,270,271,272,273,266,267,268,269],
  // Botones del navegador (MouseEvent.button) -> codigo DX.
  MOUSE_API_TO_DX:{0:256,1:258,2:257,3:259,4:260},

  init(){
    const cap=document.getElementById("em-capture");
    cap.addEventListener("click",()=>{
      this.capturing=true;
      cap.classList.add("listening");
      cap.innerHTML=escapeHtml(I18n.t("edit.listening"));
      this._startGamepadPolling();
    });
    document.addEventListener("keydown",(e)=>{
      if(!this.capturing) return;
      e.preventDefault();
      e.stopPropagation();
      const dx=EVENT_CODE_TO_DX[e.code];
      if(dx){ this.setNewKey(dx); }
      else{
        cap.classList.remove("listening");
        cap.innerHTML=escapeHtml(I18n.t("edit.unsupported"))+" <b>"+escapeHtml(e.code)+"</b>";
        this.capturing=false;
        this._stopGamepadPolling();
      }
    },true);
    // Captura de botones del raton (izq/der/central/X1/X2).
    document.addEventListener("mousedown",(e)=>{
      if(!this.capturing) return;
      // No interceptar clicks sobre botones de la UI (Cancelar, cerrar...)
      // ni sobre las teclas de las vistas mini: esas teclas seleccionan la
      // nueva asignacion con su propio click, no se capturan como "clic".
      if(e.target&&e.target.closest&&
         e.target.closest("button, .modal-close, a, select, .em-views .key[data-code]")) return;
      e.preventDefault();
      e.stopPropagation();
      const dx=this.MOUSE_API_TO_DX[e.button];
      if(dx){ this.setNewKey(dx); }
    },true);
    // Captura de la rueda (arriba/abajo).
    document.addEventListener("wheel",(e)=>{
      if(!this.capturing) return;
      e.preventDefault();
      e.stopPropagation();
      this.setNewKey(e.deltaY<0?264:265);
    },{capture:true,passive:false});
    // Evitar el menu contextual al capturar el boton derecho.
    document.addEventListener("contextmenu",(e)=>{
      if(this.capturing) e.preventDefault();
    },true);
    document.getElementById("em-key-select").addEventListener("change",(e)=>{
      const v=parseInt(e.target.value,10);
      if(!isNaN(v)) this.setNewKey(v,false);
    });
    document.getElementById("em-save").addEventListener("click",()=>this.save());
  },

  // Sondeo del Gamepad API mientras se captura (best effort: requiere
  // mando conectado y activo en el navegador).
  _startGamepadPolling(){
    this._stopGamepadPolling();
    const poll=()=>{
      this._padTimer=null;
      if(!this.capturing) return;
      try{
        const pads=(navigator.getGamepads&&navigator.getGamepads())||[];
        const MAP=this.GAMEPAD_API_TO_DX;
        for(const p of pads){
          if(!p) continue;
          for(let i=0;i<p.buttons.length&&i<MAP.length;i++){
            if(p.buttons[i]&&p.buttons[i].pressed){ this.setNewKey(MAP[i]); return; }
          }
        }
      }catch(err){ }
      this._padTimer=requestAnimationFrame(poll);
    };
    this._padTimer=requestAnimationFrame(poll);
  },
  _stopGamepadPolling(){
    if(this._padTimer){ cancelAnimationFrame(this._padTimer); this._padTimer=null; }
  },

  async open(id){
    try{
      const b=await Api.getBinding(id);
      this.binding=b;
      this.newCode=b.code;
      this.capturing=false;
      // Vistas de referencia en miniatura (teclado al layout efectivo,
      // raton y mando al estilo activo). Se reconstruyen en cada apertura
      // porque el layout/estilo pueden haber cambiado desde la ultima vez.
      this._buildViews();
      // Info del binding.
      document.getElementById("em-info").innerHTML=
        `<b>${escapeHtml(b.mod)}</b> — ${escapeHtml(b.action)}<br>`+
        `📁 ${escapeHtml(b.file)}${b.line?(":"+b.line):""}<br>`+
        `${escapeHtml(I18n.t("edit.current_key"))}: <b style="color:var(--c-used);">${escapeHtml(KeyTables.name(b.code))}</b> [${b.code}]`;
      if(b.line_preview){
        document.getElementById("em-info").innerHTML+=
          `<div style="margin-top:6px;padding:6px 8px;background:var(--bg-elevated);border-radius:4px;font-family:Consolas,monospace;font-size:11px;color:var(--text);">${escapeHtml(b.line_preview)}</div>`;
      }
      // Captura.
      const cap=document.getElementById("em-capture");
      cap.classList.remove("listening");
      cap.innerHTML=escapeHtml(I18n.t("edit.capture_hint"))+`<span class="big-key">${escapeHtml(KeyTables.name(b.code))}</span>`;
      // Dropdown de teclas (agrupado por categorias).
      this._populateSelect(b.code);
      this._checkWarn();
      this._updateMarkers();
      document.getElementById("edit-modal").classList.remove("hidden");
    }catch(e){
      showToast(I18n.t("topbar.error")+": "+e.message,"error");
    }
  },

  // Construye las tres vistas mini y les aplica el estado real (sin los
  // filtros de la barra superior, que no aplican dentro del modal).
  _buildViews(){
    const st=AppState.state;
    const eff=(st&&st.layout&&st.layout.effective)||"us";
    KeyboardWidget.buildInto("#em-kb-stage",eff,(c)=>this.setNewKey(c));
    MouseWidget.buildInto("#em-mouse-stage",(c)=>this.setNewKey(c));
    GamepadWidget.buildInto("#em-gp-wrap",(c)=>this.setNewKey(c));
    applyStatesToSelector("#em-kb-stage .key",{noFilters:true});
    applyStatesToSelector("#em-mouse-stage .key",{noFilters:true});
    applyStatesToSelector("#em-gp-wrap .key",{noFilters:true});
  },

  // Marcadores sobre las vistas mini: la tecla que se esta editando
  // (contorno discontinuo) y la nueva tecla elegida (contorno blanco).
  _updateMarkers(){
    document.querySelectorAll("#edit-modal .em-views .key").forEach(el=>{
      el.classList.remove("em-current","em-selected");
      if(!el.dataset.code) return;
      const c=parseInt(el.dataset.code,10);
      if(isNaN(c)) return;
      if(this.binding&&c===this.binding.code) el.classList.add("em-current");
      else if(this.newCode!==null&&c===this.newCode) el.classList.add("em-selected");
    });
  },

  _populateSelect(current){
    const sel=document.getElementById("em-key-select");
    if(!sel.options.length||sel.dataset.built!=="1"){
      const cats=[["letters","edit.cat_letters"],["digits","edit.cat_digits"],["fn","edit.cat_fn"],
        ["numpad","edit.cat_numpad"],["nav","edit.cat_nav"],["mods","edit.cat_mods"],
        ["symbols","edit.cat_symbols"],["mouse","edit.cat_mouse"],["gamepad","edit.cat_gamepad"]];
      let html="";
      for(const[catId,labelKey]of cats){
        const set=KeyTables.categories[catId];
        if(!set||!set.size) continue;
        const opts=[...set].sort((a,b)=>a-b).map(c=>
          `<option value="${c}">${escapeHtml(KeyTables.name(c))} [${c}]</option>`).join("");
        html+=`<optgroup label="${escapeHtml(I18n.t(labelKey))}">${opts}</optgroup>`;
      }
      sel.innerHTML=html;
      sel.dataset.built="1";
    }
    sel.value=String(current);
  },

  setNewKey(dx,updateSelect=true){
    this.newCode=dx;
    this.capturing=false;
    this._stopGamepadPolling();
    const cap=document.getElementById("em-capture");
    cap.classList.remove("listening");
    cap.innerHTML=escapeHtml(I18n.t("edit.capture_hint"))+`<span class="big-key">${escapeHtml(KeyTables.name(dx))} [${dx}]</span>`;
    if(updateSelect) document.getElementById("em-key-select").value=String(dx);
    this._checkWarn();
    this._updateMarkers();
  },

  _checkWarn(){
    const warn=document.getElementById("em-warn");
    const st=AppState.state;
    if(!st||this.newCode===null){ warn.style.display="none"; return; }
    const info=lookupKeyInfo(st,this.newCode);
    const others=(info&&info.entries||[]).filter(e=>!this.binding||e.id!==this.binding.id);
    if(this.newCode!==this.binding.code&&others.length){
      const mods=[...new Set(others.map(e=>e.mod||"?"))];
      warn.innerHTML=escapeHtml(I18n.t("edit.warn_used").replace("{key}",KeyTables.name(this.newCode)))+
        "<br>"+mods.map(m=>`<span class="mini-mod">${escapeHtml(m)}</span>`).join("");
      warn.style.display="";
    }else{
      warn.style.display="none";
    }
  },

  async save(){
    if(!this.binding||this.newCode===null) return;
    try{
      await Api.editBinding(this.binding.id,this.newCode);
      showToast(I18n.t("edit.saved")+" — "+KeyTables.name(this.newCode),"success");
      this.close();
      await App.refreshAll(true);
    }catch(e){
      showToast(I18n.t("topbar.error")+": "+e.message,"error");
    }
  },

  close(){
    this.capturing=false;
    this._stopGamepadPolling();
    document.getElementById("edit-modal").classList.add("hidden");
  },
};
window.EditModal=EditModal;

// ==================== Ajustes (engranaje) ====================
const SettingsUI={
  open:false,
  close(){
    document.getElementById("settings-modal").classList.add("hidden");
    this.open=false;
  },
  async show(){
    const st=AppState.state;
    const cfg=st&&st.config||{};
    // Idiomas disponibles.
    try{
      const data=await Api.availableLanguages();
      const langSel=document.getElementById("settings-ui-language");
      const autoOpt=langSel.querySelector('option[value="auto"]');
      langSel.innerHTML="";
      langSel.appendChild(autoOpt);
      (data.languages||[]).forEach(l=>{
        const o=document.createElement("option");
        o.value=l.code;
        o.textContent=l.name+" ("+l.code+")";
        langSel.appendChild(o);
      });
      langSel.value=data.current||"auto";
    }catch(e){ console.error(e); }
    // Valores actuales.
    document.getElementById("settings-layout").value=cfg.layout_override||"auto";
    // Pista: layout detectado por Windows (para que el usuario sepa por que
    // "automatico" elige uno u otro, y pueda corregirlo si su teclado fisico
    // es distinto al que Windows tiene configurado).
    {
      const st2=AppState.state||{};
      const lay=st2.layout||{};
      const detName=((KB_LAYOUT_CATALOG[lay.detected]||{}).name)||lay.name||lay.detected||"—";
      const hint=document.getElementById("layout-detected");
      if(hint){
        hint.textContent=(lay.detected&&lay.detected!=="auto")?
          I18n.t("settings.layout_detected").replace("{name}",detName):"";
      }
    }
    const c=cfg.colors||{};
    document.getElementById("settings-c-neon").value=c.neon||"#00E5FF";
    document.getElementById("settings-c-keybg").value=c.key_bg||"#14171D";
    document.getElementById("settings-c-keytext").value=c.key_text||"#C9D4E3";
    document.getElementById("settings-c-used").value=c.used||"#3DDC84";
    document.getElementById("settings-c-warn").value=c.warn||"#FFB020";
    document.getElementById("settings-c-conflict").value=c.conflict||"#FF5C7A";
    document.getElementById("settings-c-ignored").value=c.ignored||"#A87BFF";
    document.getElementById("settings-glow").checked=cfg.glow!==false;
    document.getElementById("settings-threshold").value=cfg.red_threshold||3;
    document.getElementById("settings-deep-scan").checked=!!cfg.deep_scan;
    document.getElementById("settings-include-psc").checked=cfg.include_psc!==false;
    document.getElementById("settings-backups").checked=cfg.backups!==false;
    document.getElementById("settings-modal").classList.remove("hidden");
    this.open=true;
  },
  // Vista previa en vivo de los colores mientras se mueven.
  liveColors(){
    const colors={
      neon:document.getElementById("settings-c-neon").value,
      key_bg:document.getElementById("settings-c-keybg").value,
      key_text:document.getElementById("settings-c-keytext").value,
      used:document.getElementById("settings-c-used").value,
      warn:document.getElementById("settings-c-warn").value,
      conflict:document.getElementById("settings-c-conflict").value,
      ignored:document.getElementById("settings-c-ignored").value,
    };
    KeyboardWidget.applyColors(colors,document.getElementById("settings-glow").checked);
  },
  async apply(){
    const payload={
      layout_override:document.getElementById("settings-layout").value,
      colors:{
        neon:document.getElementById("settings-c-neon").value,
        key_bg:document.getElementById("settings-c-keybg").value,
        key_text:document.getElementById("settings-c-keytext").value,
        used:document.getElementById("settings-c-used").value,
        warn:document.getElementById("settings-c-warn").value,
        conflict:document.getElementById("settings-c-conflict").value,
        ignored:document.getElementById("settings-c-ignored").value,
      },
      glow:document.getElementById("settings-glow").checked,
      red_threshold:Math.max(2,parseInt(document.getElementById("settings-threshold").value,10)||3),
      deep_scan:document.getElementById("settings-deep-scan").checked,
      include_psc:document.getElementById("settings-include-psc").checked,
      backups:document.getElementById("settings-backups").checked,
    };
    try{
      const cfg=await Api.setConfig(payload);
      if(AppState.state) AppState.state.config=cfg;
      showToast(I18n.t("settings.applied"),"success");
      this.close();
      await App.refreshAll(true);
    }catch(e){
      showToast(I18n.t("topbar.error")+": "+e.message,"error");
    }
  },
  async resetColors(){
    try{
      const cfg=await Api.resetColors();
      if(AppState.state) AppState.state.config=cfg;
      KeyboardWidget.applyColors(cfg.colors,cfg.glow!==false);
      // Reflejar en los inputs.
      const c=cfg.colors||{};
      document.getElementById("settings-c-neon").value=c.neon;
      document.getElementById("settings-c-keybg").value=c.key_bg;
      document.getElementById("settings-c-keytext").value=c.key_text;
      document.getElementById("settings-c-used").value=c.used;
      document.getElementById("settings-c-warn").value=c.warn;
      document.getElementById("settings-c-conflict").value=c.conflict;
      document.getElementById("settings-c-ignored").value=c.ignored;
      document.getElementById("settings-glow").checked=cfg.glow!==false;
      showToast(I18n.t("settings.colors_reset"),"success");
    }catch(e){
      showToast(I18n.t("topbar.error")+": "+e.message,"error");
    }
  },
};
window.SettingsUI=SettingsUI;

// ==================== App principal ====================
const App={
  pollMs:3000,
  scanPollMs:500,   // sondeo rapido mientras escanea: la barra avanza en vivo
  pollTimer:null,
  heartbeatTimer:null,
  _lastStateHash:"",

  async init(){
    await I18n.init();
    await KeyTables.load();
    DevicesTab.init();
    ConflictsTab.init();
    IgnoredTab.init();
    DuplicatesTab.init();
    EditModal.init();
    this.bindTopbar();
    this.bindTabs();
    await this.refreshAll(true);
    this.startPolling();
    // Si el servidor nunca ha escaneado, pedir el primer escaneo.
    const st=AppState.state;
    if(st&&st.scan&&!st.scan.ever_scanned){
      try{ await Api.startScan(); }catch(e){}
    }
    document.addEventListener("i18n:changed",()=>{ this.refreshAll(true); });
  },

  bindTabs(){
    document.querySelectorAll(".tab").forEach(b=>{
      b.addEventListener("click",()=>this.switchTab(b.dataset.tab));
    });
  },

  bindTopbar(){
    document.getElementById("btn-rescan").addEventListener("click",async()=>{
      try{
        await Api.startScan();
        showToast(I18n.t("kb.scan_started"),"info");
      }catch(e){ showToast(I18n.t("topbar.error")+": "+e.message,"error"); }
    });
    document.getElementById("btn-settings").addEventListener("click",()=>SettingsUI.show());
    // La etiqueta del layout (topbar) abre Ajustes: acceso rapido para cambiar
    // de teclado cuando el autodetectado no coincide con el fisico.
    const layoutTag=document.getElementById("layout-tag");
    if(layoutTag){
      layoutTag.style.cursor="pointer";
      layoutTag.addEventListener("click",()=>SettingsUI.show());
    }
    document.getElementById("btn-save-settings").addEventListener("click",()=>SettingsUI.apply());
    document.getElementById("btn-reset-colors").addEventListener("click",()=>SettingsUI.resetColors());
    // Vista previa en vivo de colores.
    ["settings-c-neon","settings-c-keybg","settings-c-keytext","settings-c-used",
     "settings-c-warn","settings-c-conflict","settings-c-ignored"].forEach(id=>{
      document.getElementById(id).addEventListener("input",()=>SettingsUI.liveColors());
    });
    document.getElementById("settings-glow").addEventListener("change",()=>SettingsUI.liveColors());
    // Idioma en caliente.
    document.getElementById("settings-ui-language").addEventListener("change",async(e)=>{
      const lang=e.target.value;
      try{
        const data=await Api.setLanguage(lang);
        I18n.translations=data.strings||{};
        I18n.current=data.language||lang;
        I18n.apply();
        document.documentElement.lang=I18n.current;
        showToast(I18n.t("settings.lang_applied")||"Language changed","success");
        document.getElementById("settings-modal").classList.add("hidden");
      }catch(err){
        showToast((I18n.t("topbar.error")||"Error")+": "+err.message,"error");
      }
    });
    // Pause/resume auto-refresh.
    document.getElementById("refresh-toggle").addEventListener("click",()=>{
      AppState.paused=!AppState.paused;
      const dot=document.getElementById("refresh-dot");
      const label=document.getElementById("refresh-label");
      if(AppState.paused){
        dot.classList.add("off");
        label.textContent=I18n.t("topbar.autorefresh_off")||"Paused";
      }else{
        dot.classList.remove("off");
        label.textContent=I18n.t("topbar.autorefresh_on")||"On";
      }
    });
  },

  switchTab(n){
    document.querySelectorAll(".tab").forEach(b=>b.classList.remove("active"));
    document.querySelector(`[data-tab="${n}"]`).classList.add("active");
    document.querySelectorAll(".tab-panel").forEach(p=>p.classList.remove("active"));
    document.getElementById(`tab-${n}`).classList.add("active");
    // La barra de filtros y la leyenda solo aplican a las vistas de
    // dispositivo (teclado / raton / mando), no a la tabla de conflictos.
    const isDevice=(n==="keyboard"||n==="mouse"||n==="gamepad");
    document.getElementById("device-controls").style.display=isDevice?"":"none";
    document.getElementById("device-legend-wrap").style.display=isDevice?"":"none";
  },

  async refreshAll(force=false){
    try{
      const state=await Api.getState();
      AppState.state=state;
      const hash=JSON.stringify(state);
      if(!force&&hash===this._lastStateHash) return;
      this._lastStateHash=hash;
      DevicesTab.render(state);
      // La tabla de conflictos solo depende de los bindings, que estan
      // congelados durante el escaneo (la cache se reconstruye al final):
      // saltarla evita reconstruir cientos de filas a ritmo de sondeo
      // rapido (500 ms) cuando el unico cambio es la barra de progreso.
      if(!(state.scan&&state.scan.running)){
        ConflictsTab.render(state);
        IgnoredTab.render(state);
        DuplicatesTab.render(state);
      }
      this.hideReconnectOverlay();
    }catch(e){
      console.error("refreshAll error",e);
      this._fetchErrors=(this._fetchErrors||0)+1;
    }
  },

  startPolling(){
    this.stopPolling();
    const scanRunning=()=>!!(AppState.state&&AppState.state.scan&&AppState.state.scan.running);
    const tick=async()=>{
      if(!AppState.paused){
        try{ await this.refreshAll(); }catch(e){/* refreshAll ya registra el error */}
      }
      // Mientras escanea, sondeo rapido para que la barra de progreso
      // avance en vivo; en reposo se mantiene el ritmo habitual de 3 s.
      this.pollTimer=setTimeout(tick,scanRunning()?this.scanPollMs:this.pollMs);
    };
    this.pollTimer=setTimeout(tick,scanRunning()?this.scanPollMs:this.pollMs);
    // Heartbeat cada 30s: mantiene vivo el servidor (auto-shutdown a 5 min).
    this.heartbeatTimer=setInterval(()=>{
      fetch("/api/state",{method:"GET"}).catch(()=>{});
    },30000);
  },
  stopPolling(){
    if(this.pollTimer){clearTimeout(this.pollTimer);this.pollTimer=null;}
    if(this.heartbeatTimer){clearInterval(this.heartbeatTimer);this.heartbeatTimer=null;}
  },
  showReconnectOverlay(){ console.warn("Server disconnected"); },
  hideReconnectOverlay(){ this._fetchErrors=0; },
};
window.App=App;

// ==================== Arranque ====================
document.addEventListener("DOMContentLoaded",()=>{
  App.init();
});

</script>
</body>
</html>
'''


# ==================== CLASE DEL PLUGIN ====================

class ModKeyManagerPlugin(mobase.IPluginTool if mobase else object):
    """Plugin principal de ModKey Manager para MO2 (IPluginTool).

    Hereda toda la infraestructura de la plantilla: i18n, debug log,
    servidor HTTP en localhost con heartbeat y auto-shutdown.
    """

    _LANGUAGE_NAMES = {
        "en": "English", "es": "Español", "ru": "Русский",
        "de": "Deutsch", "fr": "Français", "it": "Italiano",
        "pt": "Português", "pl": "Polski", "ja": "日本語",
        "zh": "中文", "ko": "한국어",
    }

    # Mapa KLID (4 ultimos digitos = LANGID del layout activo de Windows) ->
    # id del catalogo universal de layouts (KB_LAYOUT_CATALOG en el JS).
    # Es la via "universal" de deteccion: cualquier layout de Windows conocido
    # se traduce a su teclado fisico correspondiente.
    _KLID_LAYOUTS = {
        # Ingles: US salvo UK/Irlanda (ISO).
        "0809": "uk", "1809": "uk",
        # Aleman / Suizo aleman.
        "0407": "de", "0C07": "de", "0807": "ch", "1007": "ch",
        # Frances / Frances Canada / Suizo frances (fisico suizo).
        "040C": "fr", "0C0C": "fr", "080C": "fr", "100C": "ch",
        "140C": "fr", "170C": "fr", "180C": "fr",
        # Italiano.
        "0410": "it", "0810": "it",
        # Espanol: Espana y Latinoamerica (todos los subidiomas es-419).
        "040A": "es", "0C0A": "es",
        "080A": "latam", "100A": "latam", "140A": "latam", "180A": "latam",
        "1C0A": "latam", "200A": "latam", "240A": "latam", "280A": "latam",
        "2C0A": "latam", "300A": "latam", "340A": "latam", "380A": "latam",
        "3C0A": "latam", "400A": "latam", "440A": "latam", "480A": "latam",
        "4C0A": "latam", "500A": "latam", "540A": "latam",
        # Portugues: Portugal / Brasil (ABNT2).
        "0816": "pt", "0416": "br",
        # Neerlandes.
        "0413": "nl", "0813": "nl",
        # Nordicos: sueco/finlandes, danes, noruego.
        "041D": "sv", "080D": "sv", "040B": "sv", "081D": "sv", "0406": "da",
        "0414": "no", "0814": "no",
        # Polaco (programisty = leyendas US en ISO).
        "0415": "pl",
        # Ruso / ucraniano.
        "0419": "ru", "0422": "ua",
        # Japones (JIS) / coreano / chino (fisico US).
        "0411": "jp", "0412": "kr",
        "0804": "us", "0404": "us", "0C04": "us", "1004": "us",
        # Ingles internacional (resto de variantes en-*): US.
        "0409": "us", "0C09": "us", "1009": "us", "1409": "us",
        "1C09": "us", "2009": "us", "2409": "us", "2809": "us", "2C09": "us",
        "3009": "us", "3409": "us", "3809": "us", "3C09": "us", "4009": "us",
        "4409": "us", "4809": "us", "4C09": "us",
    }

    # Idiomas de teclado que normalmente usan fisico ISO pero no tienen
    # entrada propia en el catalogo (fallback a "iso" generico).
    _ISO_FALLBACK_LANGS = {
        "0407", "040C",   # (por seguridad, si el mapa cambiara)
        "041B", "040E", "0424", "041A", "101A",   # eslovaco / hungaro /
        # esloveno / serbio / croata
        "0423", "0402", "041F", "0418", "0405", "0408", "0816",
    }

    # Valores validos de layout_override / layout efectivo (ids del catalogo).
    _LAYOUT_VALUES = (
        "auto", "us", "iso", "uk", "de", "ch", "fr", "it", "es", "latam",
        "pt", "br", "nl", "pl", "sv", "da", "no", "ru", "ua", "jp", "kr",
    )

    def __init__(self):
        mobase.IPluginTool.__init__(self)
        # Infraestructura (plantilla).
        self._organizer = None
        self._server = None
        self._server_thread = None
        self._server_port = None
        self._translations = {}
        self._language = "en"
        self._language_override = None
        self._debug_log_path = None
        self._debug_log_date = None
        self._last_heartbeat = None
        self._heartbeat_monitor_thread = None
        self._heartbeat_stop = threading.Event()
        # Logica propia del plugin.
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        self._state_lock = threading.RLock()
        self._scan_state = {
            "running": False, "phase": "idle", "index": 0, "total": 0,
            "current": "", "error": None, "ever_scanned": False,
            "files": 0, "bindings": 0,
        }
        self._scan_thread = None
        self._bindings = {}          # id -> binding dict
        self._next_bind_id = 1
        self._state_cache = None     # cache del estado para /api/state
        self._kb_info = None         # deteccion de teclado (cacheada)
        self._auto_scan_started = False
        self._mcm_ids = set()        # ids de control MCM (para mcm_settings)
        self._mcm_id_text = {}        # id -> texto descriptivo del control
        self._file_copies = {}        # v3.1.0: ruta relativa -> n.º de copias
        self._duplicates = []         # v3.2.0: teclas en 2+ archivos (pestana Duplicados)
        self._mod_prio = {}           # v3.2.0: mod -> prioridad MO2 (None = Overwrite)
        self._update_checker = None   # v2.2.0: comprobacion contra Nexus

    # ==================== Metodos requeridos por MO2 ====================

    def init(self, organizer):
        self._organizer = organizer
        self._debug_log("=" * 60)
        self._debug_log("[INIT] ModKey Manager init() llamado")
        self._debug_log(f"[INIT] basePath() = {organizer.basePath() if organizer else 'None'}")

        try:
            persisted = self._get_string_setting("ui_language_override", "")
            if persisted and persisted.lower() != "auto":
                self._language_override = persisted.lower()[:2]
        except Exception:
            pass

        self._load_config()
        self._load_translations()
        self._debug_log(f"[INIT] Language: {self._language} ({len(self._translations)} translations)")
        self._detect_keyboard()
        # v2.2.0: comprobacion automatica de actualizaciones contra la
        # pagina de Nexus del plugin (silenciosa si falla; ver _UpdateChecker
        # al final del archivo). Requiere estar logueado en Nexus desde MO2.
        try:
            if mobase is not None and organizer is not None:
                self._update_checker = _UpdateChecker(self, organizer)
                self._update_checker.start()
        except Exception:
            pass
        return True

    def name(self):
        return "ModKey Manager"

    def displayName(self):
        return self._tr("ModKey Manager")

    def tooltip(self):
        return self._tr("Visualize mod hotkeys on a neon keyboard, mouse and gamepad, detect conflicts and fix them")

    def description(self):
        return self._tr(
            "Visual hotkey conflict manager: scans MCM/SKSE/ini/psc configs of "
            "your active mods, highlights used and conflicting keys on an "
            "ANSI/ISO keyboard, mouse and gamepad, and lets you rebind or "
            "ignore conflicts directly from the plugin (with .bak backups)."
        )

    def author(self):
        return PLUGIN_AUTHOR

    def version(self):
        return PLUGIN_VERSION

    def isActive(self):
        return self._organizer is not None

    def settings(self):
        try:
            return [
                mobase.PluginSetting("auto_open_browser",
                    self._tr("Automatically open the browser when the plugin starts"), True),
                mobase.PluginSetting("web_server_port",
                    self._tr("Web server port (default 9088; 0 = auto-select from 9088-9098; if the port is taken, the next free one is used)"), DEFAULT_PORT),
                mobase.PluginSetting("ui_language_override",
                    self._tr("Web UI language override ('auto' = follow MO2's interface language, or 'en'/'es'/... to force one). Can also be changed at runtime from the plugin's settings gear."),
                    "auto"),
                mobase.PluginSetting("debug_enabled",
                    self._tr("Enable debug logging to modkeymanager_debug.txt (cleared on each MO2 restart)"),
                    False),
            ]
        except Exception:
            return []

    def icon(self):
        """Icono vectorial: cuadrado oscuro con borde y letra 'M' en neon."""
        ICON_TEXT = "M"
        ICON_BG = "#0B1220"
        ICON_BORDER = "#00E5FF"
        try:
            from PyQt5.QtGui import QPixmap, QPainter, QColor, QIcon, QFont, QPen
            from PyQt5.QtCore import QRect, Qt
            _AA = QPainter.Antialiasing
            _NoPen = Qt.NoPen
            _AlignCenter = Qt.AlignCenter
        except ImportError:
            try:
                from PyQt6.QtGui import QPixmap, QPainter, QColor, QIcon, QFont, QPen
                from PyQt6.QtCore import QRect, Qt
                _AA = QPainter.RenderHint.Antialiasing
                _NoPen = Qt.PenStyle.NoPen
                _AlignCenter = Qt.AlignmentFlag.AlignCenter
            except ImportError:
                return None
        pix = QPixmap(32, 32)
        pix.fill(QColor(0, 0, 0, 0))
        p = QPainter(pix)
        p.setRenderHint(_AA)
        p.setBrush(QColor(ICON_BG))
        p.setPen(QPen(QColor(ICON_BORDER), 2))
        p.drawRoundedRect(2, 2, 28, 28, 6, 6)
        p.setPen(QColor(ICON_BORDER))
        f = QFont()
        f.setBold(True)
        f.setPointSize(13)
        p.setFont(f)
        p.drawText(QRect(2, 2, 28, 28), _AlignCenter, ICON_TEXT)
        p.end()
        return QIcon(pix)

    def display(self):
        self._debug_log("[DISPLAY] display() called")
        try:
            if self._server is None:
                self._start_server()
                self._start_heartbeat_monitor()
            self._last_heartbeat = datetime.datetime.now()
            # Auto-escaneo la primera vez que se abre el plugin.
            if not self._auto_scan_started and self._organizer is not None:
                self._auto_scan_started = True
                self._start_scan_async()
            if self._server_port is not None:
                url = f"http://127.0.0.1:{self._server_port}/"
                self._debug_log(f"[DISPLAY] Opening browser: {url}")
                try:
                    if self._get_bool_setting('auto_open_browser', True):
                        webbrowser.open(url)
                except Exception:
                    pass
        except Exception as e:
            self._debug_log(f"[DISPLAY] Error: {e}")

    def setParentWidget(self, widget):
        pass

    # ==================== Helpers de settings ====================

    def _get_setting(self, key, default=None):
        if self._organizer is None:
            return default
        try:
            val = self._organizer.pluginSetting(self.name(), key)
            return val if val is not None else default
        except Exception:
            return default

    def _get_bool_setting(self, key, default=False):
        val = self._get_setting(key, default)
        if isinstance(val, bool): return val
        if isinstance(val, str): return val.strip().lower() in ('true', '1', 'yes', 'on')
        if isinstance(val, (int, float)): return bool(val)
        return default

    def _get_int_setting(self, key, default=0):
        val = self._get_setting(key, default)
        try:
            return int(val)
        except (ValueError, TypeError):
            return default

    def _get_string_setting(self, key, default=''):
        val = self._get_setting(key, default)
        return str(val) if val is not None else default

    # ==================== Debug log (plantilla) ====================

    def _debug_log(self, message):
        if not self._get_bool_setting('debug_enabled', False):
            if self._debug_log_path is None and self._organizer is not None:
                try:
                    p = Path(self._organizer.basePath()) / f"{PLUGIN_PREFIX}_debug.txt"
                    if p.exists() and p.stat().st_size == 0:
                        p.unlink()
                except Exception:
                    pass
            return
        try:
            if self._debug_log_path is None:
                if self._organizer is not None:
                    self._debug_log_path = Path(self._organizer.basePath()) / f"{PLUGIN_PREFIX}_debug.txt"
                else:
                    return
            if self._debug_log_date is None:
                try:
                    self._debug_log_path.write_text("", encoding="utf-8")
                except Exception:
                    pass
                try:
                    for old in self._debug_log_path.parent.glob(f"{PLUGIN_PREFIX}_debug_*.txt"):
                        old.unlink()
                except Exception:
                    pass
                self._debug_log_date = 'session-active'
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            with open(self._debug_log_path, 'a', encoding='utf-8') as f:
                f.write(f"[{ts}] {message}\n")
        except Exception:
            pass

    # ==================== i18n (plantilla) ====================

    def _tr(self, text):
        if not self._translations and not getattr(self, '_tr_lazy_done', False):
            self._tr_lazy_done = True
            try:
                self._load_translations()
            except Exception:
                pass
        if self._translations and text in self._translations:
            return self._translations[text]
        return text

    def _detect_language(self):
        if self._language_override:
            return self._language_override
        if self._organizer is not None:
            for sn in ['language', 'locale', 'Settings\\language']:
                try:
                    val = self._organizer.setting(sn)
                    if val and isinstance(val, str):
                        lang = val.lower()[:2]
                        if len(lang) == 2 and lang.isalpha():
                            return lang
                except Exception:
                    continue
        try:
            if self._organizer is not None:
                ini_path = Path(self._organizer.basePath()) / "ModOrganizer.ini"
                if ini_path.exists():
                    cfg = configparser.ConfigParser()
                    cfg.read(ini_path, encoding='utf-8')
                    for sec in ['Settings', 'General']:
                        if sec in cfg:
                            for k in ['language', 'locale']:
                                if k in cfg[sec]:
                                    lang = cfg[sec][k].strip().lower()[:2]
                                    if len(lang) == 2 and lang.isalpha():
                                        return lang
        except Exception:
            pass
        try:
            # locale.getdefaultlocale() esta deprecado desde Python 3.11 y se
            # eliminara en 3.15: MO2 2.5.x ya trae Python 3.11 y escribia un
            # DeprecationWarning al log de los usuarios (reportado con MO2
            # 2.5.2). Reemplazo sin deprecar:
            #  - Windows: GetUserDefaultLocaleName via ctypes (es lo que
            #    getdefaultlocale hacia internamente). Devuelve "es-ES" con
            #    guion; se normaliza a guion bajo.
            #  - Otros SO (Wine/Linux): variables LC_ALL/LC_MESSAGES/LANG.
            #  - Python < 3.11: la llamada clasica, que alli no avisa.
            loc = ''
            if sys.platform.startswith('win'):
                try:
                    import ctypes
                    buf = ctypes.create_unicode_buffer(85)
                    if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
                        loc = buf.value or ''
                except Exception:
                    loc = ''
            if not loc:
                loc = (os.environ.get('LC_ALL')
                       or os.environ.get('LC_MESSAGES')
                       or os.environ.get('LANG')
                       or '')
            if not loc and sys.version_info < (3, 11):
                import locale
                loc = locale.getdefaultlocale()[0] or ''
            loc = (loc or '').replace('-', '_')
            if loc:
                lang = loc.split('_')[0].lower()
                if len(lang) == 2 and lang.isalpha():
                    return lang
        except Exception:
            pass
        return "en"

    def _find_translation_file(self, lang):
        filename = f"{PLUGIN_PREFIX}_{lang}.json"
        candidates = []
        try: candidates.append(Path.cwd() / "translations" / filename)
        except Exception: pass
        try:
            if self._organizer: candidates.append(Path(self._organizer.basePath()) / "translations" / filename)
        except Exception: pass
        try: candidates.append(Path(__file__).resolve().parent / "translations" / filename)
        except Exception: pass
        try: candidates.append(Path(__file__).resolve().parent.parent / "translations" / filename)
        except Exception: pass
        for c in candidates:
            try:
                if c.exists() and c.stat().st_size > 2:
                    return c
            except Exception:
                continue
        return None

    def _load_translations(self):
        lang = self._detect_language()
        tr_file = self._find_translation_file(lang)
        if tr_file is None and lang != "en":
            tr_file = self._find_translation_file("en")
        if tr_file is None:
            self._translations = self._builtin_strings()
            self._language = "en"
            return
        try:
            with open(tr_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                merged = self._builtin_strings()
                merged.update(data)
                self._translations = merged
                self._language = lang
        except Exception:
            self._translations = self._builtin_strings()
            self._language = "en"

    @staticmethod
    def _builtin_strings():
        return {"ModKey Manager": "ModKey Manager"}

    def _list_available_languages(self):
        seen = {}
        search_dirs = []
        try: search_dirs.append(Path.cwd() / "translations")
        except Exception: pass
        try:
            if self._organizer: search_dirs.append(Path(self._organizer.basePath()) / "translations")
        except Exception: pass
        try: search_dirs.append(Path(__file__).resolve().parent / "translations")
        except Exception: pass
        try: search_dirs.append(Path(__file__).resolve().parent.parent / "translations")
        except Exception: pass
        for d in search_dirs:
            try:
                if not d.exists(): continue
                for f in d.iterdir():
                    if not f.is_file(): continue
                    name = f.name
                    if not name.startswith(f"{PLUGIN_PREFIX}_"): continue
                    if not name.endswith(".json"): continue
                    code = name[len(PLUGIN_PREFIX)+1:-len(".json")].lower()
                    if len(code) != 2 or not code.isalpha(): continue
                    if code in seen: continue
                    if f.stat().st_size <= 2: continue
                    seen[code] = self._LANGUAGE_NAMES.get(code, code.upper())
            except Exception:
                continue
        return sorted(seen.items())

    def _set_language_override(self, lang):
        if not lang or lang.lower() == "auto":
            self._language_override = None
            to_persist = "auto"
        else:
            lang = lang.lower().strip()[:2]
            if len(lang) != 2 or not lang.isalpha():
                return False
            self._language_override = lang
            to_persist = lang
        try:
            if self._organizer is not None:
                self._organizer.setPluginSetting(self.name(), "ui_language_override", to_persist)
        except Exception:
            pass
        self._load_translations()
        self._debug_log(f"[LANG] Override set to: {to_persist} (effective: {self._language})")
        return True

    # ==================== Config del usuario ====================

    def _config_path(self):
        try:
            return Path(self._organizer.basePath()) / f"{PLUGIN_PREFIX}_config.json"
        except Exception:
            return Path.cwd() / f"{PLUGIN_PREFIX}_config.json"

    def _load_config(self):
        """Carga modkeymanager_config.json haciendo merge con los defaults
        (asi aparecen claves nuevas si se anaden en futuras versiones)."""
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        try:
            p = self._config_path()
            if p.exists():
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        if k == "colors" and isinstance(v, dict):
                            cfg["colors"].update(v)
                        elif k in cfg:
                            cfg[k] = v
        except Exception:
            pass
        # Saneado minimo.
        if cfg.get("layout_override") not in self._LAYOUT_VALUES:
            cfg["layout_override"] = "auto"
        try:
            cfg["red_threshold"] = max(2, min(20, int(cfg.get("red_threshold", 3))))
        except Exception:
            cfg["red_threshold"] = 3
        cfg["ignored_keys"] = [c for c in cfg.get("ignored_keys", [])
                               if isinstance(c, int) and MIN_KEY_CODE <= c <= MAX_KEY_CODE]
        # v3.2.0: saneado + dedupe (conservando el orden) de las listas
        # de ignorados nuevas.
        cfg["ignored_entries"] = list(dict.fromkeys(
            f for f in cfg.get("ignored_entries", [])
            if isinstance(f, str) and f.strip()))
        cfg["ignored_mods"] = list(dict.fromkeys(
            m for m in cfg.get("ignored_mods", [])
            if isinstance(m, str) and m.strip()))
        if cfg.get("gamepad_style") not in ("xbox", "ps"):
            cfg["gamepad_style"] = "xbox"
        self._config = cfg
        return cfg

    def _save_config(self):
        try:
            p = self._config_path()
            tmp = p.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=2, ensure_ascii=False)
            os.replace(str(tmp), str(p))
        except Exception as e:
            self._debug_log(f"[CONFIG] Error guardando: {e}")

    # ==================== Deteccion de teclado (Windows) ====================

    def _detect_keyboard(self):
        """Mejor esfuerzo: layout activo de Windows via GetKeyboardLayoutName
        + registro, traducido al catalogo universal de layouts. Fuera de
        Windows, devuelve el default (US ANSI)."""
        if self._kb_info is not None:
            return self._kb_info
        info = {"variant": "us", "name": "", "klid": "", "type_id": 0, "fn_keys": 0}
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(16)
            if ctypes.windll.user32.GetKeyboardLayoutNameW(buf):
                klid = buf.value.strip()
                info["klid"] = klid
                try:
                    import winreg
                    rk = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                        "SYSTEM\\CurrentControlSet\\Control\\Keyboard Layouts\\" + klid)
                    info["name"] = winreg.QueryValueEx(rk, "Layout Text")[0]
                    winreg.CloseKey(rk)
                except Exception:
                    pass
            try:
                info["type_id"] = int(ctypes.windll.user32.GetKeyboardType(0))
                info["fn_keys"] = int(ctypes.windll.user32.GetKeyboardType(2))
            except Exception:
                pass
            # Teclados japoneses (tipo 7 de GetKeyboardType) = JIS.
            lang = klid[-4:].upper() if len(klid) >= 4 else ""
            if info["type_id"] == 7:
                info["variant"] = "jp"
            elif lang in self._KLID_LAYOUTS:
                info["variant"] = self._KLID_LAYOUTS[lang]
            elif lang in self._ISO_FALLBACK_LANGS:
                info["variant"] = "iso"
            else:
                # Desconocido (o Windows sin KLID, p. ej. fuera de Windows):
                # ANSI-US es el default mas extendido.
                info["variant"] = "us"
        except Exception:
            pass
        self._kb_info = info
        self._debug_log(f"[KBD] Deteccion: {info}")
        return info

    def _effective_layout(self):
        ov = self._config.get("layout_override", "auto")
        if ov in self._LAYOUT_VALUES and ov != "auto":
            return ov
        return self._detect_keyboard().get("variant", "us")

    # ==================== Escaneo ====================

    def _overwrite_path(self):
        """Ruta absoluta de la carpeta Overwrite, con respaldos defensivos.

        MO2 normalmente devuelve una ruta absoluta valida via
        overwritePath(), pero nos protegemos contra rutas relativas o
        instancias con rutas personalizadas: se prueban, en orden,
        overwritePath() tal cual (si es absoluta), unida a basePath(),
        absolutizada contra el cwd y, por ultimo, basePath()/overwrite."""
        cands = []
        try:
            p = self._organizer.overwritePath()
            if p:
                if os.path.isabs(p):
                    cands.append(p)
                else:
                    try:
                        base = self._organizer.basePath()
                        if base:
                            cands.append(os.path.join(base, p))
                    except Exception:
                        pass
                    cands.append(os.path.abspath(p))
        except Exception:
            pass
        try:
            base = self._organizer.basePath()
            if base:
                cands.append(os.path.join(base, "overwrite"))
        except Exception:
            pass
        for c in cands:
            try:
                if c and os.path.isdir(c):
                    return os.path.abspath(c)
            except Exception:
                continue
        return None

    def _get_mod(self, mod_name):
        """Objeto de un mod por su nombre, o None si no existe.

        MO2 2.5.2 marca IOrganizer::getMod como DEPRECADA y cada llamada
        deja un aviso "[deprecated] getMod ..." en el registro de MO2
        (reportado por subirs; el desarrollo actual de MO2 ya la ha
        eliminado de la interfaz). La via oficial es IModList::getMod, o
        sea organizer.modList().getMod(). v3.3.0: el respaldo obsoleto se
        ha ELIMINADO por completo (el autor seguia viendo el aviso en su
        log): se usa exclusivamente modList().getMod(), y si modList()
        falla o no existe se devuelve None (nunca la llamada antigua).
        """
        try:
            ml = self._organizer.modList()
            if ml is not None:
                return ml.getMod(mod_name)
        except Exception:
            pass
        return None

    def _mod_path(self, mod_name):
        """Ruta absoluta de la carpeta de un mod (o Overwrite)."""
        try:
            if mod_name == "Overwrite":
                return self._overwrite_path()
            mod = self._get_mod(mod_name)
            if mod is None:
                return None
            p = mod.absolutePath()
            return p if p and os.path.isdir(p) else None
        except Exception:
            return None

    def _active_mods(self):
        """Lista de mods activos del perfil actual (incluye Overwrite).

        OJO: la API de MO2 (IModList.allModsByProfilePriority) EXCLUYE
        deliberadamente el pseudo-mod Overwrite (ModList::allModsByProfile-
        Priority lo filtra con !modInfo->isOverwrite(), ver el codigo fuente
        de MO2) y ademas su estado es ESSENTIAL, no ACTIVE, asi que tampoco
        pasaria el filtro de mods activos. Como muchos mods (MCM Helper,
        FO4 MCM, SkyUI) guardan configuraciones en Overwrite, se anade a
        mano al final de la lista (deduplicado por si una version futura
        de la API llegara a incluirlo)."""
        if self._organizer is None:
            return []
        out = []
        try:
            ml = self._organizer.modList()
            for m in ml.allModsByProfilePriority():
                try:
                    if mobase is not None:
                        if not (ml.state(m) & mobase.ModState.ACTIVE):
                            continue
                    out.append(m)
                except Exception:
                    continue
        except Exception:
            pass
        if "Overwrite" not in out:
            out.append("Overwrite")
        return out

    def _mod_priorities(self, mods):
        """v3.2.0: numero de prioridad de cada mod (el de la columna
        izquierda de MO2, 1..n donde n GANA los conflictos de archivos).

        Se usa la API real del perfil (IProfile.modPriority) cuando esta
        disponible: devuelve el numero exacto que MO2 muestra en su
        interfaz (que puede tener huecos por mods desinstalados). Si no
        esta disponible, se aproxima con la posicion en la lista de mods
        activos (valida mientras no haya inactivos intercalados).
        Overwrite no tiene numero (esta por encima de todos) -> None; la
        UI lo muestra como "Maxima"."""
        out = {}
        prof = None
        try:
            prof = self._organizer.profile()
        except Exception:
            prof = None
        for i, m in enumerate(mods):
            if m == "Overwrite":
                out[m] = None
                continue
            p = None
            if prof is not None:
                try:
                    v = prof.modPriority(m)
                    if isinstance(v, int) and v >= 0:
                        p = v
                except Exception:
                    p = None
            if p is None:
                p = i + 1   # aproximacion por posicion (prioridad ascendente)
            out[m] = p
        return out

    def _scan_progress(self, idx, total, current):
        with self._state_lock:
            self._scan_state["index"] = idx
            self._scan_state["total"] = total
            self._scan_state["current"] = current

    def _start_scan_async(self):
        with self._state_lock:
            if self._scan_state.get("running"):
                return False
            self._scan_state.update({
                "running": True, "phase": "scanning", "error": None,
                "index": 0, "total": 0, "current": "", "files": 0, "bindings": 0,
            })
        self._scan_thread = threading.Thread(target=self._run_scan, daemon=True)
        self._scan_thread.start()
        return True

    def _run_scan(self):
        try:
            mods = self._active_mods()
            mod_prio = self._mod_priorities(mods)   # v3.2.0: prioridad MO2
            scanner = HotkeyScanner(
                deep_scan=bool(self._config.get("deep_scan", False)),
                include_psc=bool(self._config.get("include_psc", True)),
                progress_cb=self._scan_progress,
            )
            with self._state_lock:
                self._bindings = {}
                self._next_bind_id = 1
                # v3.2.0: la pestana "Duplicados" (teclas asignadas en 2+
                # archivos) se calcula en _rebuild_state_cache_locked a
                # partir de los bindings efectivos, asi respeta las reglas
                # de ignorar y se actualiza en vivo al ignorar/restaurar.
                self._duplicates = []
                # v3.2.0: prioridad MO2 de cada mod (numero de la columna
                # izquierda; Overwrite = None, por encima de todos), para
                # marcar la copia que gana cada conflicto de tecla.
                self._mod_prio = dict(mod_prio)
                self._scan_state["total"] = len(mods)
            # ---- Fase 0 (v2.3.0): sombreado del sistema de archivos
            # virtual de MO2. Si el mismo archivo (misma ruta relativa)
            # existe en varios mods activos, el juego solo ve la copia del
            # mod con MAYOR prioridad: el mas abajo en la lista de mods de
            # MO2 (Overwrite esta por encima de todos). _active_mods() ya
            # devuelve los mods en ese orden (prioridad ascendente, con
            # Overwrite al final), asi que para cada ruta relativa basta
            # con quedarse con la ULTIMA copia encontrada. Antes se
            # parseaban todas las copias y los atajos de archivos
            # sobrescritos seguian apareciendo en el teclado (caso
            # Arvaetar: mods vacios al final de la lista para conservar
            # ajustes propios al actualizar el mod original).
            effective = {}   # ruta relativa normalizada -> (mod, abs, rel, diferido)
            all_copies = {}  # v3.2.0: rn -> [(mod, abs, rel, diferido)] por prioridad ASC
            total_candidates = 0
            for m in mods:
                path = self._mod_path(m)
                if not path:
                    continue
                for abs_p, rel_p, deferred in scanner.collect_scan_files(path):
                    total_candidates += 1
                    rn = rel_p.replace("\\", "/").lower()
                    effective[rn] = (m, abs_p, rel_p, deferred)
                    # v3.2.0: inventario de TODAS las copias de cada ruta
                    # (para la pestana "Duplicados"). Dentro de un mismo mod
                    # una ruta es unica; por robustez, una repeticion dentro
                    # del mismo mod reemplaza a la anterior.
                    lst = all_copies.setdefault(rn, [])
                    if lst and lst[-1][0] == m:
                        lst[-1] = (m, abs_p, rel_p, deferred)
                    else:
                        lst.append((m, abs_p, rel_p, deferred))
            copies = {rn: len(lst) for rn, lst in all_copies.items()}
            per_mod = {}
            for m, abs_p, rel_p, deferred in effective.values():
                per_mod.setdefault(m, []).append((abs_p, rel_p, deferred))
            # Contador de copias por archivo (v3.1.0): se expone junto al
            # nombre del archivo en la UI ("xN" con tooltip) para que se
            # vea cuando un mismo archivo existe en varios mods activos y
            # el mostrado es la copia que el juego usa de verdad.
            self._file_copies = copies
            shadowed = total_candidates - len(effective)
            if shadowed:
                self._debug_log(
                    f"[SCAN] {shadowed} archivo(s) con copia sombreada por un "
                    f"mod de mayor prioridad: se ignora la copia perdedora "
                    f"(el juego nunca la ve)")
            # ---- Fase 1: parseo, solo de las copias efectivas. ----
            for i, m in enumerate(mods):
                with self._state_lock:
                    if self._scan_state.get("cancelled"):
                        break
                    self._scan_state["index"] = i
                    self._scan_state["current"] = m
                files = per_mod.get(m)
                if not files:
                    continue
                found = scanner.scan_files(m, files)
                if found:
                    with self._state_lock:
                        for b in found:
                            b["id"] = "b%d" % self._next_bind_id
                            self._next_bind_id += 1
                            self._bindings[b["id"]] = b
            # Fase 2: los mcm_settings diferidos ya pueden resolverse con el
            # indice completo de ids de control MCM.
            with self._state_lock:
                self._scan_state["phase"] = "resolving"
            deferred = scanner.process_deferred_files()
            if deferred:
                with self._state_lock:
                    for b in deferred:
                        b["id"] = "b%d" % self._next_bind_id
                        self._next_bind_id += 1
                        self._bindings[b["id"]] = b
            self._mcm_ids = set(scanner.mcm_ids)
            self._mcm_id_text = dict(scanner.mcm_id_text)
            # (v3.2.0: aqui existia la "fase 2.5", que parseaba cada copia
            # de los archivos repetidos por RUTA para la pestana
            # Duplicados. Esa vista se rediseño: ahora la pestana muestra
            # las TECLAS asignadas en 2+ archivos y se construye en
            # _rebuild_state_cache_locked a partir de los bindings
            # efectivos, respetando las reglas de ignorar. La version
            # original por ruta se conserva en el documento reutilizable
            # "Pestana_DuplicadosVFS_reutilizable.md".)
            # ---- Fase 3 (v3.1.0): sombreado a NIVEL DE VARIABLE entre
            # pares defaultX.ini / X.ini (feedback de Arvaetar). Algunos
            # mods SKSE traen un defaultsettings.ini con los valores de
            # fabrica y un settings.ini que su plugin lee ENCIMA, variable
            # a variable: son ARCHIVOS distintos, asi que el sombreado por
            # ruta de la fase 0 no les aplica y sin esto la tecla por
            # defecto seguiria apareciendo aunque el usuario la haya
            # cambiado en settings.ini. Regla: si el archivo "real"
            # efectivo define la MISMA variable (misma seccion y nombre,
            # como lee la API de ini de Windows), el binding del archivo
            # default se descarta; las variables que SOLO estan en el
            # default siguen contando (esas si estan activas). El par se
            # busca entre los archivos EFECTIVOS y a traves de mods: el
            # settings.ini del usuario (en su mod de override) invalida el
            # defaultsettings.ini del mod original, que es lo que el juego
            # hace de verdad.
            var_removed = 0
            try:
                by_name = {}   # (directorio, nombre) -> ruta normalizada
                for rn, tup in effective.items():
                    p = PurePosixPath(rn)
                    by_name[(str(p.parent), p.name)] = rn
                for rn, tup in list(effective.items()):
                    p = PurePosixPath(rn)
                    sib = HotkeyScanner.default_sibling_name(p.name)
                    if not sib:
                        continue
                    real_rn = by_name.get((str(p.parent), sib))
                    if not real_rn or real_rn == rn:
                        continue
                    dm, d_abs, d_rel, d_def = tup
                    rm, r_abs, r_rel, r_def = effective[real_rn]
                    d_ext = os.path.splitext(d_abs)[1].lower()
                    r_ext = os.path.splitext(r_abs)[1].lower()
                    if d_def or r_def or d_ext != r_ext \
                            or d_ext not in HotkeyScanner.INI_LIKE_EXTS:
                        continue
                    names = HotkeyScanner.collect_ini_names(r_abs)
                    if not names:
                        continue
                    secs = HotkeyScanner.ini_section_at_lines(d_abs)
                    with self._state_lock:
                        drop = []
                        for bid, b in self._bindings.items():
                            if b.get("mod") != dm \
                                    or b["file"].replace("\\", "/").lower() != rn:
                                continue
                            sec = secs.get(b.get("line", 0), "")
                            if (sec, str(b.get("action", "")).lower()) in names:
                                drop.append(bid)
                        for bid in drop:
                            del self._bindings[bid]
                            var_removed += 1
            except Exception as e:
                self._debug_log(f"[SCAN] Sombreado por variable: error ({e})")
            if var_removed:
                self._debug_log(
                    f"[SCAN] {var_removed} binding(s) descartado(s): la "
                    f"variable esta redefinida en el settings.ini efectivo "
                    f"(el valor del defaultsettings.ini no esta activo)")
            with self._state_lock:
                self._scan_state["files"] = scanner.files_scanned
                self._scan_state["bindings"] = len(self._bindings)
                self._scan_state["ever_scanned"] = True
                self._scan_state["phase"] = "done"
                self._rebuild_state_cache_locked()
            self._debug_log(f"[SCAN] Terminado: {len(self._bindings)} bindings, "
                            f"{scanner.files_scanned} archivos con binds")
        except Exception as e:
            self._debug_log(f"[SCAN] Error: {e}")
            with self._state_lock:
                self._scan_state["error"] = str(e)
                self._scan_state["phase"] = "error"
        finally:
            with self._state_lock:
                self._scan_state["running"] = False
                # Refrescar la cache para que la UI vea running=False.
                if self._state_cache is not None:
                    self._rebuild_state_cache_locked()

    # ==================== Estado para la UI ====================

    def _public_binding(self, b):
        return {
            "id": b["id"], "mod": b.get("mod"), "action": b.get("action"),
            "file": b.get("file"), "line": b.get("line"),
            "editable": bool(b.get("editable")), "kind": b.get("kind", "dx"),
            "raw": b.get("raw_value"), "hardcoded": bool(b.get("hardcoded")),
            "source": b.get("source"), "comment": b.get("comment"),
            # Huella estable para ignorar la entrada desde la UI (v3.2.0).
            "fp": binding_fingerprint(b.get("mod"), b.get("file"), b.get("action")),
            "copies": self._file_copies.get(
                str(b.get("file") or "").replace("\\", "/").lower(), 1),
        }

    def _hidden_summary(self, b):
        """Resumen compacto de un binding oculto por una regla de ignorar
        (v3.2.0, pestana Ignorados): tecla, accion, archivo y formato.
        Sirve para mostrar QUE esta ocultando cada regla al hacer clic en
        el contador "N atajos ocultos"."""
        return {
            "mod": b.get("mod"),
            "code": b.get("code"), "action": b.get("action"),
            "file": b.get("file"), "kind": b.get("kind", "dx"),
            "raw": b.get("raw_value"),
        }

    def _rebuild_state_cache_locked(self):
        """Reconstruye self._state_cache (requiere _state_lock tomado).
        Los bindings se agrupan por dispositivo:
          - keyboard.keys : codigos DX de teclado (< 256)
          - mouse.keys    : codigos DX de raton (256-265)
          - gamepad.keys  : codigos DX de mando (266-281)
          - keyboard.others : bindings VK sin equivalente DX (raro) y
            codigos fuera de tabla, mostrados como chips sueltos.
        v3.2.0: las entradas ignoradas (por huella) y los mods ignorados
        se filtran ANTES de agrupar: no encienden teclas, no cuentan en
        estadisticas, no aparecen en conflictos ni en el desplegable de
        mods. La pestana "Ignorados" recibe 'ignored_list' con el estado
        de cada regla (cuantos atajos oculta y si sigue teniendo efecto)
        y, desde v3.2.0, tambien 'hidden_list': la lista de atajos que
        cada regla esta ocultando (tecla, accion y archivo), para poder
        verlos desde la propia pestana haciendo clic en el contador.
        La pestana "Duplicados" recibe 'duplicates': las TECLAS asignadas
        en 2+ archivos de configuracion (una fila por archivo, con la
        copia que gana el conflicto marcada por prioridad MO2), tambien
        respetando las reglas de ignorar.
        Debajo del teclado, la vista "Combinaciones detectadas"
        (v3.3.0, EXPERIMENTAL) recibe 'combos': pares modificador+tecla
        reconocidos por los detectores del registro COMBO_DETECTORS (hoy
        solo el patron de variable iModifierKey), tambien sobre bindings
        efectivos y respetando las reglas de ignorar.
        """
        ignored_mods = set(self._config.get("ignored_mods", []))
        ignored_entries = set(self._config.get("ignored_entries", []))
        keys = {}
        mouse_keys = {}
        pad_keys = {}
        others = {}
        mods_count = {}
        # v3.2.0: por regla, la LISTA de atajos ocultos (no solo el
        # contador): {code, action, file, kind, raw} de cada binding que
        # la regla esta silenciando, para mostrarlos en la pestana
        # Ignorados al hacer clic en "N atajos ocultos".
        hidden_by_mod = {m: [] for m in ignored_mods}
        # huella -> [atajos ocultos por esta regla]
        hidden_by_fp = {}
        # v3.2.0 (pestana Duplicados): tecla -> {(mod, archivo): resumen}.
        # Una tecla es "duplicada" cuando 2+ ARCHIVOS distintos la asignan
        # (del mismo mod o de mods distintos). Se llena ya filtrado por
        # las reglas de ignorar: lo oculto no genera duplicados.
        dup_by_code = {}
        # v3.3.0 (combinaciones, experimental): bindings EFECTIVOS por
        # (mod, archivo), la entrada de los detectores COMBO_DETECTORS.
        effective_by_file = {}
        for b in self._bindings.values():
            # Orden de las reglas: el mod entero subsume a la entrada (si
            # se ignora el mod, sus entradas no llegan a evaluarse).
            if b["mod"] in ignored_mods:
                hidden_by_mod[b["mod"]].append(self._hidden_summary(b))
                continue
            fp = binding_fingerprint(b.get("mod"), b.get("file"), b.get("action"))
            if fp in ignored_entries:
                hidden_by_fp.setdefault(fp, []).append(self._hidden_summary(b))
                continue
            # v3.2.0: alimentar el inventario de duplicados por tecla
            # (una entrada por archivo, agregando las variables que en
            # ese archivo usan esta tecla).
            files_map = dup_by_code.setdefault(b["code"], {})
            fk = (b["mod"], str(b.get("file") or ""))
            finfo = files_map.get(fk)
            if finfo is None:
                files_map[fk] = {
                    "abs": b.get("abs"), "actions": [b.get("action")],
                    "hardcoded": bool(b.get("hardcoded")),
                }
            else:
                finfo["actions"].append(b.get("action"))
                finfo["hardcoded"] = finfo["hardcoded"] and bool(b.get("hardcoded"))
            # Combo de alimentacion de los detectores (experimental).
            effective_by_file.setdefault(
                (b["mod"], str(b.get("file") or "")), []).append(b)
            code = b["code"]
            if b.get("kind") == "vk_only" or code not in DX_CODES:
                target = others
            elif code < 256:
                target = keys
            elif code <= 265:
                target = mouse_keys
            else:
                target = pad_keys
            cs = str(code)
            if cs not in target:
                target[cs] = {"count": 0, "entries": []}
            target[cs]["count"] += 1
            target[cs]["entries"].append(self._public_binding(b))
            mods_count[b["mod"]] = mods_count.get(b["mod"], 0) + 1
        # ---- Combinaciones detectadas (v3.3.0, EXPERIMENTAL): pares
        # modificador+tecla por patron de guardado. Los detectores viven
        # en el registro COMBO_DETECTORS (hoy solo el patron iModifierKey);
        # un detector que reviente no rompe el resto de la vista.
        combos = []
        for detector in COMBO_DETECTORS:
            try:
                combos.extend(detector(effective_by_file))
            except Exception as e:
                self._debug_log(f"[COMBOS] detector {detector.__name__} "
                                f"fallo: {e}")
        # Orden estable global (mod, archivo, tecla, variable).
        combos.sort(key=lambda r: (str(r["mod"]).lower(),
                                   str(r["file"]).lower(),
                                   r.get("base_code") or 0,
                                   str(r.get("base_var")).lower()))
        # ---- Pestana "Duplicados" (v3.2.0): teclas asignadas en 2+
        # archivos de configuracion. Una fila por archivo: mod (carpeta),
        # archivo, prioridad MO2, variables que usan la tecla en ese
        # archivo y cual copia gana el conflicto: la del mod con MAYOR
        # prioridad (Overwrite por encima de todos; a igual prioridad,
        # p. ej. dos archivos del mismo mod, todas las copias del maximo
        # cuentan como ganadoras porque el juego lee ambas). Se basa en
        # los bindings EFECTIVOS (ya filtrados por sombreado VFS y por
        # variable) y respeta las reglas de ignorar.
        def _prio_key(r):
            p = r.get("priority")
            return (1, 0) if p is None else (0, p)

        duplicates = []
        for code, files_map in dup_by_code.items():
            if len(files_map) < 2:
                continue
            rows = []
            for (mod, file), finfo in files_map.items():
                rows.append({
                    "mod": mod, "file": file,
                    # Ruta absoluta de ESTA copia (boton "Abrir ubicacion"
                    # por fila; cada archivo vive en la carpeta de su mod).
                    "path": finfo["abs"],
                    "priority": self._mod_prio.get(mod),
                    "actions": sorted({str(a) for a in finfo["actions"] if a}),
                    "hardcoded": finfo["hardcoded"],
                    "winner": False,
                })
            top = max(_prio_key(r) for r in rows)
            for r in rows:
                r["winner"] = _prio_key(r) == top
            # Ganadoras primero; a igualdad, prioridad descendente y luego
            # nombre de archivo (orden estable entre escaneos).
            rows.sort(key=lambda r: (0 if r["winner"] else 1,
                                     tuple(-x for x in _prio_key(r)),
                                     str(r["file"]).lower()))
            duplicates.append({"code": code, "count": len(rows),
                               "rows": rows})
        # Las teclas con mas archivos implicados primero; a igualdad,
        # por codigo de tecla.
        duplicates.sort(key=lambda g: (-g["count"], g["code"]))
        self._duplicates = duplicates
        # ---- Pestana "Ignorados" (v3.2.0): estado de cada regla. ----
        ignored_list = []
        for fp in self._config.get("ignored_entries", []):
            hit = hidden_by_fp.get(fp)
            if hit:
                b = hit[0]
                ignored_list.append({
                    "type": "entry", "fp": fp, "mod": b.get("mod"),
                    "action": b.get("action"), "file": b.get("file"),
                    "code": b.get("code"), "hidden": len(hit),
                    "hidden_list": hit,
                })
            else:
                # No aparece en el ultimo escaneo (mod desactivado o
                # archivo cambiado): la regla se conserva por si vuelve
                # y se muestra como "sin efecto".
                parts = fp.split(FP_SEP)
                ignored_list.append({
                    "type": "entry", "fp": fp,
                    "mod": parts[0] if parts else "?",
                    "file": parts[1] if len(parts) > 1 else "",
                    "action": parts[2] if len(parts) > 2 else "",
                    "code": None, "hidden": 0, "hidden_list": [],
                })
        for m in self._config.get("ignored_mods", []):
            lst = hidden_by_mod.get(m, [])
            ignored_list.append({"type": "mod", "mod": m,
                                 "hidden": len(lst),
                                 "hidden_list": lst})
        # Estadisticas segun umbral e ignoradas (sobre todos los dispositivos).
        threshold = self._config.get("red_threshold", 3)
        ignored = set(self._config.get("ignored_keys", []))
        stats = {"used": 0, "warn": 0, "conflict": 0, "ignored": 0,
                 "mods": len(mods_count), "bindings": len(self._bindings)}
        all_buckets = list(keys.items()) + list(mouse_keys.items()) \
            + list(pad_keys.items()) + list(others.items())
        for cs, info in all_buckets:
            c = info["count"]
            code = int(cs)
            if code in ignored and c > 0:
                stats["ignored"] += 1
            elif c == 1:
                stats["used"] += 1
            elif c >= threshold:
                stats["conflict"] += 1
            else:
                stats["warn"] += 1
        kb = self._detect_keyboard()
        self._state_cache = {
            "scan": dict(self._scan_state),
            "layout": {
                "detected": kb.get("variant", "ansi"),
                "name": kb.get("name", ""),
                "type_id": kb.get("type_id", 0),
                "override": self._config.get("layout_override", "auto"),
                "effective": self._effective_layout(),
            },
            "keyboard": {"keys": keys, "others": others},
            "mouse": {"keys": mouse_keys},
            "gamepad": {"keys": pad_keys},
            "stats": stats,
            "ignored_list": ignored_list,
            "duplicates": self._duplicates,
            "combos": combos,
            "mods": [{"name": m, "bindings": n} for m, n in
                     sorted(mods_count.items(), key=lambda x: -x[1])],
            "config": self._config,
        }

    def _get_state(self):
        with self._state_lock:
            if self._state_cache is None:
                self._rebuild_state_cache_locked()
            state = copy.deepcopy(self._state_cache)
            # El progreso del escaneo se entrega SIEMPRE en vivo: la cache
            # solo se reconstruye al terminar el escaneo, asi que si se
            # devolviera tal cual la barra de progreso de la UI quedaria
            # congelada desde el arranque hasta el final del escaneo.
            state["scan"] = dict(self._scan_state)
            return state

    # ==================== Acciones sobre bindings ====================

    def _make_backup(self, abs_path):
        """Crea <archivo>.bak junto al original (solo si no existe ya)."""
        if not self._config.get("backups", True):
            return False
        bak = abs_path + ".bak"
        if os.path.exists(bak):
            return False
        try:
            shutil.copy2(abs_path, bak)
            self._debug_log(f"[EDIT] Backup creado: {bak}")
            return True
        except Exception as e:
            self._debug_log(f"[EDIT] Error creando backup: {e}")
            return False

    @staticmethod
    def _detect_json_indent(raw_text):
        for line in raw_text.splitlines():
            stripped = line.lstrip(" ")
            if stripped and line != stripped:
                return len(line) - len(stripped)
        return 2

    def _edit_json_binding(self, b, new_code):
        path = b["abs"]
        with open(path, "r", encoding="utf-8", errors="surrogateescape") as f:
            raw = f.read()
        data = json.loads(raw)
        # Navegar hasta el padre del valor.
        node = data
        for p in b["json_path"][:-1]:
            node = node[p]
        last = b["json_path"][-1]
        current = node[last] if (isinstance(node, dict) and last in node) else None
        if isinstance(current, str):
            current = HotkeyScanner._parse_int_value(current)
        if current != b["raw_value"]:
            raise ValueError("file changed since last scan")
        node[last] = new_code
        self._make_backup(path)
        indent = self._detect_json_indent(raw)
        out = json.dumps(data, indent=indent, ensure_ascii=False)
        if raw.endswith("\n"):
            out += "\n"
        with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(out)

    def _edit_text_binding(self, b, new_code):
        path = b["abs"]
        # Detectar estilo de salto de linea original para preservarlo.
        with open(path, "rb") as f:
            head = f.read(8192)
        crlf = b"\r\n" in head
        # Leer con traduccion universal de newlines (igual que el escaner).
        with open(path, "r", encoding="utf-8", errors="surrogateescape") as f:
            lines = f.readlines()
        idx = b["line"] - 1
        if idx < 0 or idx >= len(lines):
            raise ValueError("file changed since last scan")
        line = lines[idx]
        start, end = b["span"]
        old_txt = line[start:end]
        old_val = HotkeyScanner._parse_int_value(old_txt)
        if old_val != b["raw_value"]:
            raise ValueError("file changed since last scan")
        lines[idx] = line[:start] + str(new_code) + line[end:]
        self._make_backup(path)
        with open(path, "w", encoding="utf-8", errors="surrogateescape",
                  newline=("\r\n" if crlf else "\n")) as f:
            f.writelines(lines)

    def _rescan_file(self, old_binding):
        """Re-escanea un solo archivo tras editarlo y refresca la cache."""
        abs_path = old_binding["abs"]
        rel_path = old_binding["file"]
        mod_name = old_binding["mod"]
        scanner = HotkeyScanner(
            deep_scan=bool(self._config.get("deep_scan", False)),
            include_psc=bool(self._config.get("include_psc", True)),
        )
        # Si es un archivo de ajustes de usuario MCM, usar el indice de ids
        # (y textos) de control MCM del ultimo escaneo.
        parts = PurePosixPath(rel_path.replace("\\", "/")).parts
        extra = self._mcm_ids if HotkeyScanner.is_mcm_settings_path(parts) else None
        scanner.mcm_id_text = self._mcm_id_text
        with self._state_lock:
            self._bindings = {k: v for k, v in self._bindings.items()
                              if v["abs"] != abs_path}
            found = scanner.parse_file(abs_path, rel_path, mod_name, extra_ids=extra)
            for b in found:
                b["id"] = "b%d" % self._next_bind_id
                self._next_bind_id += 1
                self._bindings[b["id"]] = b
            self._rebuild_state_cache_locked()

    def _api_edit_binding(self, payload):
        bid = payload.get("id")
        new_code = payload.get("new_code")
        with self._state_lock:
            b = self._bindings.get(bid)
            if b is None:
                return 404, "binding not found"
            if self._scan_state.get("running"):
                return 409, "scan in progress"
            if not b.get("editable"):
                return 400, "binding is read-only"
            try:
                new_code = int(new_code)
            except (ValueError, TypeError):
                return 400, "invalid new_code"
            if new_code not in DX_CODES:
                return 400, "code not in DX table"
            if new_code == b["code"]:
                # Sin cambios: devolver ok directamente.
                return 200, {"unchanged": True}
            old = copy.deepcopy(b)
            try:
                if "json_path" in b:
                    self._edit_json_binding(b, new_code)
                elif "line" in b:
                    self._edit_text_binding(b, new_code)
                else:
                    return 400, "binding has no editable location"
            except ValueError as e:
                return 409, str(e)
            except Exception as e:
                self._debug_log(f"[EDIT] Error: {e}")
                return 500, "edit failed: %s" % e
            self._rescan_file(old)
            return 200, {"ok": True}

    def _api_open_file(self, payload):
        with self._state_lock:
            b = self._bindings.get(payload.get("id"))
            if b is None:
                return 404, "binding not found"
            path = b["abs"]
        try:
            if sys.platform == "win32":
                os.startfile(path)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return 200, {"ok": True}
        except Exception as e:
            return 500, str(e)

    def _reveal_in_explorer(self, path):
        """Abre el Explorador de Windows con `path` seleccionado.

        Estrategia en cascada (bug clasico: pasar '/select,' y la ruta como
        argumentos SEPARADOS de una lista genera 'explorer /select, "C:\\ruta
        con espacios"' — el espacio tras la coma hace que Explorer ignore la
        ruta y abra la carpeta por defecto, tipico en instalaciones de MO2
        cuyas rutas contienen espacios):
          1) API oficial del shell (SHOpenFolderAndSelectItems), la misma que
             usan los navegadores para "Mostrar en la carpeta".
          2) Linea de comando UNICA con '/select,' pegado a la ruta entre
             comillas:  explorer /select,"C:\\ruta con espacios\\archivo"
          3) Ultimo recurso: abrir la carpeta contenedora sin seleccionar.
        Devuelve True si alguna estrategia se ejecuto.
        """
        # 1) API oficial del shell.
        try:
            import ctypes
            from ctypes import wintypes
            shell32 = ctypes.WinDLL("shell32")
            ole32 = ctypes.WinDLL("ole32")
            shell32.ILCreateFromPathW.restype = ctypes.c_void_p
            shell32.ILCreateFromPathW.argtypes = (wintypes.LPCWSTR,)
            shell32.SHOpenFolderAndSelectItems.restype = ctypes.HRESULT
            shell32.SHOpenFolderAndSelectItems.argtypes = (
                ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD)
            shell32.ILFree.restype = None
            shell32.ILFree.argtypes = (ctypes.c_void_p,)
            try:
                ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
            except Exception:
                pass  # COM ya inicializado en otro modo: continuar igualmente
            pidl = shell32.ILCreateFromPathW(str(path))
            if pidl:
                try:
                    hr = shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
                    if hr == 0:
                        return True
                    self._debug_log("[OPEN] SHOpenFolderAndSelectItems hr=0x%08X" % (hr & 0xFFFFFFFF))
                finally:
                    shell32.ILFree(pidl)
            else:
                self._debug_log("[OPEN] ILCreateFromPathW devolvio PIDL nulo")
        except Exception as e:
            self._debug_log("[OPEN] API shell fallo: %r" % (e,))
        # 2) Comando clasico con '/select,' PEGADO a la ruta entre comillas y
        #    como cadena unica (sin lista => sin espacio tras la coma).
        try:
            explorer = os.path.join(os.environ.get("WINDIR", r"C:\Windows"),
                                    "explorer.exe")
            subprocess.Popen('"{0}" /select,"{1}"'.format(explorer, path))
            return True
        except Exception as e:
            self._debug_log("[OPEN] explorer /select fallo: %r" % (e,))
        # 3) Abrir al menos la carpeta contenedora.
        try:
            folder = os.path.dirname(path) or path
            os.startfile(folder)  # noqa: S606
            return True
        except Exception as e:
            self._debug_log("[OPEN] startfile carpeta fallo: %r" % (e,))
            return False

    def _open_path_location(self, path):
        """Abre el explorador del sistema mostrando `path` seleccionado
        (Windows: Explorador con /select; macOS: Finder -R; Linux: xdg-open
        de la carpeta). Parte multiplataforma comun, usada por el popup de
        tecla y por la pestana Duplicados. Devuelve (status, resultado)."""
        try:
            if sys.platform == "win32":
                # El Explorador exige barras invertidas y una ruta existente.
                path = os.path.normpath(os.path.abspath(path))
                if os.path.isfile(path):
                    if not self._reveal_in_explorer(path):
                        return 500, "could not open Explorer"
                elif os.path.isdir(os.path.dirname(path) or "."):
                    # El archivo desaparecio desde el escaneo: abrir su carpeta.
                    os.startfile(os.path.dirname(path))  # noqa: S606
                else:
                    return 404, "file not found"
            elif sys.platform == "darwin":
                # -R revela el archivo en Finder (equivalente a /select,).
                subprocess.Popen(["open", "-R", path])
            else:
                folder = os.path.dirname(path) or path
                if not os.path.isdir(folder):
                    return 404, "folder not found"
                subprocess.Popen(["xdg-open", folder])
            return 200, {"ok": True}
        except Exception as e:
            return 500, str(e)

    def _api_open_location(self, payload):
        with self._state_lock:
            b = self._bindings.get(payload.get("id"))
            if b is None:
                return 404, "binding not found"
            path = b["abs"]
        return self._open_path_location(path)

    def _api_dup_open_location(self, payload):
        """v3.2.0: abrir la ubicacion de UNA copia concreta de la pestana
        Duplicados (la ganadora o cualquiera de las sombreadas, cada una en
        la carpeta de su mod). Por seguridad solo acepta rutas presentes
        en el inventario de duplicados del ultimo escaneo, nunca rutas
        arbitrarias."""
        want = payload.get("path")
        if not isinstance(want, str) or not want:
            return 400, "invalid path"

        def _norm(p):
            p = os.path.normpath(os.path.abspath(p))
            return os.path.normcase(p) if sys.platform == "win32" else p

        with self._state_lock:
            known = set()
            for g in self._duplicates or []:
                for r in g.get("rows", []):
                    p = r.get("path")
                    if isinstance(p, str) and p:
                        known.add(_norm(p))
        if _norm(want) not in known:
            return 404, "path not in duplicates"
        return self._open_path_location(want)

    def _api_binding_detail(self, payload):
        with self._state_lock:
            b = self._bindings.get(payload.get("id"))
            if b is None:
                return 404, "binding not found"
            out = self._public_binding(b)
            out["abs"] = b.get("abs")
            out["source"] = b.get("source")
            out["code"] = b.get("code")
            preview = None
            if b.get("line"):
                try:
                    with open(b["abs"], "r", encoding="utf-8", errors="surrogateescape") as f:
                        for i, ln in enumerate(f, 1):
                            if i == b["line"]:
                                preview = ln.strip()[:200]
                                break
                except Exception:
                    pass
            out["line_preview"] = preview
            return 200, out

    def _api_ignore(self, payload):
        try:
            code = int(payload.get("code"))
        except (ValueError, TypeError):
            return 400, "invalid code"
        if not (MIN_KEY_CODE <= code <= MAX_KEY_CODE):
            return 400, "code out of range"
        ignored = bool(payload.get("ignored", True))
        lst = self._config.get("ignored_keys", [])
        if ignored and code not in lst:
            lst.append(code)
        elif not ignored and code in lst:
            lst.remove(code)
        self._config["ignored_keys"] = lst
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, {"ok": True}

    def _api_unignore_all(self, payload):
        self._config["ignored_keys"] = []
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, {"ok": True}

    def _api_ignore_entry(self, payload):
        """v3.2.0 (peticion de Arvaetar): ignorar UNA entrada concreta.

        La huella identifica el ajuste (mod + archivo + accion) sin la
        tecla, asi que la entrada sigue ignorada aunque el usuario le
        reasigne la tecla despues. Deja de contar como conflicto y
        desaparece de las vistas hasta que se restaure desde la pestana
        "Ignorados"."""
        fp = str(payload.get("fp") or "")
        if not fp or len(fp) > 4096 or FP_SEP not in fp:
            return 400, "invalid fp"
        ignored = bool(payload.get("ignored", True))
        lst = self._config.get("ignored_entries", [])
        if ignored and fp not in lst:
            lst.append(fp)
        elif not ignored and fp in lst:
            lst.remove(fp)
        self._config["ignored_entries"] = lst
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, {"ok": True}

    def _api_ignore_mod(self, payload):
        """v3.2.0: ignorar un mod entero (todas sus entradas de golpe)."""
        mod = str(payload.get("mod") or "").strip()
        if not mod or len(mod) > 512:
            return 400, "invalid mod"
        ignored = bool(payload.get("ignored", True))
        lst = self._config.get("ignored_mods", [])
        if ignored and mod not in lst:
            lst.append(mod)
        elif not ignored and mod in lst:
            lst.remove(mod)
        self._config["ignored_mods"] = lst
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, {"ok": True}

    def _api_clear_ignored_list(self, payload):
        """v3.2.0: boton "Restaurar todo" de la pestana Ignorados."""
        self._config["ignored_entries"] = []
        self._config["ignored_mods"] = []
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, {"ok": True}

    @staticmethod
    def _valid_hex_color(v):
        return isinstance(v, str) and re.match(r'^#[0-9a-fA-F]{6}$', v) is not None

    def _api_set_config(self, payload):
        cfg = self._config
        # Layout.
        if "layout_override" in payload:
            v = payload.get("layout_override")
            cfg["layout_override"] = v if v in self._LAYOUT_VALUES else "auto"
        # Colores.
        if isinstance(payload.get("colors"), dict):
            for k in ("neon", "key_bg", "key_text", "used", "warn", "conflict", "ignored"):
                v = payload["colors"].get(k)
                if self._valid_hex_color(v):
                    cfg["colors"][k] = v
        if "glow" in payload:
            cfg["glow"] = bool(payload.get("glow"))
        if "red_threshold" in payload:
            try:
                cfg["red_threshold"] = max(2, min(20, int(payload.get("red_threshold"))))
            except (ValueError, TypeError):
                pass
        for flag in ("deep_scan", "include_psc", "backups"):
            if flag in payload:
                cfg[flag] = bool(payload.get(flag))
        if "gamepad_style" in payload:
            v = payload.get("gamepad_style")
            cfg["gamepad_style"] = v if v in ("xbox", "ps") else "xbox"
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, copy.deepcopy(cfg)

    def _api_reset_colors(self, payload):
        self._config["colors"] = copy.deepcopy(DEFAULT_CONFIG["colors"])
        self._config["glow"] = True
        self._save_config()
        with self._state_lock:
            self._rebuild_state_cache_locked()
        return 200, copy.deepcopy(self._config)

    # ==================== Servidor HTTP ====================

    def _start_server(self):
        """Arranca el servidor en 127.0.0.1 (v3.3.0: logica de puertos nueva).

        Orden de decision:
          1. setting web_server_port (por defecto 9088): se intenta ESE
             puerto tal cual. Si esta ocupado (otro plugin/app tardo mas en
             bindarlo), NO se deja el plugin muerto: se pasa al punto 2 y
             se deja nota en el debug log.
          2. auto-seleccion: se prueban 9088, 9089... hasta 9098 (rango
             AUTO_PORT_RANGE) y se queda con el primero libre. Es tambien
             el significado de web_server_port=0 para quien prefiera
             auto en lugar de un puerto fijo.

        El bind usa _ExclusiveHTTPServer: en Windows pide SO_EXCLUSIVEADDRUSE
        para que OTRO plugin con servidor propio en el mismo puerto no pueda
        robarle las conexiones a este (el caso "abro ModKey Manager y me
        carga el otro plugin" que reporto el autor).
        """
        if self._server is not None:
            return
        try:
            setting_port = self._get_int_setting('web_server_port', DEFAULT_PORT)
            if setting_port and setting_port > 0:
                try:
                    self._server = _ExclusiveHTTPServer(
                        ("127.0.0.1", setting_port), self._make_handler())
                    self._server_port = setting_port
                except OSError as e:
                    self._debug_log(
                        f"[SERVER] Puerto {setting_port} ocupado ({e}); "
                        f"se prueba auto-seleccion en {AUTO_PORT_RANGE.start}-"
                        f"{AUTO_PORT_RANGE.stop - 1}")
            if self._server is None:
                for p in AUTO_PORT_RANGE:
                    try:
                        self._server = _ExclusiveHTTPServer(
                            ("127.0.0.1", p), self._make_handler())
                        self._server_port = p
                        break
                    except OSError:
                        continue
            if self._server is None:
                self._debug_log("[SERVER] No se pudo bindar ningun puerto")
                return
            self._server_thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._server_thread.start()
            self._debug_log(f"[SERVER] Server started OK on port {self._server_port}")
        except Exception as e:
            self._debug_log(f"[SERVER] Error starting: {e}")

    def _stop_server(self):
        if self._server is None:
            return
        try:
            self._server.shutdown()
            self._server.server_close()
        except Exception:
            pass
        self._server = None
        self._server_thread = None
        self._server_port = None
        self._debug_log("[SERVER] Server stopped")

    def _make_handler(self):
        plugin_self = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send_json(self, status, obj):
                self.send_response(status)
                self.send_header("Content-type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(json.dumps(obj, ensure_ascii=False).encode("utf-8"))

            def _client_ok(self):
                # Anti-CSRF: el JS propio siempre manda el header custom.
                return self.headers.get(CLIENT_HEADER) is not None

            def do_GET(self):
                self.handle_request("GET")

            def do_POST(self):
                self.handle_request("POST")

            def handle_request(self, method):
                try:
                    parsed = urllib.parse.urlparse(self.path)
                    path = parsed.path
                    body = None
                    if method == "POST":
                        length = int(self.headers.get('Content-Length', 0) or 0)
                        body = self.rfile.read(length) if length > 0 else b''

                    # ---------- HTML principal ----------
                    if path == "/" and method == "GET":
                        html = HTML_CONTENT.replace("__LANG__", plugin_self._language or "en")
                        html = html.replace("__PLUGIN_NAME__", PLUGIN_NAME)
                        self.send_response(200)
                        self.send_header("Content-type", "text/html; charset=utf-8")
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(html.encode("utf-8"))
                        return

                    # ---------- i18n / idiomas (plantilla) ----------
                    if path == "/i18n.json" and method == "GET":
                        self._send_json(200, {
                            "ok": True,
                            "data": {"language": plugin_self._language,
                                     "strings": plugin_self._translations}
                        })
                        return

                    if path == "/api/available_languages" and method == "GET":
                        langs = plugin_self._list_available_languages()
                        self._send_json(200, {
                            "ok": True,
                            "data": {
                                "languages": [{"code": c, "name": n} for c, n in langs],
                                "current": plugin_self._language_override or "auto",
                                "effective": plugin_self._language,
                            }
                        })
                        return

                    if path == "/api/set_language" and method == "POST":
                        if not self._client_ok():
                            self._send_json(403, {"ok": False, "error": "forbidden"})
                            return
                        try:
                            payload = json.loads(body.decode("utf-8")) if body else {}
                        except Exception:
                            self._send_json(400, {"ok": False, "error": "JSON invalido"})
                            return
                        lang = (payload.get("lang") or "auto").strip().lower()
                        ok = plugin_self._set_language_override(lang)
                        if not ok:
                            self._send_json(400, {"ok": False, "error": "Codigo invalido"})
                            return
                        self._send_json(200, {
                            "ok": True,
                            "data": {"language": plugin_self._language,
                                     "override": plugin_self._language_override or "auto",
                                     "strings": plugin_self._translations}
                        })
                        return

                    # ---------- Endpoints propios ----------
                    # Todos los POST requieren el header del cliente.
                    if path.startswith("/api/") and method == "POST":
                        if not self._client_ok():
                            self._send_json(403, {"ok": False, "error": "forbidden"})
                            return
                        try:
                            payload = json.loads(body.decode("utf-8")) if body else {}
                        except Exception:
                            self._send_json(400, {"ok": False, "error": "JSON invalido"})
                            return

                        if path == "/api/scan":
                            started = plugin_self._start_scan_async()
                            self._send_json(200, {"ok": True, "data": {"started": started}})
                            return

                        handlers = {
                            "/api/ignore": plugin_self._api_ignore,
                            "/api/unignore_all": plugin_self._api_unignore_all,
                            "/api/ignore_entry": plugin_self._api_ignore_entry,
                            "/api/ignore_mod": plugin_self._api_ignore_mod,
                            "/api/clear_ignored_list": plugin_self._api_clear_ignored_list,
                            "/api/open_file": plugin_self._api_open_file,
                            "/api/open_location": plugin_self._api_open_location,
                            "/api/dup_open_location": plugin_self._api_dup_open_location,
                            "/api/binding": plugin_self._api_binding_detail,
                            "/api/edit_binding": plugin_self._api_edit_binding,
                            "/api/set_config": plugin_self._api_set_config,
                            "/api/reset_colors": plugin_self._api_reset_colors,
                        }
                        if path in handlers:
                            status, result = handlers[path](payload)
                            if status == 200:
                                self._send_json(200, {"ok": True, "data": result})
                            else:
                                self._send_json(status, {"ok": False, "error": str(result)})
                            return

                        self._send_json(404, {"ok": False, "error": "Ruta no encontrada"})
                        return

                    # ---------- GET endpoints ----------
                    if path == "/api/state" and method == "GET":
                        plugin_self._last_heartbeat = datetime.datetime.now()
                        self._send_json(200, {"ok": True, "data": plugin_self._get_state()})
                        return

                    if path == "/api/key_tables" and method == "GET":
                        self._send_json(200, {
                            "ok": True,
                            "data": {
                                "dx": {str(k): v for k, v in DX_CODES.items()},
                                "vk": {str(k): v for k, v in VK_CODES.items()},
                                "vk_to_dx": {str(k): v for k, v in VK_TO_DX.items()},
                            }
                        })
                        return

                    self._send_json(404, {"ok": False, "error": "Ruta no encontrada"})
                except Exception as e:
                    plugin_self._debug_log(f"[HTTP] Error: {e}")
                    try:
                        self._send_json(500, {"ok": False, "error": str(e)})
                    except Exception:
                        pass

        return Handler

    def _start_heartbeat_monitor(self):
        """Apaga el servidor tras 5 min sin actividad (plantilla)."""
        if self._heartbeat_monitor_thread is not None:
            return
        self._heartbeat_stop.clear()
        self._last_heartbeat = datetime.datetime.now()

        def monitor():
            timeout = 300
            check_interval = 10
            while not self._heartbeat_stop.is_set():
                self._heartbeat_stop.wait(check_interval)
                if self._heartbeat_stop.is_set():
                    break
                if self._last_heartbeat is None:
                    continue
                elapsed = (datetime.datetime.now() - self._last_heartbeat).total_seconds()
                if elapsed > timeout:
                    self._debug_log("[SERVER] Shutting down due to inactivity (5 min)")
                    self._stop_server()
                    break

        self._heartbeat_monitor_thread = threading.Thread(target=monitor, daemon=True)
        self._heartbeat_monitor_thread.start()


# ==================== ACTUALIZACIONES DESDE NEXUS (v2.2.0) ====================
#
# Mecanismo adaptado del usado por "MO2 Improved" (mod 201313 de Nexus): en
# lugar de una clave de API propia, se reutiliza el NexusBridge de MO2
# (organizer.createNexusBridge()), que consulta la API de Nexus con la sesion
# con la que el usuario ya esta logueado en MO2 (Ajustes > Nexus). Por eso
# no hay que pedir ninguna clave a nadie.
#
# Flujo:
#   1. 5 segundos despues de cargar el plugin se pide a Nexus la descripcion
#      del mod, que incluye la version publicada en la pagina.
#   2. Si la version de Nexus es mayor que la instalada, aparece un cuadro
#      NO modal con tres botones:
#        - "Get it on Nexus"  -> abre la pestana Files del mod en el navegador.
#        - "Skip this version"-> guarda la version en la config del plugin
#                               (clave update_skip) y no vuelve a avisar de
#                               ESA version concreta (las siguientes si).
#        - "Later"            -> cierra y no hace nada.
#   3. Cualquier fallo (sin login de Nexus, sin red, señal con otra firma en
#      una version futura de MO2...) solo deja rastro en el debug log: el
#      arranque de MO2 nunca se interrumpe ni se molesta al usuario.
#
# La comprobacion es independiente del juego gestionado: el plugin vive en la
# pagina de Skyrim SE, asi que siempre se consulta "SkyrimSE" aunque MO2 este
# gestionando Fallout 4, TTW, etc.

NEXUS_GAME = "SkyrimSE"                    # nombre del juego en Nexus (nxm)
NEXUS_DOMAIN = "skyrimspecialedition"      # dominio de la pagina del mod
NEXUS_MOD_ID = 201454                      # pagina de ModKey Manager en Nexus
NEXUS_URL = f"https://www.nexusmods.com/{NEXUS_DOMAIN}/mods/{NEXUS_MOD_ID}"
NEXUS_FILES_URL = NEXUS_URL + "?tab=files"
UPDATE_START_DELAY_MS = 5000               # espera tras cargar el plugin

# Qt tolerante: MO2 2.5.x usa PyQt6; MO2 2.4 usaba PyQt5. Si no hay Qt (tests
# fuera de MO2), el comprobador simplemente queda desactivado.
try:
    from PyQt6.QtCore import QTimer, QUrl
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtWidgets import QApplication, QMessageBox
    _UPD_QT = True
    _UPD_ICON_INFO = QMessageBox.Icon.Information
    _UPD_ROLE_ACCEPT = QMessageBox.ButtonRole.AcceptRole
    _UPD_ROLE_SKIP = QMessageBox.ButtonRole.DestructiveRole
    _UPD_ROLE_LATER = QMessageBox.ButtonRole.RejectRole
except ImportError:
    try:
        from PyQt5.QtCore import QTimer, QUrl
        from PyQt5.QtGui import QDesktopServices
        from PyQt5.QtWidgets import QApplication, QMessageBox
        _UPD_QT = True
        _UPD_ICON_INFO = QMessageBox.Information
        _UPD_ROLE_ACCEPT = QMessageBox.AcceptRole
        _UPD_ROLE_SKIP = QMessageBox.DestructiveRole
        _UPD_ROLE_LATER = QMessageBox.RejectRole
    except ImportError:
        QTimer = QUrl = QDesktopServices = QApplication = QMessageBox = None
        _UPD_QT = False
        _UPD_ICON_INFO = _UPD_ROLE_ACCEPT = _UPD_ROLE_SKIP = _UPD_ROLE_LATER = None


class _UpdateChecker:
    """Comprueba en Nexus si hay una version mas nueva de ModKey Manager.

    Todo es defensivo: cualquier excepcion se traga y se anota en el debug
    log (nunca hubo que romper MO2 por un aviso de actualizacion).
    """

    def __init__(self, plugin, organizer):
        self._plugin = plugin
        self._organizer = organizer
        self._bridge = None
        self._box = None          # referencia al cuadro abierto (evita GC)
        self._started = False

    def _dbg(self, msg):
        try:
            self._plugin._debug_log(msg)
        except Exception:
            pass

    def start(self):
        """Programa la comprobacion automatica (una sola vez por sesion)."""
        if self._started:
            return
        self._started = True
        if not _UPD_QT or self._organizer is None:
            return
        try:
            QTimer.singleShot(UPDATE_START_DELAY_MS, self._request)
        except Exception as e:
            self._dbg(f"[UPDATE] No se pudo programar la comprobacion: {e}")

    def _ensure_bridge(self):
        """Crea (una sola vez) el puente hacia la API de Nexus de MO2."""
        if self._bridge is not None:
            return True
        try:
            self._bridge = self._organizer.createNexusBridge()
            self._bridge.descriptionAvailable.connect(self._on_description)
            self._bridge.requestFailed.connect(self._on_failed)
            return True
        except Exception as e:
            self._dbg(f"[UPDATE] NexusBridge no disponible: {e}")
            self._bridge = None
            return False

    def _request(self):
        try:
            if self._ensure_bridge():
                self._bridge.requestDescription(NEXUS_GAME, NEXUS_MOD_ID, None)
                self._dbg(f"[UPDATE] Consultando {NEXUS_DOMAIN}/mods/{NEXUS_MOD_ID} ...")
        except Exception as e:
            self._dbg(f"[UPDATE] Error al consultar Nexus: {e}")

    def _on_failed(self, *args):
        try:
            self._dbg("[UPDATE] Peticion fallida (sin login de Nexus o sin red?): "
                      + ", ".join(str(a) for a in args[-2:] if str(a)))
        except Exception:
            pass

    def _on_description(self, *args):
        try:
            # Senal: (gameName, modID, userData, resultDict, [error, msg])
            if len(args) < 4:
                return
            try:
                if int(args[1]) != NEXUS_MOD_ID:
                    return
            except Exception:
                return
            data = args[3] if isinstance(args[3], dict) else {}
            remote = str(data.get("version") or "").strip()
            if not remote:
                self._dbg("[UPDATE] Nexus no devolvio version; se ignora")
                return
            if not self._is_newer(remote):
                self._dbg(f"[UPDATE] Al dia (instalada {self._installed()}, "
                          f"Nexus {remote})")
                return
            if str(self._plugin._config.get("update_skip", "") or "") == remote:
                self._dbg(f"[UPDATE] Version {remote} disponible, "
                          f"omitida por el usuario")
                return
            self._dbg(f"[UPDATE] Version {remote} disponible "
                      f"(instalada {self._installed()})")
            self._notify(remote)
        except Exception as e:
            self._dbg(f"[UPDATE] Error procesando la respuesta: {e}")

    def _installed(self):
        try:
            v = self._plugin.version()
            try:
                return v.displayString()
            except Exception:
                try:
                    return v.displayString(4)
                except Exception:
                    return str(v)
        except Exception:
            return "?"

    @staticmethod
    def _version_parts(value):
        nums = re.findall(r"\d+", str(value))[:3]
        nums += ["0"] * (3 - len(nums))
        return tuple(int(n) for n in nums)

    def _is_newer(self, remote):
        # Preferir el comparador de versiones de mobase; si la firma de
        # VersionInfo no aceptara una cadena, respaldo numerico propio.
        try:
            latest = mobase.VersionInfo(remote)
            if latest.isValid():
                return self._plugin.version() < latest
        except Exception:
            pass
        try:
            return self._version_parts(remote) > self._version_parts(self._installed())
        except Exception:
            return False

    def _notify(self, remote):
        if not _UPD_QT:
            return
        try:
            tr = self._plugin._tr

            def _fmt(template, **kw):
                try:
                    return template.format(**kw)
                except Exception:
                    return template

            parent = None
            try:
                parent = QApplication.activeModalWidget() or QApplication.activeWindow()
            except Exception:
                parent = None
            box = QMessageBox(parent) if parent is not None else QMessageBox()
            box.setIcon(_UPD_ICON_INFO)
            box.setWindowTitle(tr("ModKey Manager update"))
            box.setText(_fmt(tr("ModKey Manager {version} is available."),
                             version=remote))
            box.setInformativeText(_fmt(tr("You have {version}."),
                                        version=self._installed()))
            main_btn = box.addButton(tr("Get it on Nexus"), _UPD_ROLE_ACCEPT)
            skip_btn = box.addButton(tr("Skip this version"), _UPD_ROLE_SKIP)
            box.addButton(tr("Later"), _UPD_ROLE_LATER)
            box.setDefaultButton(main_btn)
            box.setModal(False)

            def _done(_result):
                self._box = None
                try:
                    clicked = box.clickedButton()
                    if clicked is main_btn:
                        QDesktopServices.openUrl(QUrl(NEXUS_FILES_URL))
                    elif clicked is skip_btn:
                        try:
                            self._plugin._config["update_skip"] = remote
                            self._plugin._save_config()
                        except Exception:
                            pass
                except Exception:
                    pass

            box.finished.connect(_done)
            self._box = box
            box.show()
        except Exception as e:
            self._dbg(f"[UPDATE] No se pudo mostrar el aviso: {e}")


# ==================== REGISTRO DEL PLUGIN EN MO2 ====================

def createPlugin():
    return ModKeyManagerPlugin()



