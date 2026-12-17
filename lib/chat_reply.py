# -*- coding: utf-8 -*-
"""chat_reply.py — черновики ответов работодателям в чатах hh.

Этап rm-chatreply (05.12), security-рулинг соблюдён: система ГОТОВИТ
ответ, человек отправляет (кнопка «Скопировать» в витрине → вставка в
чатик hh). Авто-отправка — за отдельным тумблером после обкатки.

Без LLM: интент последнего сообщения (приглашение/вопрос/отказ/оффер)
→ шаблон, собранный из ответов engine-personal.yml. Черновик по
конструкции не врёт: только факты из конфига и вежливые формулы,
факт-гвард писем не нужен (метрик/процентов нет).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent

INTENTS = ("invite", "question", "offer", "rejection", "other")

_RULES: list[tuple[str, re.Pattern]] = [
    ("invite", re.compile(
        r"приглаш|собеседов|созвон|звонок|позвон|встреч|интервью|interview|"
        r"skype|zoom|тelephone|телефон", re.I)),
    ("offer", re.compile(r"оффер|offer|делаем предложение|принимаем|"
                         r"готовы предложить", re.I)),
    ("rejection", re.compile(
        r"отказ|выбрал[аи]? друг|не подошл|другой кандидат|отклоняем|"
        r"вами занят", re.I)),
]


def intent_of(text: str) -> str:
    """Последнее сообщение → интент. Чистая функция."""
    t = str(text or "").strip()
    if not t:
        return "other"
    for name, pat in _RULES:
        if pat.search(t):
            return name
    if t.endswith("?") or re.search(
            r"\b(подскажи|скажите|подскажите|когда|какой|какая|сколько)\b",
            t, re.I):
        return "question"
    return "other"


def _answers() -> dict:
    import yaml
    try:
        d = yaml.safe_load((BASE / "config" / "engine-personal.yml")
                           .read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return {}
    a = d.get("answers") or {}
    return a if isinstance(a, dict) else {}


def draft_for(text: str, company: str = "") -> str:
    """Черновик ответа на сообщение. Пустая строка = нечего предложить
    (other без явного вопроса молчать честнее, чем генерить шум)."""
    a = _answers()
    it = intent_of(text)
    hi = "Здравствуйте!"
    if it == "invite":
        return (f"{hi} Спасибо за приглашение — интересно, готов "
                f"созвониться. Подскажите удобное время и формат "
                f"(ссылку на созвон), подтвержу. "
                f"Мой телефон: {a.get('phone', '—')}.")
    if it == "question":
        exp = str(a.get("experience") or "").strip()
        why = str(a.get("why") or "").strip()
        parts = [f"{hi} Спасибо за сообщение."]
        if exp:
            parts.append(f"Коротко по опыту: {exp}.")
        if why:
            parts.append(why)
        parts.append("Готов ответить подробнее — спросите прямо здесь.")
        return " ".join(parts)
    if it == "offer":
        return (f"{hi} Спасибо за предложение! Заинтересован — давайте "
                f"обсудим условия: {str(a.get('salary') or 'зарплатная вилка — по результатам разговора')}"
                f", формат: {str(a.get('format') or 'удалённо')}.")
    if it == "rejection":
        return ("Спасибо за обратную связь и уделённое время! "
                "Буду рад пересечься снова, если появится подходящая "
                "роль.")
    return ""


def drafts(chats: list[dict], limit: int = 12) -> list[dict]:
    """Чаты (последнее сообщение = поле text) → черновики с интентом.

    Возвращает только те, где есть что ответить (invite/question/
    offer/rejection); other не озвучиваем."""
    out = []
    for c in chats:
        d = draft_for(c.get("text") or "", c.get("company") or "")
        if not d:
            continue
        out.append({
            "company": c.get("company") or "?",
            "role": c.get("role") or "",
            "message": (c.get("text") or "")[:140],
            "date": c.get("date") or "",
            "intent": intent_of(c.get("text") or ""),
            "draft": d,
        })
        if len(out) >= limit:
            break
    return out


if __name__ == "__main__":
    for t in ("Приглашаем на собеседование завтра в 14:00",
              "Расскажите про опыт с Vue?",
              "К сожалению, мы выбрали другого кандидата",
              "Готовим оффер", "Спасибо, посмотрим"):
        print(f"[{intent_of(t):9}] {t[:40]} → {draft_for(t)[:60]}…")
