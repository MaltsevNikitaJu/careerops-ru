# -*- coding: utf-8 -*-
"""gate_runner.py — решение об отклике: гейты → скор-банд → движок (dry по умолчанию).

Лестница гейтов (АРХИТЕКТУРА L3):
  1. blacklist-маски (data/blacklist.md) по компании/титулу
  2. liveness-вердикт (data/liveness-checks.tsv; нет записи — считаем живой,
     этап 2 уже отфильтровал Pending)
  3. dealbreaker: remote-паттерн титула/JD-фразы
  4. скор-банд из отчёта (Machine Summary) или триаж-лога
  5. факт-гвард письма (если письмо есть)

Движок: engine/hh_worker.py --dry (проверка сессии/кнопки без сабмита).
Бой: --live флаг. Результат → tracker.add_row + set_status(applied).

Запуск: python core/gate_runner.py <vid> [--letter файл] [--live]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

# Локальный движок (волна 4): hh_worker перенесён в engine/, внешний архив
# job-hunt для откликов больше не нужен. Имя REBUILD — историческое.
REBUILD = BASE / "engine" / "hh_worker.py"
# маркер передачи движку: wave.py отличает «гейт отклонил» (код до движка)
# от «движок вернул» — константа ЕДИНСТВЕННЫЙ источник, импортируется волной
ENGINE_MARKER = "→ движок:"

from lib.score_action import recommendation_for


def load_masks() -> list:
    bl = (BASE / "data" / "blacklist.md").read_text(encoding="utf-8")
    if "```" not in bl:
        return []
    return [l.strip() for l in bl.split("```")[1].splitlines() if l.strip()]


def liveness_of(url: str) -> str:
    f = BASE / "data" / "liveness-checks.tsv"
    if not f.exists():
        return "unknown"
    u = url.split("?")[0]
    for ln in f.read_text(encoding="utf-8").splitlines()[1:]:
        parts = ln.split("\t")
        if len(parts) >= 3 and parts[0] == u:
            return parts[2]
    return "unknown"


def find_score(vid: str) -> tuple:
    """(score, source) из Machine Summary отчётов или триаж-лога.

    Фикс A-5: отчёты перебираются свежими первыми (mtime, не алфавит —
    устаревший скор не должен затирать решение гейта), vid матчится по
    границам числа (?<!\\d)vid(?!\\d) — «111111» не ловится внутри
    «1111112» (чужой/соседний vid в тексте отчёта).
    """
    pat = re.compile(rf"(?<!\d){re.escape(vid)}(?!\d)")
    for rep in sorted((BASE / "reports").glob("*.md"),
                      key=lambda p: p.stat().st_mtime, reverse=True):
        t = rep.read_text(encoding="utf-8")
        if pat.search(t) and "```yaml" in t:
            block = t.split("```yaml")[1].split("```")[0]
            try:
                ms = yaml.safe_load(block)
                return float(ms.get("score", 0)), str(rep.name)
            except Exception:
                pass
    for ln in (BASE / "data" / "triage-log.tsv").read_text(encoding="utf-8") \
            .splitlines():
        if pat.search(ln):
            m = re.search(r"(\d\.\d)/5", ln)
            if m:
                return float(m.group(1)), "triage"
    return 0.0, "none"


import yaml  # noqa: E402 (после функций — читается в find_score)


def pick_fullstack(title: str) -> bool:
    """Фуллстек-титул → резюме hh_resume_full (--full движку).

    Точный порт hh_orchestrator.py:60 (READ-ONLY архив): тот же список
    ключей и lower-нормализация. Фикс A-2: в порте ветка потерялась и
    флаг --full не передавал никто — все отклики уходили с front-резюме.
    """
    t = (title or "").lower()
    return any(k in t for k in ("fullstack", "фулстек", "full-stack",
                                "full stack", "bitrix", "битрикс",
                                "php", "backend", "бэкенд"))


def gate_decision(score: float) -> str:
    """Скор → решение гейта: 'skip' | 'maybe' | 'engine'. Чистая функция.

    Движок (и боевой отклик) — только для ≥4.0 (apply/strong_apply,
    этическая линия Apply из score_action/АРХИТЕКТУРЫ L3). Фикс A-3:
    maybe_pass (3.5–3.99, «триаж прошёл, полная оценка ещё не делалась»)
    раньше проваливался в движок — мёртвое условие
    ``action == "maybe" and "maybe_pass" != action`` ловило только maybe.
    """
    action = recommendation_for(score)["action"]
    if action == "skip":
        return "skip"
    if action in ("maybe", "maybe_pass"):
        return "maybe"
    return "engine"


def run(vid: str, letter: Path | None, live: bool) -> int:
    url = f"https://hh.ru/vacancy/{vid}"
    print(f"=== ГЕЙТ-РАННЕР {vid} ===")

    # 1) blacklist
    masks = load_masks()
    hit = next((m for m in masks if re.search(m, vid, re.I)), None)
    # маски по тайтлу: возьмём тайтл из pipeline
    title = ""
    for ln in (BASE / "data" / "pipeline.md").read_text(encoding="utf-8") \
            .splitlines():
        if vid in ln:
            title = ln.split("|")[2] if ln.count("|") >= 2 else ""
            break
    hit = hit or next((m for m in masks if title and re.search(m, title, re.I)),
                      None)
    if hit:
        print(f"⛔ blacklist: /{hit}/")
        return 2

    # 2) liveness
    liv = liveness_of(url)
    if liv.startswith("expired"):
        print(f"⛔ liveness: {liv}")
        return 2
    print(f"✓ liveness: {liv}")

    # 2b) ранг-конфликт компании: в одну компанию не откликаемся на
    # разноранговые позиции (джун + сеньор — рекрутерам не нравится,
    # директива 05.12). Компания кандидата — из индекса (трекер от
    # гейт-раннера компанию не пишет); индекса нет → правила нет
    try:
        from lib.rank_gate import rank_conflict
        import sqlite3
        con = sqlite3.connect(
            f"file:{(BASE / 'data' / 'index.db').as_posix()}?mode=ro",
            uri=True)
        try:
            row = con.execute(
                "SELECT company, title FROM jobs WHERE job_key = ?",
                (f"hh:{vid}",)).fetchone()
        finally:
            con.close()
        if row:
            conflict = rank_conflict(row[0], row[1] or title)
            if conflict:
                print(f"⛔ {conflict}")
                return 2
            if row[0]:
                print(f"✓ ранг-гвард: «{row[0].strip()}» чисто")
    except Exception:
        pass  # индекса нет/читается — не повод ронять отклик

    # 3) dealbreaker: офис без удалёнки в строке пайпа (грубая проверка)
    if title and re.search(r"офис|на месте работодателя", title, re.I):
        print(f"⛔ dealbreaker: офис в титуле")
        return 2

    # 4) скор
    score, src = find_score(vid)
    rec = recommendation_for(score)
    print(f"скор {score}/5 ({src}) → {rec['action']}: {rec['reason']}")
    decision = gate_decision(score)
    if decision == "skip":
        return 2
    if decision == "maybe":
        print("⚠ maybe — требуется полная оценка перед откликом")
        return 3

    # 5) факт-гвард письма
    if letter:
        from core.verify_facts import verify
        v = verify(letter)
        print(f"факт-гвард письма: {v['verdict'].upper()}")
        for b in v["blocks"]:
            print(f"  ⛔ {b}")
        if v["verdict"] == "block":
            return 4

    # 6) движок (dry по умолчанию); фуллстек-титул → --full → hh_resume_full
    cmd = [sys.executable, str(REBUILD), vid]
    if pick_fullstack(title):
        cmd.append("--full")
    if not live:
        cmd.append("--dry")
    print(f"{ENGINE_MARKER} {'БОЙ' if live else 'DRY'} {' '.join(cmd[1:])}")
    r = subprocess.run(cmd, capture_output=True, text=True,
                       creationflags=getattr(subprocess,
                                             'CREATE_NO_WINDOW', 0),
                       encoding="utf-8", errors="replace", timeout=600)
    out = r.stdout.strip().splitlines()
    emit = next((l for l in out if l.startswith("{")), "")
    print(f"  exit={r.returncode} emit={emit[:160] or (out[-1] if out else '')}")
    st = ""
    if emit:
        try:
            st = json.loads(emit).get("status", "")
        except Exception:
            pass
    if live and st in ("applied", "already"):
        from core import tracker
        num = tracker.add_row(
            company="", role=title.strip(), score=f"{score}/5",
            source="gate_runner", notes=f"hh:{vid}")
        tracker.set_status(num, "applied", source="gate_runner",
                           note=f"hh:{vid} evidence={st}")
        print(f"  → трекер #{num} applied + follow-up пин посеян")
    return r.returncode


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("vid")
    ap.add_argument("--letter", type=Path, default=None)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--dry", action="store_true",
                    help="dry-режим (по умолчанию; флаг для совместимости "
                         "с волной)")
    a = ap.parse_args()
    sys.exit(run(a.vid, a.letter, a.live))
