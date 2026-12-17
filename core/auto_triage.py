# -*- coding: utf-8 -*-
"""auto_triage.py — скоринг пула без LLM: ключевые слова стека.

v2 (сравнение со старым движком, 05.12): два разрыва устранены —
(1) скоры писались только в index.db, а гейты/волны читают ФАЙЛЫ
(триаж-лог) → невидимы; теперь канон — triage-log.tsv (reindex
подхватывает, gate_runner.find_score видит);
(2) без JD вакансия не скорилась вовсе → волна хватала первые
попавшиеся без скора и гейт их резал (боевой лог 05.12: «4 из 4 —
скор 0.0 (none) → skip»). Фолбэк: скор по титулу (как score.py
старого ассистента — он так и жил на названиях).

Запуск: python core/auto_triage.py [--rebuild-index]
"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

from lib.score_action import _thresholds  # noqa: E402

# Паттерн → (вес, причина). Веса подобраны по профилю (Vue/PHP —
# рабочий стек; Java/QA — мимо).
RULES: dict[str, tuple[float, str]] = {
    r"\bvue\b|vue[ .]?js|vue[ .]?2|vue[ .]?3|nuxt": (1.2, "Vue — ядро"),
    r"bitrix|битрикс|1с-битрикс": (1.0, "Bitrix — рабочий стек"),
    r"\bphp\b": (0.5, "PHP — рабочий стек"),
    r"typescript|javascript|js\b": (0.4, "JS/TS — каждый день"),
    r"frontend|фронтенд|фронтенд|фронт\b": (0.5, "Frontend — профиль"),
    r"fullstack|фулстек|full.?stack": (0.4, "Фуллстек — беру"),
    r"удалённ|удаленн|remote": (0.3, "Удалёнка"),
    r"react|next\.?js": (0.4, "React — подхватываю"),
    r"\bjava\b(?!script)": (-1.5, "Java — не мой стек"),
    r"\bqa\b|тестировщик|quality assurance": (-2.0, "QA — не моё"),
    r"ментор|mentor|наставник|преподаватель": (-2.5, "Менторство — мимо"),
    r"стажер|стажёр|intern|junior": (-0.8, "Джун-уровень — регресс"),
    # Директива 15.12 («слишком часто откликаемся на лидов и сеньоров,
    # где нет шансов»): ранг-потолок — опыт 2,5 года против сеньорских
    # требований. Вакансии без явного ранга не трогаем (их большинство).
    r"\bsenior\b|сеньор|\blead\b|тим.?лид|team.?lead|ведущ\w* (?:разработчик|программист|инженер)|главн\w* (?:разработчик|программист)|руководител\w* (?:разработки|команды|группы)|principal|staff engineer": (-1.2, "Сеньор/лид — выше опыта (2,5 года)"),
}
BASE_SCORE = 3.0  # нейтральная вакансия

# vid из URL hh/rabota (для дедупа триаж-лога)
_VID_RE = re.compile(r"/vacancy/([0-9A-Za-zА-Яа-яЁё_-]+)")


def score_text(title: str, jd: str = "") -> tuple[float, list[str]]:
    """Скоринг по тайтлу + JD (JD может быть пуст — фолбэк по титулу)."""
    text = f"{title or ''} {jd or ''}".lower()[:5000]
    score = BASE_SCORE
    reasons = []
    for pat, (w, why) in RULES.items():
        if re.search(pat, text, re.I):
            score += w
            reasons.append(f"{why} ({'+' if w > 0 else ''}{w})")
    return round(max(0, min(5, score)), 1), reasons


def _logged_vids(triage_path: Path) -> set:
    """vid'ы, уже отмеченные в триаж-логе (идемпотентность)."""
    out = set()
    if not triage_path.exists():
        return out
    for ln in triage_path.read_text(encoding="utf-8").splitlines():
        for m in _VID_RE.finditer(ln):
            out.add(m.group(1))
    return out


def triage_all(db_path: Path | None = None,
               triage_path: Path | None = None) -> dict:
    """Скоринг ВСЕГО пула (с JD — полный текст, без JD — титул) →
    ДОПИСЫВАЕТ новые строки в triage-log.tsv (канон: reindex подхватит,
    gate_runner.find_score увидит). Повторные запуски не дублируют."""
    from core.reindex import DB_PATH
    p = db_path or DB_PATH
    tp = triage_path or (BASE / "data" / "triage-log.tsv")
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    jobs = con.execute("""
        SELECT j.job_key, j.url, j.title,
               (SELECT t.raw FROM jd_texts t WHERE t.job_key = j.job_key)
        FROM jobs j
    """).fetchall()
    con.close()

    seen = _logged_vids(tp)
    th = _thresholds()
    added = with_jd = 0
    lines = []
    for key, url, title, jd in jobs:
        m = _VID_RE.search(url or "") or \
            re.match(r"^(?:hh|rabota):(.+)$", key)
        if not m or m.group(1) in seen:
            continue
        score, reasons = score_text(title, jd or "")
        verdict = ("PASS" if score >= th["triage_pass"]
                   else "MARGINAL" if score >= th["maybe"] else "FAIL")
        note = "; ".join(reasons) if reasons else "нейтральная"
        if not jd:
            note = "без JD — по титулу; " + note
        # формат всегда X.Y (5 → 5.0): регекс читателя (\d\.\d)/5
        # не матчил целые — «5/5» оставлял гейт слепым (найдено
        # живьём 14.12: скор 5.0 в индексе, 0.0 в гейте)
        lines.append(f"TRIAGE: {verdict} | ? | "
                     f"{(title or '?').replace('|', '/')} | "
                     f"{score:.1f}/5 | {note} | {url or key}")
        seen.add(m.group(1))
        added += 1
        if jd:
            with_jd += 1
    if lines:
        with tp.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return {"added": added, "with_jd": with_jd, "pool": len(jobs)}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-index", action="store_true")
    a = ap.parse_args()

    # СНАЧАЛА канон (триаж-лог), ПОТОМ индекс: reindex свернёт новые
    # скоры в index.db — и витрина, и волны видят одно и то же
    result = triage_all()
    from core import oplog
    oplog.log("triage", **result)
    print(f"авто-триаж: +{result['added']} строк в триаж-лог "
          f"(из них с JD: {result['with_jd']}; пул {result['pool']})")
    if a.rebuild_index:
        from core.reindex import rebuild
        st = rebuild()
        print(f"reindex: {st}")

    con = sqlite3.connect("data/index.db")
    for r in con.execute("""
        SELECT decision, COUNT(*) FROM jobs
        WHERE score IS NOT NULL GROUP BY decision ORDER BY 2 DESC
    """):
        print(f"  {r[0] or '—':>15}: {r[1]}")
    con.close()
