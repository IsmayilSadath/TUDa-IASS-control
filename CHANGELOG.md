# Changelog

All notable changes to this project will be documented in this file.

## [0.1.1] - 2026-12-29

Corrects shutdown, restart, and input-length faults.

### Fixed

- Stopping a server with the SSH launcher, `SIGTERM`, or Ctrl-C now switches off every pump, valve, and heater before the server ends. Previously the launcher ended the server without cleanup.
- Ctrl-C on the NanoPS or MultiMINI8 server no longer deletes the saved sampling progress.
- A SPAFiS filter that was exposed before a pressure-sensor failure is now recorded as used.
- State files and server logs are kept in one absolute directory, whichever directory the server is started from.
- A missing state file with an older copy elsewhere, or an unreadable state file, now blocks sampling until the operator repairs it or selects Reset. Previously the server returned to position 1.
- NanoPS and MultiMINI8 state files are replaced atomically and saved after every sample.
- The 4096-byte limit now applies to complete TCP commands as well as incomplete ones.
- The servers refuse Reset while a sample is active, and the interface disables the button.
- NanoPS cleanup switches the heater off first. A failed switch-off is logged and stays visible in the status.
- A failed NanoPS temperature reading is logged as `nan` instead of ending temperature logging.

### Added

- Optional NanoPS limits for heater time and temperature. They are off until set.
- The SSH launcher confirms that a server became ready or has stopped, and reports failures.
- A simulated two-position sampler in `examples/demo_sampler` that shows how to add an instrument.
- 12 regression tests, including tests that run the complete server programs with stand-in hardware modules.

## [0.1.0] - 2026-09-02

Initial production release.

- Includes production code for NanoPS, MultiMINI8, and SPAFiS.
- Replaces unsafe state and command parsing with validated numeric parsing.
- Adds input validation, TCP command framing, socket-timeout restoration, and incomplete-status handling.
- Queues GUI status updates on the Tkinter main thread.
- Adds command-send and sampling locks plus cleanup paths for interrupted operations.
- Uses verified SSH host keys, shell-quoted remote paths, and private external configuration.
- Includes the NanoPS GPIO pin configuration tested on the Raspberry Pi hardware.
- Adds SPAFiS SPI pressure logging with sensor-status validation and local recovery state.
- Configures SPAFiS pressure conversion for the Honeywell SSCDRRD010MDSA3 sensor (-10 to +10 mbar, or -1000 to +1000 Pa) while retaining raw SPI counts in the local log.
- Adds 17 regression tests.
