#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Command-line client for the simulated sampler, using the shared network code."""

import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'tuda_iass_control'))

from demoserver import name_demo, status_demo
from tpcomm import BL, Controlclient


def show(status):
    print('Not connected' if status is None else status)


def main():
    BL.allowed_samplers.add(name_demo)  # let discovery accept the new name
    client = Controlclient(name_demo, status_demo, statfunc=show)
    print('Type NEXT, STOP, RESET, or QUIT.')
    for line in sys.stdin:
        command = line.strip().upper()
        if command == 'QUIT':
            break
        if command and not client.send_command(command):
            print('Not connected yet')


if __name__ == '__main__':
    main()
