# -*- coding: utf-8 -*-
"""email_draft.py — email-черновики 5 типов (порт modes/email.md).

НИКОГДА не отправляет: только файлы в output/. Персональные данные
(имя, контакты, флор) — из config/profile.yml, не из кода.
Типы:
  application   — отклик прямому работодателю (без формы на борде)
  followup      — напоминание по заявке
  process_stuck — «ATS сломался»: шаг/ошибка/что пробовал/дедлайн/адреса
  confirm_time  — подтверждение договорённости о созвоне (<120 слов)
  noshow        — не пришёл на встречу: факт без обвинений (<120 слов)

Запуск: python core/email_draft.py <тип> --company X --role Y [--extra ...]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core.user_profile import profile


def _sig() -> str:
    c = profile()["candidate"]
    s = c["full_name"]
    if c.get("phone"):
        s += f"\n{c['phone']}"
    if c.get("github"):
        s += f" · {c['github']}"
    return s


def _floor() -> str:
    comp = profile().get("compensation", {})
    mn = comp.get("minimum")
    if not mn:
        return "условия обсуждаются"
    mark = {"RUB": "₽", "USD": "$", "EUR": "€"}.get(
        comp.get("currency", "RUB"), "")
    return f"от {mn} {mark}".strip()


def _headlines() -> str:
    """2-3 строки профиля из narrative.proof_points (или заглушка)."""
    pts = profile().get("narrative", {}).get("proof_points") or []
    return "\n".join(f"— {p.splitlines()[0].strip()}" for p in pts[:3]) \
        or "— см. резюме"


TEMPLATES = {
    "application": {
        "subject": "{role} — отклик ({name})",
        "body": ("Добрый день!\n\nПишу по позиции «{role}». Мой профиль:\n"
                 "{headlines}\n— {extra}\n\nРезюме во вложении. Удалённо, "
                 "обсуждаю {floor}.\n\n{sig}"),
    },
    "followup": {
        "subject": "«{role}» — уточнение по отклику",
        "body": ("Добрый день!\n\nНеделю назад отправлял отклик на "
                 "«{role}». Хотел уточнить, актуален ли поиск и нужны ли "
                 "материалы с моей стороны. {extra}\n\n{sig_first}"),
    },
    "process_stuck": {
        "subject": "«{role}» — не удаётся завершить шаг в системе",
        "body": ("Добрый день!\n\nНе получается пройти шаг на сайте: "
                 "{extra}\nЧто пробовал: повторная отправка, другой "
                 "браузер. Подскажите, как быть? Если удобно — пришлю "
                 "данные письмом.\n\n{sig_first}"),
    },
    "confirm_time": {
        "subject": "Подтверждение: {role}, {extra}",
        "body": ("Добрый день!\n\nПодтверждаю нашу договорённость: "
                 "{extra}. Ссылку/адрес жду. Спасибо!\n\n{sig_first}"),
    },
    "noshow": {
        "subject": "«{role}» — наша встреча {extra}",
        "body": ("Добрый день!\n\nКажется, наша встреча {extra} не "
                 "состоялась — со своей стороны был на связи. Предлагаю "
                 "перенести: подойдёт любой день на следующей неделе."
                 "\n\n{sig_first}"),
    },
}


def render(kind: str, role: str, extra: str) -> str:
    c = profile()["candidate"]
    t = TEMPLATES[kind]
    fmt = {"role": role, "extra": extra, "name": c["full_name"],
           "headlines": _headlines(), "floor": _floor(), "sig": _sig(),
           "sig_first": c["full_name"]}
    return t["subject"].format(**fmt), t["body"].format(**fmt)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=list(TEMPLATES))
    ap.add_argument("--company", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--extra", default="; стек совпадает с описанием")
    a = ap.parse_args()
    subj, body = render(a.kind, a.role, a.extra)
    text = (f"Кому: (адрес компании/рекрутера)\n"
            f"Тема: {subj}\n\n{body}\n\n— черновик {date.today().isoformat()},"
            f" НЕ отправлено")
    slug = "".join(ch for ch in a.company.lower() if ch.isalnum())[:16]
    dest = BASE / "output" / f"email-{a.kind}-{slug}-{date.today().isoformat()}.md"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    print(f"черновик → {dest}")
    print(text[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
