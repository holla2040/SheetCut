"""Runs a job on the pretend cutter with the same loader code that runs the real cuts.

The address is fixed to this PC. Nothing here can reach the real machine.
"""
import re
import threading
import time

from emulator import Emulator                 # also makes the loader's folder importable
import metalfab_gcode as g
from metalfab_load import Cutter
from machine import Machine
from runner import BUSY, Runner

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

    brief = info


class Emulated(Machine):
    """The pretend cutter that Machine control uses on Emulated. It does all the real one does, so the PC and the phone can both work it."""
    name, doubt, patience = Practice.name, Practice.doubt, 20

    def __init__(self):
        self.emu = Emulator()
        self.emu.set(rate=1)                # in real time, so the time left is true
        self.emu.calibrated = False         # as on the real one, Calibrate has to be done first. Here it always works
        super().__init__("", self.emu.port)

    def _saved(self):
        return HOST

    def _remember(self):
        pass

    def join(self):
        if self.c is None and self.state not in BUSY:
            self.connect(HOST)

    def begin(self, data, psi, about):
        try:
            self.join()
        except g.JobError:                  # its pretend cable is out. The job then fails as it would on the real one
            self.job = dict(about)
            return self.load(data, psi)
        self.load_job(data, psi, about)

    def air(self, psi):
        """There's no regulator to turn here, so the air is always what the job wants."""
        if isinstance(psi, (int, float)) and self.state not in BUSY:
            self.emu.set(psi=psi)

    def load_job(self, data, psi, about, other_firmware=False):
        self.air(psi)
        super().load_job(data, psi, about, other_firmware)

    def brief(self):
        """For the PC's Emulated panel."""
        return dict(state=self.state, log=self.log[-12:], no=self.no, machine=self.emu.info(), busy=self.busy, calibrated=self.emu.calibrated, cal_at=self.cal_at, paused=self.paused if self.state == "cutting" else "")

    def info(self):
        r, e = super().info(), self.emu.info()
        if r["job"]["at"] is not None:
            r["job"].update(at=e["at"], seconds=e["total"])         # its clock runs faster
        return r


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
