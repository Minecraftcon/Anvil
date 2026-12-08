"""Minimal ANSI color logger for Anvil."""

from __future__ import annotations

import os
import sys

_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

_RESET = "\033[0m" if _USE_COLOR else ""
_DIM = "\033[2m" if _USE_COLOR else ""
_RED = "\033[31m" if _USE_COLOR else ""
_YELLOW = "\033[33m" if _USE_COLOR else ""
_GREEN = "\033[32m" if _USE_COLOR else ""


def _level() -> str:
    return os.environ.get("ANVIL_LOG_LEVEL", "info")


def info(msg: str) -> None:
    if _level() != "quiet":
        print(f"{_DIM}▸{_RESET} {msg}")


def debug(msg: str) -> None:
    if _level() == "debug":
        print(f"{_DIM}  {msg}{_RESET}")


def warn(msg: str) -> None:
    if _level() != "quiet":
        print(f"{_YELLOW}warn:{_RESET} {msg}", file=sys.stderr)


def error(msg: str) -> None:
    print(f"{_RED}error:{_RESET} {msg}", file=sys.stderr)


def hint(msg: str) -> None:
    if _level() != "quiet":
        print(f"{_DIM}hint:{_RESET} {msg}", file=sys.stderr)


def success(msg: str) -> None:
    if _level() != "quiet":
        print(f"{_GREEN}✓{_RESET} {msg}")
