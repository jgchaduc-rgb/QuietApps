# SPDX-License-Identifier: GPL-3.0-or-later
"""Read key notifications from the be quiet! Light Mount vendor interface.

The keyboard reports every key press on USB interface 2 (usage page 0xff00) as a
QLink notification: request ID 0, feature 0x11, command 0x02 (ActionFired), data
[key ID][flags][state][action type][action data...]. Reading needs no session.
See docs/protocol.md of QuietLinux. Only M1-M5 and the knob are acted on here;
other presses are used only to light the pressed key (reactive effect) and never stored.
"""
import os
import select

VENDOR_ID = 0x373F
PRODUCT_ID = 0x0002
VENDOR_INTERFACE = 2
PACKET = 64

KEY_IDS = {0x02: "M1", 0x03: "M2", 0x04: "M3", 0x05: "M4", 0x06: "M5",
           0x6E: "KnobRight", 0x6F: "KnobLeft", 0x70: "Knob"}


def find_vendor_hidraw():
    """Return /dev/hidrawN of the Light Mount's vendor interface, or None."""
    hid_id = f"HID_ID=0003:{VENDOR_ID:08X}:{PRODUCT_ID:08X}"
    base = "/sys/class/hidraw"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    for name in names:
        dev = os.path.join(base, name, "device")
        try:
            with open(os.path.join(dev, "uevent")) as f:
                uevent = f.read()
            if hid_id not in uevent:
                continue
            # .../usb.../1-2:1.2/0003:373F:0002.000X -> the interface is the parent
            iface = os.path.realpath(os.path.join(dev, ".."))
            with open(os.path.join(iface, "bInterfaceNumber")) as f:
                if int(f.read(), 16) == VENDOR_INTERFACE:
                    return "/dev/" + name
        except (OSError, ValueError):
            continue
    return None


def parse(packet):
    """Return (key ID, fn layer) for an ActionFired notification, else None.

    Only the key ID is returned, never the character: it is used to pick M-key actions and to
    light the pressed key, and is not logged or kept.
    """
    if len(packet) < 9:
        return None
    # byte 4 request ID (0 = notification), 5 feature, 6 command, 7.. data
    if packet[4] != 0 or packet[5] != 0x11 or packet[6] != 0x02:
        return None
    return packet[7], bool(packet[8] & 0x80)


class KeyReader:
    """Non-blocking reader; call fileno() for a poll loop and read() when ready."""

    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)

    def fileno(self):
        return self.fd

    def read(self):
        events = []
        while True:
            try:
                data = os.read(self.fd, PACKET)
            except BlockingIOError:
                break
            if not data:
                raise OSError("keyboard gone")
            ev = parse(data)
            if ev:
                events.append(ev)
            if not select.select([self.fd], [], [], 0)[0]:
                break
        return events

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass
