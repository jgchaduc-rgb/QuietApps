# SPDX-License-Identifier: GPL-3.0-or-later
"""QuietApps settings window: per-application M-key actions and key lighting."""
import copy
import json
import os
import shutil
import subprocess
import sys
import time

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from . import config
from .inject import MEDIA_LABELS

BUS = ("fr.quietapps.Daemon", "/fr/quietapps/Daemon", "fr.quietapps.Daemon")
# A "website" binding makes the keyboard only report the press (it sends nothing to the PC).
# ("shortcut calculator" does not: the keyboard sends the Calculator media key itself.)
def report_only(key):
    return ["website", f"https://quietapps.invalid/{key}"]


def quietlinux():
    return shutil.which("quietlinux") or os.path.expanduser("~/.local/bin/quietlinux")


def ql(*args, timeout=15):
    r = subprocess.run([quietlinux(), *args], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def dbus_call(method, *args):
    """Call the service with busctl (no extra Python D-Bus dependency in the window)."""
    sig = "s" * len(args)
    cmd = ["busctl", "--user", "--json=short", "call", *BUS[:2], BUS[2], method]
    if args:
        cmd += [sig, *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        data = json.loads(r.stdout).get("data", [])
    except ValueError:
        return ""
    return data[0] if data else ""


# --- keyboard drawing --------------------------------------------------------------
X0 = 1.35  # main block starts right of the M-key column


def _row(y, x, keys):
    out = []
    for item in keys:
        if item is None:
            x += 0.25
            continue
        name, w = item if isinstance(item, tuple) else (item, 1)
        out.append((name, x, y, w, 1))
        x += w
    return out


def layout_iso():
    y0, y = 0, [1.4, 2.4, 3.4, 4.4, 5.4]
    k = [("Escape", X0, y0, 1, 1)]
    for i, n in enumerate(["F1", "F2", "F3", "F4"]):
        k.append((n, X0 + 2 + i, y0, 1, 1))
    for i, n in enumerate(["F5", "F6", "F7", "F8"]):
        k.append((n, X0 + 6.5 + i, y0, 1, 1))
    for i, n in enumerate(["F9", "F10", "F11", "F12"]):
        k.append((n, X0 + 11 + i, y0, 1, 1))
    for i, n in enumerate(["PrintScreen", "ScrollLock", "Pause"]):
        k.append((n, X0 + 15.25 + i, y0, 1, 1))
    k.append(("Knob", X0 + 21.5, y0 - 0.05, 1.1, 1.1))
    for i in range(5):
        k.append((f"M{i + 1}", 0, y[i], 1, 1))
    nav, pad = X0 + 15.25, X0 + 18.5
    k += _row(y[0], X0, ["Backquote", "Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7",
                         "Digit8", "Digit9", "Digit0", "Minus", "Equal", ("Backspace", 2)])
    k += _row(y[0], nav, ["Insert", "Home", "PageUp"])
    k += _row(y[0], pad, ["NumLock", "NumpadDivide", "NumpadMultiply", "NumpadSubtract"])
    k += _row(y[1], X0, [("Tab", 1.5), "KeyQ", "KeyW", "KeyE", "KeyR", "KeyT", "KeyY", "KeyU", "KeyI",
                         "KeyO", "KeyP", "BracketLeft", "BracketRight"])
    k.append(("Enter", X0 + 13.5, y[1], 1.5, 2))
    k += _row(y[1], nav, ["Delete", "End", "PageDown"])
    k += _row(y[1], pad, ["Numpad7", "Numpad8", "Numpad9"])
    k.append(("NumpadAdd", pad + 3, y[1], 1, 2))
    k += _row(y[2], X0, [("CapsLock", 1.75), "KeyA", "KeyS", "KeyD", "KeyF", "KeyG", "KeyH", "KeyJ", "KeyK",
                         "KeyL", "Semicolon", "Quote", "Backslash"])
    k += _row(y[2], pad, ["Numpad4", "Numpad5", "Numpad6"])
    k += _row(y[3], X0, [("ShiftLeft", 1.25), "IntlBackslash", "KeyZ", "KeyX", "KeyC", "KeyV", "KeyB", "KeyN",
                         "KeyM", "Comma", "Period", "Slash", ("ShiftRight", 2.75)])
    k.append(("ArrowUp", nav + 1, y[3], 1, 1))
    k += _row(y[3], pad, ["Numpad1", "Numpad2", "Numpad3"])
    k.append(("NumpadEnter", pad + 3, y[3], 1, 2))
    k += _row(y[4], X0, [("ControlLeft", 1.25), ("MetaLeft", 1.25), ("AltLeft", 1.25), ("Space", 6.25),
                         ("AltRight", 1.25), ("MetaRight", 1.25), ("Fn", 1.25), ("ControlRight", 1.25)])
    k += _row(y[4], nav, ["ArrowLeft", "ArrowDown", "ArrowRight"])
    k.append(("Numpad0", pad, y[4], 2, 1))
    k.append(("NumpadDecimal", pad + 2, y[4], 1, 1))
    return k


def load_legends():
    try:
        code, out = ql("--layout", "fr", "--json", "keys", timeout=5)
        if code == 0:
            return {k["name"]: k["legend"] for k in json.loads(out)}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return {}


class KeyboardView(QWidget):
    changed = pyqtSignal()
    WIDTH_U = X0 + 22.8
    HEIGHT_U = 6.6

    def __init__(self, legends):
        super().__init__()
        self.keys = layout_iso()
        self.legends = legends
        self.lighting = {"base": config.EFFECT, "top": "", "keys": {}}
        self.effect_color = "ffffff"  # background of the keyboard's stored effect
        self.brush = "ff3000"
        self.highlight = set()
        self.setMinimumSize(760, 330)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMouseTracking(True)
        self.hover = None

    def set_lighting(self, lighting):
        self.lighting = lighting
        self.update()

    def _geom(self):
        u = min(self.width() / self.WIDTH_U, (self.height() - 4) / self.HEIGHT_U)
        ox = (self.width() - self.WIDTH_U * u) / 2
        return u, ox, 0.5 * u  # top bar band

    def _rects(self):
        u, ox, top = self._geom()
        for name, x, y, w, h in self.keys:
            yield name, QRectF(ox + x * u + 2, top + 0.35 * u + y * u + 2, w * u - 4, h * u - 4)

    def _top_rect(self):
        u, ox, _ = self._geom()
        return QRectF(ox + X0 * u, 2, (self.WIDTH_U - X0 - 0.3) * u, 0.3 * u)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self.palette()
        follow = self.lighting.get("base") == config.EFFECT
        top = self.lighting.get("top") or (self.effect_color if follow else "")
        p.setPen(QPen(pal.mid().color(), 1))
        p.setBrush(QColor("#" + top) if top else pal.base().color())
        p.drawRoundedRect(self._top_rect(), 4, 4)
        base = self.effect_color if follow else (self.lighting.get("base") or "000000")
        u, _, _ = self._geom()
        font = QFont(self.font())
        for name, r in self._rects():
            color = self.lighting["keys"].get(name) or base
            fill = QColor("#" + color)
            lit = name in self.lighting["keys"]
            p.setBrush(fill)
            pen = QPen(pal.highlight().color() if name == self.hover else pal.mid().color(), 2 if name == self.hover else 1)
            p.setPen(pen)
            if name == "Knob":
                p.drawEllipse(r)
            else:
                p.drawRoundedRect(r, 5, 5)
            text = self.legends.get(name, name)
            light = fill.lightness() > 130
            p.setPen(QColor("#111") if light else QColor("#eee"))
            font.setPointSizeF(max(6.0, u * (0.22 if len(text) <= 3 else 0.16)))
            font.setBold(lit)
            p.setFont(font)
            p.drawText(r.adjusted(3, 2, -3, -2), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)

    def _hit(self, pos):
        if self._top_rect().contains(pos.toPointF()):
            return "__top__"
        for name, r in self._rects():
            if r.contains(pos.toPointF()):
                return name
        return None

    def mouseMoveEvent(self, ev):
        h = self._hit(ev.position().toPoint())
        if h != self.hover:
            self.hover = h
            self.update()
        if ev.buttons() & Qt.MouseButton.LeftButton and h and h != "__top__":
            self._paint(h, ev.buttons())

    def mousePressEvent(self, ev):
        h = self._hit(ev.position().toPoint())
        if h:
            self._paint(h, ev.button())

    def _paint(self, name, button):
        right = bool(button & Qt.MouseButton.RightButton)
        if name == "__top__":
            self.lighting["top"] = "" if right else self.brush
        elif right:
            self.lighting["keys"].pop(name, None)
        else:
            self.lighting["keys"][name] = self.brush
        self.update()
        self.changed.emit()


# --- action editor -----------------------------------------------------------------
TYPES = [("inherit", "Comme par défaut"), ("media", "Touche multimédia"), ("combo", "Raccourci clavier"),
         ("command", "Commande"), ("none", "Rien")]


class ActionRow(QWidget):
    changed = pyqtSignal()

    def __init__(self, allow_inherit):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kind = QComboBox()
        for key, label in TYPES:
            if key == "inherit" and not allow_inherit:
                continue
            self.kind.addItem(label, key)
        self.media = QComboBox()
        for key, label in MEDIA_LABELS.items():
            self.media.addItem(label, key)
        self.text = QLineEdit()
        lay.addWidget(self.kind, 0)
        lay.addWidget(self.media, 1)
        lay.addWidget(self.text, 1)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.media.currentIndexChanged.connect(self.changed)
        self.text.textEdited.connect(self.changed)
        self._kind_changed()

    def _kind_changed(self):
        k = self.kind.currentData()
        self.media.setVisible(k == "media")
        self.text.setVisible(k in ("combo", "command"))
        self.text.setPlaceholderText({"combo": "ex. ctrl+alt+shift+d", "command": "ex. notify-send Bonjour"}.get(k, ""))
        self.changed.emit()

    def set_action(self, action):
        for w in (self.kind, self.media, self.text):
            w.blockSignals(True)
        k = action.get("type") if action else "inherit"
        i = self.kind.findData(k)
        self.kind.setCurrentIndex(max(i, 0))
        if k == "media":
            self.media.setCurrentIndex(max(self.media.findData(action.get("value")), 0))
        self.text.setText(action.get("value", "") if action and k in ("combo", "command") else "")
        for w in (self.kind, self.media, self.text):
            w.blockSignals(False)
        self._kind_changed()

    def action(self):
        k = self.kind.currentData()
        if k == "inherit":
            return None
        if k == "media":
            return {"type": "media", "value": self.media.currentData()}
        if k in ("combo", "command"):
            return {"type": k, "value": self.text.text().strip()}
        return {"type": "none"}


# --- main window -------------------------------------------------------------------
class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("QuietApps : profils par application (be quiet! Light Mount)")
        self.resize(1200, 760)
        self.cfg = config.load()
        self.saved_managed = list(self.cfg.get("managed_keys", []))
        self.loading = False
        self.dirty = False
        self.legends = load_legends()

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)

        # header
        head = QHBoxLayout()
        self.status = QLabel("…")
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        head.addWidget(self.status, 1)
        b_kb = QPushButton("Réglages du clavier (effets, touches, macros)…")
        b_kb.setToolTip("Ouvre QuietLinux, l'équivalent d'IO Center sous Linux")
        b_kb.clicked.connect(lambda: subprocess.Popen(["quietlinux-gui"], start_new_session=True))
        head.addWidget(b_kb)
        self.b_save = QPushButton("Enregistrer et appliquer")
        self.b_save.clicked.connect(self.save)
        head.addWidget(self.b_save)
        outer.addLayout(head)

        split = QSplitter()
        outer.addWidget(split, 1)

        # left: profiles
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(QLabel("<b>Profils</b>"))
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.show_entry)
        ll.addWidget(self.list, 1)
        row = QHBoxLayout()
        b_add = QToolButton()
        b_add.setText("Ajouter une application")
        b_add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_menu = QMenu(self)
        self.add_menu.aboutToShow.connect(self.fill_add_menu)
        b_add.setMenu(self.add_menu)
        row.addWidget(b_add)
        b_del = QPushButton("Supprimer")
        b_del.clicked.connect(self.delete_app)
        row.addWidget(b_del)
        ll.addLayout(row)
        split.addWidget(left)

        # right: editor
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        editor = QWidget()
        scroll.setWidget(editor)
        el = QVBoxLayout(editor)
        split.addWidget(scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 940])

        self.g_app = QGroupBox("Application")
        f = QFormLayout(self.g_app)
        self.e_name = QLineEdit()
        self.e_match = QLineEdit()
        self.e_match.setPlaceholderText("classes de fenêtre, séparées par des virgules (ex. blender, org.blender.blender)")
        f.addRow("Nom", self.e_name)
        f.addRow("Reconnue par", self.e_match)
        self.e_name.textEdited.connect(self.on_edit)
        self.e_match.textEdited.connect(self.on_edit)
        el.addWidget(self.g_app)

        g_keys = QGroupBox("Touches M1 à M5")
        gk = QFormLayout(g_keys)
        self.managed_note = QLabel()
        self.managed_note.setWordWrap(True)
        gk.addRow(self.managed_note)
        self.rows, self.managed = {}, {}
        for key in config.M_KEYS:
            line = QHBoxLayout()
            cb = QCheckBox("piloté")
            cb.setToolTip("Coché : la touche change d'action selon l'application (QuietApps l'exécute).\n"
                          "Décoché : la touche garde ce qui est enregistré dans le clavier.")
            cb.toggled.connect(self.on_managed)
            self.managed[key] = cb
            line.addWidget(cb)
            r = ActionRow(allow_inherit=True)
            r.changed.connect(self.on_edit)
            self.rows[key] = r
            line.addWidget(r, 1)
            gk.addRow(f"<b>{key}</b>", line)
        el.addWidget(g_keys)

        self.g_light = QGroupBox("Éclairer des touches quand cette application est au premier plan")
        self.g_light.setCheckable(True)
        self.g_light.toggled.connect(self.on_light_toggled)
        gl = QVBoxLayout(self.g_light)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("Pinceau :"))
        self.b_brush = QPushButton()
        self.b_brush.setFixedWidth(70)
        self.b_brush.clicked.connect(self.pick_brush)
        tools.addWidget(self.b_brush)
        for c in [config.ORANGE, config.GREEN, config.BLUE, config.RED, config.PURPLE, config.CYAN,
                  config.YELLOW, "ffffff", config.GREY]:
            b = QPushButton()
            b.setFixedSize(26, 22)
            b.setStyleSheet(f"background:#{c}; border:1px solid #666;")
            b.clicked.connect(lambda _, c=c: self.set_brush(c))
            tools.addWidget(b)
        tools.addSpacing(16)
        tools.addWidget(QLabel("Autres touches :"))
        self.cb_effect = QCheckBox("comme l'effet du clavier")
        self.cb_effect.setToolTip("Les touches non coloriées et les barres lumineuses gardent la couleur de "
                                  "l'effet enregistré dans le clavier.\nL'animation s'arrête : le clavier n'a "
                                  "qu'une couche d'éclairage, le coloriage par touche la remplace.")
        self.cb_effect.toggled.connect(self.on_follow_effect)
        tools.addWidget(self.cb_effect)
        self.b_base = QPushButton()
        self.b_base.setFixedWidth(70)
        self.b_base.clicked.connect(self.pick_base)
        tools.addWidget(self.b_base)
        tools.addStretch(1)
        gl.addLayout(tools)
        hint = QLabel("Clic gauche : colorier (on peut glisser) · clic droit : effacer · "
                      "clic sur la barre du haut : la colorier")
        hint.setStyleSheet("color: gray")
        gl.addWidget(hint)
        self.kb = KeyboardView(self.legends)
        self.kb.changed.connect(self.on_edit)
        gl.addWidget(self.kb, 1)
        prev = QHBoxLayout()
        b_try = QPushButton("Essayer sur le clavier")
        b_try.clicked.connect(self.preview)
        b_back = QPushButton("Revenir à l'effet du clavier")
        b_back.clicked.connect(lambda: self.run_ql("light", "stored"))
        b_clear = QPushButton("Tout effacer")
        b_clear.clicked.connect(self.clear_keys)
        for b in (b_try, b_back, b_clear):
            prev.addWidget(b)
        prev.addStretch(1)
        gl.addLayout(prev)
        el.addWidget(self.g_light, 1)

        self.default_note = QLabel()
        self.default_note.setWordWrap(True)
        el.addWidget(self.default_note)

        self.set_brush("ff3000")
        self.kb.effect_color = config.effect_background(quietlinux())
        self.refresh_list(0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(2000)
        self.poll()

    # list ---------------------------------------------------------------
    def refresh_list(self, select):
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItem(QListWidgetItem("Toutes les applications (par défaut)"))
        for app in self.cfg["apps"]:
            self.list.addItem(QListWidgetItem(app["name"]))
        self.list.blockSignals(False)
        self.list.setCurrentRow(select)
        self.show_entry(select)

    def current_app(self):
        i = self.list.currentRow()
        return self.cfg["apps"][i - 1] if i > 0 else None

    def show_entry(self, i):
        if i < 0:
            return
        self.loading = True
        app = self.current_app()
        is_default = app is None
        self.g_app.setVisible(not is_default)
        self.g_light.setVisible(not is_default)
        for key in config.M_KEYS:
            cb, r = self.managed[key], self.rows[key]
            cb.blockSignals(True)
            cb.setChecked(key in self.cfg["managed_keys"])
            cb.blockSignals(False)
            cb.setEnabled(is_default)
            # on the defaults page, "inherit" means the key's factory action: not offered
            r.kind.model().item(0).setEnabled(not is_default)
            if is_default:
                r.set_action(self.cfg["defaults"].get(key, {"type": "none"}))
            else:
                r.set_action(app.get("keys", {}).get(key))
            r.setEnabled(key in self.cfg["managed_keys"])
        if is_default:
            self.managed_note.setText(
                "Coche les touches que QuietApps doit piloter. Une touche pilotée est réglée une fois dans le "
                "clavier pour ne plus rien envoyer d'elle-même ; QuietApps fait alors l'action de "
                "l'application au premier plan, sinon celle choisie ici. Il faut que le service QuietApps tourne.")
            self.default_note.setText(
                "Les effets lumineux, les autres touches, les macros et le mode jeu se règlent dans "
                "« Réglages du clavier » (QuietLinux), comme dans IO Center.")
        else:
            self.managed_note.setText("Actions de cette application. Seules les touches cochées dans "
                                      "« Toutes les applications » sont modifiables.")
            self.default_note.setText("")
            self.e_name.setText(app["name"])
            self.e_match.setText(", ".join(app.get("match", [])))
            lighting = app.get("lighting")
            self.g_light.setChecked(bool(lighting))
            self.kb.set_lighting(copy.deepcopy(lighting) if lighting else {"base": config.EFFECT, "top": "", "keys": {}})
            self.kb.setEnabled(bool(lighting))
            self.update_base_button()
        self.loading = False

    def fill_add_menu(self):
        self.add_menu.clear()
        status = dbus_call("Status")
        recent = json.loads(status)["recent"] if status else []
        known = {m.lower() for a in self.cfg["apps"] for m in a.get("match", [])}
        any_item = False
        for w in recent:
            ids = [i for i in (w["class"], w["desktop"]) if i]
            if not ids or {i.lower() for i in ids} & known or w["class"] in ("quietapps", "python3"):
                continue
            label = f"{w['caption'] or ids[0]}  [{', '.join(ids)}]"
            act = QAction(label, self)
            act.triggered.connect(lambda _, w=w, ids=ids: self.add_app(w["caption"] or ids[0], ids))
            self.add_menu.addAction(act)
            any_item = True
        if not any_item:
            a = self.add_menu.addAction("(aucune fenêtre récente : passe d'abord sur l'application)")
            a.setEnabled(False)
        self.add_menu.addSeparator()
        self.add_menu.addAction("Application vide…", lambda: self.add_app("Nouvelle application", []))

    def add_app(self, name, ids):
        name = name.split(" — ")[-1].split(" - ")[-1][:40] or "Application"
        self.cfg["apps"].append({"name": name, "match": [i.lower() for i in ids], "keys": {}, "lighting": None})
        self.dirty = True
        self.refresh_list(len(self.cfg["apps"]))

    def delete_app(self):
        app = self.current_app()
        if not app:
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le profil « {app['name']} » ?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.cfg["apps"].remove(app)
        self.dirty = True
        self.refresh_list(0)

    # editing ------------------------------------------------------------------
    def on_edit(self, *_):
        if self.loading:
            return
        app = self.current_app()
        if app is None:
            for key, r in self.rows.items():
                self.cfg["defaults"][key] = r.action() or {"type": "none"}
        else:
            app["name"] = self.e_name.text().strip() or "Application"
            app["match"] = [m.strip().lower() for m in self.e_match.text().split(",") if m.strip()]
            keys = {}
            for key, r in self.rows.items():
                a = r.action()
                if a is not None:
                    keys[key] = a
            app["keys"] = keys
            app["lighting"] = copy.deepcopy(self.kb.lighting) if self.g_light.isChecked() else None
            item = self.list.currentItem()
            if item:
                item.setText(app["name"])
        self.dirty = True

    def on_managed(self, *_):
        self.cfg["managed_keys"] = [k for k in config.M_KEYS if self.managed[k].isChecked()]
        for k, r in self.rows.items():
            r.setEnabled(k in self.cfg["managed_keys"])
        self.dirty = True

    def on_light_toggled(self, on):
        self.kb.setEnabled(on)
        self.on_edit()

    def set_brush(self, c):
        self.kb.brush = c
        self.b_brush.setStyleSheet(f"background:#{c}; border:1px solid #666;")
        self.b_brush.setText("")

    def pick_brush(self):
        c = QColorDialog.getColor(QColor("#" + self.kb.brush), self, "Couleur du pinceau")
        if c.isValid():
            self.set_brush(c.name()[1:])

    def on_follow_effect(self, on):
        if self.loading:
            return
        if on:
            self.kb.lighting["base"] = config.EFFECT
        elif self.kb.lighting.get("base") == config.EFFECT:
            self.kb.lighting["base"] = "080808"
        self.update_base_button()
        self.kb.update()
        self.on_edit()

    def pick_base(self):
        cur = self.kb.lighting.get("base") or "000000"
        if cur == config.EFFECT:
            cur = self.kb.effect_color
        c = QColorDialog.getColor(QColor("#" + cur), self,
                                  "Couleur des autres touches")
        if c.isValid():
            self.kb.lighting["base"] = c.name()[1:]
            self.update_base_button()
            self.kb.update()
            self.on_edit()

    def update_base_button(self):
        follow = self.kb.lighting.get("base") == config.EFFECT
        self.cb_effect.blockSignals(True)
        self.cb_effect.setChecked(follow)
        self.cb_effect.blockSignals(False)
        self.b_base.setVisible(not follow)
        b = self.kb.lighting.get("base") or "000000"
        if not follow:
            self.b_base.setStyleSheet(f"background:#{b}; border:1px solid #666;")

    def clear_keys(self):
        self.kb.lighting["keys"] = {}
        self.kb.update()
        self.on_edit()

    def preview(self):
        self.run_ql("light", "set", *config.lighting_args(self.kb.lighting, self.kb.effect_color))

    def run_ql(self, *args):
        code, out = ql(*args)
        self.statusBar().showMessage(("OK" if code == 0 else "Erreur : " + out)[:200], 6000)
        return code == 0

    # saving -------------------------------------------------------------------
    def bind_managed_keys(self):
        """Write the M-key bindings that changed: report-only for managed keys, factory otherwise."""
        new, old = set(self.cfg["managed_keys"]), set(self.saved_managed)
        if new == old:
            return True
        backup = os.path.join(config.CONFIG_DIR, "sauvegarde-clavier-origine.toml")
        if not os.path.exists(backup):
            code, out = ql("backup", backup)
            if code != 0:
                QMessageBox.warning(self, "Sauvegarde", "Sauvegarde du clavier impossible :\n" + out)
                return False
        for key in config.M_KEYS:
            if (key in new) == (key in old):
                continue
            args = ["bind", key, *report_only(key)] if key in new else ["bind", key, "default"]
            code, out = ql(*args)
            if code != 0:
                QMessageBox.warning(self, "Clavier", f"Réglage de {key} impossible :\n{out}")
                return False
        self.saved_managed = sorted(new)
        return True

    def save(self):
        self.on_edit()
        if not self.bind_managed_keys():
            return
        config.save(self.cfg)
        self.dirty = False
        ok = dbus_call("Reload") is not None
        self.statusBar().showMessage("Enregistré" + ("" if ok else " (le service QuietApps ne tourne pas)"), 6000)

    def poll(self):
        s = dbus_call("Status")
        if s is None:
            self.status.setText("<span style='color:#c33'>Service QuietApps arrêté</span> : "
                                "<code>systemctl --user start quietapps</code>")
            return
        st = json.loads(s)
        kb = "clavier connecté" if st.get("keyboard") else "<span style='color:#c33'>clavier introuvable</span>"
        app = st.get("app") or "aucun profil (par défaut)"
        w = st.get("window", {})
        self.status.setText(f"Service actif · {kb} · fenêtre : <b>{w.get('class') or '?'}</b> → profil : <b>{app}</b>")

    def closeEvent(self, ev):
        if self.dirty:
            r = QMessageBox.question(self, "Modifications", "Enregistrer les modifications ?",
                                     QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                     | QMessageBox.StandardButton.Cancel)
            if r == QMessageBox.StandardButton.Cancel:
                ev.ignore()
                return
            if r == QMessageBox.StandardButton.Save:
                self.save()
        ev.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("QuietApps")
    app.setDesktopFileName("quietapps")
    w = Window()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
