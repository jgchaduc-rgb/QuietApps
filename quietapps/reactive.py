# SPDX-License-Identifier: GPL-3.0-or-later
"""Reactive lighting while per-key colours are shown.

The Light Mount has a single lighting layer: per-key colours (realtime mode) stop its own
effects. When the stored effect is "reactive", QuietApps redraws it on top of the
application's colours: a pressed key lights up in the effect's press colour, then fades back
to its own colour. Key presses come from the vendor interface (key IDs only: nothing is
logged or kept); colours are sent with QLink `10:0d` PerformRealtimeUpdates, which gets no
reply. Encoding as in QuietLinux (crates/quietlinux-core/src/protocol.rs).
"""
import logging
import os
import threading
import time

log = logging.getLogger("quietapps")

PACKET = 64
SESSION = 0x01          # accepted without opening a session
FEATURE_LIGHTINGS, CMD_REALTIME = 0x10, 0x0D
OP_SET_COLOR, OP_COMMIT = 0x03, 0x00
PER_PACKET = 8          # 1 + 8*6 + 1 = 50 data bytes <= 55 of a first fragment
FPS = 40

# Vendor key ID -> key name (W3C code, as QuietLinux names keys). docs/protocol.md "Key IDs".
KEY_NAMES = {
    0x01: "Escape", 0x02: "M1", 0x03: "M2", 0x04: "M3", 0x05: "M4", 0x06: "M5",
    0x07: "Backquote", 0x08: "Tab", 0x09: "CapsLock", 0x0A: "Enter", 0x0B: "ControlLeft",
    0x0C: "Digit1", 0x0D: "KeyQ", 0x0E: "KeyA", 0x0F: "KeyZ", 0x10: "MetaLeft",
    0x11: "Digit2", 0x12: "KeyW", 0x13: "KeyS", 0x14: "KeyX", 0x15: "AltLeft", 0x16: "F1",
    0x17: "Digit3", 0x18: "KeyE", 0x19: "KeyD", 0x1A: "KeyC", 0x1B: "ShiftLeft", 0x1C: "F2",
    0x1D: "Digit4", 0x1E: "KeyR", 0x1F: "KeyF", 0x20: "KeyV", 0x21: "F3", 0x22: "Digit5",
    0x23: "KeyT", 0x24: "KeyG", 0x25: "KeyB", 0x26: "F4", 0x27: "Digit6", 0x28: "KeyY",
    0x29: "KeyH", 0x2A: "Space", 0x2B: "KeyN", 0x2C: "Digit7", 0x2D: "KeyU", 0x2E: "KeyJ",
    0x2F: "KeyM", 0x30: "Backslash", 0x31: "F5", 0x32: "Digit8", 0x33: "KeyI", 0x34: "KeyK",
    0x35: "Comma", 0x36: "F6", 0x37: "Digit9", 0x38: "KeyO", 0x39: "KeyL", 0x3A: "Period",
    0x3B: "F7", 0x3C: "Digit0", 0x3D: "KeyP", 0x3E: "Semicolon", 0x3F: "Slash", 0x40: "F8",
    0x41: "Minus", 0x42: "BracketLeft", 0x43: "Quote", 0x44: "AltRight", 0x45: "F9",
    0x46: "Equal", 0x47: "BracketRight", 0x48: "NumpadEnter", 0x49: "MetaRight", 0x4A: "F10",
    0x4B: "Fn", 0x4C: "F11", 0x4D: "Backspace", 0x4E: "ShiftRight", 0x4F: "ControlRight",
    0x50: "F12", 0x51: "Insert", 0x52: "Delete", 0x53: "ArrowLeft", 0x54: "PrintScreen",
    0x55: "Home", 0x56: "End", 0x57: "ArrowUp", 0x58: "ArrowDown", 0x59: "ScrollLock",
    0x5A: "PageDown", 0x5B: "PageUp", 0x5C: "ArrowRight", 0x5D: "Pause", 0x5E: "NumLock",
    0x5F: "Numpad7", 0x60: "Numpad4", 0x61: "Numpad1", 0x62: "Numpad0", 0x63: "NumpadDivide",
    0x64: "Numpad8", 0x65: "Numpad5", 0x66: "Numpad2", 0x67: "NumpadMultiply",
    0x68: "Numpad9", 0x69: "Numpad6", 0x6A: "Numpad3", 0x6B: "NumpadDecimal",
    0x6C: "NumpadSubtract", 0x6D: "NumpadAdd", 0x70: "Knob",
    0x71: "Backslash",       # ISO key left of Enter (K42)
    0x72: "IntlBackslash",   # ISO key right of left Shift (K45)
}


def crc16_modbus(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def realtime_packet(leds, request_id, commit=True):
    """One `10:0d` packet: leds = [(index, 'rrggbb'), ...] (at most PER_PACKET)."""
    data = [len(leds) + (1 if commit else 0)]
    for index, color in leds:
        c = int(color, 16)
        data += [OP_SET_COLOR, index & 0xFF, index >> 8, c >> 16, (c >> 8) & 0xFF, c & 0xFF]
    if commit:
        data.append(OP_COMMIT)
    body = [0x00, request_id, FEATURE_LIGHTINGS, CMD_REALTIME] + data
    raw = bytearray(PACKET)
    raw[0] = 2 + len(body)
    raw[1] = 0
    raw[2] = SESSION
    raw[3:3 + len(body)] = bytes(body)
    raw[62:64] = crc16_modbus(raw[:62]).to_bytes(2, "little")
    return bytes(raw)


def mix(a, b, t):
    """Colour between a (t=0) and b (t=1)."""
    a, b = int(a, 16), int(b, 16)
    out = 0
    for shift in (16, 8, 0):
        x, y = (a >> shift) & 0xFF, (b >> shift) & 0xFF
        out |= round(x + (y - x) * t) << shift
    return f"{out:06x}"


class Reactive(threading.Thread):
    def __init__(self, find_device):
        super().__init__(daemon=True)
        self.find_device = find_device
        self.cond = threading.Condition()
        self.active = False
        self.base = {}        # LED index -> colour shown when not pressed
        self.press_color = "e63000"
        self.duration = 0.6
        self.pressed = {}     # LED index -> press time
        self.fd = None
        self.request_id = 1
        self.start()

    def activate(self, base, press_color, duration):
        with self.cond:
            self.base = dict(base)
            self.press_color = press_color
            self.duration = max(0.1, duration)
            self.pressed.clear()
            self.active = True
        log.info("effet réactif recréé (appui %s, %.2f s)", press_color, duration)

    def deactivate(self):
        """Stop writing; returns once no write is in progress."""
        with self.cond:
            if self.active:
                log.info("effet réactif arrêté")
            self.active = False
            self.pressed.clear()
            self._close()

    def press(self, key_id):
        name = KEY_NAMES.get(key_id)
        with self.cond:
            if not self.active or name is None:
                return
            index = self.leds.get(name)
            if index is None or index not in self.base:
                return
            self.pressed[index] = time.monotonic()
            self.cond.notify()

    leds = {}  # key name -> LED index, set by the daemon from `quietlinux keys`

    def _close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def _write(self, changes):
        if self.fd is None:
            path = self.find_device()
            if not path:
                return
            self.fd = os.open(path, os.O_WRONLY)
        for i in range(0, len(changes), PER_PACKET):
            chunk = changes[i:i + PER_PACKET]
            last = i + PER_PACKET >= len(changes)
            os.write(self.fd, b"\x00" + realtime_packet(chunk, self.request_id, commit=last))
            self.request_id = self.request_id % 255 + 1  # 1..255, 0 marks notifications

    def run(self):
        while True:
            with self.cond:
                while not (self.active and self.pressed):
                    self.cond.wait()
                now = time.monotonic()
                changes = []
                for index, t0 in list(self.pressed.items()):
                    t = (now - t0) / self.duration
                    if t >= 1:
                        changes.append((index, self.base[index]))
                        del self.pressed[index]
                    else:
                        changes.append((index, mix(self.press_color, self.base[index], t)))
                try:
                    self._write(changes)
                except OSError as err:
                    log.warning("effet réactif : écriture impossible (%s)", err)
                    self._close()
                    self.pressed.clear()
            time.sleep(1 / FPS)
