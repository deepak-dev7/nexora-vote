# Installation and distribution

## Source

Use 64-bit CPython 3.13 on Windows. Run these commands from the repository root.

```powershell
py -3.13 -m venv .venv
& .venv/Scripts/python.exe -m pip install -r requirements.txt
& .venv/Scripts/python.exe scripts/fetch_models.py
& .venv/Scripts/python.exe run.py --check
& .venv/Scripts/python.exe run.py
```

Once Python packages and models are installed, runtime requests stay local. Node is needed only to rebuild assets. Run `npm.cmd ci` and `npm.cmd run build` from the root after changing frontend dependencies or Tailwind classes. The resulting static files are checked into the repository.

The launcher starts at [http://127.0.0.1:8765](http://127.0.0.1:8765) and selects a free port if needed. Use `--port 0` for a random free port or `--no-browser` to leave the browser closed. An active launcher for the same data directory is reused. Stop it from its console with Ctrl+C.

## Windows build

Install `requirements-dev.txt`, then run the build script in 64-bit Windows with Inno Setup 6. The script verifies the model files, generates the PyInstaller directory build, and invokes Inno Setup.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build-windows.ps1
```

The PyInstaller build is `dist/NEXORA Vote/NEXORA Vote.exe`. The per-user installer is `installer/output/NEXORA-Vote-Setup-1.0.0.exe`. It supplies Python, the native OpenCV runtime, verified ONNX models, migration scripts, and local frontend assets. It creates Start Menu shortcuts and can create a desktop shortcut. The installer targets 64-bit Windows 10 and 11. See the test report for the operating system exercised. The build is unsigned.

The install directory and runtime storage are separate. Local data and secrets live under `%LOCALAPPDATA%\NEXORA Vote`, which remains when uninstalling or applying an update. A clean first launch creates an empty migrated database and installation-specific keys. Keep any data-directory override outside the checkout and under private OS access controls.

For independent demonstration storage, set `NEXORA_DATA_DIR` before launch.

```powershell
$env:NEXORA_DATA_DIR = Join-Path $env:LOCALAPPDATA 'NEXORA Vote Demo'
& .venv/Scripts/python.exe run.py --port 8770
```

To check package startup, run `"NEXORA Vote.exe" --check` in PowerShell with the call operator `&`. Model loading and database migration should both succeed before the process exits. For camera access, open the printed localhost address in a current browser and enable the operating system’s camera permission for that browser.
