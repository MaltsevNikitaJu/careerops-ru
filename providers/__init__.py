# -*- coding: utf-8 -*-
"""Реестр провайдеров (порт _registry.mjs): импорт всех модулей папки
БЕЗ префикса '_' в алфавитном порядке (детерминированный приоритет).
Каждый провайдер: fetch(entry, ctx) -> List[Job]; id = имя файла.
"""
from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path

_ERRORS: list = []


def load_providers(package) -> dict:
    out = {}
    for mod in pkgutil.iter_modules(package.__path__):
        if mod.name.startswith("_"):
            continue
        try:
            m = importlib.import_module(f"{package.__name__}.{mod.name}")
            if hasattr(m, "fetch"):
                out[mod.name] = m
        except Exception as e:  # битый модуль — warn и skip, не фатально
            _ERRORS.append(f"{mod.name}: {e}")
    return dict(sorted(out.items()))
