# SPDX-FileCopyrightText: 2015-present William Schoenell <wschoenell@gmail.com>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Expose an EnerGenie switched output as a fan (start/stop via the switch)."""

from chimera.interfaces.fan import Fan, FanControl

from chimera_energenieswitch.instruments.energenieswitch import EnergenieSwitch


class EnergenieFan(EnergenieSwitch, FanControl, Fan):
    """A fan driven through an EnerGenie power switch output.

    FanControl inherits the Switch on/off contract, so the switch
    implementation doubles as the fan start/stop control. FanControl is a
    Switch, not a Fan: the Fan base is what lets ``/Fan/0`` (the default fan
    of chimera-dome and chimera-tel) find this class.
    """
