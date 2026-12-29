#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NanoPS Raspberry Pi server."""

import time
import os
import math
import threading
from tpcomm import Controlserver, status_nanops, name_nanops
from logger import Logger
from server_runtime import (
    announce_ready,
    find_legacy_state,
    ignore_stop_signals,
    install_stop_handlers,
    parse_server_args,
    prepare_data_dir,
    stop_requested,
    write_state_atomic,
)
from tphardware import pump_controller, pump_config_nanops, heater_config_nano, temperature_reader

class nanocontrol():
    # Defaults for a server that has not been blocked or asked to shut down.
    state_error = None
    closing = False
    # Heater limits are off unless the operator sets them.
    max_heater_seconds = None
    max_temperature = None
    heater_on_since = None

    def __init__(self, status_def, pump_config, heater_config, statefile='nanostate.dat', logfunc=None,
                 max_heater_seconds=None, max_temperature=None):
        self.log = logfunc if logfunc else self.dummy
        self.status_def = status_def
        self.ready = 0
        self.bypass = 0
        self.statefile = statefile
        self.max_heater_seconds = max_heater_seconds
        self.max_temperature = max_temperature
        self.maxsample = 6
        self.active_sample = -1
        self.pump = [0 for _ in range(self.maxsample)]
        self.heater = [0 for _ in range(self.maxsample)]
        self.sampling = False
        self.sample_lock = threading.Lock()
        self.stop = False
        self.pumpcontrol = pump_controller(pump_config, logfunc=logfunc)
        self.pumpcontrol.switch()  # turn off all pumps
        self.heatercontrol = pump_controller(heater_config, logfunc=logfunc)
        self.heatercontrol.switch()  # turn off all heaters
        self.sampling_time = [0 for _ in range(self.maxsample)]
        self.last_sample = -1
        self.load_state()
        self.stop = False

        # Initialize temperature reader
        self.temp_reader = temperature_reader(logfunc=logfunc)
        self.start_temp_logging()

    def start_temp_logging(self):
        threading.Thread(target=self.log_temperatures, daemon=True).start()

    def log_temperatures(self):
        while not self.temp_reader.stop_temp:
            temperatures = self.temp_reader.read()
            self.log(f'Temperatures: {temperatures}')
            time.sleep(5)  # Log every 5 seconds

    def load_state(self):
        if not os.path.isfile(self.statefile):
            legacy = find_legacy_state(self.statefile)
            if legacy:
                self.block_sampling(
                    f'No state file at {self.statefile}, but an earlier one exists at '
                    f'{legacy}. Move it there and restart the server, or use RESET to '
                    f'start again at position 1.'
                )
            else:
                self.clear_progress()
            return

        try:
            with open(self.statefile, 'r') as sf:
                stateline = sf.readline().strip().split(',')
            self.sampling_time, self.last_sample = self.parse_state(stateline)
            self.active_sample = -1
            self.ready = 4 if self.last_sample >= self.maxsample - 1 else 1
        except Exception as e:
            self.block_sampling(
                f'The state file {self.statefile} could not be read ({e}). Repair it '
                f'and restart the server, or use RESET to start again at position 1.'
            )

    def block_sampling(self, reason):
        # Never guess the position: a wrong guess would expose a used sample again.
        self.log(f'[Sampler control] ERROR: {reason}')
        self.state_error = reason
        self.sampling_time = [0 for _ in range(self.maxsample)]
        self.last_sample = -1
        self.active_sample = -1
        self.ready = 4  # the GUI then offers RESET only

    def parse_state(self, stateline):
        if len(stateline) != self.maxsample + 1:
            raise ValueError(
                f'expected {self.maxsample + 1} state values, received {len(stateline)}'
            )

        sampling_time = [float(value) for value in stateline[:self.maxsample]]
        if any(not math.isfinite(value) or value < 0 for value in sampling_time):
            raise ValueError('sampling times must be finite, non-negative numbers')

        last_sample = int(stateline[-1])
        if not -1 <= last_sample < self.maxsample:
            raise ValueError(
                f'last sample must be between -1 and {self.maxsample - 1}'
            )

        return sampling_time, last_sample

    def reset(self, *args):
        with self.sample_lock:
            if self.sampling:
                self.log('[Sampler control] RESET refused while a sample is active, use STOP first')
                return False
            self.clear_progress()
            return True

    def clear_progress(self):
        try:
            if self.state_error and os.path.isfile(self.statefile):
                os.replace(self.statefile, f'{self.statefile}.bak')
        except Exception as e:
            self.log(f'ERROR: Exception {e} while keeping a copy of the state file')
        self.state_error = None
        self.sampling_time = [0 for _ in range(self.maxsample)]
        self.last_sample = -1
        self.active_sample = -1
        self.ready = 1
        self.save_state()

    def write_statefile(self, force=False):
        if force or self.timepassed('statefile', 5):  # write at most once every 5 seconds
            state_sample = self.active_sample if self.active_sample >= 0 else self.last_sample
            stateline = ','.join([f'{x:.1f}'.rstrip('0').rstrip('.') for x in self.sampling_time]) + ',' + f'{state_sample}'
            write_state_atomic(self.statefile, stateline)

    def save_state(self):
        if self.state_error:
            return  # keep the blocked file as it is until the operator decides
        try:
            self.write_statefile(force=True)
        except Exception as e:
            self.log(f'[Sampler control] ERROR: Could not save state: {e}')

    def switch_off(self, controller, number, label):
        # Returns the state to display: 0 for off, 1 if the output may still be on.
        if controller.switch(number, False) == 0:
            return 0
        self.log(
            f'[Sampler control] ERROR: Could not switch off {label}, '
            f'check the output physically'
        )
        return 1

    def next_sample(self, cmd):
        self.log(f'[Sampler control] Sampling of next sample requested')
        if self.last_sample < self.maxsample - 1:
            sample_now = self.last_sample + 1
            self.sample(sample_now)
        else:
            self.log(f'[Sampler control] Could not proceed: all samples used')
            self.ready = 4

    def manual_sample(self, cmd):
        self.log(f'[Sampler control] Manual sampling request received')
        try:
            command = cmd.split()
            if len(command) != 2:
                raise ValueError('expected command syntax STARTMANUAL <sample_number>')
            sno = int(command[1])
            if not 0 <= sno < self.maxsample:
                raise ValueError(
                    f'sample number must be between 0 and {self.maxsample - 1}'
                )
            self.sample(sno)
        except Exception as e:
            self.log(f'ERROR: Exception {e} encountered')

    def sample(self, sampleno):
        if not isinstance(sampleno, int) or not 0 <= sampleno < self.maxsample:
            self.log(f'[Sampler control] Invalid sample number {sampleno}')
            return False

        if self.state_error:
            self.log(f'[Sampler control] Could not proceed: {self.state_error}')
            return False

        with self.sample_lock:
            if self.closing:
                self.log(f'[Sampler control] Could not proceed, server is shutting down')
                return False
            if self.sampling:
                self.log(f'[Sampler control] Could not proceed, system already sampling')
                return False
            self.stop = False
            self.sampling = True

        sampling_started = False
        self.active_sample = sampleno

        try:
            self.log(
                f'[Sampler control] Sample {sampleno} requested: '
                f'start heating / bypass'
            )
            if self.pumpcontrol.switch(6, True) != 0:
                raise RuntimeError('could not start bypass pump')
            self.bypass = True
            self.ready = 2
            self.timepassed('nanobypass', 0)  # bypass, wait 5 seconds
            while (not self.timepassed('nanobypass', 5)) and not self.stop:
                time.sleep(1)
            if self.stop:
                self.log(
                    f'[Sampler control] Sampling request aborted during '
                    f'bypass phase, stop bypass'
                )
                return False

            if self.pumpcontrol.switch(sampleno, True) != 0:
                raise RuntimeError(f'could not start purge pump {sampleno}')
            self.pump[sampleno] = 1
            self.timepassed('nanopurge', 0)  # purge sample chamber for 3 seconds
            while (not self.timepassed('nanopurge', 3)) and not self.stop:
                time.sleep(1)
            if self.stop:
                self.log(
                    f'[Sampler control] Sampling request aborted during '
                    f'purge phase, stop purge and bypass'
                )
                return False

            if self.pumpcontrol.switch(sampleno, False) != 0:
                raise RuntimeError(f'could not stop purge pump {sampleno}')
            self.pump[sampleno] = 0

            if self.heatercontrol.switch(sampleno, True) != 0:
                raise RuntimeError(f'could not start heater {sampleno}')
            self.heater[sampleno] = 1
            self.heater_on_since = time.monotonic()
            self.timepassed('nanoheat', 0)  # heat for 20 seconds
            while (not self.timepassed('nanoheat', 20)) and not self.stop:
                self.check_heater_limits()
                time.sleep(1)
            if self.stop:
                self.log(
                    f'[Sampler control] Sampling request aborted during '
                    f'pre-heat phase, stop heater and bypass'
                )
                return False

            self.log(f'[Sampler control] Sample {sampleno}: start sampling')
            self.write_statefile(force=True)
            if self.pumpcontrol.switch(sampleno, True) != 0:
                raise RuntimeError(f'could not start sample pump {sampleno}')
            self.pump[sampleno] = 1
            sampling_started = True
            self.ready = 3

            tstart = time.monotonic() - self.sampling_time[sampleno]
            while not self.stop:
                self.check_heater_limits()
                self.sampling_time[sampleno] = time.monotonic() - tstart
                self.write_statefile()
                time.sleep(1)

            self.log(f'[Sampler control] Sample {sampleno}: stop sampling')
            return True
        except Exception as e:
            self.log(
                f'[Sampler control] ERROR: Sample {sampleno} failed with exception {e}'
            )
            return False
        finally:
            self.heater[sampleno] = self.switch_off(
                self.heatercontrol, sampleno, f'heater {sampleno + 1}'
            )
            self.heater_on_since = None
            self.pump[sampleno] = self.switch_off(
                self.pumpcontrol, sampleno, f'sample pump {sampleno + 1}'
            )
            self.bypass = self.switch_off(self.pumpcontrol, 6, 'the bypass pump')

            if sampling_started:
                self.last_sample = sampleno

            self.active_sample = -1
            self.ready = 1 if self.last_sample < self.maxsample - 1 else 4
            self.save_state()

            with self.sample_lock:
                self.sampling = False

    def stop_sample(self, cmd):
        self.log(f'[Sampler control] Sample stop requested')
        self.stop = True

    def check_heater_limits(self):
        # Raising ends the sample; its cleanup switches the heater off first.
        if self.max_heater_seconds is not None:
            heating_time = time.monotonic() - self.heater_on_since
            if heating_time >= self.max_heater_seconds:
                raise RuntimeError(
                    f'heater time limit reached ({heating_time:.0f} s, '
                    f'limit {self.max_heater_seconds:g} s)'
                )
        if self.max_temperature is not None:
            temperature = self.temp_reader.highest()
            if temperature is None:
                raise RuntimeError('no recent valid temperature while a limit is set')
            if temperature >= self.max_temperature:
                raise RuntimeError(
                    f'temperature limit reached ({temperature:.1f} °C, '
                    f'limit {self.max_temperature:g} °C)'
                )

    def shutdown(self, timeout=5):
        with self.sample_lock:
            self.closing = True
        self.stop_sample('')
        self.all_off()
        deadline = time.monotonic() + timeout
        while self.sampling and time.monotonic() < deadline:
            time.sleep(0.1)
        self.all_off()  # a preparation step may have switched an output on meanwhile
        self.save_state()
        self.temp_reader.stop()

    def all_off(self):
        # Heaters first: they are the outputs that can cause damage.
        if self.heatercontrol.switch() == 0:
            self.heater = [0 for _ in range(self.maxsample)]
        else:
            self.log('[Sampler control] ERROR: Not all heaters could be switched off')
        if self.pumpcontrol.switch() == 0:
            self.pump = [0 for _ in range(self.maxsample)]
            self.bypass = 0
        else:
            self.log('[Sampler control] ERROR: Not all pumps could be switched off')

    def dummy(self, *args):
        pass

    def timepassed(self, timer, since=0):
        test = time.monotonic()
        try:
            self.which[timer]
        except:
            try:
                self.which
            except:
                self.which = {}
            self.which[timer] = time.monotonic()
        if since > 0:
            if time.monotonic() - self.which[timer] > since:
                self.which[timer] = time.monotonic()
                return True
            else:
                return False
        else:
            self.which[timer] = time.monotonic()
            return False

    def status(self):
        statx = []
        for var in self.status_def:
            try:
                statx.append(self.__dict__[var])
            except:
                statx.append('')
        return statx

options = parse_server_args('NanoPS Raspberry Pi server', heater_limits=True)
install_stop_handlers()
data_dir = prepare_data_dir(options.data_dir)
log = Logger(logfile='nanops.log', logpath=data_dir)

nano = None
nanoserver = None
try:
    if options.max_heater_seconds is None and options.max_temperature is None:
        log.log('[Sampler control] WARNING: No heater time or temperature limit is set')
    nano = nanocontrol(
        status_nanops,
        pump_config_nanops,
        heater_config_nano,
        statefile=os.path.join(data_dir, 'nanostate.dat'),
        logfunc=log.log,
        max_heater_seconds=options.max_heater_seconds,
        max_temperature=options.max_temperature,
    )
    commands = {
        'NEXT': nano.next_sample,
        'STOP': nano.stop_sample,
        'RESET': nano.reset,
        'STARTMANUAL': nano.manual_sample,
    }
    nanoserver = Controlserver(name_nanops, command_table=commands, logfunc=log.log)
    announce_ready('NanoPS', nano, data_dir, log.log)

    while not stop_requested.is_set():
        time.sleep(1.5)
        nanoserver.send_status(nano.status())
        time.sleep(1.5)
except KeyboardInterrupt:
    pass
finally:
    ignore_stop_signals()
    log.log('[Sampler control] Closing Controlserver')
    if nanoserver is not None:
        nanoserver.stop()
    if nano is not None:
        nano.shutdown()
