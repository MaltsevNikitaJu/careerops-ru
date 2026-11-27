# -*- coding: utf-8 -*-
"""bootstrap.py — единственная точка путей и конфига движка откликов.

Все модули engine/ берут отсюда ROOT/PROFILE_*/EVENTS_PATH/SCREENSHOTS
и load_engine_config(): в engine/ нет абсолютных путей и хардкода дисков.

Конфиг — послойный merge (личное никогда не коммитится):
  config/engine.yml          — публичная политика (в git, основа);
  config/engine-personal.yml — контакты/ответы/письма → под ключом
                               `personal` (вне git, шаблон в examples/);
  config/profile.yml         — ключи candidate.hh_resume_front/full;
  config/secrets.yml         — rabota_x_token.
Отсутствие любого файла не ломает загрузку: чистый клон получает только
публичную политику, а personal_missing() подсказывает, что заполнить
из examples/ (воркеры в этом случае выходят кодом 8, а не traceback).
"""
from __future__ import annotations

from pathlib import Path

import yaml

# Корень репо: engine/core/bootstrap.py → на два уровня вверх
ROOT = Path(__file__).resolve().parents[2]

# Браузерные профили Playwright (profiles/ — вне git)
PROFILE_HH = ROOT / "profiles" / "browser-profile-hh"
PROFILE_RABOTA = ROOT / "profiles" / "browser-profile-rabota"
PROFILE_HIREHI = ROOT / "profiles" / "browser-profile-hirehi"
PROFILE_SCAN = ROOT / "profiles" / "scan"  # чистый скан-профиль (vakradar)

# Журнал движка и скрины-доказательства (data/ и output/ — вне git)
EVENTS_PATH = ROOT / "data" / "events.jsonl"
SCREENSHOTS = ROOT / "output" / "screenshots"

# Личные конфиги: их отсутствие = «заполни из examples/»
PERSONAL_FILES = (
    "config/engine-personal.yml",
    "config/profile.yml",
    "config/secrets.yml",
)


def personal_missing() -> list[str]:
    """Отсутствующие личные конфиги (пути относительно ROOT).

    engine-personal.yml проверяется на существование И непустоту (dict):
    пустой/кривой файл = «отсутствует» — симметрично merge в
    load_engine_config(), который мёржит personal по факту наличия
    ДАННЫХ, а не файла."""
    miss = []
    for p in PERSONAL_FILES:
        if p == "config/engine-personal.yml":
            if not _read_yaml(p):
                miss.append(p)
        elif not (ROOT / p).exists():
            miss.append(p)
    return miss


def _read_yaml(rel: str) -> dict:
    """YAML относительно ROOT; нет файла или пусто → {} (не падаем)."""
    f = ROOT / rel
    if not f.exists():
        return {}
    data = yaml.safe_load(f.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _merge(base: dict, extra: dict) -> dict:
    """Глубокий merge в новые словари — исходники не мутируются."""
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_engine_config() -> dict:
    """engine.yml (основа) + personal-слои, если файлы есть."""
    cfg = _read_yaml("config/engine.yml")
    personal = _read_yaml("config/engine-personal.yml")
    if personal:
        cfg = _merge(cfg, {"personal": personal})
    candidate = _read_yaml("config/profile.yml").get("candidate") or {}
    for k in ("hh_resume_front", "hh_resume_full", "rabota_resume_id"):
        if candidate.get(k):
            cfg = _merge(cfg, {k: str(candidate[k])})
    token = _read_yaml("config/secrets.yml").get("rabota_x_token")
    if token:
        cfg = _merge(cfg, {"rabota_x_token": str(token)})
    return cfg
