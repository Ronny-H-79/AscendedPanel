"""Start/Stop/Status einer ARK-Instanz unter Wine bzw. Proton."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import time

from .installer import _plattform_flagge, pump_output
from .instance import Instance
from .rcon import RconClient, RconError

STEAMCMD = os.path.expanduser("~/steamcmd/steamcmd.sh")


class RunnerError(RuntimeError):
    pass


def _env(inst: Instance) -> dict[str, str]:
    env = dict(os.environ)
    env.setdefault("WINEDEBUG", "-all")
    if inst.wine_prefix:
        env["WINEPREFIX"] = os.path.expanduser(inst.wine_prefix)
    env.setdefault("WINEDLLOVERRIDES", "mscoree,mshtml=")
    if getattr(inst, "headless", False):
        # Wine 11 verbindet sich sonst per libwayland (Default wayland-0) und oeffnet ein Fenster
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        runtime = os.path.join(inst.directory, ".runtime")
        os.makedirs(runtime, mode=0o700, exist_ok=True)
        env["XDG_RUNTIME_DIR"] = runtime
    return env


def read_pid(inst: Instance) -> int | None:
    try:
        with open(inst.pid_file) as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    return pid


def is_running(inst: Instance) -> bool:
    return read_pid(inst) is not None


def maintenance_lock(inst: Instance) -> str:
    return os.path.join(inst.directory + ".maintenance")


class maintenance:
    """Kontextmanager: haelt den Supervisor fern, waehrend Dateien ersetzt werden."""

    def __init__(self, inst: Instance, reason: str = "Wartung"):
        self.inst = inst
        self.reason = reason

    def __enter__(self) -> maintenance:
        try:
            with open(maintenance_lock(self.inst), "w") as fh:
                fh.write("%s %s\n" % (time.strftime("%F %T"), self.reason))
        except OSError:
            pass
        return self

    def __exit__(self, *_exc) -> None:
        try:
            os.unlink(maintenance_lock(self.inst))
        except OSError:
            pass


def console_socket(inst: Instance) -> str:
    return os.path.join(inst.directory, ".AscendedPanel-console.sock")


def send_console(inst: Instance, cmd: str) -> str:
    """Befehl ueber den consoled-Socket an die stdin-Pipe des Servers schicken."""
    import socket as _socket
    if not is_running(inst):
        raise RunnerError("Server laeuft nicht")
    path = console_socket(inst)
    if not os.path.exists(path):
        raise RunnerError("kein Konsolen-Socket (Server ohne consoled gestartet?)")
    try:
        with _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM) as s:
            s.settimeout(8)
            s.connect(path)
            s.sendall(cmd.strip().encode())
            reply = s.recv(256).decode("utf-8", "replace")
    except OSError as exc:
        raise RunnerError("Konsolen-Socket: %s" % exc) from exc
    return "gesendet: %s (%s)" % (cmd.strip(), reply)


def tail_console(inst: Instance, lines: int = 60) -> list[str]:
    return tail(inst.console_log, lines)


def _ports_free(inst: Instance) -> list[int]:
    """Belegte Ports zurueckgeben - fremde Prozesse blockieren den Start."""
    import socket as _socket
    busy = []
    for port, kind in ((inst.port, _socket.SOCK_DGRAM), (inst.query_port, _socket.SOCK_DGRAM),
                       (inst.rcon_port, _socket.SOCK_STREAM)):
        sock = _socket.socket(_socket.AF_INET, kind)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError:
            busy.append(port)
        finally:
            sock.close()
    return busy


def _scope_belegt(unit: str) -> bool:
    """Gibt es die systemd-Scope schon? (alte Scope aus einem frueheren Lauf)"""
    try:
        aus = subprocess.run(["systemctl", "--user", "show", "-p", "LoadState", "--value", unit],
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return aus not in ("", "not-found")


def start(inst: Instance, wait: int = 0) -> int:
    if is_running(inst):
        raise RunnerError("laeuft bereits (PID %s)" % read_pid(inst))
    busy = _ports_free(inst)
    if busy:
        raise RunnerError(
            "Port %s ist schon belegt - vermutlich von einer anderen Instanz oder einem anderen "
            "Serverprogramm. Ports in den Einstellungen aendern (Spiel, Query, RCON)."
            % ", ".join(str(p) for p in busy))
    if not os.path.exists(inst.server_exe):
        raise RunnerError("Server nicht installiert: %s fehlt" % inst.server_exe)
    inst.write_ini()
    try:
        os.makedirs(inst.cluster_path, exist_ok=True)
    except OSError:
        pass
    clear_stopped(inst)

    # Firewall: Spiel- und Query-Port freigeben (best effort, blockiert den Start nie)
    try:
        from . import firewall, panellog
        fw = firewall.open_ports(inst)
        if not fw.get("ok"):
            panellog.write("Firewall: Ports fuer %s nicht freigegeben (%s) - "
                           "sudo-Regel fuer ufw pruefen"
                           % (inst.name, "; ".join(fw.get("meldungen", []))[:160]))
    except Exception:  # noqa: BLE001 - Firewall darf den Start nicht verhindern
        pass

    # consoled starten: er haelt die stdin-Pipe und startet die Server-exe.
    # In einer eigenen systemd-Scope, damit Wine-Prozesse nicht in der Prozessgruppe
    # des Web-Dienstes haengen und dessen Neustart blockieren.
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    argv = [sys.executable, "-m", "ascendedpanel.consoled", inst.name]
    launcher = list(argv)
    scope_unit = "AscendedPanel-%s.scope" % re.sub(r"[^A-Za-z0-9_.-]", "-", inst.name)
    if os.environ.get("NOAH_NO_SCOPE") != "1" and shutil.which("systemd-run"):
        # Alte Scope mit gleichem Namen (z. B. nach einem Wine-Wechsel) laesst systemd-run
        # scheitern; der Server liefe dann ohne Scope im Web-Dienst und stirbt bei dessen
        # Neustart - das sah wie ein Spielabsturz aus. Deshalb eindeutig ausweichen.
        if _scope_belegt(scope_unit):
            scope_unit = scope_unit[:-len(".scope")] + "-%d.scope" % int(time.time())
        launcher = ["systemd-run", "--scope", "--collect", "--quiet",
                    "--unit", scope_unit] + argv
        if os.geteuid() != 0:
            # als normaler Benutzer laeuft die Scope ueber den User-Manager (loginctl enable-linger)
            launcher.insert(1, "--user")
            runtime = "/run/user/%d" % os.getuid()
            if os.path.isdir(runtime):
                os.environ.setdefault("XDG_RUNTIME_DIR", runtime)
                os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", "unix:path=%s/bus" % runtime)

    def _spawn(cmd: list[str]) -> None:
        proto = open(os.path.join(inst.directory, ".start.log"), "ab")
        subprocess.Popen(cmd, cwd=base, stdout=proto, stderr=subprocess.STDOUT,
                         start_new_session=True)

    _spawn(launcher)
    deadline = time.time() + 45
    fell_back = False
    while time.time() < deadline:
        if is_running(inst):
            break
        # Scope-Start gescheitert (kein systemd, kein Bus)? Dann ohne Scope versuchen
        if not fell_back and launcher is not argv and time.time() > (deadline - 36):
            _spawn(argv)
            fell_back = True
        time.sleep(0.5)
    else:
        raise RunnerError("Server nicht gestartet - siehe %s" % inst.console_log)
    pid = read_pid(inst)
    if wait and pid:
        deadline = time.time() + wait
        while time.time() < deadline:
            if not is_running(inst):
                raise RunnerError("Prozess beendet - siehe %s" % inst.console_log)
            if server_ready(inst):
                return pid
            time.sleep(5)
    return pid or 0


def _kill_leftovers(inst: Instance) -> None:
    """Prozessreste der Instanz anstoßen zu beenden (nach einem Stop haengt Wine kurz nach)."""
    for pid in instance_pids(inst):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def wait_ports_free(inst: Instance, timeout: float = 25) -> list[int]:
    """Warten, bis Spiel-, Query- und RCON-Port frei sind; eigene Reste dabei wegraeumen.

    Direkt nach einem Stop haelt Wine die Ports manchmal noch ein paar Sekunden - ein sofortiger
    Start scheitert dann mit "Port belegt" und der Server bleibt aus.
    """
    busy = _ports_free(inst)
    deadline = time.time() + timeout
    while busy and time.time() < deadline:
        _kill_leftovers(inst)
        time.sleep(1)
        busy = _ports_free(inst)
    return busy


def restart(inst: Instance, timeout: int = 90) -> str:
    """Stop + Start in einem Zug und mit Begruendung, wenn es nicht klappt.

    Der frueher benutzte Weg ("stop(); sleep(3); start()") verschluckte jede Ausnahme im Thread:
    der Server blieb einfach aus. Hier werden Schritte gesammelt, Ports abgewartet und der Start
    einmal wiederholt - der Aufrufer bekommt am Ende entweder einen Bericht oder eine RunnerError
    mit allen Schritten.
    """
    steps: list[str] = ["stop: " + stop(inst, timeout=timeout)]
    busy = wait_ports_free(inst)
    if busy:
        raise RunnerError("Ports nach dem Stop immer noch belegt (%s) - laeuft ein fremder Prozess "
                          "darauf? (%s)" % (", ".join(str(p) for p in busy), "; ".join(steps)))
    time.sleep(2)
    for attempt in (1, 2):
        try:
            pid = start(inst)
            steps.append("start: PID %s" % pid)
            return ", ".join(steps)
        except RunnerError as exc:
            steps.append("start (Versuch %d) fehlgeschlagen: %s" % (attempt, exc))
            if attempt == 1:
                wait_ports_free(inst, 10)
                time.sleep(3)
    raise RunnerError(", ".join(steps))


def stop_marker(inst: Instance) -> str:
    return os.path.join(inst.directory + ".stopped")


def mark_stopped(inst: Instance) -> None:
    try:
        with open(stop_marker(inst), "w") as fh:
            fh.write(time.strftime("%F %T"))
    except OSError:
        pass


def clear_stopped(inst: Instance) -> None:
    try:
        os.remove(stop_marker(inst))
    except OSError:
        pass


def was_stopped(inst: Instance) -> bool:
    return os.path.exists(stop_marker(inst))


def instance_pids(inst: Instance) -> list[int]:
    """Alle Prozesse dieser Instanz - auch die Wine-Kinder.

    Der PID in der PID-Datei gehoert dem Starter (consoled), nicht dem Spiel.
    Beim Beenden verschwindet der Starter zuerst, waehrend ArkAscendedServer.exe
    und wineserver noch laufen. Deshalb ueber die Kommandozeile suchen.
    """
    base = os.path.realpath(inst.directory)
    needle = os.path.join(base, "ShooterGame")
    own = os.getpid()
    pids: list[int] = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return pids
    for entry in entries:
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid == own:
            continue
        try:
            with open("/proc/%d/cmdline" % pid, "rb") as fh:
                raw = fh.read().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if needle in raw or ("ArkAscendedServer.exe" in raw and base in raw):
            pids.append(pid)
    return pids


GAME_EXES = ("ArkAscendedServer.exe", "AsaApiLoader.exe")


def game_pid(inst: Instance) -> int | None:
    """PID des eigentlichen Spielprozesses (nicht des Starter-Wrappers).

    `start.exe` (Proton) bleibt oft stehen, obwohl das Spiel schon weg ist - dann haelt
    es sogar den Spielport und die Karte wirkt im Panel "online". Nur ein Prozess mit
    ArkAscendedServer.exe/AsaApiLoader.exe zaehlt deshalb als laufendes Spiel.
    """
    own = os.getpid()
    for pid in instance_pids(inst):
        if pid == own:
            continue
        try:
            with open("/proc/%d/cmdline" % pid, "rb") as fh:
                raw = fh.read().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if any(exe in raw for exe in GAME_EXES):
            return pid
    return None


def game_running(inst: Instance) -> bool:
    return game_pid(inst) is not None


# Laufende Stop-Vorgaenge: Name -> Startzeit. Die Karte zeigt damit "FAHRT HERUNTER",
# solange der Prozess noch lebt (sonst stand dort bis zum letzten Moment "LAEUFT").
STOP_STATE: dict[str, float] = {}


def stop(inst: Instance, timeout: int = 45) -> str:
    """Beendet die Instanz und meldet, was passiert ist.

    Setzt waehrend des Vorgangs STOP_STATE, damit die Oberflaeche den Zustand
    anzeigen kann.

    Reihenfolge: SaveWorld -> DoExit -> warten, bis wirklich kein Prozess der
    Instanz mehr laeuft -> SIGTERM an die Gruppe -> SIGKILL auf die Reste.
    """
    STOP_STATE[inst.name] = time.time()
    try:
        return _stop(inst, timeout)
    finally:
        STOP_STATE.pop(inst.name, None)


def _stop(inst: Instance, timeout: int = 45) -> str:
    """Arbeitsteil von stop() - ohne Zustandsverwaltung."""
    started = time.time()
    pid = read_pid(inst)
    leftovers = instance_pids(inst)
    if pid is None and not leftovers:
        mark_stopped(inst)          # gewollt aus: Supervisor soll nicht neu starten
        return "lief nicht"
    steps: list[str] = []
    mark_stopped(inst)

    # 1. Sauber ueber RCON: Welt speichern, dann beenden
    try:
        with RconClient("127.0.0.1", inst.rcon_port, inst.admin_pw, timeout=15) as rc:
            rc.command("SaveWorld", timeout=20)
            steps.append("SaveWorld ok")
            rc.command("DoExit", timeout=8)
            steps.append("DoExit gesendet")
    except (RconError, OSError) as exc:
        steps.append("RCON nicht erreichbar (%s)" % exc.__class__.__name__)

    # 2. Warten, bis die Prozesse der Instanz wirklich weg sind
    rcon_ok = "SaveWorld ok" in steps
    grace = timeout if rcon_ok else min(15, timeout)
    deadline = time.time() + grace
    while time.time() < deadline:
        if not instance_pids(inst):
            _cleanup(inst)
            steps.append("beendet nach %.0f s" % (time.time() - started))
            return ", ".join(steps)
        time.sleep(1)

    # 3. SIGTERM an die Prozessgruppe, dann an die Reste
    targets = instance_pids(inst)
    if pid is not None:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except OSError:
            pass
    for target in targets:
        try:
            os.kill(target, signal.SIGTERM)
        except OSError:
            pass
    if targets or pid is not None:
        steps.append("SIGTERM")

    for _ in range(15):
        time.sleep(1)
        if not instance_pids(inst):
            _cleanup(inst)
            steps.append("beendet nach %.0f s" % (time.time() - started))
            return ", ".join(steps)

    # 4. SIGKILL auf alles, was uebrig ist
    for target in instance_pids(inst):
        try:
            os.kill(target, signal.SIGKILL)
        except OSError:
            pass
    if pid is not None:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            pass
    steps.append("SIGKILL nach %.0f s" % (time.time() - started))
    _cleanup(inst)
    return ", ".join(steps)


def _cleanup(inst: Instance) -> None:
    for datei in (inst.pid_file, ready_file(inst)):
        try:
            os.unlink(datei)
        except OSError:
            pass


def tail(path: str, lines: int = 20) -> list[str]:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - 65536))
            data = fh.read().decode("utf-8", "replace")
    except OSError:
        return []
    return [ln.rstrip("\r") for ln in data.splitlines()[-lines:]]


def ready_file(inst: Instance) -> str:
    return os.path.join(inst.directory, ".AscendedPanel.ready")


def _pid_alter(pid: int) -> float:
    """Laufzeit des Prozesses in Sekunden (0.0, wenn nicht lesbar)."""
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8") as fh:
            felder = fh.read().rsplit(") ", 1)[1].split()
        start_ticks = float(felder[19])          # Feld 22 = starttime
        hz = os.sysconf("SC_CLK_TCK")
        with open("/proc/uptime", encoding="utf-8") as fh:
            system_uptime = float(fh.read().split()[0])
        return system_uptime - start_ticks / hz
    except (OSError, ValueError, IndexError):
        return 0.0


def _ready_merken(inst: Instance, pid: int) -> None:
    try:
        with open(ready_file(inst), "w", encoding="utf-8") as fh:
            fh.write(str(pid))
    except OSError:
        pass


def server_ready(inst: Instance) -> bool:
    """Bereit = Marker nach dem letzten 'Log file open' und kein 'Log file closed' danach.

    Der Marker steht nur einmal beim Hochfahren im Log. Nach ein paar Stunden ist er aus
    dem gelesenen Ende (letzte 64 KB) herausgerutscht - die Karte zeigte dann dauerhaft
    "Startet", obwohl der Server lief. Deshalb wird eine einmal erkannte Bereitschaft mit
    der PID gemerkt (andere PID = Neustart, dann neu pruefen). Laeuft der Prozess schon
    laenger als fuenf Minuten, gilt er ebenfalls als bereit.
    """
    pid = read_pid(inst)
    if pid is None:
        return False
    try:
        with open(ready_file(inst), encoding="utf-8") as fh:
            if fh.read().strip() == str(pid):
                return True
    except OSError:
        pass
    lines = tail(inst.log_path, 3000)
    start = -1
    for idx in range(len(lines) - 1, -1, -1):
        if "Log file open" in lines[idx]:
            start = idx
            break
    if start >= 0:
        for line in lines[start + 1:]:
            if "Log file closed" in line:
                return False
            if "has successfully started" in line:
                _ready_merken(inst, pid)
                return True
    # Marker nicht (mehr) im Log-Fenster: ein Server, der seit Minuten laeuft, ist bereit.
    if _pid_alter(pid) > 300:
        _ready_merken(inst, pid)
        return True
    return False


def last_log_line(inst: Instance) -> str:
    lines = tail(inst.log_path, 1)
    return lines[-1] if lines else ""


def status(inst: Instance) -> dict[str, object]:
    pid = read_pid(inst)
    info: dict[str, object] = {
        "name": inst.name,
        "pid": pid,
        "running": pid is not None,
        "ready": server_ready(inst) if pid else False,
        "last_log": last_log_line(inst)[:160],
    }
    if pid:
        try:
            with RconClient("127.0.0.1", inst.rcon_port, inst.admin_pw, timeout=12) as rc:
                out = rc.command("ListPlayers", timeout=12)
                info["players"] = [zeile for zeile in out.splitlines() if zeile.strip()]
                info["rcon"] = "ok"
        except (RconError, OSError) as exc:
            info["rcon"] = "fehler: %s" % exc.__class__.__name__
    return info


UPDATE_STATE: dict[str, object] = {"name": "", "running": False, "started": 0.0}


def update_log_path(inst: Instance) -> str:
    return os.path.join(inst.directory, ".update.log")


def update_lock_path(inst: Instance) -> str:
    """Existiert genau waehrend eines laufenden Updates - auch wenn ein anderer Prozess es startet."""
    return os.path.join(inst.directory, ".update.lock")


def _manifest_zuruecklegen(inst: Instance) -> None:
    """Kaputten Steam-Zustand (StateFlags 0x6) wegraeumen: Manifest und Download-Rest."""
    import shutil
    sa = os.path.join(inst.directory, "steamapps")
    ablage = os.path.join(inst.directory, ".update-reparatur-%s" % time.strftime("%Y%m%d-%H%M%S"))
    try:
        os.makedirs(ablage, exist_ok=True)
        for name in ("appmanifest_2430930.acf", "downloading"):
            quelle = os.path.join(sa, name)
            if os.path.exists(quelle):
                shutil.move(quelle, os.path.join(ablage, name))
    except OSError:
        pass


def update_laeuft(inst: Instance) -> bool:
    """Laeuft wirklich ein Update? Die Lock-Datei kann verwaist sein, wenn der Prozess
    (z. B. durch einen Neustart des Web-Dienstes) beendet wurde - dann PID pruefen."""
    pfad = update_lock_path(inst)
    try:
        with open(pfad, encoding="utf-8") as fh:
            felder = fh.read().split()
    except OSError:
        return False
    pid = int(felder[0]) if felder and felder[0].isdigit() else 0
    lebendig = True
    if pid:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            lebendig = False
        except PermissionError:
            lebendig = True
    if not lebendig:
        try:
            os.unlink(pfad)
        except OSError:
            pass
        _history_notiz(inst, "%s ABBRUCH Update-Prozess %d war nicht mehr da"
                       % (time.strftime("%d.%m.%Y %H:%M:%S"), pid))
        return False
    return True


def update_history_path(inst: Instance) -> str:
    """Kurzprotokoll aller Updates (Zeitpunkt, Build vorher/nachher, Ergebnis)."""
    return os.path.join(inst.directory, ".update-history.log")


def update_history(inst: Instance, zeilen: int = 40) -> list[str]:
    try:
        with open(update_history_path(inst), encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines()[-zeilen:]
    except OSError:
        return []


def _history_notiz(inst: Instance, text: str) -> None:
    try:
        zeilen = update_history(inst, 400)
        zeilen.append(text)
        with open(update_history_path(inst), "w", encoding="utf-8") as fh:
            fh.write("\n".join(zeilen[-400:]) + "\n")
    except OSError:
        pass


def update(inst: Instance, validate: bool = True) -> int:
    """SteamCMD-Update. Die Ausgabe landet in .update.log, damit die Oberflaeche mitlesen kann."""
    argv = ([STEAMCMD] + _plattform_flagge("2430930") +
            ["+force_install_dir", inst.directory, "+login", "anonymous",
             "+app_update", "2430930"])
    if validate:
        argv.append("validate")
    argv.append("+quit")
    log = update_log_path(inst)
    UPDATE_STATE.update({"name": inst.name, "running": True, "started": time.time()})
    build_vorher = installed_build(inst)
    _history_notiz(inst, "%s START build=%s validate=%s"
                   % (time.strftime("%d.%m.%Y %H:%M:%S"), build_vorher or "?", "ja" if validate else "nein"))
    try:
        with open(update_lock_path(inst), "w", encoding="utf-8") as lk:
            lk.write("%d %s\n" % (os.getpid(), time.strftime("%d.%m.%Y %H:%M:%S")))
    except OSError:
        pass
    def _lauf(modus: str) -> int:
        with open(log, modus, encoding="utf-8", errors="replace") as fh:
            fh.write("steamcmd %s\n" % " ".join(argv[3:]))
            fh.flush()
            proc = subprocess.Popen(argv, cwd=os.path.expanduser("~/steamcmd"),
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            pump_output(proc.stdout, lambda t: (fh.write(t + "\n"), fh.flush()))
            return proc.wait()

    try:
        rc = _lauf("w")
        if rc == 8 and "state is 0x6" in "".join(tail(log, 20)):
            # SteamCMD verweigert mit 0x6 (Update noetig + halb installiert), wenn der
            # appmanifest-Zustand kaputt ist. Manifest beiseitelegen, dann neu verifizieren.
            _history_notiz(inst, "%s REPARATUR appmanifest_2430930.acf beiseitegelegt"
                           % time.strftime("%d.%m.%Y %H:%M:%S"))
            _manifest_zuruecklegen(inst)
            rc = _lauf("a")
        build_nachher = installed_build(inst)
        _history_notiz(inst, "%s ENDE rc=%d build=%s%s"
                       % (time.strftime("%d.%m.%Y %H:%M:%S"), rc, build_nachher or "?",
                          "" if build_nachher == build_vorher else " (neu)"))
        return rc
    finally:
        UPDATE_STATE["running"] = False
        try:
            os.unlink(update_lock_path(inst))
        except OSError:
            pass


# ------------------------------------------------------------------ Updates
def installed_build(inst: Instance) -> str | None:
    """BuildID der installierten Serverdateien (Steam schreibt sie in die ACF)."""
    import re as _re
    path = os.path.join(inst.directory, "steamapps", "appmanifest_2430930.acf")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            txt = fh.read()
    except OSError:
        return None
    m = _re.search(r'"buildid"\s+"(\d+)"', txt)
    return m.group(1) if m else None


def remote_build(timeout: int = 180) -> str | None:
    """Aktueller BuildID des public-Zweigs laut Steam."""
    import re as _re
    try:
        res = subprocess.run(
            [STEAMCMD, "+login", "anonymous", "+app_info_print", "2430930", "+quit"],
            capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    m = _re.search(r'"buildid"\s+"(\d+)"', res.stdout)
    return m.group(1) if m else None


# Update-Abfrage bei Steam ist teuer (eigener steamcmd-Prozess): Ergebnis 15 Minuten merken.
UPDATE_TTL = 900
_UPDATE_CACHE: dict[str, tuple[float, dict[str, object]]] = {}


def check_update(inst: Instance, max_age: float | None = None) -> dict[str, object]:
    """Installierter vs. verfuegbarer Build.

    ``max_age`` in Sekunden: 0 = immer frisch bei Steam nachfragen, ``None`` = UPDATE_TTL.
    Ohne Cache lief beim offenen Browser jede Minute ein steamcmd-Prozess.
    """
    grenze = UPDATE_TTL if max_age is None else max_age
    jetzt = time.time()
    treffer = _UPDATE_CACHE.get(inst.name)
    if treffer and grenze > 0 and jetzt - treffer[0] < grenze:
        daten = dict(treffer[1])
        daten["cached"] = True
        daten["age"] = int(jetzt - treffer[0])
        return daten
    got = installed_build(inst)
    want = remote_build(app_id=inst.profile.server_app_id) if hasattr(inst, "profile") else remote_build()
    daten = {
        "installed": got,
        "available": want,
        "up_to_date": (got is not None and got == want) if want else None,
        "running": is_running(inst),
        "cached": False,
        "age": 0,
        "reason": ("not_installed" if got is None
                   else ("steam_unreachable" if want is None else None)),
    }
    _UPDATE_CACHE[inst.name] = (jetzt, {k: v for k, v in daten.items() if k not in ("cached", "age")})
    return daten

def update_installed(inst: Instance, restart_after: bool = True,
                     validate_update: bool = True,
                     keep_stopped: bool = False) -> dict[str, object]:
    """Sauber updaten: stoppen, Backup, SteamCMD, wieder starten - unter Wartungssperre.

    keep_stopped: lief die Instanz vor dem Update nicht, bleibt sie danach aus.
    Damit aktualisiert der Zeitplan auch Karten, die gerade nicht in der
    Rotation sind, ohne sie hochzufahren.
    """
    with maintenance(inst, "Update"):
        steps: list[str] = []
        was_running = is_running(inst)
        if was_running:
            steps.append("stop: " + stop(inst, timeout=90))
            time.sleep(3)
        # Daten vor dem Update sichern (Welt + Configs)
        try:
            from . import backups as _bk
            info = _bk.create(inst, label="vor-update")
            steps.append("Backup vor Update: %s (%.1f MB)" % (info["file"], info["size_mb"]))
        except Exception as exc:  # noqa: BLE001 - Update nicht blockieren
            steps.append("Backup vor Update fehlgeschlagen: %s" % exc)

        rc = update(inst, validate=validate_update)
        steps.append("steamcmd exit %d" % rc)
        if rc != 0:
            return {"ok": False, "steps": steps, "restart": False}
        started = False
        stays_off = bool(keep_stopped and not was_running)
        if restart_after and not stays_off:
            try:
                pid = start(inst, wait=300)
                started = True
                steps.append("start: PID %s" % pid)
            except RunnerError as exc:
                steps.append("start fehlgeschlagen: %s" % exc)
        elif stays_off:
            steps.append("bleibt aus (lief vor dem Update nicht)")
        return {"ok": rc == 0 and (started or stays_off), "steps": steps,
                "restart": started, "stayed_off": stays_off}
