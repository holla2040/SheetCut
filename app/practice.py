"""Runs a job on the pretend cutter with the same loader code that runs the real cuts.

The address is fixed to this PC. Nothing here can reach the real machine.
"""
from emulator import Emulator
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
