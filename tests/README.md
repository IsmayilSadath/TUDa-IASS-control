# Tests

Run the regression suite from the repository root:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
```

`test_regressions.py` loads selected production classes with mocks. `test_server_processes.py` runs the complete server programs with the stand-in modules in `fakes`; it is skipped on Windows. Neither initializes Raspberry Pi GPIO pins.
