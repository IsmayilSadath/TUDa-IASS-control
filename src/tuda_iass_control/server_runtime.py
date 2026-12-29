#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Start-up options, state files, and shutdown shared by the sampler servers."""

import argparse
import math
import os
import signal
import threading

DATA_DIR_ENV = 'TUDA_IASS_DATA_DIR'
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'data')
READY_MARKER = 'TUDa-IASS server ready'

stop_requested = threading.Event()
_state_write_lock = threading.Lock()


def positive_number(text):
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError('must be a finite number above zero')
    return value


def parse_server_args(description, heater_limits=False, argv=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        '--data-dir',
        help=f'absolute directory for the state file and log '
             f'(default: ${DATA_DIR_ENV}, then {DEFAULT_DATA_DIR})',
    )
    if heater_limits:
        parser.add_argument(
            '--max-heater-seconds', type=positive_number,
            help='end the sample when its heater has been on this long',
        )
        parser.add_argument(
            '--max-temperature', type=positive_number,
            help='end the sample when any temperature channel reaches this value in °C',
        )
    return parser.parse_args(argv)


def prepare_data_dir(option=None):
    """Return the absolute data directory, creating it if necessary.

    A relative path is refused: it would make the state file depend on the
    directory from which the server happens to be started.
    """
    path = os.path.expanduser(option or os.environ.get(DATA_DIR_ENV) or DEFAULT_DATA_DIR)
    if not os.path.isabs(path):
        raise SystemExit(f'The data directory must be an absolute path: {path}')
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        raise SystemExit(f'Could not create the data directory {path}: {e}')
    if not os.access(path, os.W_OK):
        raise SystemExit(f'The data directory is not writable: {path}')
    return path


def write_state_atomic(statefile, stateline):
    """Replace the state file so that a power loss leaves the old or new version."""
    temporary_statefile = f'{statefile}.tmp'
    with _state_write_lock:
        try:
            with open(temporary_statefile, 'w') as sf:
                sf.write(f'{stateline}\n')
                sf.flush()
                os.fsync(sf.fileno())
            os.replace(temporary_statefile, statefile)
        except Exception:
            try:
                if os.path.isfile(temporary_statefile):
                    os.remove(temporary_statefile)
            except Exception:
                pass
            raise


def find_legacy_state(statefile):
    """Find a state file left by v0.1.0, which used the current directory."""
    name = os.path.basename(statefile)
    for folder in (os.getcwd(), os.path.expanduser('~'), os.path.dirname(DEFAULT_DATA_DIR)):
        candidate = os.path.join(folder, name)
        if os.path.isfile(candidate) and os.path.realpath(candidate) != os.path.realpath(statefile):
            return candidate
    return None


def _request_stop(signum, frame):
    stop_requested.set()
    raise KeyboardInterrupt


def _stop_signals():
    names = ('SIGINT', 'SIGTERM', 'SIGHUP')
    return [getattr(signal, name) for name in names if hasattr(signal, name)]


def install_stop_handlers():
    """Turn termination signals into an orderly shutdown.

    Without a handler, SIGTERM (sent by the SSH launcher) ends Python at once,
    and the GPIO outputs keep their last state. Signals that the parent process
    chose to ignore, such as SIGHUP under nohup, stay ignored.
    """
    for signum in _stop_signals():
        if signal.getsignal(signum) != signal.SIG_IGN:
            signal.signal(signum, _request_stop)


def ignore_stop_signals():
    """Let a shutdown in progress finish."""
    for signum in _stop_signals():
        signal.signal(signum, signal.SIG_IGN)


def announce_ready(name, control, data_dir, log):
    """Report the data directory and next position to the log and to the launcher."""
    if control.state_error:
        text = f'WARNING: sampling is blocked. {control.state_error}'
    elif control.last_sample >= control.maxsample - 1:
        text = 'all sample positions are used'
    else:
        text = f'next sample position is {control.last_sample + 2}'
    for line in (f'[{name}] Data directory: {data_dir}', f'[{name}] Start-up: {text}'):
        log(line)
        print(line)
    print(f'{READY_MARKER}: {name}', flush=True)
