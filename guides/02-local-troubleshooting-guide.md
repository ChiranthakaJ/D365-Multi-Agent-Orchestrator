# 02 - Local Troubleshooting Guide

This guide covers common issues encountered when setting up and running `D365-Multi-Agent-Orchestrator` locally on Windows 11 using PowerShell or Git Bash.

---

## 1. `ModuleNotFoundError: No module named 'orchestrator'` on `uvicorn` Startup

### Symptom

`pytest -v` passes all unit tests, but running `uvicorn orchestrator.api.app:app --reload` fails with:

```text
ModuleNotFoundError: No module named 'orchestrator'
```

### Cause

The project uses a `src/` layout. `pytest` resolves `orchestrator` automatically via `pyproject.toml`, whereas `uvicorn` only searches the project root directory by default.

### Recommended Fix (Permanent)

With your virtual environment (`.venv`) activated, install the package in editable mode from the repository root:

```powershell
pip install -e .
```

Afterward, `uvicorn` will resolve `orchestrator` cleanly from anywhere inside `.venv`:

```powershell
uvicorn orchestrator.api.app:app --reload
```

### Quick One-Off Alternatives

* **Pass `--app-dir src` directly to `uvicorn`:**

  ```powershell
  uvicorn orchestrator.api.app:app --app-dir src --reload
  ```
* **Set `PYTHONPATH=src` for the current terminal session:**
  * **PowerShell:**

    ```powershell
    $env:PYTHONPATH="src"
    uvicorn orchestrator.api.app:app --reload
    ```
  * **Git Bash:**

    ```bash
    PYTHONPATH=src uvicorn orchestrator.api.app:app --reload
    ```

---

## 2. VS Code Warning: *"You may have installed Python packages into your global environment"*

### Symptom

After running `pip install -e .` with `(.venv)` active in the VS Code terminal, VS Code displays a notification popup warning that packages may have been installed into the global Python environment.

![VS Code global environment warning and uvicorn verification](../screenshots/guides/You-may-have-installed-Python-packages-into-your-global-environment.png)

### Cause

This is a false-alarm warning from the VS Code Python extension. It can appear when the extension's workspace interpreter selector hasn't synced with the terminal's active `.venv` or when running `pip` directly instead of `python -m pip`.

### Resolution

Verify which `pip` executable is first on your `PATH`:

```powershell
where.exe pip
```

If `.venv\Scripts\pip.exe` is listed first (for example, `C:\My Dev\D365-Multi-Agent-Orchestrator\.venv\Scripts\pip.exe`), the package was installed correctly inside your virtual environment and you can safely click **Don't show again**.

---

## 3. Capturing `uvicorn` Output and Errors to a Log File

To save both standard output (`stdout`) and error output (`stderr`) to a file inside `logs/`:

**PowerShell:**

```powershell
mkdir -Force logs
uvicorn orchestrator.api.app:app --reload > logs/uvicorn-errors.txt 2>&1
```

**Git Bash:**

```bash
mkdir -p logs
uvicorn orchestrator.api.app:app --reload > logs/uvicorn-errors.txt 2>&1
```

> **Note:** Because output is redirected to the file, the terminal will appear blank while `uvicorn` runs. Wait 2–3 seconds for the error to occur, press `Ctrl + C` to stop it, and then inspect `logs/uvicorn-errors.txt`. Avoid committing temporary log files to Git.

---

## 4. Verifying the Running Server

Once `uvicorn` starts successfully (`Application startup complete.`), you can inspect your API endpoints, schemas, and parameters in the browser:

* **Swagger UI (Interactive Testing):** `http://127.0.0.1:8000/docs`
* **ReDoc (Read-Only Documentation):** `http://127.0.0.1:8000/redoc`
* **Health Check:** `http://127.0.0.1:8000/health`
* **OpenAPI Schema JSON:** `http://127.0.0.1:8000/openapi.json`