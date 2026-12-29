"""Takes a job through a cutter: check, load, wait for the button on the machine, watch, cancel.

practice.py uses it for the pretend cutter and machine.py for the real one. It has no way to start a cut.
"""
import threading
import time

import metalfab_gcode as g
from metalfab_load import RESTING

BUSY = ("checking", "loading", "ready", "cutting", "cancelling", "reconnecting")


class Runner:
    name, patience = "the cutter", 60

    def __init__(self):
        self.state, self.log, self.want = "idle", [], None
        self.lock, self.no, self.started = threading.Lock(), 0, False
        self.halt, self.paused = False, ""       # paused: "" | "asked", until the cutter says so | "yes"
        self.asked = 0          # when a page last asked how it's going

    # ---- what each kind of cutter fills in
    def open(self):
        """A fresh connection."""
        raise NotImplementedError

    def saw(self, c, mode, alarms):
        """Called with every status reading during a job."""

    def short(self, c):
        """Asked when the cutter says a job is finished. -> why it can't have been, or None. The cutter also says "finished" after an error."""

    def over(self, result, started):
        """Called once when a job is done with, before the state changes."""

    # ----
    def say(self, text):
        self.log = (self.log + [dict(t=time.strftime("%H:%M:%S"), text=text)])[-60:]

    def go(self, state, text):
        self.say(text)
        self.state = state

    def load(self, data, psi):
        with self.lock:
            if self.state in BUSY:
                raise g.JobError(f"a job is already on {self.name}")
            g.check(data)
            self.want, self.log, self.no = None, [], self.no + 1
            self.go("checking", f"Checking {self.name}")
            threading.Thread(target=self._run, args=(data, psi), daemon=True).start()

    def left(self, wait=5):
        """The page was closed. A job that isn't cutting yet comes off, unless a page asks again soon, as it does after a refresh."""
        t, no = time.time() + 0.3, self.no

        def later():
            time.sleep(wait)
            if self.asked <= t and self.no == no and not self.started and self.state in ("checking", "loading", "ready"):
                self.say("The browser was closed")
                self.cancel()
        threading.Thread(target=later, daemon=True).start()

    def cancel(self):
        if self.state in BUSY:
            self.want = "cancel"
            self.say("Cancel asked for")

    def pause(self):
        """Stops the cut where it is. Only the button on the machine carries on."""
        if self.state != "cutting":
            raise g.JobError("nothing is being cut, so there's nothing to pause")
        self.halt = True

    def _pause(self, c, sub):
        """During a cut. A cutter that won't pause is left cutting."""
        if self.halt:
            self.halt = False
            try:
                c.pause()
                self.paused = "asked"
                self.say("Paused. Press the button on the machine to carry on")
            except g.JobError as e:
                self.say(f"Not paused: use the button on the machine ({e})")
        elif self.paused and sub != "working":
            self.paused = "yes"
        elif self.paused == "yes":
            self.paused = ""
            self.say("Cutting again")

    def _run(self, data, psi):
        c, self.started, end = None, False, lambda state, text: (self.over(state, self.started), self.go(state, text))
        self.halt, self.paused = False, ""
        try:
            c = self.open()
            mode, alarms = c.status()
            self.saw(c, mode, alarms)
            if mode.get("mode") not in RESTING:
                raise g.JobError("it's busy; nothing was sent")
            if alarms and alarms != "[]":
                raise g.JobError(f"it has an active alarm ({alarms[0].get('type') if isinstance(alarms, list) else alarms}); nothing was sent")
            now = c.wait_psi()
            if now is None:
                raise g.JobError("couldn't read the gas pressure; nothing was sent")
            if abs(now - psi) > 5:
                raise g.JobError(f"the gas is at {now:.0f} PSI but this job wants {psi:g}; nothing was sent")
            if self.want:
                return end("cancelled", "Cancelled; nothing was sent")
            self.go("loading", f"Gas {now:.0f} PSI. Sending {len(data) / 1024:.0f} KB")
            c.load(data)
            self.go("ready", "Loaded. Waiting for the button on the machine")
            while True:
                if self.want:
                    self.go("cancelling", "Cancelling")
                    c.cancel()
                    self.started = self.started or "WORK_STARTED" in c.job_events()       # the button may have been pressed just before
                    return end("cancelled", "Cancelled" + (" during the cut" if self.started else "; nothing was cut"))
                try:
                    mode, alarms = c.status()
                    events = c.job_events()
                except OSError:
                    c = self._again(c)
                    self.go("cutting" if self.started else "ready", "Connected again; the job is still there")
                    continue
                if mode.get("subMode") == "working" and not self.started or "WORK_STARTED" in events:
                    self.started = True
                    self.go("cutting", "Cutting")
                if self.state == "cutting":
                    self._pause(c, mode.get("subMode"))
                self.saw(c, mode, alarms)
                if "WORK_FINISHED" in events:
                    why = self.short(c)
                    return end("failed", why) if why else end("finished", "Finished")
                if {"WORK_STOPED", "EMERGENCY_STOP"} & set(events):
                    return end("stopped", "Stopped at the machine")
                if mode.get("mode") in RESTING:
                    done = mode["mode"] == "P_WORK_DONE"
                    self.started = self.started or done
                    why = self.short(c) if done else None
                    return end("failed", why) if why else end("finished" if done else "stopped", "The cutter is resting; the job is over")
                time.sleep(0.2)
        except (g.JobError, OSError) as e:
            why = "The network connection to the cutter failed" if isinstance(e, OSError) and not isinstance(e, g.JobError) else str(e) or type(e).__name__
            why = why.replace("the cutter", self.name)
            if c and c.loaded:
                try:
                    c.cancel(5)
                    why += ". The job was cancelled"
                except (g.JobError, OSError):
                    why += ". The cancel couldn't be confirmed. " + self.doubt
            end("failed", why[0].upper() + why[1:])
        finally:
            c and self.done_with(c)

    doubt = "Don't press the button, and stop the job at the machine"

    def done_with(self, c):
        c.close()

    def _again(self, old):
        """A dropped connection doesn't stop the cutter, so keep trying to pick the job up again."""
        self.go("reconnecting", "Lost the connection. The cutter carries on by itself; trying again")
        old.close()
        end = time.time() + self.patience
        while time.time() < end:
            time.sleep(0.5)
            try:
                c = self.open()
                mode, _ = c.status()
            except (g.JobError, OSError):
                continue
            c.task, c.loaded = old.task, True
            if mode.get("taskId") != old.task:
                raise g.JobError("a different job is on the cutter now")
            return c
        raise g.JobError("the connection didn't come back")
