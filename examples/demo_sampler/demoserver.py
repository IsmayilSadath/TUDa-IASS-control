#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simulated two-position sampler that shows how to add an instrument.

It uses the same communication, logging, state-file, and shutdown code as the
real servers. Only the outputs are simulated, so it runs on any computer.
"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src', 'tuda_iass_control'))

from logger import Logger
from server_runtime import (
    announce_ready,
    ignore_stop_signals,
    install_stop_handlers,
    parse_server_args,
    prepare_data_dir,
    stop_requested,
    write_state_atomic,
)
from tpcomm import Controlserver

name_demo = 'DemoSampler'
status_demo = ['ready', 'pump', 'active_sample', 'sampling_time']


class SimulatedPumps:
    """Has the same switch() method as pump_controller in tphardware.py."""

    def __init__(self, count, logfunc):
        self.count = count
        self.log = logfunc

    def switch(self, number=-1, on=False):
        for pump in range(self.count) if number < 0 else [number]:
            self.log(f'[Simulated output] pump {pump + 1} {"on" if on else "off"}')
        return 0


class democontrol:
    def __init__(self, statefile, logfunc):
        self.log = logfunc
        self.statefile = statefile
        self.maxsample = 2
        self.ready = 1  # 0: not ready, 1: idle, 3: sampling, 4: all positions used
        self.pump = [0] * self.maxsample
        self.active_sample = -1
        self.last_sample = -1
        self.sampling_time = [0.0] * self.maxsample
        self.sampling = False
        self.stop = False
        self.closing = False
        self.state_error = None
        self.sample_lock = threading.Lock()
        self.pumpcontrol = SimulatedPumps(self.maxsample, logfunc)
        self.pumpcontrol.switch()
        self.load_state()

    def load_state(self):
        if not os.path.isfile(self.statefile):
            self.save_state()
            return
        try:
            with open(self.statefile, 'r') as sf:
                values = sf.readline().strip().split(',')
            times, last = [float(v) for v in values[:-1]], int(values[-1])
            if len(times) != self.maxsample or not -1 <= last < self.maxsample:
                raise ValueError('unexpected number of values or position')
            self.sampling_time, self.last_sample = times, last
            self.ready = 4 if last == self.maxsample - 1 else 1
        except Exception as e:
            self.state_error = f'The state file {self.statefile} could not be read ({e}).'
            self.ready = 4
            self.log(f'ERROR: {self.state_error}')

    def save_state(self):
        position = self.active_sample if self.active_sample >= 0 else self.last_sample
        write_state_atomic(
            self.statefile,
            ','.join([f'{t:.1f}' for t in self.sampling_time] + [str(position)]),
        )

    def next_sample(self, cmd):
        with self.sample_lock:
            if (self.sampling or self.closing or self.state_error
                    or self.last_sample >= self.maxsample - 1):
                self.log('NEXT refused')
                return
            self.sampling = True
            self.stop = False
        position = self.last_sample + 1
        try:
            self.active_sample = position
            self.save_state()  # before the output is switched on
            if self.pumpcontrol.switch(position, True) != 0:
                raise RuntimeError(f'could not start pump {position + 1}')
            self.pump[position] = 1
            self.last_sample = position
            self.ready = 3
            start = time.monotonic()
            while not self.stop:
                self.sampling_time[position] = time.monotonic() - start
                time.sleep(0.2)
        except Exception as e:
            self.log(f'ERROR: Sample {position + 1} failed: {e}')
        finally:
            self.pump[position] = 1 if self.pumpcontrol.switch(position, False) else 0
            self.active_sample = -1
            self.ready = 4 if self.last_sample >= self.maxsample - 1 else 1
            self.save_state()
            self.sampling = False

    def stop_sample(self, cmd):
        self.stop = True

    def reset(self, cmd):
        with self.sample_lock:
            if self.sampling:
                self.log('RESET refused while a sample is active')
                return
            self.sampling_time = [0.0] * self.maxsample
            self.last_sample = -1
            self.state_error = None
            self.ready = 1
            self.save_state()

    def status(self):
        return [getattr(self, field) for field in status_demo]

    def shutdown(self):
        with self.sample_lock:
            self.closing = True
        self.stop = True
        deadline = time.monotonic() + 5
        while self.sampling and time.monotonic() < deadline:
            time.sleep(0.1)
        self.pumpcontrol.switch()


def main():
    options = parse_server_args('Simulated demo sampler server')
    install_stop_handlers()
    data_dir = prepare_data_dir(options.data_dir)
    log = Logger(logfile='demo.log', logpath=data_dir)
    demo = server = None
    try:
        demo = democontrol(os.path.join(data_dir, 'demostate.dat'), log.log)
        server = Controlserver(name_demo, logfunc=log.log, command_table={
            'NEXT': demo.next_sample,
            'STOP': demo.stop_sample,
            'RESET': demo.reset,
        })
        announce_ready(name_demo, demo, data_dir, log.log)
        while not stop_requested.is_set():
            server.send_status(demo.status())
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        ignore_stop_signals()
        if server is not None:
            server.stop()
        if demo is not None:
            demo.shutdown()


if __name__ == '__main__':
    main()
