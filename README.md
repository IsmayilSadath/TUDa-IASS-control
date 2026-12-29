# TUDa-IASS Aerosol Sampler Control

TUDa-IASS Aerosol Sampler Control is the hardware-control software for the Technical University of Darmstadt Integrated Aerosol Sampling System. It provides a desktop graphical interface and Raspberry Pi server programs for three aerosol samplers:

- NanoPS
- MultiMINI8
- SPAFiS

The operator computer discovers the Raspberry Pis on a local network, sends sampler commands, and displays pump, valve, heater, sample-position, and elapsed-time status.

> **Hardware safety:** This research software directly controls pumps, valves, and heaters. Verify the GPIO assignments, electrical protections, network configuration, and safe shutdown behaviour on the intended hardware before operation. Use it only on a supervised, trusted local network.

## Releases

- `v0.1.1` is the current release. It corrects shutdown, restart, and input-length faults in `v0.1.0`; see the [changelog](CHANGELOG.md).
- `v0.1.0` was the initial production release.

## Repository layout

```text
.
├── config/
│   └── config.example.yaml
├── docs/
│   ├── known_limitations.md
│   └── operating_manual.md
├── examples/
│   └── demo_sampler/
├── src/tuda_iass_control/
│   ├── control.py
│   ├── logger.py
│   ├── miniserver.py
│   ├── nanoserver.py
│   ├── server_runtime.py
│   ├── spafisserver.py
│   ├── ssh_launcher.py
│   ├── tpcomm.py
│   └── tphardware.py
├── tests/
│   ├── fakes/
│   ├── test_regressions.py
│   └── test_server_processes.py
├── CITATION.cff
├── LICENSE
├── requirements.txt
└── requirements-rpi.txt
```

## Requirements

The operator computer requires:

- Python 3
- Tkinter
- Paramiko
- PyYAML

Each Raspberry Pi additionally requires the GPIO, MAX31865, and SPI packages listed in `requirements-rpi.txt`.

Install the operator-computer dependencies in a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On each Raspberry Pi, install the hardware dependencies:

```bash
python3 -m pip install -r requirements-rpi.txt
```

Tkinter is normally supplied by the operating system rather than `pip`. For example, Debian and Raspberry Pi OS provide it through the `python3-tk` package.

## SSH launcher configuration

The operator computer and Raspberry Pis must share a supervised local network. The launcher also requires SSH access to each Raspberry Pi and independently verified host keys.

Create a private local configuration file:

```bash
cp config/config.example.yaml config/config.yaml
```

Edit `config/config.yaml` with the real Raspberry Pi addresses, usernames, and remote script paths. The private file is ignored by Git. Do not commit passwords, private keys, or operational network details.

The launcher accepts an SSH key, a password stored in a named environment variable, or a password entered in the graphical prompt. Unknown or changed SSH host keys are rejected. Verify each Raspberry Pi fingerprint before adding it to `known_hosts`.

Start or stop the configured Raspberry Pi server programs with:

```bash
python src/tuda_iass_control/ssh_launcher.py
```

## Running the samplers

On the matching Raspberry Pi, run one server. Keep all nine source files in the same directory:

```bash
cd src/tuda_iass_control
python nanoserver.py
# or: python miniserver.py
# or: python spafisserver.py
```

On the operator computer, start the control interface:

```bash
python src/tuda_iass_control/control.py
```

## State files and logs

Each server keeps its state file and log in one absolute directory. It uses the first of these that is set:

1. the `--data-dir` option, or `data_dir` in `config/config.yaml` when the SSH launcher starts the server
2. the `TUDA_IASS_DATA_DIR` environment variable
3. a `data` directory beside the server source files

The directory does not depend on where the server is started. If you set `data_dir` for the launcher, use the same `--data-dir` for a manual start. The server prints the directory and the next sample position when it starts.

**Upgrading from v0.1.0:** move each `*state.dat` file into the new directory before the first start. If the server finds an old state file in the current, home, or source directory, it blocks sampling until you move the file or select **Reset**.

## NanoPS heater limits

`--max-heater-seconds` and `--max-temperature` (°C), or the matching entries in `config/config.yaml`, end the sample when the limit is reached. The temperature limit applies to every sensor channel and also ends the sample if there is no valid reading for 10 seconds. Both limits are off until set, because safe values must be determined on the instrument. They supplement independent hardware protection and do not replace it.

## SPAFiS pressure logging and recovery

During an active SPAFiS sample, the server reads one four-byte pressure frame over SPI each second and writes the value, raw sensor count, sample position, and elapsed time to `spafis.log`. Pressure is not included in UDP status packets. A sensor status error stops the active sequence and the cleanup code switches the pump and selected valve off. The filter is recorded as used, because it was already exposed.

The release is configured for the installed Honeywell `SSCDRRD010MDSA3` sensor: differential SPI output, a -10 to +10 mbar span, and calibrated logging in Pa (-1000 to +1000 Pa). Each log entry also retains the raw sensor count for diagnostics. The SPI bus, chip-select, frame format, output-count limits, and pressure span are defined in `tphardware.py` as `pressure_config_spafis`. If the installed sensor is changed, update that configuration from its datasheet and repeat the hardware verification before use.

SPAFiS writes its state before activating the valve and pump, replaces the state file atomically, and saves the completed position after cleanup. After a restart, **Start** selects the next unused position from that saved state. Do not use **Reset** when recovering an interrupted run.

The default UDP discovery port is `55120`. Discovery uses the IPv4 limited-broadcast address; see [known limitations](docs/known_limitations.md) before using a multi-interface host or a network with restricted broadcast routing.

## Operational notes

- Use **Stop** and confirm that the sampler is idle before using **Reset**. The server refuses it while a sample is active.
- In NanoPS, the selected heater is enabled after the bypass and purge phases, preheats for 20 seconds, and remains fully enabled during sampling until **Stop** is processed or an optional heater limit is reached.
- The production release does not implement closed-loop or PI temperature regulation.
- Runtime logs and state files are intentionally excluded from version control.

See the [operating manual](docs/operating_manual.md) for the normal startup and shutdown sequence.

## Adding another sampler

[examples/demo_sampler](examples/demo_sampler/README.md) contains a simulated two-position sampler that runs without hardware. Its guide lists what can be reused, what needs configuration, and which files must be changed to add an instrument.

## Validation

Run the focused regression suite from the repository root:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
```

The suite contains 29 regression tests. It uses mocks and stand-in hardware modules and does not energize GPIO outputs. See [VALIDATION.md](VALIDATION.md) for scope and limitations.

## Citation and authors

The software authors are:

- Sadath Ismayil
- Konrad Kandler

Citation metadata are provided in [`CITATION.cff`](CITATION.cff). GitHub will display a **Cite this repository** option after the file is committed to the default branch.

## Licence

This software is distributed under the GNU General Public License v3.0 only (`GPL-3.0-only`). See [`LICENSE`](LICENSE).
