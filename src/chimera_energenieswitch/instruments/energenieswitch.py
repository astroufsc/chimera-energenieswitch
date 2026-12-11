# SPDX-FileCopyrightText: 2015-present William Schoenell <wschoenell@gmail.com>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Driver for EnerGenie EG-PMS-LAN / EG-PM2-LAN network power switches."""

import ast

import requests
from chimera.core.chimeraobject import ChimeraObject
from chimera.core.exceptions import ChimeraException
from chimera.core.lock import lock
from chimera.interfaces.switch import Switch

# seconds to wait for the device when switch_timeout is not set
DEFAULT_TIMEOUT = 10


class EnergenieSwitch(ChimeraObject, Switch):
    __config__ = {
        "device": "127.0.0.1",
        "output": 1,  # which output to switch on/off
        "switch_timeout": None,  # max seconds to wait for the device to answer
        "password": "",
    }

    def _post(self, path, data):
        """POST to the device and return the socket states its page reports."""
        timeout = self["switch_timeout"] or DEFAULT_TIMEOUT
        try:
            r = requests.post(
                f"http://{self['device']}{path}", data=data, timeout=timeout
            )
        except requests.RequestException as e:
            raise ChimeraException(f"EnerGenie at {self['device']}: {e}") from e
        try:
            return ast.literal_eval(r.text.split("sockstates = ")[1].split(";")[0])
        except (IndexError, ValueError, SyntaxError) as e:
            raise ChimeraException(
                f"EnerGenie at {self['device']} sent no socket states (wrong password?)"
            ) from e

    def _get_state(self):
        return self._post("/login.html", {"pw": self["password"]})

    def _set_state(self, state):
        states = self._post(
            "/", {"pw": self["password"], f"cte{self['output']}": f"{int(state)}"}
        )
        return bool(states[self["output"] - 1]) == state

    @lock
    def switch_on(self):
        if self.is_switched_on():
            return True
        if self._set_state(True):
            self.switched_on()
            return True
        return False

    @lock
    def switch_off(self):
        if not self.is_switched_on():
            return True
        if self._set_state(False):
            self.switched_off()
            return True
        return False

    def is_switched_on(self):
        return bool(self._get_state()[self["output"] - 1])
