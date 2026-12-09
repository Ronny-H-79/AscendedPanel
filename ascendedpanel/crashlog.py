"""Absturzbericht: sammelt Beweise, wenn eine Instanz ohne Abschied verschwindet.

Der reine Hinweis "Prozess weg (Absturz)" hilft bei der Ursachensuche nicht weiter.
Beim naechsten Absturz sollen Kernel-Log, Speicherlage, die letzten Server- und
Konsolenzeilen und vorhandene Core-Dateien zusammen in einer Datei liegen.
"""
from __future__ import annotations

import glob
import os
import subprocess
import time

from . import runner
from .instance import Instance

MAX_BERICHTE = 5          # so viele Berichte bleiben je Instanz liegen


def _lauf(befehl: list[str], timeout: int = 10) -> str:
    """Kommando ausfuehren und Ausgabe einsammeln - Fehler sind hier normal."""
    try:
        p = subprocess.run(befehl, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return ((p.stdout or "") + (p.stderr or "")).strip()


def _letzte(zeilen: int, text: str) -> str:
    out = text.splitlines()
    return "\n".join(out[-zeilen:]) if out else "(leer)"


def _cores(inst: Instance) -> str:
    muster = [
        os.path.join(inst.directory, "core*"),
        os.path.join(inst.directory, "*.core"),
        "/var/crash/*%s*" % inst.name,
        "/var/crash/ark/*%s*" % inst.name,
    ]
    treffer: list[str] = []
    for m in muster:
        treffer.extend(glob.glob(m))
    if not treffer:
        return "(keine)"
    return "\n".join(sorted(treffer)[-10:])


def _aufraeumen(inst: Instance) -> None:
    alt = sorted(glob.glob(os.path.join(inst.directory, ".ascendedpanel-crash-*.log")))
    for pfad in alt[:-MAX_BERICHTE]:
        try:
            os.unlink(pfad)
        except OSError:
            pass


def bericht(inst: Instance, grund: str, pid: int | None = None) -> str:
    """Schreibt den Bericht in das Instanzverzeichnis und liefert den Pfad."""
    jetzt = time.strftime("%Y-%m-%d %H:%M:%S")
    pfad = os.path.join(inst.directory, ".ascendedpanel-crash-%s.log" % time.strftime("%Y%m%d-%H%M%S"))
    teile: list[str] = [
        "=== Absturzbericht %s ===" % jetzt,
        "Instanz:  %s (Map %s, Port %d)" % (inst.name, inst.map, inst.port),
        "Grund:    %s" % grund,
        "Letzte PID: %s" % (pid if pid else "unbekannt"),
        "Wine:     %s" % inst.wine_bin,
        "Log:      %s" % inst.log_path,
        "",
        "--- Speicher (free -m) ---",
        _lauf(["free", "-m"]) or "(nicht lesbar)",
        "",
        "--- Kernel, letzte 2 Minuten ---",
        # dmesg zuerst: journalctl -k ist fuer den Panel-Benutzer meist gesperrt und liefert
        # dann nur den Hinweis "No entries" samt Rechte-Tipp.
        _letzte(30, _lauf(["dmesg", "--ctime"]) or _lauf(["journalctl", "-k", "--since", "-2 min", "--no-pager"]))
        or "(nicht lesbar, Rechte?)",
        "",
        "--- Server-Log, letzte 60 Zeilen ---",
        "\n".join(runner.tail(inst.log_path, 60)) or "(kein Log)",
        "",
        "--- Konsole, letzte 20 Zeilen ---",
        "\n".join(runner.tail(inst.console_log, 20)) or "(keine Konsole)",
        "",
        "--- Core-Dateien ---",
        _cores(inst),
        "",
    ]
    try:
        with open(pfad, "w", encoding="utf-8") as fh:
            fh.write("\n".join(teile) + "\n")
    except OSError:
        return ""
    _aufraeumen(inst)
    return pfad
