# -*- coding: utf-8 -*-
"""followup_sweep.py — дежурный свип: due-пины → черновики сообщений.

Черновики ТОЛЬКО в output/ (никогда не отправляет — принцип оригинала,
усиленный директивой стройки). Каденция: applied 7/7/2, responded 1/3,
interview thank-you 1 (константы followup_cadence из profile.yml).

Запуск: python core/followup_sweep.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import yaml

from core import tracker
from core.user_profile import first_name


def main() -> int:
    p = yaml.safe_load((BASE / "config" / "profile.yml")
                       .read_text(encoding="utf-8"))
    fc = p["followup_cadence"]
    due = tracker.due_followups()
    rows = {r[0]: r for r in tracker._load_rows()}
    if not due:
        print("дежурных пинов нет")
        return 0
    out = [f"# Follow-up черновики — {date.today().isoformat()}",
           f"(каденция applied {fc['applied_first']}/{fc['applied_subsequent']}"
           f"/max {fc['applied_max']} дн; отправка вручную)", ""]
    for d in due:
        r = rows.get(str(d["num"]))
        if not r:
            continue
        company, role, status = r[2], r[3], r[5]
        if status == "interview":
            body = (f"Добрый день! Спасибо за вчерашнее общение по позиции"
                    f" «{role}» — было полезно. Если нужны какие-то материалы"
                    f" с моей стороны, пришлю. Буду рад следующим шагам.")
            kind = "thank-you"
        elif status in ("responded", "assessment"):
            body = (f"Добрый день! По позиции «{role}» — готов ответить на "
                    f"оставшиеся вопросы или прислать что нужно. Удобно ли "
                    f"на этой неделе?")
            kind = "nudge (диалог активен — мягко)"
        else:  # applied — вежливый пинг
            body = (f"Добрый день! Неделю назад откликался на «{role}». "
                    f"Актуален ли поиск? Готов обсудить детали. "
                    f"{first_name()}")
            kind = "первый пинг"
        out += [f"## #{d['num']} · {company} · {role} · due {d['due']}"
                f" · {kind}", "", body, ""]
    dest = BASE / "output" / f"followup-drafts-{date.today().isoformat()}.md"
    dest.write_text("\n".join(out), encoding="utf-8")
    print(f"черновиков: {len(due)} → {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
