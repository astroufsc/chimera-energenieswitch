# SPDX-FileCopyrightText: 2015-present William Schoenell <wschoenell@gmail.com>
# SPDX-License-Identifier: GPL-2.0-or-later
"""EnergenieSwitch and EnergenieFan against a fake EG-PMS-LAN web page on localhost."""

import random
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import pytest
from chimera.core.bus import Bus
from chimera.core.manager import Manager
from chimera.core.site import Site

from chimera_energenieswitch.instruments.energeniefan import EnergenieFan
from chimera_energenieswitch.instruments.energenieswitch import EnergenieSwitch

PASSWORD = "secret"


@pytest.fixture
def manager():
    bus = Bus(f"tcp://127.0.0.1:{random.randint(20000, 60000)}")
    bus_thread = threading.Thread(target=bus.run_forever, daemon=True)
    bus_thread.start()
    assert bus._bus_started.wait(5)
    manager = Manager(bus, site=Site())
    yield manager
    manager.shutdown()
    bus.shutdown()
    bus_thread.join(timeout=10)


class FakeDevice(HTTPServer):
    """Four sockets behind the device's login form; a wrong password gets the login page."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), FakeDeviceHandler)
        self.states = [0, 0, 0, 0]
        self.posts = []

    @property
    def address(self):
        return f"127.0.0.1:{self.server_port}"


class FakeDeviceHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        self.server.posts.append((self.path, form))
        if form.get("pw") != PASSWORD:
            page = "<html><form><input name='pw'></form></html>"
        else:
            for key, value in form.items():
                if key.startswith("cte"):
                    self.server.states[int(key[3:]) - 1] = int(value)
            page = (
                f"<html><script>var sockstates = {self.server.states};</script></html>"
            )
        self.send_response(200)
        self.end_headers()
        self.wfile.write(page.encode())


@pytest.fixture
def device():
    server = FakeDevice()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def silent_device():
    # accepts the connection (kernel backlog) and never answers
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    yield f"127.0.0.1:{listener.getsockname()[1]}"
    listener.close()


def wait_for(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not predicate():
        time.sleep(0.05)
    return predicate()


def test_switches_only_the_configured_output(manager, device):
    switch = manager.add_class(
        EnergenieSwitch,
        "sw",
        {"device": device.address, "output": 2, "password": PASSWORD},
    )
    events = []
    switch.switched_on += lambda: events.append("on")
    switch.switched_off += lambda: events.append("off")

    assert switch.is_switched_on() is False
    assert switch.switch_on() is True
    assert device.states == [0, 1, 0, 0]
    assert switch.is_switched_on() is True
    assert switch.switch_off() is True
    assert device.states == [0, 0, 0, 0]
    assert wait_for(lambda: events == ["on", "off"]), events

    paths = {path for path, _ in device.posts}
    assert paths == {"/login.html", "/"}
    assert ("/", {"pw": PASSWORD, "cte2": "1"}) in device.posts


def test_silent_device_times_out(manager, silent_device):
    switch = manager.add_class(
        EnergenieSwitch, "sw", {"device": silent_device, "switch_timeout": 1}
    )
    errors = []

    def call():
        try:
            switch.is_switched_on()
        except Exception as e:
            errors.append(str(e))

    caller = threading.Thread(target=call, daemon=True)
    caller.start()
    caller.join(10)
    assert not caller.is_alive(), "is_switched_on() still blocked after 10 s"
    assert errors and "ChimeraException: EnerGenie at" in errors[0]
    assert "timed out" in errors[0]


def test_wrong_password_is_named(manager, device):
    switch = manager.add_class(
        EnergenieSwitch, "sw", {"device": device.address, "password": "wrong"}
    )
    with pytest.raises(Exception, match="sent no socket states"):
        switch.is_switched_on()


def test_fan_resolves_as_the_cli_default_fan(manager, device):
    manager.add_class(
        EnergenieFan,
        "fan",
        {"device": device.address, "output": 3, "password": PASSWORD},
    )
    for location in ("/Fan/0", "/FanControl/0", "/Switch/0"):
        assert manager.get_proxy(location).ping(), location

    fan = manager.get_proxy("/Fan/0")
    assert fan.switch_on() is True
    assert device.states == [0, 0, 1, 0]
