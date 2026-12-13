// SPDX-License-Identifier: GPL-3.0-or-later
// QuietApps: report the active window to the QuietApps service over D-Bus.
function report(w) {
    if (!w) return;
    callDBus("fr.quietapps.Daemon", "/fr/quietapps/Daemon", "fr.quietapps.Daemon",
             "WindowActivated",
             String(w.resourceClass || ""), String(w.caption || ""), String(w.desktopFileName || ""));
}
workspace.windowActivated.connect(report);
report(workspace.activeWindow);
