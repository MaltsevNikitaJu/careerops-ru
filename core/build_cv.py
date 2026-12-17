# -*- coding: utf-8 -*-
"""build_cv.py — payload → ATS-HTML (порт build-cv-html.mjs).

Принцип: модель НИКОГДА не генерит разметку — только JSON-payload;
этот билдер детерминированно мержит его в шаблон. escapeHtml везде
(вкл. {{ }}); незаполненный токен = исключение (не молчаливый рендер).

Запуск: python core/build_cv.py payload.json out.html
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from core.normalize_ats import nowrap_defis


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def validate(payload: dict) -> None:
    need = {"candidate", "experience", "skills"}
    miss = need - set(payload)
    if miss:
        raise ValueError(f"payload без ключей: {miss}")
    c = payload["candidate"]
    for k in ("name", "title", "phone", "email"):
        if not c.get(k):
            raise ValueError(f"candidate.{k} пуст")
    for i, e in enumerate(payload["experience"]):
        for k in ("company", "role", "dates"):
            if not e.get(k):
                raise ValueError(f"experience[{i}].{k} пуст")


TEMPLATE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<style>
 @page {{ size: A4; margin: 14mm 16mm; }}
 body {{ font: 11pt/1.42 "Segoe UI", Arial, sans-serif; color: #1a1a1a; }}
 h1 {{ font-size: 17pt; margin: 0 0 2pt; }}
 .sub {{ color: #555; margin: 0 0 10pt; font-size: 10pt; }}
 h2 {{ font-size: 12pt; margin: 12pt 0 4pt; border-bottom: 1px solid #ccc;
      padding-bottom: 2pt; }}
 .job {{ margin: 0 0 8pt; }}
 .job .r {{ font-weight: 600; }}
 .job .d {{ color: #666; font-size: 10pt; }}
 ul {{ margin: 3pt 0 6pt 14pt; padding: 0; }}
 li {{ margin: 1pt 0; }}
 .skills td {{ padding: 1pt 10pt 1pt 0; vertical-align: top; }}
</style></head><body>
<h1>{name}</h1>
<p class="sub">{title} · {phone} · {email}{extra_contacts}</p>
{summary}
<h2>Опыт работы</h2>
{experience}
<h2>Навыки</h2>
{skills}
{education}
{footer}
</body></html>"""


def build(payload: dict) -> str:
    validate(payload)
    c = payload["candidate"]
    extra = ""
    for k in ("github", "telegram", "location"):
        if c.get(k):
            extra += f" · {esc(c[k])}"
    summary = ""
    if payload.get("summary"):
        summary = f"<p>{esc(payload['summary'])}</p>"
    exp_html = []
    for e in payload["experience"]:
        bullets = "".join(f"<li>{esc(b)}</li>" for b in e.get("bullets", []))
        ctx = f" <span class='d'>· {esc(e['context'])}</span>" if e.get("context") else ""
        exp_html.append(
            f"<div class='job'><span class='r'>{esc(e['role'])}</span> — "
            f"{esc(e['company'])}{ctx}<br>"
            f"<span class='d'>{esc(e['dates'])}</span>"
            + (f"<ul>{bullets}</ul>" if bullets else "") + "</div>")
    sk = payload["skills"]
    if isinstance(sk, dict):
        rows = "".join(f"<tr><td><b>{esc(k)}</b></td><td>{esc(', '.join(v) if isinstance(v, list) else v)}</td></tr>"
                       for k, v in sk.items())
        skills_html = f"<table class='skills'>{rows}</table>"
    else:
        skills_html = f"<p>{esc(', '.join(sk))}</p>"
    edu_html = ""
    if payload.get("education"):
        rows = "".join(
            f"<div class='job'><span class='r'>{esc(x.get('title',''))}</span> — "
            f"{esc(x.get('org',''))} <span class='d'>{esc(x.get('year',''))}</span></div>"
            for x in payload["education"])
        edu_html = f"<h2>Образование</h2>{rows}"
    page = TEMPLATE.format(
        name=esc(c["name"]), title=esc(c["title"]), phone=esc(c["phone"]),
        email=esc(c["email"]), extra_contacts=extra, summary=summary,
        experience="".join(exp_html), skills=skills_html, education=edu_html,
        footer="")
    # незаполненные токены = ошибка (не молчалим)
    left = re.findall(r"\{[a-zA-Z_]+\}", page)
    if left:
        raise ValueError(f"незаполненные токены: {left[:4]}")
    return nowrap_defis(page)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("payload")
    ap.add_argument("out")
    a = ap.parse_args()
    p = json.loads(Path(a.payload).read_text(encoding="utf-8"))
    Path(a.out).write_text(build(p), encoding="utf-8")
    print(f"→ {a.out}")
