"""Module entrypoint for `python3 -m memory_kernel_kit`."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
