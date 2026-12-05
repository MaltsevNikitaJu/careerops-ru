# -*- coding: utf-8 -*-
"""auto_triage.py — скоринг вакансий по ключевым словам из JD/титула.

БЕЗ LLM: чистая эвристика по стеку из профиля.
Порог: ≥4.0 = откликаться, 3.0-3.9 = может быть, <3.0 = skip.

Запуск: python core/auto_triage.py [--rebuild-index]
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import yaml
import sqlite3

# Правила скоринга: (паттерн, вес, комментарий)
RULES = {
    # Стек (из cv.md): Vue, TypeScript, PHP/Bitrix
    "vue|nuxt": (1.2, "Vue — основной стек"),
    "typescript|ts\b": (0.6, "TypeScript"),
    "bitrix|битрикс|1с-битрикс": (1.0, "Bitrix — рабочий стек"),
    "php": (0.5, "PHP — рабочий стек"),
    r"react|next\.?js": (0.4, "React — подхватываю"),
    "javascript|js\b": (0.4, "JavaScript"),
    "frontend|фронтенд|фронт": (0.5, "Frontend"),
    "fullstack|фулстек|full-stack|full stack": (0.4, "Fullstack"),
    # Анти-паттерны (снижают скор)
    "java\b(?!script)": (-1.5, "Java (не JavaScript)"),
    "python|django|fastapi": (-0.8, "Python backend"),
    "qa|тестировщик": (-2.0, "QA"),
    "ментор|преподавател": (-2.5, "Преподавание"),
    "teamlead|тимлид|руководител": (-1.5, "Руководство"),
    "call.?центр|колл.?центр": (-3.0, "Call-центр"),
    "продавец|менеджер по продажам": (-3.0, "Продажи"),
    "сторож|охранник": (-3.0, "Не IT"),
    "дизайнер|верстальщик(?!.*vue)": (-0.5, "Дизайн/вёрстка без стека"),
    # Формат работы
    "удалённ|remote": (0.3, "Удалёнка"),
    "москва|московск": (-0.2, "Москва (переезд?)"),
    # Уровень
    "senior|сеньор": (-0.3, "Senior (я middle)"),
    "junior|стажер|intern": (-0.5, "Junior/стажёр"),
    "middle": (0.2, "Middle — мой уровень"),
}

BASE_SCORE = 3.0  # нейтральная вакансия


def score_text(title: str, jd: str = "") -> tuple[float, list[str]]:
    """Скоринг по тайтлу + JD. Возвращает (score, причины)."""
    text = f"{title or ''} {jd or ''}".lower()[:5000]
    score = BASE_SCORE
    reasons = []
    for pat, (w, why) in RULES.items():
        if re.search(pat, text, re.I):
            score += w
            reasons.append(f"{why} ({'+' if w > 0 else ''}{w})")
    return round(max(0, min(5, score)), 1), reasons


def auto_triage(db_path: Path | None = None) -> dict:
    """Скоринг всех вакансий с JD, без существующего скора."""
    from core.reindex import DB_PATH
    p = db_path or DB_PATH
    con = sqlite3.connect(str(p))
    jobs = con.execute("""
        SELECT j.job_key, j.title, t.raw
        FROM jobs j
        JOIN jd_texts t ON t.job_key = j.job_key
        WHERE j.score IS NULL OR j.score = 0
    """).fetchall()

    scored = 0
    for key, title, jd in jobs:
        score, reasons = score_text(title, jd)
        decision = "strong_apply" if score >= 4.5 else \
                   "apply" if score >= 4.0 else \
                   "maybe" if score >= 3.0 else "skip"
        con.execute("""
            UPDATE jobs SET score = ?, decision = ? WHERE job_key = ?
        """, (score, decision, key))
        scored += 1

    con.commit()
    con.close()
    return {"scored": scored, "total_with_jd": len(jobs)}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-index", action="store_true")
    a = ap.parse_args()

    # Пересобрать индекс (подхватит новые JD)
    if a.rebuild_index:
        from core.reindex import rebuild
        st = rebuild()
        print(f"reindex: {st}")

    result = auto_triage()
    print(f"авто-триаж: {result['scored']} из {result['total_with_jd']} "
          f"вакансий с JD отсорено")

    # Статистика
    con = sqlite3.connect("data/index.db")
    for r in con.execute("""
        SELECT decision, COUNT(*) FROM jobs 
        WHERE score IS NOT NULL GROUP BY decision ORDER BY 2 DESC
    """):
        print(f"  {r[0] or '—':>15}: {r[1]}")
    con.close()
