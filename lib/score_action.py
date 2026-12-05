# -*- coding: utf-8 -*-
"""score_action.py — ЕДИНСТВЕННАЯ таблица порогов скоринга (порт lib/score-action.mjs).

Никакие другие модули не хардкодят пороги. Порог Apply 4.0 — этическая
линия (ниже — рекомендовано НЕ откликаться). Block G «Suspicious» и
hard_dealbreaker форсируют действие, но НЕ меняют число 1–5.
"""
from __future__ import annotations

STRONG_APPLY = 4.5
APPLY = 4.0
MAYBE = 3.0
TRIAGE_PASS = 3.5

ACTIONS = ("strong_apply", "apply", "maybe", "skip")

# Пороги живут в config/profile.yml (score_thresholds) — пульт правит
# «Порог отклика» в профиле, гейты подхватывают на следующем такте
# (воркеры/гейт-раннер — короткоживущие процессы, кэш перечитывается).
# Константы выше — дефолт для чистого клона без конфига.
_TH_CACHE: dict | None = None


def _thresholds() -> dict:
    global _TH_CACHE
    if _TH_CACHE is not None:
        return _TH_CACHE
    th = {"strong_apply": STRONG_APPLY, "apply": APPLY,
          "maybe": MAYBE, "triage_pass": TRIAGE_PASS}
    try:
        from pathlib import Path
        import yaml
        p = Path(__file__).resolve().parent.parent / "config" / "profile.yml"
        cfg = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) \
            .get("score_thresholds") or {}
        for k in th:
            if isinstance(cfg.get(k), (int, float)):
                th[k] = float(cfg[k])
    except Exception:
        pass  # чистый клон/нет yaml — дефолт
    _TH_CACHE = th
    return th


def recommendation_for(score: float, *, hard_stop: bool = False,
                       suspicious: bool = False) -> dict:
    """score → {action, reason}. hard_stop (dealbreaker/blacklist) форсирует skip."""
    if hard_stop:
        return {"action": "skip", "reason": "hard_stop"}
    th = _thresholds()
    if score >= th["strong_apply"]:
        a, r = "strong_apply", "полный приоритет: черновики Block H"
    elif score >= th["apply"]:
        a, r = "apply", f"откликать (порог {th['apply']:.1f})"
    elif score >= th["triage_pass"]:
        a, r = "maybe_pass", "триаж прошёл, полная оценка"
    elif score >= th["maybe"]:
        a, r = "maybe", "откликать только с явной причиной"
    else:
        a, r = "skip", "ниже пола"
    if suspicious and a in ("strong_apply", "apply"):
        r += " + research_first (Block G suspicious)"
    return {"action": a, "reason": r}


def triage_verdict(score: float) -> str:
    th = _thresholds()
    if score >= th["triage_pass"]:
        return "PASS"
    if score >= th["maybe"]:
        return "MARGINAL"
    return "FAIL"
