# Known Limitations

- The production network protocol is intended for an isolated, trusted local network. Sampler TCP commands and UDP status messages are not authenticated or encrypted.
- The server sockets listen on all local interfaces.
- Discovery announcements use the IPv4 limited-broadcast address `255.255.255.255`; deployments with multiple interfaces or restricted broadcast routing may require a deployment-specific change and renewed network testing.
- GPIO assignments are fixed in `tphardware.py` and are specific to the tested instrument wiring.
- Reset is refused while a sample is active. It clears progress as soon as the sampler is idle, so operators should verify the outputs first.
- State files record commanded actions. The servers have no feedback from pumps or valves and cannot detect an output that fails physically.
- SPAFiS pressure conversion is configured for the installed Honeywell `SSCDRRD010MDSA3` sensor (-10 to +10 mbar, or -1000 to +1000 Pa). If the sensor or pressure range changes, update `tphardware.py` and repeat hardware verification; the regression suite cannot establish sensor calibration.
- The pressure reader expects a four-byte SPI frame with a two-bit status field and a 14-bit measurement field. Confirm that this frame matches the installed sensor before operation.
- NanoPS uses a 20-second preheat and then keeps the selected heater fully enabled while sampling. Production code does not implement closed-loop or PI temperature control. The optional heater limits are off until set.
- Sampling continues if the operator computer disconnects. Without a heater limit, a NanoPS heater then stays on until the server receives **Stop** or is stopped.
- Cleanup cannot run after a power loss, a frozen Raspberry Pi, or `SIGKILL`. Heater protection must not depend on the software.
- The automated regression suite uses mocks and cannot validate electrical behaviour, component limits, sensor accuracy, sampling flow, or physical fail-safe mechanisms.
