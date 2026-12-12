"""Health-Check: verwaister Starter ohne Spielprozess wird als Absturz erkannt."""
from __future__ import annotations

import os
import tempfile
import time
import unittest

from ascendedpanel import runner
from ascendedpanel.instance import Instance
from ascendedpanel.supervisor import Supervisor


class StarterHaengtTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.inst = Instance(name="Probe", directory=self.tmp.name)
        self.sup = Supervisor(self.inst)
        self.sup.state.clear()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _pid_datei(self, alter_sekunden: float) -> None:
        with open(self.inst.pid_file, "w") as fh:
            fh.write(str(os.getpid()))
        jetzt = time.time()
        os.utime(self.inst.pid_file, (jetzt - alter_sekunden, jetzt - alter_sekunden))

    def test_ohne_pid_datei_kein_haenger(self) -> None:
        self.assertFalse(self.sup._starter_hing())

    def test_frischer_starter_kein_haenger(self) -> None:
        self._pid_datei(5)
        self.assertFalse(self.sup._starter_hing())

    def test_alte_pid_ohne_spiel_ist_haenger(self) -> None:
        self._pid_datei(max(120, int(self.inst.hang_seconds) + 30))
        self.assertFalse(runner.game_running(self.inst))
        self.assertTrue(self.sup._starter_hing())

    def test_health_meldet_game_feld(self) -> None:
        h = self.sup.health()
        self.assertIn("game", h)
        self.assertFalse(h["game"])


if __name__ == "__main__":
    unittest.main()
