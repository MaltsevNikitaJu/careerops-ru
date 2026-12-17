# -*- coding: utf-8 -*-
"""wave.py — волна откликов hh: Pending пайпа → гейты → движок, ПОСЛЕДОВАТЕЛЬНО.

    python core/wave.py [N] [--dry] [--status]

Правила волны (интерфейс волны 5, заметки ревью волны 3):
  * один воркер в момент времени: лок ProfileLock(PROFILE_HH, "wave")
    держится ВСЮ волну, снятие — в finally (параллельных воркеров нет);
  * кандидаты = parse_pending(hh) минус Events.is_done('hh', vid)
    (applied/skipped больше не трогаем) минус капча-очередь
    Events.waiting_human('hh') по vid (captcha/need_human/anti_ai уже
    ждут человека — фикс A-1: без этого вычета стоп «капча → СТОП волны»
    превращается в стену, один и тот же vid доходит до движка каждый
    запуск); нечисловой vid → skip с логом
    (int(vid)%3 в hh_worker падает на нечисловом — не крах волны);
  * каждый кандидат — subprocess `python core/gate_runner.py <vid>
    (--live|--dry)`; письма — короткие движковые, волна ничего не добавляет;
  * exit 8 воркера = personal-гейт без JSON → СТОП волны с подсказкой
    «заполни конфиг из examples/» (не считается not_applied);
  * login_dead / капча (код дошедшего до движка) → СТОП волны;
    коды 2/3 БЕЗ движка — это гейты gate_runner (skip/maybe), волна идёт дальше;
  * пауза pacing.hh_* ТОЛЬКО после applied (длинная hh_long_min/max после
    каждого hh_long_after-го); после последнего кандидата паузы нет;
    в --dry пауз нет (реальных откликов не было);
  * --status печатает Events.waiting_human('hh') — единственная поверхность
    капча-очереди после смерти старого оркестратора (без лока и браузера).

Выход: 0 волна дошла до конца · 2 стоп-капча · 3 стоп-login_dead ·
8 стоп-personal · 9 лок занят.
"""
from __future__ import annotations

import argparse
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

from engine.core.bootstrap import (EVENTS_PATH, PROFILE_HH,  # noqa: E402
                                   load_engine_config)
from engine.core.events import Events      # noqa: E402
from engine.core.locks import ProfileLock  # noqa: E402

GATE_RUNNER = BASE / "core" / "gate_runner.py"
# gate_runner печатает этот маркер непосредственно перед запуском движка:
# по нему волна отличает его собственные коды гейтов от кодов движка
try:  # единый источник маркера — gate_runner (переименование атомарно)
    from core.gate_runner import ENGINE_MARKER
except ImportError:  # прямой запуск файла без пакета
    ENGINE_MARKER = "→ движок:"


def parse_pending(root: Path, host_filter: str) -> list[dict]:
    """Pending-строки data/pipeline.md хоста host_filter → [{url, vid?, title}].

    root — корень репо (читается root/data/pipeline.md) либо сам файл пайпа.
    Берутся только строки `- [ ]` из секции `## Pending` (Processed — нет).
    host сравнивается по доменным границам: hh.ru матчит www.hh.ru и
    tyumen.hh.ru, но не rabota.ru. title — 3-е поле через `|` (как в
    gate_runner); строка без title → title=''. vid — цифры из
    /vacancy/(\\d+) (hh); записей без vid (нет цифр в пути) волна не катает.
    Дубли по vid схлопываются (остаётся первое вхождение).
    """
    f = root if root.is_file() else root / "data" / "pipeline.md"
    out: list[dict] = []
    seen: set[str] = set()
    in_pending = False
    for ln in f.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s.startswith("## "):
            in_pending = s[3:].strip().lower() == "pending"
            continue
        if not in_pending or not s.startswith("- [ ]"):
            continue
        m = re.search(r"https?://[^\s|]+", s)
        if not m:
            continue
        url = m.group(0)
        hm = re.match(r"https?://([^/]+)", url)
        host = (hm.group(1) if hm else "").lower()
        if not (host == host_filter or host.endswith("." + host_filter)
                or host.startswith(host_filter + ".")):
            continue
        parts = [p.strip() for p in s.split("|")]
        title = parts[2] if len(parts) >= 3 else ""
        if title == "-":
            title = ""
        rec = {"url": url, "title": title}
        vm = re.search(r"/vacancy/(\d+)", url)
        if vm:
            rec["vid"] = vm.group(1)
        key = rec.get("vid") or url
        if key in seen:
            continue
        seen.add(key)
        out.append(rec)
    return out


def tracker_done_vids() -> set:
    """vid'ы, уже отмеченные в applications.md (канон трекера).

    Журнал Events не видит откликов, сделанных до системы/старыми
    скриптами (борд молча возвращает старый response_id — волна
    считала «новый отклик», находка 01.12). Канон видит всех.
    """
    import re as _re
    f = BASE / "data" / "applications.md"
    out = set()
    if not f.exists():
        return out
    for ln in f.read_text(encoding="utf-8").splitlines():
        if ln.startswith("|"):
            for m in _re.finditer(r"\b(?:hh|rabota):(\d+)\b", ln):
                out.add(m.group(0))
    return out


def score_map() -> dict:
    """vid → скор из триаж-лога (канон; пишет auto_triage, включая
    фолбэк по титулу). Читается один раз на волну."""
    out = {}
    f = BASE / "data" / "triage-log.tsv"
    if not f.exists():
        return out
    for ln in f.read_text(encoding="utf-8").splitlines():
        vm = _VAC_URL_RE.search(ln)
        sm = re.search(r"\| (\d\.\d)/5 \|", ln)
        if vm and sm:
            out[vm.group(1)] = float(sm.group(1))
    return out


_VAC_URL_RE = re.compile(r"/vacancy/([0-9A-Za-zА-Яа-яЁё_-]+)")


_ARCHIVE_RE = re.compile(r"в архиве|архив с", re.I)


def drop_archived(candidates: list[dict]) -> list[dict]:
    """Мёртвые по титулу («В архиве с …») — мимо волны: боевой урок
    05.12 — топ-1 кандидат strong_apply 4.9 оказался архивом, движок
    сжёг на него слот и паузу."""
    return [c for c in candidates
            if not _ARCHIVE_RE.search(str(c.get("title") or ""))]


def by_score_best_first(candidates: list[dict]) -> list[dict]:
    """Сортировка «лучшие первыми» (сравнение со старым движком 05.12:
    его пул шёл топ-скорными, наш хватал первые попавшиеся Pending —
    все без скора, гейт резал; боевой лог: «4 из 4 — скор none → skip»).
    Без скора — в хвост: слот не занимает, пока есть оценённые."""
    sm = score_map()
    return sorted(candidates,
                  key=lambda c: sm.get(str(c.get("vid") or ""), -1.0),
                  reverse=True)


def exclude_done(candidates: list[dict], events: Events,
                 platform: str = "hh",
                 skip_waiting_human: bool = False) -> list[dict]:
    """Кандидаты минус закрытые: Events.is_done(platform, vid) минус
    vid'ы из applications.md (канон трекера — ловит до-системные
    отклики, которые борд молча дедуплит, а волна считала своими).

    applied/skipped по журналу больше не предлагаются воркеру. Записи без
    vid проходят насквозь — их отсекает вызывающий (нечисловой vid).

    skip_waiting_human=True дополнительно вычитает капча-очередь
    Events.waiting_human(platform) по vid (фикс A-1, порт вычета
    captcha/need_human/anti_ai из hh_orchestrator.py:41): ждущие
    человека не занимают слоты волны и не доходят до движка повторно.
    Только hh (вычитает wave.py): на rabota капча не возникает (API),
    wave_rabota вызывает без флага.
    """
    canon = tracker_done_vids()
    done = [c for c in candidates
            if not (c.get("vid") and events.is_done(platform, str(c["vid"])))
            and f"{platform}:{c.get('vid', '')}" not in canon]
    if not skip_waiting_human:
        return done
    # капча-очередь с правом на ретрай: запись старше CAPTCHA_RETRY_DAYS
    # (3) больше не блокирует vid — человек мог решить капчу в браузере
    # движка, а наш журнал этого не видел (боевой урок 05-09.12:
    # 17 позиций висели мёртвым грузом и никогда не ретраились)
    from datetime import datetime, timedelta
    horizon = datetime.now() - timedelta(days=3)
    wait = set()
    for r in events.waiting_human(platform):
        ts = str(r.get("ts") or "")
        try:
            stale = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S") <= horizon
        except ValueError:
            stale = False
        if not stale:
            wait.add(str(r.get("vid")))
    return [c for c in done if str(c.get("vid", "")) not in wait]


def next_pause(count: int, pacing: dict) -> int:
    """Секунды паузы после count-го applied ПОДРЯД (вызывать только после applied).

    Обычная — равномерно из [hh_pause_min, hh_pause_max]; после каждого
    hh_long_after-го (count кратен) — длинная из [hh_long_min, hh_long_max].
    """
    lo, hi = pacing["hh_pause_min"], pacing["hh_pause_max"]
    every = pacing.get("hh_long_after") or 0
    if count > 0 and every > 0 and count % every == 0:
        lo, hi = pacing["hh_long_min"], pacing["hh_long_max"]
    return random.randint(lo, hi)


def run_one(vid: str, dry: bool) -> tuple[int, bool]:
    """Один кандидат: subprocess gate_runner → (exit-код, дошёл-ли-до-движка).

    «Дошёл до движка» определяется по маркеру «→ движок:» в stdout
    gate_runner: коды его собственных гейтов и коды движка пересекаются
    (2 = гейт-skip / captcha, 3 = maybe / login_dead) — без маркера волна
    не может отличить стоп-ситуацию движка от штрафа гейтов.
    """
    cmd = [sys.executable, str(GATE_RUNNER), vid, "--dry" if dry else "--live"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           creationflags=getattr(subprocess,
                                                 'CREATE_NO_WINDOW', 0),
                           encoding="utf-8", errors="replace",
                           timeout=900, cwd=str(BASE))
    except subprocess.TimeoutExpired:
        print("  ✗ таймаут gate_runner (>900с) — кандидат пропущен")
        return -1, False
    for ln in (r.stdout or "").strip().splitlines()[-3:]:  # хвост — человеку
        print(f"  {ln}")
    return r.returncode, ENGINE_MARKER in (r.stdout or "")


def run_wave(todo: list[dict], dry: bool, cfg: dict,
             _spawn=None, _sleep=None) -> tuple[int, dict]:
    """Прогнать кандидатов последовательно; лок профиля держит вызывающий.

    Возвращает (exit-код волны, счётчики). Стопы: personal-гейт (8),
    login_dead (3 у дошедшего до движка), капча (2 у дошедшего). Счёт
    applied растёт только на код 0 в live; паузы — только после applied
    и только если кандидаты ещё остались. _spawn/_sleep — швы для тестов.
    """
    spawn = _spawn or run_one
    sleep = _sleep or time.sleep
    pacing = cfg.get("pacing") or {}
    st = {"applied": 0, "dry_ok": 0, "already": 0, "gates": 0, "other": 0}
    for i, c in enumerate(todo):
        vid, title = str(c.get("vid", "?")), c.get("title", "")
        print(f"\n=== [{i + 1}/{len(todo)}] hh:{vid} {title}".rstrip())
        code, ran = spawn(vid, dry)
        if code == 8:
            print("\n✗ СТОП волны: нет personal-конфига (exit 8, без JSON)."
                  "\n  Заполни из examples/: engine-personal.yml, profile.yml,"
                  " secrets.yml — и перезапусти волну.")
            return 8, st
        if ran and code == 3:
            print("\n✗ СТОП волны: сессия hh мертва (login_dead)."
                  "\n  Залогинься в профиле browser-profile-hh и перезапусти.")
            return 3, st
        if ran and code == 2:
            print("\n✗ СТОП волны: капча. Ручная очередь: "
                  "python core/wave.py --status")
            return 2, st
        if code == 0:
            st["dry_ok" if dry else "applied"] += 1
            if not dry and i + 1 < len(todo):
                p = next_pause(st["applied"], pacing)
                print(f"… пауза {p}с после отклика {st['applied']}")
                sleep(p)
        elif code == 6:
            st["already"] += 1
        elif not ran and code in (2, 3):
            st["gates"] += 1  # гейты gate_runner отклонили (skip/maybe)
        else:
            st["other"] += 1  # not_applied/anti_ai/blocked/invalid/таймаут
    return 0, st


def _chat_lock_alive() -> bool:
    """Жив ли .lock-chat на hh-профиле (чат-адаптер читает). Семантика как
    в locks.py: PermissionError = жив-но-недоступен, OSError = протух."""
    import os
    f = PROFILE_HH / ".lock-chat"
    if not f.exists():
        return False
    try:
        pid = int(f.read_text(encoding="utf-8").strip())
    except ValueError:
        return False
    from core.procutil import pid_alive  # os.kill на Windows лжёт/убивает
    return pid_alive(pid)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="волна откликов hh: Pending → гейты → движок")
    ap.add_argument("n", nargs="?", type=int, default=None,
                    help="сколько вакансий откатать "
                         "(по умолчанию limits.hh_per_wave)")
    ap.add_argument("--dry", action="store_true",
                    help="без сабмита (движок в dry-режиме, пауз нет)")
    ap.add_argument("--status", action="store_true",
                    help="капча-очередь hh (waiting_human) — без лока")
    a = ap.parse_args(argv)

    cfg = load_engine_config()
    ev = Events(EVENTS_PATH)

    if a.status:
        q = ev.waiting_human("hh")
        print(f"капча-очередь hh: {len(q)}")
        for r in q:
            print(f"  {r.get('ts', '')} vid={r.get('vid')} "
                  f"{r.get('status')} {r.get('title', '')}")
        return 0

    limit = a.n if a.n is not None else \
        (cfg.get("limits") or {}).get("hh_per_wave", 5)
    if limit < 1:
        print("✗ N должен быть ≥ 1")
        return 1

    from core.profile_admin import board_enabled, load_engine
    if not board_enabled("hh", load_engine()):
        print("✗ борд hh выключен в профиле (/#profile → «Где ищем») — "
              "волна не стартует")
        return 2
    pipe = BASE / "data" / "pipeline.md"
    if not pipe.exists():  # чистый клон: подсказка, не traceback
        print("нет data/pipeline.md — конвейер ещё не наполнялся "
              "(python core/scan.py) или чистый клон")
        return 2
    cands = parse_pending(BASE, "hh.ru")
    num = []
    for c in cands:
        if str(c.get("vid", "")).isdigit():
            num.append(c)
        else:
            # заметка ревью волны 3: нечисловой vid валит int(vid)%3 в
            # hh_worker — пропускаем с логом, волну не роняем
            print(f"· skip {c.get('url', '?')}: нечисловой vid")
    todo = by_score_best_first(drop_archived(
        exclude_done(num, ev, skip_waiting_human=True)))[:limit]
    print(f"волна hh {'DRY' if a.dry else 'БОЙ'}: Pending hh {len(cands)}, "
          f"к откату {len(todo)} (лимит {limit})")
    if not todo:
        return 0

    PROFILE_HH.mkdir(parents=True, exist_ok=True)  # симметрия с wave_rabota
    lock = ProfileLock(PROFILE_HH, "wave")  # на ВСЮ волну, снятие — finally
    if not lock.acquire():
        return 9
    # симметрия локов (находка Task 12): чат-адаптер держит профиль своим
    # локом — второй chromium на профиле убивает сессию; отказ, не гонка
    if _chat_lock_alive():
        lock.release()
        print("профиль hh занят чат-адаптером — попробуй через минуту")
        return 9
    try:
        code, st = run_wave(todo, a.dry, cfg)
    except KeyboardInterrupt:
        print("\n✗ волна прервана (Ctrl+C)")
        return 130
    finally:
        lock.release()
    from core import oplog
    oplog.log("wave-hh", **st)
    print(f"\nИТОГ волны: applied={st['applied']} dry_ok={st['dry_ok']} "
          f"already={st['already']} гейты={st['gates']} прочее={st['other']}")
    return code


if __name__ == "__main__":
    sys.exit(main())
