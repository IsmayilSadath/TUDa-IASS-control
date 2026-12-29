"""Run the complete server programs with stand-ins for the hardware modules.

These tests check what a stopped or restarted server leaves behind. They need
POSIX signals and are skipped on Windows. They never touch real GPIO pins.
"""

import os
import re
import signal
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

TESTS_DIR = Path(__file__).resolve().parent
SOURCE_DIR = TESTS_DIR.parent / "src" / "tuda_iass_control"
EXAMPLE_DIR = TESTS_DIR.parent / "examples" / "demo_sampler"


def wait_for(condition, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("condition was not met in time")


class Server:
    def __init__(self, script, folder, cwd, name, *options):
        self.gpio_log = Path(folder) / f"{name}.gpio"
        self.gpio_log.touch()
        self.output = Path(folder) / f"{name}.out"
        self.data_dir = Path(folder) / "data"
        self.earlier_starts = sum(
            log.read_text(encoding="utf-8").count("commands on port")
            for log in self.data_dir.glob("*.log")
        )
        environment = dict(
            os.environ,
            PYTHONPATH=str(TESTS_DIR / "fakes"),
            PYTHONDONTWRITEBYTECODE="1",
            FAKE_GPIO_LOG=str(self.gpio_log),
            HOME=str(folder),
        )
        with open(self.output, "w", encoding="utf-8") as output:
            self.process = subprocess.Popen(
                [sys.executable, str(SOURCE_DIR / script),
                 "--data-dir", str(self.data_dir), *options],
                cwd=cwd, env=environment, stdout=output, stderr=subprocess.STDOUT,
            )
        self.connection = None

    def wait_ready(self):
        wait_for(lambda: "server ready" in self.output.read_text(encoding="utf-8"))
        return self

    def connect(self):
        port = wait_for(self._listening_port)
        self.connection = socket.create_connection(("127.0.0.1", port))
        return self

    def _listening_port(self):
        # Logs are kept between runs, so take the port that was announced last.
        for log in self.data_dir.glob("*.log"):
            ports = re.findall(r"commands on port (\d+)", log.read_text(encoding="utf-8"))
            if len(ports) > self.earlier_starts:
                return int(ports[-1])
        return None

    def send(self, command):
        self.connection.sendall(command.encode() + b"\n")

    def pins_on(self):
        pins = {}
        for line in self.gpio_log.read_text().splitlines():
            if line != "cleanup":
                pin, value = line.split()
                pins[int(pin)] = int(value)
        return {pin for pin, value in pins.items() if value}

    def close(self):
        if self.connection:
            self.connection.close()
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()


@unittest.skipIf(os.name == "nt", "needs POSIX signals")
class ServerProcessTests(unittest.TestCase):
    def make_folder(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return folder.name

    def start(self, script, folder, cwd=None, name="run", options=()):
        server = Server(script, folder, cwd or folder, name, *options)
        self.addCleanup(server.close)
        return server.wait_ready().connect()

    def test_termination_during_sampling_switches_outputs_off_and_keeps_position(self):
        # The pin that shows each instrument has passed its first preparation step.
        cases = [
            ("nanoserver.py", "nanostate.dat", 2, "-1"),  # heater 1, before sampling
            ("miniserver.py", "ministate.dat", 17, "-1"),  # flush pump, before sampling
            ("spafisserver.py", "spafisstate.dat", 19, "0"),  # common pump, sampling
        ]
        running = []
        for signum in (signal.SIGTERM, signal.SIGINT):
            for case in cases:
                server = self.start(case[0], self.make_folder())
                server.send("NEXT")
                running.append((server, signum, case))
        for server, signum, (script, statefile, pin, position) in running:
            with self.subTest(script=script, signal=signum.name):
                wait_for(lambda: pin in server.pins_on())
                server.process.send_signal(signum)
                self.assertEqual(server.process.wait(timeout=15), 0)
                self.assertEqual(server.pins_on(), set())
                state = (server.data_dir / statefile).read_text(encoding="utf-8")
                self.assertEqual(state.strip().split(",")[-1], position)

    def test_restart_from_another_directory_uses_next_position(self):
        folder = self.make_folder()
        other = self.make_folder()
        first = self.start("spafisserver.py", folder, name="first")
        first.send("NEXT")
        wait_for(lambda: first.pins_on() == {17, 19})
        first.send("STOP")
        wait_for(lambda: not first.pins_on())
        first.process.terminate()
        first.process.wait(timeout=15)

        second = self.start("spafisserver.py", folder, cwd=other, name="second")
        self.assertIn(
            "next sample position is 2", second.output.read_text(encoding="utf-8")
        )
        second.send("NEXT")
        wait_for(lambda: second.pins_on() == {18, 19})

    def test_demo_sampler_example_runs_and_resumes(self):
        folder = self.make_folder()
        script = str(EXAMPLE_DIR / "demoserver.py")
        first = self.start(script, folder, name="first")
        first.send("NEXT")
        log = first.data_dir / "demo.log"
        wait_for(lambda: "pump 1 on" in log.read_text(encoding="utf-8"))
        first.send("STOP")
        wait_for(lambda: "pump 1 off" in log.read_text(encoding="utf-8"))
        first.process.terminate()
        self.assertEqual(first.process.wait(timeout=15), 0)

        second = self.start(script, folder, name="second")
        self.assertIn(
            "next sample position is 2", second.output.read_text(encoding="utf-8")
        )


if __name__ == "__main__":
    unittest.main()
