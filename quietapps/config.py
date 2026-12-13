# SPDX-License-Identifier: GPL-3.0-or-later
"""QuietApps settings: per-application M-key actions and key lighting.

Stored as JSON in ~/.config/quietapps/config.json.

Action: {"type": "media", "value": "play-pause"} | {"type": "combo", "value": "ctrl+alt+shift+d"}
        | {"type": "command", "value": "notify-send hi"} | {"type": "none"}
Lighting: {"base": "effect", "top": "", "keys": {"KeyG": "ff4000", ...}}  (QuietLinux key names,
          base "effect" = the other keys and the light bars keep the colour of the keyboard's
          stored effect (its background colour; realtime mode cannot keep the animation),
          physical positions; empty string = off) or null for "the keyboard's stored effect".
"""
import copy
import json
import os

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "quietapps")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

M_KEYS = ["M1", "M2", "M3", "M4", "M5"]
EFFECT = "effect"  # lighting base: same colour as the keyboard's stored effect

ORANGE, GREEN, BLUE, RED, PURPLE, CYAN, YELLOW, GREY = (
    "ff3000", "00ff20", "0040ff", "ff0000", "a000ff", "00b0ff", "ff9000", "303030")

BLENDER_KEYS = {
    # transformer : G R S
    "KeyG": ORANGE, "KeyR": ORANGE, "KeyS": ORANGE,
    # modéliser : E I K B F J P
    "KeyE": GREEN, "KeyI": GREEN, "KeyK": GREEN, "KeyB": GREEN, "KeyF": GREEN,
    "KeyJ": GREEN, "KeyP": GREEN,
    # modes et sélection : Tab, A (touche KeyQ en AZERTY), 1 2 3, L, C
    "Tab": BLUE, "KeyQ": BLUE, "Digit1": BLUE, "Digit2": BLUE, "Digit3": BLUE,
    "KeyL": BLUE, "KeyC": BLUE,
    # supprimer : X, Suppr
    "KeyX": RED, "Delete": RED,
    # ajouter, dupliquer, cacher : Maj (Maj+A, Maj+D), D, H
    "ShiftLeft": PURPLE, "KeyD": PURPLE, "KeyH": PURPLE,
    # interface : N, T, Z (touche KeyW en AZERTY : menu d'ombrage), Espace
    "KeyN": CYAN, "KeyT": CYAN, "KeyW": CYAN, "Space": CYAN,
    # vues du pavé numérique
    "Numpad0": YELLOW, "Numpad1": YELLOW, "Numpad3": YELLOW, "Numpad7": YELLOW,
    "Numpad5": YELLOW, "NumpadDecimal": YELLOW, "Home": YELLOW,
    # modificateurs
    "ControlLeft": GREY, "AltLeft": GREY,
}

DEFAULT = {
    "version": 1,
    "layout": "fr",
    # M keys QuietApps handles: bound once in the keyboard to a "report only" action,
    # then performed here. Keys not listed keep their binding in the keyboard.
    "managed_keys": ["M1"],
    "defaults": {
        "M1": {"type": "media", "value": "play-pause"},
        "M2": {"type": "media", "value": "next-track"},
        "M3": {"type": "media", "value": "previous-track"},
        "M4": {"type": "media", "value": "stop"},
        "M5": {"type": "media", "value": "mic-mute"},
    },
    "apps": [
        {
            "name": "Claude",
            "match": ["com.anthropic.claude", "claude"],
            "keys": {"M1": {"type": "combo", "value": "ctrl+d"}},  # dictée de Claude (raccourci par défaut sous Linux),
            "lighting": None,
        },
        {
            "name": "Blender",
            "match": ["blender", "org.blender.blender"],
            "keys": {},
            "lighting": {"base": EFFECT, "top": "", "keys": BLENDER_KEYS},
        },
    ],
}


def load():
    try:
        with open(CONFIG_FILE) as f:
            cfg = json.load(f)
    except FileNotFoundError:
        cfg = copy.deepcopy(DEFAULT)
        save(cfg)
    cfg.setdefault("layout", "fr")
    cfg.setdefault("managed_keys", [])
    cfg.setdefault("defaults", copy.deepcopy(DEFAULT["defaults"]))
    cfg.setdefault("apps", [])
    return cfg


def save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_FILE)


def find_app(cfg, ids):
    """First app whose match list contains one of the window's ids (case-insensitive)."""
    ids = {i.lower() for i in ids if i}
    for app in cfg["apps"]:
        if ids & {m.lower() for m in app.get("match", [])}:
            return app
    return None


def stored_effect(quietlinux="quietlinux"):
    """The keyboard's stored effect: {"effect", "colors", "brightness" (0-100), "speed" (0-100)}.

    Read from `quietlinux info` ("Layer 0: reactive, colors e63000 and ffffff, brightness 254,
    speed 50, ..."), else from QuietLinux's last-effect.toml, else a white static effect.
    """
    import re
    import subprocess
    eff = {"effect": "", "colors": [], "brightness": 100, "speed": 50}
    try:
        out = subprocess.run([quietlinux, "info"], capture_output=True, text=True, timeout=10).stdout
        line = next((l for l in out.splitlines() if l.startswith("Layer 0:")), "")
        if line:
            eff["effect"] = line.split(":", 1)[1].strip().split(",")[0].strip()
            eff["colors"] = re.findall(r"\b[0-9a-fA-F]{6}\b", line.split("brightness")[0])
            m = re.search(r"brightness (\d+)", line)
            if m:
                b = int(m.group(1))
                eff["brightness"] = b * 100 / 255 if b > 100 else b
            m = re.search(r"speed (\d+)", line)
            if m:
                eff["speed"] = int(m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    if not eff["colors"]:
        try:
            import tomllib
            with open(os.path.expanduser("~/.config/quietlinux/last-effect.toml"), "rb") as f:
                e = tomllib.load(f).get("effect", {})
            eff.update(effect=e.get("effect", ""), brightness=e.get("brightness", 100),
                       speed=e.get("speed", 50),
                       colors=e.get("dual") or ([e["color"]] if e.get("color") else []))
        except (OSError, ValueError, KeyError):
            pass
    if not eff["colors"]:
        eff.update(effect="static", colors=["ffffff"])
    return eff


def dim(color, brightness):
    f = max(0.0, min(1.0, brightness / 100))
    return "".join(f"{round(int(color[i:i + 2], 16) * f):02x}" for i in (0, 2, 4))


def effect_background(quietlinux="quietlinux", eff=None):
    """Background colour of the stored effect: for "reactive" with two colours the second
    (the first lights pressed keys), otherwise the first; scaled by the brightness."""
    eff = eff or stored_effect(quietlinux)
    c = eff["colors"]
    color = c[1] if eff["effect"] == "reactive" and len(c) > 1 else c[0]
    return dim(color, eff["brightness"])


def reactive_params(eff):
    """(press colour, fade duration in s) if the stored effect is reactive, else None."""
    if eff["effect"] != "reactive":
        return None
    press = dim(eff["colors"][0], eff["brightness"])
    duration = 1.3 - eff["speed"] / 100 * 1.1   # speed 0 -> 1.3 s, 50 -> 0.75 s, 100 -> 0.2 s
    return press, duration


def lighting_args(lighting, effect_color="ffffff"):
    """quietlinux `light set` arguments for a lighting entry."""
    base = lighting.get("base") or "000000"
    follow = base == EFFECT
    if follow:
        base = effect_color
    args = [f"keys={base}"]
    for zone in ("top", "left", "right", "knob"):
        color = lighting.get(zone) or (effect_color if follow else "000000")
        args.append(f"{zone}={color}")
    for key, color in lighting.get("keys", {}).items():
        if color:
            args.append(f"{key}={color}")
    return args
