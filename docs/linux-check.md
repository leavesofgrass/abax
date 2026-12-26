# Linux check

This page is for people who change abax. The check runs lint, tests, docs and
the zipapp build on Linux, in a container, before a push. It finds Linux-only
faults early on a Windows computer. CI still has the last word.

You need Docker. Run every command from the project folder.

## Build the image

```text
docker build -f Dockerfile.dev -t abax-dev:0.1.21 .
```

Build it again when `pyproject.toml` or `Dockerfile.dev` changes. Other
changes need no rebuild, since abax itself is not in the image. Add
`--no-cache` to pick up newer dependency versions.

## Run the check

PowerShell:

```text
docker run --rm --cpus 4 --memory 8g --network none -v "${PWD}:/src:ro" abax-dev:0.1.21
```

Git Bash:

```text
MSYS_NO_PATHCONV=1 docker run --rm --cpus 4 --memory 8g --network none -v "$(pwd -W):/src:ro" abax-dev:0.1.21
```

To run chosen tests only, add pytest arguments at the end, for example
`tests/test_clipboard.py`. The other three steps are then left out.

## What it does

The project folder is the only mount, and it is read-only. The script,
`scripts/linux-check.sh`, copies the project inside the container and works on
the copy, so a run writes nothing to your folder. There is no network, display
or sound.

1. **Lint:** `ruff check .`
2. **Tests:** pytest with four workers, without the three Windows sandbox
   files: `test_sandbox.py`, `test_sandbox_windows.py` and
   `test_sandbox_gate.py`.
3. **Docs:** `mkdocs build --strict`
4. **Zipapp:** `make_pyz.py`, then `abax.pyz --version`.

Each step ends with a line that starts with Pass or Fail and gives its exit
code. A failed step does not stop the next one. The last lines are the
summary. The exit code is 0 only if every step passed.

## Time and size

Measured on December 26, 2026, on the maintainer's Windows computer:

- First build: about 1 minute, with downloads.
- Full check: about 1 minute.
- Image size: 1.14 GB.
- Base image: `python:3.13.18-slim-trixie`, digest
  `sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f`.

## What it does not cover

- **`git status`:** run it on the host. Git data is not copied.
- **Windows and macOS:** CI tests those.
- **Other Python versions:** the image has 3.13 only. CI tests the rest.
- **The three Windows sandbox test files:** CI runs them.
- **The Linux sandbox, end to end:** those tests skip, because the image has
  no `bwrap`.
- **Optional science libraries:** tests that need them skip. CI's science job
  runs them.
- **Line endings:** a Windows checkout is copied as it is, so most files have
  Windows line endings here and Linux ones in CI.
