# Adding a sampler: a worked example

`DemoSampler` is a simulated instrument with two pumps and two sample positions. It uses the shared communication, logging, state-file, and shutdown code. Only its outputs are simulated.

## Run it

Start the server and the client in two terminals. Both can run on the same computer if it is connected to a network that allows broadcasts.

```bash
python examples/demo_sampler/demoserver.py --data-dir /absolute/path/for/demo
python examples/demo_sampler/democlient.py
```

After discovery, which can take about 10 seconds, type `NEXT` to start position 1 and `STOP` to end it. Restart the server and type `NEXT` again: it continues with position 2.

## What a new instrument needs

| Level | Files | Work |
| --- | --- | --- |
| Reuse unchanged | `logger.py`, `server_runtime.py`, `ssh_launcher.py`, and the client, server, and message framing in `tpcomm.py` | None |
| Configure | `config/config.yaml` | Add an entry with the host, user, script path, and optional data directory |
| Change code | `tpcomm.py`, `tphardware.py`, a new server file, `control.py` | See the steps below |

## Steps for a real instrument

1. **`tpcomm.py`:** add the name and the status fields, as `name_demo` and `status_demo` do here. Add the name to `allowed_samplers` in `Broadcast_listener`.
2. **`tphardware.py`:** add the GPIO pin map. Use `pump_controller` in place of `SimulatedPumps`. Its `pump_limit` allows two outputs to be on together unless you change it. Add a reader class for any new sensor.
3. **New server file:** copy `demoserver.py` and replace the sequence in `next_sample`. Save the state before switching an output on, and switch every output off in the `finally` block.
4. **`control.py`:** add a frame with its buttons and indicators, the functions for start, stop, reset, display mode, and status, and a `Controlclient`. The MultiMINI8 section is a suitable template of roughly 100 lines.
5. **`config/config.yaml`:** add the instrument so that the SSH launcher can start and stop it. The launcher itself needs no change.
6. **Tests:** add cases for start, stop, restart, and a failed output, as in `tests/test_server_processes.py`.

Validate GPIO assignments, timing rules, sensor handling, and safety limits on the target instrument before use.
