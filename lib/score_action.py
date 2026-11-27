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


def recommendation_for(score: float, *, hard_stop: bool = False,
                       suspicious: bool = False) -> dict:
    """score → {action, reason}. hard_stop (dealbreaker/blacklist) форсирует skip."""
    if hard_stop:
        return {"action": "skip", "reason": "hard_stop"}
    if score >= STRONG_APPLY:
        a, r = "strong_apply", "полный приоритет: черновики Block H"
    elif score >= APPLY:
        a, r = "apply", "откликать (этическая линия 4.0)"
    elif score >= TRIAGE_PASS:
        a, r = "maybe_pass", "триаж прошёл, полная оценка"
    elif score >= MAYBE:
        a, r = "maybe", "откликать только с явной причиной"
    else:
        a, r = "skip", "ниже пола"
    if suspicious and a in ("strong_apply", "apply"):
        r += " + research_first (Block G suspicious)"
    return {"action": a, "reason": r}


def triage_verdict(score: float) -> str:
    if score >= TRIAGE_PASS:
        return "PASS"
    if score >= MAYBE:
        return "MARGINAL"
    return "FAIL"
