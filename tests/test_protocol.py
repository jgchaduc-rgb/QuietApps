# SPDX-License-Identifier: GPL-3.0-or-later
"""Packet encoding and key-event decoding, checked against captures of IO Center for Windows
(QuietLinux, crates/quietlinux-core/tests/fixtures/windows.hex)."""
import unittest

from quietapps import hid
from quietapps.reactive import KEY_NAMES, crc16_modbus, mix, realtime_packet

# out 10:0d PerformRealtimeUpdates: LED 57 -> 000000, LED 6c -> ff0000, commit (request ID 0x57)
CAPTURED_TWO = bytes.fromhex(
    "1400010057100d03035700000000036c00ff0000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000f3f8")
# out 10:0d: LED 6c -> 00ff00, commit (request ID 0x59)
CAPTURED_ONE = bytes.fromhex(
    "0e00010059100d02036c0000ff00000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000d7f2")


def notification(key_id, flags=0x00, action=(0x01, 0x01, 0x00, 0x04)):
    data = bytes([key_id, flags, *action])
    body = bytes([0x00, 0x00, 0x11, 0x02]) + data
    raw = bytearray(64)
    raw[0] = 2 + len(body)
    raw[2] = 0x01
    raw[3:3 + len(body)] = body
    return bytes(raw)


class RealtimePacket(unittest.TestCase):
    def test_matches_capture_two_leds(self):
        self.assertEqual(realtime_packet([(0x57, "000000"), (0x6C, "ff0000")], 0x57), CAPTURED_TWO)

    def test_matches_capture_one_led(self):
        self.assertEqual(realtime_packet([(0x6C, "00ff00")], 0x59), CAPTURED_ONE)

    def test_crc(self):
        for raw in (CAPTURED_ONE, CAPTURED_TWO):
            self.assertEqual(crc16_modbus(raw[:62]).to_bytes(2, "little"), raw[62:])

    def test_without_commit(self):
        raw = realtime_packet([(0x2E, "010203")], 1, commit=False)
        self.assertEqual(raw[7], 1)            # one operation, no commit
        self.assertEqual(raw[0], 6 + 1 + 6)    # index of the last meaningful byte

    def test_mix(self):
        self.assertEqual(mix("ff0000", "0000ff", 0), "ff0000")
        self.assertEqual(mix("ff0000", "0000ff", 1), "0000ff")
        self.assertEqual(mix("000000", "ffffff", 0.5), "808080")


class KeyEvents(unittest.TestCase):
    def test_m1(self):
        self.assertEqual(hid.parse(notification(0x02, action=(0x01, 0x06, 0x13))), (0x02, False))
        self.assertEqual(hid.KEY_IDS[0x02], "M1")

    def test_fn_layer(self):
        self.assertEqual(hid.parse(notification(0x5C, 0x80, (0x01, 0x09, 0x03))), (0x5C, True))

    def test_reply_is_not_an_event(self):
        raw = bytearray(notification(0x02))
        raw[4] = 0x05  # request ID: a reply, not a notification
        self.assertIsNone(hid.parse(bytes(raw)))

    def test_other_command(self):
        raw = bytearray(notification(0x02))
        raw[5] = 0x10
        self.assertIsNone(hid.parse(bytes(raw)))

    def test_key_names(self):
        self.assertEqual(KEY_NAMES[0x24], "KeyG")
        self.assertEqual(KEY_NAMES[0x71], "Backslash")
        self.assertEqual(len(set(KEY_NAMES.values())), len(KEY_NAMES) - 1)  # 0x30 and 0x71: Backslash


if __name__ == "__main__":
    unittest.main()
