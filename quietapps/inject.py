# SPDX-License-Identifier: GPL-3.0-or-later
"""Send key combinations and media keys through a virtual keyboard (uinput)."""
import time

from evdev import UInput, ecodes as e

MODIFIERS = {
    "ctrl": e.KEY_LEFTCTRL, "shift": e.KEY_LEFTSHIFT, "maj": e.KEY_LEFTSHIFT,
    "alt": e.KEY_LEFTALT, "altgr": e.KEY_RIGHTALT,
    "meta": e.KEY_LEFTMETA, "super": e.KEY_LEFTMETA, "win": e.KEY_LEFTMETA,
}

MEDIA = {
    "play-pause": e.KEY_PLAYPAUSE, "next-track": e.KEY_NEXTSONG,
    "previous-track": e.KEY_PREVIOUSSONG, "stop": e.KEY_STOPCD,
    "mute": e.KEY_MUTE, "mic-mute": e.KEY_MICMUTE,
    "volume-up": e.KEY_VOLUMEUP, "volume-down": e.KEY_VOLUMEDOWN,
}
MEDIA_LABELS = {
    "play-pause": "Lecture / pause", "next-track": "Piste suivante",
    "previous-track": "Piste précédente", "stop": "Stop", "mute": "Muet",
    "mic-mute": "Couper le micro", "volume-up": "Volume +", "volume-down": "Volume -",
}

# Letters whose physical key differs on a French AZERTY layout:
# the label typed by the user -> the QWERTY-position key code the kernel uses.
AZERTY = {"a": "q", "q": "a", "z": "w", "w": "z", "m": "semicolon"}

NAMED = {
    "space": e.KEY_SPACE, "espace": e.KEY_SPACE, "enter": e.KEY_ENTER, "entrée": e.KEY_ENTER,
    "tab": e.KEY_TAB, "esc": e.KEY_ESC, "echap": e.KEY_ESC, "backspace": e.KEY_BACKSPACE,
    "delete": e.KEY_DELETE, "suppr": e.KEY_DELETE, "insert": e.KEY_INSERT,
    "home": e.KEY_HOME, "end": e.KEY_END, "pageup": e.KEY_PAGEUP, "pagedown": e.KEY_PAGEDOWN,
    "up": e.KEY_UP, "down": e.KEY_DOWN, "left": e.KEY_LEFT, "right": e.KEY_RIGHT,
    "print": e.KEY_SYSRQ, "pause": e.KEY_PAUSE,
}


def key_code(name, layout="fr"):
    n = name.strip().lower()
    if n in MODIFIERS:
        return MODIFIERS[n]
    if n in NAMED:
        return NAMED[n]
    if len(n) == 1 and n.isalpha():
        if layout == "fr":
            n = AZERTY.get(n, n)
        return getattr(e, "KEY_" + n.upper())
    if len(n) == 1 and n.isdigit():
        return getattr(e, "KEY_" + n)
    if n.startswith("f") and n[1:].isdigit() and 1 <= int(n[1:]) <= 24:
        return getattr(e, "KEY_F" + n[1:])
    code = getattr(e, "KEY_" + n.upper(), None)
    if isinstance(code, int):
        return code
    raise ValueError(f"touche inconnue : {name!r}")


def parse_combo(combo, layout="fr"):
    parts = [p for p in combo.replace(" ", "").split("+") if p]
    if not parts:
        raise ValueError("combinaison vide")
    return [key_code(p, layout) for p in parts]


class Injector:
    def __init__(self):
        keys = set(MODIFIERS.values()) | set(MEDIA.values()) | set(NAMED.values())
        keys |= {getattr(e, "KEY_" + c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
        keys |= {getattr(e, f"KEY_F{i}") for i in range(1, 25)}
        keys |= {e.KEY_SEMICOLON, e.KEY_COMMA, e.KEY_DOT, e.KEY_SLASH, e.KEY_MINUS, e.KEY_EQUAL}
        self.ui = UInput({e.EV_KEY: sorted(keys)}, name="QuietApps virtual keyboard")
        time.sleep(0.3)  # let the compositor pick the new device up

    def _tap(self, codes):
        for c in codes:
            self.ui.write(e.EV_KEY, c, 1)
        self.ui.syn()
        time.sleep(0.02)
        for c in reversed(codes):
            self.ui.write(e.EV_KEY, c, 0)
        self.ui.syn()

    def combo(self, combo, layout="fr"):
        self._tap(parse_combo(combo, layout))

    def media(self, action):
        self._tap([MEDIA[action]])

    def close(self):
        self.ui.close()
