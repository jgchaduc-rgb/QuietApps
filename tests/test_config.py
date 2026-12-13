# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import unittest

from quietapps import config


class Profiles(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(config.DEFAULT)

    def test_find_app_case_insensitive(self):
        self.assertEqual(config.find_app(self.cfg, ["com.anthropic.Claude"])["name"], "Claude")
        self.assertEqual(config.find_app(self.cfg, ["", "org.blender.Blender"])["name"], "Blender")
        self.assertIsNone(config.find_app(self.cfg, ["org.kde.konsole"]))


class Lighting(unittest.TestCase):
    def test_follow_effect(self):
        args = config.lighting_args({"base": config.EFFECT, "top": "", "keys": {"M1": "ff9000"}}, "fefefe")
        self.assertEqual(args, ["keys=fefefe", "top=fefefe", "left=fefefe", "right=fefefe",
                                "knob=fefefe", "M1=ff9000"])

    def test_fixed_base(self):
        args = config.lighting_args({"base": "080808", "top": "301000", "keys": {}}, "fefefe")
        self.assertEqual(args, ["keys=080808", "top=301000", "left=000000", "right=000000", "knob=000000"])

    def test_reactive_background_is_second_colour(self):
        eff = {"effect": "reactive", "colors": ["e63000", "ffffff"], "brightness": 100, "speed": 50}
        self.assertEqual(config.effect_background(eff=eff), "ffffff")
        self.assertEqual(config.reactive_params(eff), ("e63000", 0.75))

    def test_static_background_is_first_colour_dimmed(self):
        eff = {"effect": "static", "colors": ["ff0000"], "brightness": 50, "speed": 50}
        self.assertEqual(config.effect_background(eff=eff), "800000")
        self.assertIsNone(config.reactive_params(eff))


if __name__ == "__main__":
    unittest.main()
