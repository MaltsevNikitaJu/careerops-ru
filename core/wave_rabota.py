# -*- coding: utf-8 -*-
"""wave_rabota.py — волна откликов rabota.ru: Pending → фильтры → rabota_respond.

    python core/wave_rabota.py [N] [--dry]

Правила волны (по образцу core/wave.py; волна 6):
  * один воркер в момент времени: лок ProfileLock(PROFILE_RABOTA, "wave")
    держится ВСЮ волну, снятие — в finally; сам rabota_respond на каждый
    отклик берёт свой .lock-main — имена разные, конфликта нет;
  * кандидаты = parse_pending(rabota.ru) минус записи без числового vid
    (skip с логом) → позитивный фильтр rabota_good_re по титулу (скоринга
    на rabota нет — triage-log пуст, расширение оценки на rabota — пункт
    роадмапа; good_re — осознанный боевой критерий ноября) → минус
    scam-маски scam_title_re → минус Events.is_done('rabota', vid);
  * каждый кандидат — subprocess `python engine/rabota_respond.py <vid>
    [--dry]`: JSON-итог на stdout, прогресс-лог — на stderr;
  * applied → строка трекера: tracker.add_row('—', титул, score='N/A',
    source='wave_rabota', notes='rabota:{vid}') + set_status(applied)
    (ledger-строка + follow-up-пин). Компании в записи Pending волна не
    видит (parse_pending даёт только титул) — как в events-импорте
    import_history: company='—', role=титул. Идемпотентность: маркер
    rabota:{vid} уже в notes существующих строк (tracker._load_rows())
    → дубль не пишем (защита от повторного прогона и строк импорта);
  * already → только events (их пишет сам воркер), БЕЗ трекер-дубля;
  * exit 8 воркера (personal: нет конфига/resume_id, без JSON) → СТОП
    с подсказкой «заполни из examples/»; login_dead → СТОП (залогинься
    в профиле browser-profile-rabota); not_applied/таймаут/прочее →
    кандидат пропускается, волна идёт дальше;
  * пауза — рандом из pacing.rabota_pause [120,240] ТОЛЬКО после applied
    (не после последнего кандидата); в --dry пауз и записи в трекер нет.

Выход: 0 волна дошла до конца · 3 стоп-login_dead · 8 стоп-personal ·
9 лок занят.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # консоль Windows (cp1251)

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from core import tracker                          # noqa: E402
from core.wave import exclude_done, parse_pending  # noqa: E402
from engine.core.bootstrap import (EVENTS_PATH, PROFILE_RABOTA,  # noqa: E402
                                   load_engine_config)
from engine.core.events import Events             # noqa: E402
from engine.core.locks import ProfileLock         # noqa: E402

RABOTA_RESPOND = BASE / "engine" / "rabota_respond.py"

# Маркер vid в notes трекера — та же конвенция, что в import_history
# (``rabota:{vid}``; ловим и слаговые vid старого CSV)
_VID_MARKER_RE = re.compile(r"\brabota:([0-9A-Za-zА-Яа-яЁё_-]+)")


def admit(cands: list[dict], cfg: dict) -> list[dict]:
    """Критерий допуска: позитивный фильтр rabota_good_re по титулу,
    минус scam-маски scam_title_re (обе группы — из engine.yml, re.I)
    ПЛЮС скор-гейт (01.12): скор из триаж-лога ≥ порога отклика
    (lib/score_action, настраивается в профиле). Без скора — ждём
    оценки: неоцененное не откликаем (boa-wide сетка «чат/поддержка»
    тащила мимо-профильных: «Тестировщик сайтов», «Менеджер
    цифровой поддержки»).

    Пустой набор масок не режет (ключ guarded валидацией engine.yml) —
    «не настроено» ≠ «ничего не подходит». title без единого матча
    good_re не допускается.
    """
    from lib.score_action import _thresholds
    th = _thresholds()["apply"]
    good = "|".join(cfg.get("rabota_good_re") or [])
    scam = "|".join(cfg.get("scam_title_re") or [])
    good_re = re.compile(good, re.I) if good else None
    scam_re = re.compile(scam, re.I) if scam else None
    from core.gate_runner import find_score
    from lib.rank_gate import applied_company_ranks, norm_company, rank_of
    import hashlib
    import sqlite3
    # ранг-карта откликнутых компаний (одна на волну — индекс read-only)
    try:
        _ranks = applied_company_ranks()
    except Exception:
        _ranks = {}
    con = None
    if _ranks:
        try:
            idx = (Path(__file__).parent.parent / "data" / "index.db")
            con = sqlite3.connect(f"file:{idx.as_posix()}?mode=ro", uri=True)
        except sqlite3.Error:
            con = None
    out = []
    for c in cands:
        title = str(c.get("title") or "")
        if good_re and not good_re.search(title):
            continue
        if scam_re and scam_re.search(title):
            continue
        vid = str(c.get("vid") or "")
        if vid:
            score, _src = find_score(vid)
            if score < th:
                continue  # неоцененное/ниже порога — не откликаем
        # ранг-гвард: компания кандидата — из индекса по URL (ключ sha1)
        if con is not None and _ranks and c.get("url"):
            try:
                key = hashlib.sha1(str(c["url"]).encode("utf-8")) \
                    .hexdigest()[:16]
                row = con.execute(
                    "SELECT company FROM jobs WHERE job_key = ?",
                    (key,)).fetchone()
                nc = norm_company(row[0]) if row and row[0] else ""
                want = rank_of(title)
                if nc and want and (nc in _ranks
                                    and want not in _ranks[nc]):
                    print(f"· ранг-гвард: {title[:40]} — в «{row[0].strip()}»"
                          f" уже есть отклик другого ранга, скип")
                    continue
            except sqlite3.Error:
                pass
        out.append(c)
    if con is not None:
        con.close()
    return out


def tracker_action(status: str) -> str:
    """Итог отклика (outcome JSON воркера) → действие трекера. Pure-функция:
    applied → 'add' (строка + set_status), login_dead → 'stop' (стоп
    волны), прочее (already/not_found/rate_limited/unknown/dry_ok/'')
    → 'skip' — события пишет сам воркер, трекер не трогаем. Personal-гейт
    (exit 8) приходит без JSON и обрабатывается по коду до этого маппера.
    """
    if status == "applied":
        return "add"
    if status == "login_dead":
        return "stop"
    return "skip"


def tracked_vids(rows: list | None = None) -> set[str]:
    """vid rabota из маркеров ``rabota:{vid}`` в notes существующих строк
    трекера — база идемпотентности add_row (rows можно передать явно)."""
    if rows is None:
        if not tracker.APPS.exists():
            return set()
        rows = tracker._load_rows()
    out: set[str] = set()
    for r in rows:
        out.update(_VID_MARKER_RE.findall(r[8] if len(r) > 8 else ""))
    return out


def track_applied(cand: dict, vid: str) -> None:
    """applied → строка трекера (единственный писатель — core/tracker).

    Идемпотентна: маркер rabota:{vid} уже в notes существующих строк →
    дубль не пишется. Компании в Pending-строке нет (parse_pending даёт
    только титул) — company='—', role=титул, как в events-импорте.
    """
    if vid in tracked_vids():
        print(f"  · трекер: rabota:{vid} уже есть — дубль не пишем")
        return
    num = tracker.add_row("—", str(cand.get("title") or "—"), "N/A",
                          "wave_rabota", notes=f"rabota:{vid}")
    tracker.set_status(num, "applied", source="wave_rabota")
    print(f"  ✓ трекер #{num}: rabota:{vid} applied")


def run_one(vid: str, dry: bool, title: str = "") -> tuple[int, dict | None]:
    """Один кандидат: subprocess rabota_respond → (exit-код, JSON-итог).

    JSON-итог — последняя {...}-строка stdout воркера (воркер печатает
    его отдельно; прогресс идёт в stderr); exit 8 (personal) приходит
    БЕЗ JSON. Хвост stderr печатаем человеку. title идёт воркеру флагом
    --title (фикс A-4): он знает только vid, а события applied/already
    без названия vacancy теряют смысл для витрины; list-аргумент
    subprocess экранирует титул сам — shell-инъекция невозможна.
    """
    cmd = [sys.executable, str(RABOTA_RESPOND), vid]
    if title:
        cmd += ["--title", title]
    if dry:
        cmd.append("--dry")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=600, cwd=str(BASE))
    except subprocess.TimeoutExpired:
        print("  ✗ таймаут rabota_respond (>600с) — кандидат пропущен")
        return -1, None
    js = None
    for ln in (r.stdout or "").splitlines():
        s = ln.strip()
        if s.startswith("{"):
            try:
                js = json.loads(s)
            except ValueError:
                pass  # мусорная строка stdout — берём последнюю валидную
    for ln in (r.stderr or "").strip().splitlines()[-3:]:  # хвост — человеку
        print(f"  {ln}")
    if js:
        print(f"  итог: {js.get('outcome')} (exit {r.returncode})")
    return r.returncode, js


def run_wave(todo: list[dict], dry: bool, cfg: dict,
             _spawn=None, _sleep=None) -> tuple[int, dict]:
    """Прогнать кандидатов последовательно; лок профиля держит вызывающий.

    Возвращает (exit-код волны, счётчики {applied, dry_ok, already,
    other}). Стопы: exit 8 воркера (personal, без JSON) и login_dead
    (tracker_action → 'stop'). applied → трекер (идемпотентно) + пауза
    из pacing.rabota_pause, если кандидаты ещё остались; в dry — только
    счётчик dry_ok, без трекера и пауз. _spawn/_sleep — швы для тестов
    (как в wave.py).
    """
    spawn = _spawn or run_one
    sleep = _sleep or time.sleep
    pause = (cfg.get("pacing") or {}).get("rabota_pause") or [120, 240]
    lo, hi = int(pause[0]), int(pause[1])
    st = {"applied": 0, "dry_ok": 0, "already": 0, "other": 0}
    for i, c in enumerate(todo):
        vid = str(c.get("vid", "?"))
        print(f"\n=== [{i + 1}/{len(todo)}] rabota:{vid} "
              f"{c.get('title', '')}".rstrip())
        code, js = spawn(vid, dry, str(c.get("title") or ""))
        outcome = str((js or {}).get("outcome") or "")
        if code == 8:
            print("\n✗ СТОП волны: нет personal-конфига/resume_id (exit 8, "
                  "без JSON).\n  Заполни из examples/: engine-personal.yml, "
                  "profile.yml, secrets.yml\n  (rabota_resume_id — в блоке "
                  "candidate config/profile.yml) — и перезапусти волну.")
            return 8, st
        act = tracker_action(outcome)
        if act == "stop":
            print("\n✗ СТОП волны: сессия rabota мертва (login_dead)."
                  "\n  Залогинься в профиле browser-profile-rabota "
                  "и перезапусти.")
            return 3, st
        if act == "add" and not dry:
            st["applied"] += 1
            track_applied(c, vid)
            if i + 1 < len(todo):
                p = random.randint(lo, hi)
                print(f"… пауза {p}с после отклика {st['applied']}")
                sleep(p)
        elif code == 0:
            st["dry_ok"] += 1  # dry-прогон воркера: сессия жива, отклика не было
        elif outcome == "already" or code == 6:
            st["already"] += 1  # события пишет сам воркер, трекер не трогаем
        elif code == 9:
            # лок профиля занят (ручной воркер/зомби-PID/fail-closed) —
            # СТОП, не «иное»: волна не должна молча дорабатывать вхолостую
            # до exit 0 (Important ревью T11)
            print("\n✗ СТОП волны: лок профиля rabota занят (код 9)."
                  "\n  Держатель указан в выводе воркера выше — "
                  "taskkill /PID <PID> /F и перезапусти волну.")
            return 9, st
        else:
            st["other"] += 1  # not_applied/таймаут/крах
    return 0, st


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="волна откликов rabota.ru: Pending → фильтры → "
                    "rabota_respond → трекер")
    ap.add_argument("n", nargs="?", type=int, default=None,
                    help="сколько вакансий откатать "
                         "(по умолчанию limits.rabota_per_wave)")
    ap.add_argument("--dry", action="store_true",
                    help="проверить сессию, не отправляя отклики "
                         "(пауз и записи в трекер нет)")
    a = ap.parse_args(argv)

    cfg = load_engine_config()
    from core.profile_admin import board_enabled as _be, load_engine as _le
    if not _be("rabota", _le()):
        print("✗ борд rabota выключен в профиле (/#profile → «Где ищем») — волна не стартует")
        return 2
    ev = Events(EVENTS_PATH)

    limit = a.n if a.n is not None else \
        (cfg.get("limits") or {}).get("rabota_per_wave", 5)
    if limit < 1:
        print("✗ N должен быть ≥ 1")
        return 1

    cands = parse_pending(BASE, "rabota.ru")
    num = []
    for c in cands:
        if str(c.get("vid", "")).isdigit():
            num.append(c)
        else:
            # vid rabota в URL числовой; записи без цифр в пути волна не катает
            print(f"· skip {c.get('url', '?')}: нечисловой vid")
    admitted = admit(num, cfg)
    from core.wave import by_score_best_first
    todo = by_score_best_first(
        exclude_done(admitted, ev, platform="rabota"))[:limit]
    print(f"волна rabota {'DRY' if a.dry else 'БОЙ'}: Pending rabota "
          f"{len(cands)}, допуск {len(admitted)}, к откату {len(todo)} "
          f"(лимит {limit})")
    if not todo:
        return 0

    PROFILE_RABOTA.mkdir(parents=True, exist_ok=True)  # чистый клон без profiles/
    lock = ProfileLock(PROFILE_RABOTA, "wave")  # на ВСЮ волну, снятие — finally
    if not lock.acquire():
        return 9
    try:
        code, st = run_wave(todo, a.dry, cfg)
    except KeyboardInterrupt:
        print("\n✗ волна прервана (Ctrl+C)")
        return 130
    finally:
        lock.release()
    from core import oplog
    oplog.log("wave-rabota", **st)
    print(f"\nИТОГ волны rabota: applied={st['applied']} "
          f"dry_ok={st['dry_ok']} already={st['already']} "
          f"прочее={st['other']}")
    return code


if __name__ == "__main__":
    sys.exit(main())
