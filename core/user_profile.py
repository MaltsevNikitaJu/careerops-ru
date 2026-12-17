# -*- coding: utf-8 -*-
"""user_profile.py — доступ к config/profile.yml для подписей/шаблонов.

Персональные данные живут только в локальном profile.yml (вне git);
код читает их отсюда, не хардкодит.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent


@lru_cache(maxsize=1)
def profile() -> dict:
    import yaml
    f = BASE / "config" / "profile.yml"
    return yaml.safe_load(f.read_text(encoding="utf-8"))


def first_name() -> str:
    full = profile()["candidate"]["full_name"]
    return full.split()[0] if full else ""


def sign_block() -> str:
    """Подпись писем: имя, телефон, github, город/удалёнка."""
    c = profile()["candidate"]
    parts = [c["full_name"], c["phone"]]
    if c.get("github"):
        parts.append(c["github"])
    city = profile().get("location", {})
    geo = c.get("city", "")
    if city.get("remote_only", False):
        geo = f"{geo}, удалённо" if geo else "удалённо"
    if geo:
        parts.append(geo)
    return "\n" + "\n".join(parts)
