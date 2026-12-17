# -*- coding: utf-8 -*-
"""make_brief.py — генератор modes/_brief.md (компактный бриф триажа, ~2К токенов).

Собирается из config/profile.yml + cv.md — единый источник, ручное редактирование
запрещено (рассинхрон). Запуск: python core/make_brief.py
"""
from __future__ import annotations

import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import yaml


def main() -> int:
    p = yaml.safe_load((BASE / "config" / "profile.yml").read_text(encoding="utf-8"))
    cv = (BASE / "cv.md").read_text(encoding="utf-8")

    # пруфы из cv.md — многострочные буллеты с цифрами (до "## Навыки")
    body = cv.split("## Навыки")[0]
    bullets: list = []
    cur = ""
    for ln in body.splitlines():
        if ln.strip().startswith("- "):
            if cur:
                bullets.append(cur)
            cur = ln.strip()[2:]
        elif cur and ln.startswith("  ") and ln.strip():
            cur += " " + ln.strip()
        elif cur and ln.strip() and not ln.startswith("#"):
            cur += " " + ln.strip()
        elif ln.strip().startswith("#"):
            if cur:
                bullets.append(cur)
            cur = ""
    if cur:
        bullets.append(cur)
    proofs = [b for b in bullets if any(c.isdigit() for c in b)][:8]

    c = p["candidate"]
    tr = p["target_roles"]
    comp = p["compensation"]
    loc = p["location"]

    lines = [
        "# _brief.md — бриф триажа (генерится core/make_brief.py; НЕ править руками)",
        "",
        "## Identity",
        f"- {c['full_name']}, {c['city']}, опыт {c['years_of_experience']} года",
        f"- Frontend Vue/TypeScript → фуллстек (PHP/Битрикс); GitHub {c['github']}",
        "",
        "## Target Archetypes",
        "- PRIMARY frontend: vue, typescript, javascript, react, фронтенд, spa",
        "- SECONDARY fullstack: fullstack, фуллстек, php, битрикс, 1с-битрикс",
        "- НЕ профиль: qa/devops/data/analytics/преподаватели (North Star=1)",
        "",
        "## Proof Points (из cv.md)",
    ]
    lines += [f"- {x}" for x in proofs]
    lines += [
        "",
        "## Comp Strategy",
        f"- Флор: {comp['minimum']} ₽ нет/мес (ниже — Hard DQ)",
        f"- Цель: {comp['target_range'][0]}–{comp['target_range'][1]} ₽",
        "- Неизвестный комп: исключается из оценки с рескейлом весов — не ставить 3",
        "",
        "## Location Scoring",
        f"- remote_only={loc['remote_only']}, релокация={loc['relocation']},"
        f" звонки={loc['calls']}",
        "- Офис/гибрид без удалёнки = Hard DQ; «на месте работодателя» в тексте — стоп",
        "",
        "## Hard DQ (мгновенный FAIL ≤2.5)",
    ]
    lines += [f"- {d}" for d in p["hard_dealbreakers"]]
    lines += [
        "",
        "## Soft Red Flags (−0.5 каждая)",
        "- «готов выполнять любые задачи», стек-зоопарк без фокуса,",
        "- формальный шаблонный текст без требований, крипто-обёртки.",
        "",
        "## Формула триажа",
        "архетип 35% + комп 25% + локация 25% + cv_match 15%; Hard DQ → ≤2.5.",
        "Вывод ОДНОЙ строкой:",
        "TRIAGE: PASS|MARGINAL|FAIL | Company | Role | X.X/5 | причина ≤25 слов",
    ]
    out = BASE / "modes" / "_brief.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"_brief.md: {len(''.join(lines))} символов")
    return 0


if __name__ == "__main__":
    sys.exit(main())
