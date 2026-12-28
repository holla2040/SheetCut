"""Runs a job on the pretend cutter with the same loader code that runs the real cuts.

The address is fixed to this PC. Nothing here can reach the real machine.
"""
import re
import threading
import time

from emulator import Emulator                 # also makes the loader's folder importable
import metalfab_gcode as g
from metalfab_load import Cutter
from runner import Runner

HOST = "127.0.0.1"


class Practice(Runner):
    name, doubt = "the pretend cutter", "On the real machine, don't press the button, and stop it there"

    def __init__(self, patience=20):
        super().__init__()
        self.emu, self.patience = Emulator(), patience

    def open(self):
        return Cutter(HOST, self.emu.port)

    def info(self):
        return dict(state=self.state, log=self.log[-12:], no=self.no, machine=self.emu.info())


class Lessons:
    """A pretend cutter of its own for each lesson, so a lesson can't touch anyone's practice job or practice cuts."""
    MOST, IDLE = 12, 1800

    def __init__(self):
        self.all, self.lock = {}, threading.Lock()

    def get(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9]{8,40}", key):
            raise g.JobError("that isn't a lesson")
        with self.lock:
            now = time.monotonic()
            for k in [k for k, (_, seen) in self.all.items() if k != key and now - seen > self.IDLE]:
                self._drop(k)
            if key not in self.all:
                if len(self.all) >= self.MOST:
                    raise g.JobError("too many lessons are open on this computer. Close one, then try again")
                self.all[key] = [Practice(), now]
                self.all[key][0].emu.set(rate=1)
            self.all[key][1] = now
            return self.all[key][0]

    def end(self, key):
        with self.lock:
            if key in self.all:
                self._drop(key)

    def _drop(self, key):
        run, _ = self.all.pop(key)
        run.cancel()
        run.emu.close()
