# SPDX-License-Identifier: GPL-3.0-or-later
"""QuietApps background service.

- KWin (script "quietapps") calls WindowActivated on D-Bus whenever the active window changes.
- The Light Mount reports M1-M5 presses on its vendor interface; for the keys QuietApps
  manages, the action of the active application (or the default one) is performed here.
- Applications with a lighting entry get their key colors (QuietLinux realtime mode,
  volatile: nothing is written to the keyboard's memory); leaving them shows the
  keyboard's stored effect again.
- Realtime mode stops the keyboard's own effect. If that effect is "reactive", QuietApps
  redraws it on top of the application's colours (reactive.py): every key press is then
  read, for its key ID only, to light that key; nothing about it is logged or kept.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from . import config, hid
from .reactive import Reactive
from .inject import Injector

BUS_NAME = "fr.quietapps.Daemon"
OBJ_PATH = "/fr/quietapps/Daemon"
IFACE = "fr.quietapps.Daemon"

log = logging.getLogger("quietapps")


def quietlinux():
    return shutil.which("quietlinux") or os.path.expanduser("~/.local/bin/quietlinux")


def key_leds():
    """Key name -> LED index of the keys (not the knob or the light bars)."""
    try:
        out = subprocess.run([quietlinux(), "--json", "keys"], capture_output=True, text=True, timeout=10).stdout
        return {k["name"]: int(k["led"], 16) for k in json.loads(out) if 0x2E <= int(k["led"], 16) <= 0x9D}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return {}


class Lighting(threading.Thread):
    """Applies the latest wanted lighting in the background; intermediate ones are skipped."""

    def __init__(self):
        super().__init__(daemon=True)
        self.cond = threading.Condition()
        self.wanted = None      # (key, lighting) ; lighting None = stored effect
        self.applied = None     # key of what is shown now; None = not touched by us
        self.effect = None      # the keyboard's stored effect, read when first needed
        self.reactive = Reactive(hid.find_vendor_hidraw)
        Reactive.leds = key_leds()
        self.start()

    def want(self, key, lighting):
        with self.cond:
            self.wanted = (key, lighting)
            self.cond.notify()

    def forget(self):
        """The keyboard was replugged, its effect changed, or the settings changed."""
        self.reactive.deactivate()
        with self.cond:
            self.applied = None
            self.effect = None

    def run(self):
        while True:
            with self.cond:
                while self.wanted is None:
                    self.cond.wait()
                key, lighting = self.wanted
                self.wanted = None
                if key == self.applied:
                    continue
                if lighting is None and self.applied is None:
                    continue  # we never changed it: leave the user's lighting alone
            args, follow = None, False
            if lighting is not None:
                follow = lighting.get("base") == config.EFFECT
                if follow and self.effect is None:
                    self.effect = config.stored_effect(quietlinux())
                    log.info("effet du clavier : %s %s", self.effect["effect"], " ".join(self.effect["colors"]))
                background = config.effect_background(eff=self.effect) if follow else "ffffff"
                args = config.lighting_args(lighting, background)
            self.reactive.deactivate()  # no realtime write while QuietLinux talks to the keyboard
            cmd = [quietlinux(), "light"] + (["set", *args] if args is not None else ["stored"])
            for attempt in range(3):
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode == 0:
                    with self.cond:
                        self.applied = key if args is not None else None
                    log.info("éclairage : %s", (key or "effet enregistré").split(":{")[0])
                    if follow:
                        self._start_reactive(lighting, background)
                    break
                log.warning("quietlinux %s : %s", " ".join(cmd[1:3]), r.stderr.strip())
                time.sleep(0.5)

    def _start_reactive(self, lighting, background):
        params = config.reactive_params(self.effect)
        if not params or not Reactive.leds:
            return
        own = lighting.get("keys", {})
        base = {led: own.get(name) or background for name, led in Reactive.leds.items()}
        self.reactive.activate(base, *params)


class Daemon(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(dbus.service.BusName(BUS_NAME, bus), OBJ_PATH)
        self.cfg = config.load()
        self.window = {"class": "", "caption": "", "desktop": ""}
        self.recent = []  # recent window ids, for the settings window
        self.app = None
        self.injector = None
        self.reader = None
        self.watch = None
        self.lighting = Lighting()
        GLib.timeout_add_seconds(3, self._open_keyboard)
        self._open_keyboard()

    # --- D-Bus API -------------------------------------------------------------
    @dbus.service.method(IFACE, in_signature="sss")
    def WindowActivated(self, resource_class, caption, desktop_file):
        self.window = {"class": str(resource_class), "caption": str(caption), "desktop": str(desktop_file)}
        ids = [i for i in (self.window["class"], self.window["desktop"]) if i]
        if ids:
            entry = {"class": self.window["class"], "desktop": self.window["desktop"],
                     "caption": self.window["caption"][:80]}
            self.recent = [r for r in self.recent if (r["class"], r["desktop"]) != (entry["class"], entry["desktop"])]
            self.recent.insert(0, entry)
            del self.recent[15:]
        self._update_app()

    @dbus.service.method(IFACE)
    def Reload(self):
        self.cfg = config.load()
        self.app = None
        self.lighting.forget()  # the stored effect may have changed too
        self._update_app(force=True)
        log.info("configuration relue")

    @dbus.service.method(IFACE, out_signature="s")
    def Status(self):
        return json.dumps({
            "window": self.window,
            "app": self.app["name"] if self.app else None,
            "keyboard": self.reader.path if self.reader else None,
            "recent": self.recent,
        }, ensure_ascii=False)

    @dbus.service.method(IFACE, in_signature="s")
    def Test(self, key):
        """Act as if a key (M1..M5) had been pressed: for the settings window."""
        self._on_key(str(key), False)

    @dbus.service.signal(IFACE, signature="s")
    def ActiveAppChanged(self, name):
        pass

    # --- windows ---------------------------------------------------------------
    def _update_app(self, force=False):
        app = config.find_app(self.cfg, [self.window["class"], self.window["desktop"]])
        if app is self.app and not force:
            return
        self.app = app
        name = app["name"] if app else ""
        log.info("application active : %s (%s)", name or "-", self.window["class"])
        self.ActiveAppChanged(name)
        lighting = app.get("lighting") if app else None
        if lighting:
            self.lighting.want("app:" + name + ":" + json.dumps(lighting, sort_keys=True), lighting)
        else:
            self.lighting.want(None, None)

    # --- keyboard --------------------------------------------------------------
    def _open_keyboard(self):
        if self.reader is None:
            path = hid.find_vendor_hidraw()
            if path:
                try:
                    self.reader = hid.KeyReader(path)
                    self.watch = GLib.io_add_watch(self.reader.fileno(),
                                                   GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._on_readable)
                    log.info("clavier ouvert : %s", path)
                    self.lighting.forget()
                    if self.app and self.app.get("lighting"):
                        self._update_app(force=True)
                except OSError as err:
                    log.warning("ouverture de %s impossible : %s", path, err)
                    self.reader = None
        return True  # keep the timer

    def _close_keyboard(self):
        if self.reader:
            self.reader.close()
            log.info("clavier débranché")
        self.reader = None
        self.watch = None

    def _on_readable(self, fd, cond):
        if cond & (GLib.IO_HUP | GLib.IO_ERR):
            self._close_keyboard()
            return False
        try:
            events = self.reader.read()
        except OSError:
            self._close_keyboard()
            return False
        for key_id, fn in events:
            if fn and key_id in (0x53, 0x5C):  # Fn+←/→: the keyboard changes its effect itself
                self.lighting.forget()
                GLib.timeout_add(600, self._reapply)
                continue
            self.lighting.reactive.press(key_id)
            key = hid.KEY_IDS.get(key_id)
            if key:
                self._on_key(key, fn)
        return True

    def _reapply(self):
        self._update_app(force=True)
        return False

    def _on_key(self, key, fn):
        if fn or key not in self.cfg.get("managed_keys", []):
            return
        action = None
        if self.app:
            action = self.app.get("keys", {}).get(key)
        if action is None:
            action = self.cfg["defaults"].get(key, {"type": "none"})
        log.info("%s → %s (%s)", key, action, self.app["name"] if self.app else "défaut")
        GLib.idle_add(self._perform, action)

    def _perform(self, action):
        kind, value = action.get("type"), action.get("value", "")
        try:
            if kind in ("combo", "media") and self.injector is None:
                self.injector = Injector()
            if kind == "combo":
                self.injector.combo(value, self.cfg.get("layout", "fr"))
            elif kind == "media":
                self.injector.media(value)
            elif kind == "command":
                subprocess.Popen(value, shell=True, start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as err:  # noqa: BLE001 - a bad action must not stop the service
            log.error("action %s impossible : %s", action, err)
        return False


def ask_kwin_for_active_window(bus):
    """Run a one-shot KWin script that reports the active window now."""
    js = ("var w = workspace.activeWindow;\n"
          f"if (w) callDBus('{BUS_NAME}', '{OBJ_PATH}', '{IFACE}', 'WindowActivated',"
          " String(w.resourceClass || ''), String(w.caption || ''), String(w.desktopFileName || ''));\n")
    fd, path = tempfile.mkstemp(suffix=".js", prefix="quietapps-once-")
    with os.fdopen(fd, "w") as f:
        f.write(js)
    try:
        scripting = dbus.Interface(bus.get_object("org.kde.KWin", "/Scripting"), "org.kde.kwin.Scripting")
        scripting.unloadScript("quietapps-once")
        scripting.loadScript(path, "quietapps-once", signature="ss")  # overloaded in KWin
        scripting.start()
        GLib.timeout_add_seconds(2, lambda: (scripting.unloadScript("quietapps-once"), os.unlink(path), False)[-1])
    except dbus.DBusException as err:
        log.warning("KWin injoignable : %s", err)
        os.unlink(path)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    if bus.name_has_owner(BUS_NAME):
        print("QuietApps tourne déjà.", file=sys.stderr)
        return 1
    Daemon(bus)
    GLib.idle_add(lambda: (ask_kwin_for_active_window(bus), False)[-1])
    GLib.MainLoop().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
