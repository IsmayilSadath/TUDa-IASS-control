"""Stand-in for RPi.GPIO that appends every output change to a file."""

import os

BCM = OUT = 1
LOW = 0
HIGH = 1


def _record(text):
    with open(os.environ["FAKE_GPIO_LOG"], "a", encoding="utf-8") as handle:
        handle.write(text + "\n")


def setmode(mode):
    pass


def setup(pin, direction, initial=LOW):
    _record(f"{pin} {initial}")


def output(pin, value):
    _record(f"{pin} {value}")


def cleanup():
    _record("cleanup")
