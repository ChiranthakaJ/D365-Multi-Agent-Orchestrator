### Why `pyproject.toml` matters (even in a small project)

In modern Python, **`pyproject.toml`** is the single, standardized configuration file at the root of a repository (defined by PEP 518 and PEP 621). Instead of scattering settings across `setup.py`, `pytest.ini`, `setup.cfg`, and manual terminal commands, everything lives in one clean, version-controlled file recognized by `pytest`, `pip`, linters, type checkers, and CI/CD pipelines.

For **`D365-Multi-Agent-Orchestrator`**, our `pyproject.toml` solves three practical problems immediately:

1. **Eliminates fragile terminal commands (`pythonpath = ["src", "."]`)**
   * Without it, every developer who clones the repo has to remember to manually set `$env:PYTHONPATH = "src;."` in PowerShell (or `PYTHONPATH=src:.` in Bash) before running `pytest`—otherwise Python throws `ModuleNotFoundError` for `orchestrator.*`.
   * With it, Python automatically resolves both the `src/` layout (`orchestrator.*`) and `tests/in_memory/`, so anyone can activate `.venv`, run `pytest -v`, and get a green build on the first try.

2. **Locks in predictable async testing (`asyncio_default_fixture_loop_scope = "function"`)**
   * Because our Hexagonal ports (`CaseReader`, `CaseWriter`, `TriageClassifier`, `ResolutionDrafter`, `ApprovalNotifier`) are `async`, `pytest-asyncio` emits a deprecation warning if the event-loop scope isn't explicitly declared.
   * Declaring `"function"` scope silences the warning and guarantees every async unit test runs in a fresh, isolated event loop (zero state leaking between tests), keeping both local and CI output completely clean (0 warnings).

3. **Future-proofs the repo for packaging, linting, and CI/CD**
   * As the project grows—adding FastAPI, Ruff/Flake8 linting, MyPy strict type-checking, or Azure DevOps / GitHub Actions pipelines—their configurations plug directly into sections inside this same `pyproject.toml` rather than cluttering the root directory with extra dotfiles.

### Quick Summary

* **Single Source of Truth:** Replaces legacy config sprawl (`setup.py`, `pytest.ini`, `setup.cfg`) with one standard TOML file.
* **Zero-Setup Imports:** Automatically maps `src` and `.` so `orchestrator.*` and `tests/in_memory/` resolve without manual `PYTHONPATH` overrides.
* **Deterministic Async Test Isolation:** Silences `pytest-asyncio` warnings and isolates every async test in its own event loop.
* **Developer Experience & Reproducibility:** Any reviewer, recruiter, or teammate cloning the repository gets the exact same test behavior by simply running `pytest -v`.
