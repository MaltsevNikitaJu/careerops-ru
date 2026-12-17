# -*- coding: utf-8 -*-
"""reply_watch.py — классификация ответов работодателей (порт reply-watch).

Порядок решает (ложный «оффер» при «unable to offer» — потому Rejected
раньше Offer): Noise → Rejected → Offer → Interview → NeedAction →
Auto-confirmation → Responded → Unknown.

Вход: data/reply-candidates.json — [{id, chat, company, text, received_at}]
(формат paste-reply оригинала: туда же пишет чат-адаптер; с 28.11 файл —
{"chats": [...], "negotiations": [...]}, классифицируем chats).
Выход: рекомендации set_status + матчинг к строкам трекера (company-сигнал).
Ничего не пишет само: применение — через core.tracker.set_status
(человек/раннер подтверждает).

Запуск: python core/reply_watch.py [--file ...] [--apply]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

# Порядок классификации важен!
RULES = [
    ("noise", [
        r"отклик на вакансию", r"рассмотрим ваше резюме",
        r"если навыки и опыт подойдут", r"job alert", r"рассылк",
    ]),
    ("rejected", [
        r"отказ", r"не\s+подошли", r"к\s+сожалению",
        r"ваша кандидатура.{0,40}(не\s+подош|отклон)",
        r"не\s+смогли\s+предложить", r"выбрали\s+друг",
    ]),
    ("offer", [
        r"оффер", r"офер", r"предлагаем.{0,30}(работу|должность|оффер)",
        r"offer\s+letter", r"будем\s+рады\s+видеть\s+в\s+команде",
    ]),
    ("interview", [
        r"приглаша\w+\s+на\s+собеседование", r"созвон",
        r"skype|zoom|телемост", r"назнач\w+\s+интервью",
        r"давайте\s+обсудим.{0,30}(детали|время)",
    ]),
    ("need_action", [
        r"тестовое", r"анкет", r"заполните", r"пришлите.{0,20}(тестов|задан)",
        r"опросник", r"ассессмент",
        r"[Бб]ыл\s+ли\s+вы", r"[Кк]акие\s+", r"[Рр]асскажите",
        r"[Уу]точните", r"[Пп]одтвердите", r"\?\s*$",
        r"[Ии]нтересует\s+ли", r"\bли\s+вы\b", r"жд[её]м\s+ответ",
    ]),
    ("auto_confirmation", [
        r"ваш\s+отклик\s+получен", r"спасибо\s+за\s+отклик",
        r"благодарим\s+за\s+отклик",
    ]),
    ("responded", [
        r"добрый\s+день", r"здравствуйте", r"ответ",
    ]),
]

STATUS_MAP = {
    "noise": None,               # квитанция — статус не трогаем
    "rejected": "rejected",
    "offer": "offer",
    "interview": "interview",
    "need_action": "assessment",
    "auto_confirmation": "responded",
    "responded": "responded",
}


def classify(text: str) -> tuple:
    for label, pats in RULES:
        for p in pats:
            if re.search(p, text or "", re.I):
                return label, p
    return "unknown", ""


def match_tracker(company: str, rows: list) -> list:
    """К каким строкам трекера относится ответ (company-сигнал)."""
    c = re.sub(r"[«»\"']|(ооо|зао|ип)\s*", "", (company or "").lower()).strip()
    if len(c) < 3:
        return []
    out = []
    for r in rows:
        rc = re.sub(r"[«»\"']|(ооо|зао|ип)\s*", "", (r[2] or "").lower())
        if c[:6] in rc:
            out.append(r[0])
    return out


def main(path: Path, apply: bool) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    # chat_adapter 28.11: файл стал {"chats": [...], "negotiations": [...]}
    # (negotiations — структурированные отклики для витрины, не для
    # классификации); классифицируем по-прежнему chats, легаси-список ок.
    if isinstance(data, dict):
        data = data.get("chats", [])
    from core import tracker
    rows = tracker._load_rows()
    print(f"кандидатов: {len(data)}")
    for it in data:
        label, pat = classify(it.get("text", ""))
        to = STATUS_MAP.get(label)
        nums = match_tracker(it.get("company", ""), rows)
        print(f"— [{label:>18}] {it.get('company', '?')[:24]:24} "
              f"| {it.get('text', '')[:60]!r}")
        print(f"    сигнал /{pat}/ → статус {to or '—'}; строки трекера: "
              f"{nums or 'нет'}")
        if apply and to and nums:
            for n in nums:
                tracker.set_status(int(n), to, source="reply-watch",
                                   note=f"сигнал: /{pat}/")
                print(f"    ✓ #{n} → {to}")
    if not apply:
        print("\n(dry — применение через --apply)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path,
                    default=BASE / "data" / "reply-candidates.json")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    sys.exit(main(a.file, a.apply))
