# Validation

## Production source

The source in `src/tuda_iass_control/` is the production code for the release. The checks below use simulated hardware.

## Automated checks

The repository includes 29 regression tests covering:

- absence of `eval()` in production Python files
- safe state-file and manual-sample parsing
- newline-delimited TCP command framing
- command-send locking and socket-timeout restoration
- incomplete status-packet handling
- initial state-file persistence and state loading without deleting a valid file
- atomic SPAFiS state replacement and preservation of the completed position
- SPAFiS pressure-frame decoding and sensor-status rejection
- Tkinter main-thread status queuing
- MultiMINI8 bypass status reporting
- rejection of concurrent sampling requests
- NanoPS cleanup after a preheat interruption
- SPAFiS pump and valve cleanup after stop
- SPAFiS pressure logging during sampling
- pressure-read failure cleanup that records the exposed filter as used
- the TCP command-length limit for complete and incomplete commands
- blocked sampling after a damaged or misplaced state file
- saved progress and switched-off outputs after shutdown
- matching positions in memory and on disk after a failed start
- NanoPS heater time and temperature limits, and heater-first cleanup
- the absolute data directory and the launcher options
- complete server programs ended by `SIGTERM` and `SIGINT` (skipped on Windows)
- a SPAFiS restart from a different directory (skipped on Windows)
- refusal of Reset during an active sample
- the simulated sampler in `examples/demo_sampler`, including a restart (skipped on Windows)
- strict SSH host-key verification

Run them with:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
```

The tests use mocks and the stand-in modules in `tests/fakes`. They do not import or energize Raspberry Pi GPIO hardware.

## Scope

These checks support software reproducibility and regression detection. They do not replace hardware-specific verification of wiring, pin assignments, SPI frame configuration, pressure calibration, heater limits, flow paths, electrical interlocks, or emergency shutdown.
