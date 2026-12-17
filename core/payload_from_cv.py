# -*- coding: utf-8 -*-
"""payload_from_cv.py — cv.md → JSON-payload для build_cv (детерминированно).

Кanon cv.md остаётся единственным источником фактов: парсер не выдумывает
ничего, только переставляет. Тайтул и контакты — из профиля.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

import yaml


def parse_cv(cv_text: str) -> dict:
    exp = []
    edu = []
    cur = None
    section = ""
    coll = None  # список-приёмник продолжений (bullets опыта или пункты образования)
    for raw in cv_text.splitlines():
        s = raw.strip()
        if raw.startswith("### "):
            if cur:
                exp.append(cur)
            head = raw[4:].strip()
            # "Компания — Роль · месяц год — месяц год"
            m = re.match(r"(.+?)\s*[—-]\s*(.+?)(?:\s*·\s*(.+))?$", head)
            if m:
                cur = {"company": m.group(1).strip(), "role": m.group(2).strip(),
                       "dates": (m.group(3) or "").strip(), "bullets": []}
            else:
                cur = {"company": head, "role": "", "dates": "", "bullets": []}
            coll = cur["bullets"]
        elif raw.startswith("## "):
            if cur:
                exp.append(cur)
                cur = None
            section = raw[3:].strip()
            coll = None
        elif s.startswith("- "):
            if cur is not None:
                cur["bullets"].append(s[2:])
                coll = cur["bullets"]
            elif section == "Образование":
                edu.append(s[2:])
                coll = edu
            else:
                coll = None
        elif s and raw[:1] in (" ", "\t") and coll is not None:
            # продолжение многострочного пункта (отступ) — доклеиваем
            coll[-1] += " " + s
        elif not s:
            coll = None
    if cur:
        exp.append(cur)
    return {"experience": exp, "education_raw": edu}


def main() -> int:
    cv = (BASE / "cv.md").read_text(encoding="utf-8")
    p = yaml.safe_load((BASE / "config" / "profile.yml")
                       .read_text(encoding="utf-8"))
    c = p["candidate"]
    parsed = parse_cv(cv)
    edu = []
    for line in parsed["education_raw"]:
        m = re.match(r"(.+?)\s*[—-]\s*(.+?),\s*(бакалавр|магистр|специалитет|среднее специальное),?\s*(\d{4})?", line)
        if m:
            title = m.group(2).strip().strip("«»“”\"")
            edu.append({"org": m.group(1).strip(),
                        "title": f"{m.group(3)}, {title}",
                        "year": (m.group(4) or "")})
        else:
            edu.append({"org": line, "title": "", "year": ""})
    skills = {}
    cur_cat = None
    for ln in cv.split("## Навыки")[1].split("## ")[0].splitlines() \
            if "## Навыки" in cv else []:
        m = re.match(r"- \*\*(.+?)\*\*:\s*(.+)", ln.strip())
        if m:
            skills[m.group(1)] = [x.strip() for x in m.group(2).split(",")]
    payload = {
        "candidate": {
            "name": c["full_name"], "title": p["narrative"]["headline"],
            "phone": c["phone"], "email": c["email"],
            "github": c["github"], "telegram": c["telegram"],
            "location": c["city"],
        },
        "summary": None,
        "experience": parsed["experience"],
        "skills": skills,
        "education": edu,
    }
    import json
    dest = BASE / "output" / "cv-payload.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"payload → {dest} "
          f"(опыт: {len(parsed['experience'])}, навыки: {len(skills)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
