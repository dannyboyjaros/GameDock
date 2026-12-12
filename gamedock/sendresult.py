"""Shared result type for every download-manager transport."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SendResult:
    ok: bool
    mode: str
    message: str
    detail: str = ""
    copy_text: str = ""
