"""Runs a job on the pretend cutter with the same loader code that ran the real cuts.

The address is fixed to this PC. Nothing here can reach the real machine.
"""
import re
import threading
import time

from emulator import Emulator, g
from metalfab_load import RESTING, Cutter

HOST = "127.0.0.1"
BUSY = ("checking", "loading", "ready", "cutting", "cancelling", "reconnecting")


class Practice:
    def __init__(self, patience=20):
        self.emu, self.patience = Emulator(), patience
        self.state, self.log, self.want = "idle", [], None
        self.lock, self.no = threading.Lock(), 0

    def say(self, text):
        self.log = (self.log + [dict(t=time.strftime("%H:%M:%S"), text=text)])[-60:]

    def go(self, state, text):
        self.state = state
        self.say(text)

    def info(self):
        return dict(state=self.state, log=self.log[-12:], no=self.no, **{"machine": self.emu.info()})

    def load(self, data, psi):
        with self.lock:
            if self.state in BUSY:
                raise g.JobError("a job is already on the pretend cutter")
            g.check(data)
            self.want, self.log, self.no = None, [], self.no + 1
            self.go("checking", "Checking the pretend cutter")
            threading.Thread(target=self._run, args=(data, psi), daemon=True).start()

    def cancel(self):
        if self.state in BUSY:
            self.want = "cancel"
            self.say("Cancel asked for")

    def _run(self, data, psi):
        c, started = None, False
        try:
            c = Cutter(HOST, self.emu.port)
            mode, alarms = c.status()
            if mode.get("mode") not in RESTING:
                raise g.JobError("it's busy; nothing was sent")
            if alarms and alarms != "[]":
                raise g.JobError(f"it has an active alarm ({alarms[0].get('type') if isinstance(alarms, list) else alarms}); nothing was sent")
            now = c.wait_psi()
            if now is None:
                raise g.JobError("couldn't read the gas pressure; nothing was sent")
            if abs(now - psi) > 5:
                raise g.JobError(f"the gas is at {now:.0f} PSI but this job wants {psi:g}; nothing was sent")
            self.go("loading", f"Gas {now:.0f} PSI. Sending {len(data) / 1024:.0f} KB")
            c.load(data)
            self.go("ready", "Loaded. Waiting for the button on the machine")
            while True:
                if self.want:
                    self.go("cancelling", "Cancelling")
                    c.cancel()
                    return self.go("cancelled", "Cancelled" + (" during the cut" if started else "; nothing was cut"))
                try:
                    mode, _ = c.status()
                    events = c.job_events()
                except OSError:
                    c = self._again(c)
                    self.go("cutting" if started else "ready", "Connected again; the job is still there")
                    continue
                if mode.get("subMode") == "working" and not started or "WORK_STARTED" in events:
                    started = True
                    self.go("cutting", "Cutting")
                if "WORK_FINISHED" in events:
                    return self.go("finished", "Finished")
                if {"WORK_STOPED", "EMERGENCY_STOP"} & set(events):
                    return self.go("stopped", "Stopped at the machine")
                if mode.get("mode") in RESTING:
                    return self.go("finished" if mode["mode"] == "P_WORK_DONE" else "stopped", "The cutter is resting; the job is over")
                time.sleep(0.2)
        except (g.JobError, OSError) as e:
            why = "The network connection to the cutter failed" if isinstance(e, OSError) and not isinstance(e, g.JobError) else str(e) or type(e).__name__
            why = why.replace("the cutter", "the pretend cutter")
            if c and c.loaded:
                try:
                    c.cancel(5)
                    why += ". The job was cancelled"
                except (g.JobError, OSError):
                    why += ". The cancel couldn't be confirmed: on the real machine, don't press the button, and stop it there"
            self.go("failed", why[0].upper() + why[1:])

    def _again(self, old):
        """A dropped connection doesn't stop the cutter, so keep trying to pick the job up again."""
        self.go("reconnecting", "Lost the connection. The cutter carries on by itself; trying again")
        end = time.time() + self.patience
        while time.time() < end:
            time.sleep(0.5)
            try:
                c = Cutter(HOST, self.emu.port)
                mode, _ = c.status()
            except (g.JobError, OSError):
                continue
            c.task, c.loaded = old.task, True
            if mode.get("taskId") != old.task:
                raise g.JobError("a different job is on the cutter now")
            return c
        raise g.JobError("the connection didn't come back")
