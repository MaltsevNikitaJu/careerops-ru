# -*- coding: utf-8 -*-
"""secrets.py — загрузчик секретов (НИКОГДА не в git).

Порядок: переменная окружения → config/secrets.yml → ошибка.
config/secrets.yml в .gitignore; шаблон — examples/secrets.example.yml.

  from core.secrets import get_secret
  tok = get_secret("rabota_x_token")
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).parent.parent

ENV_KEYS = {
    "rabota_x_token": "RABOTA_X_TOKEN",
    "hh_cookie": "HH_COOKIE",
}


def get_secret(name: str, required: bool = True) -> str | None:
    env = ENV_KEYS.get(name, name.upper())
    v = os.environ.get(env)
    if v:
        return v
    f = BASE / "config" / "secrets.yml"
    if f.exists():
        import yaml
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        if data.get(name):
            return str(data[name])
    if required:
        raise SystemExit(
            f"секрет «{name}» не найден: задай {env} или config/secrets.yml "
            f"(шаблон examples/secrets.example.yml)")
    return None
