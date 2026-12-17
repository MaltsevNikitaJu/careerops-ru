# -*- coding: utf-8 -*-
"""conveyor_loop.py — демон автоконвейера: циклы скан→JD→триаж→волна.

Отвечает на вопрос «почему автоотклики не идут»: никто не крутит рукоятку.
Этот демон крутит: полный такт конвейера, между тактами — пауза (по
умолчанию 40 мин, волна с боевыми паузами 8–12/25–35 мин сама занимает
полчаса-час). Волна БОЕВАЯ по умолчанию (--dry — прогон без сабмита).

Стоп-правила (волну не гасим, гасим перегрев):
  - капча-очередь hh ≥ --captcha-max (15) → hh-волну скипаем (rabota идёт):
    движок hh всё равно упрётся в капчу, плодить waiting_human нечестно;
  - живой .lock-chat на hh-профиле → hh-волну скипаем (чат-адаптер читает
    переговоры — взаимное исключение из chat_adapter);
  - ошибка шага → цикл прерывается, следующая попытка после паузы.

Состояние — data/conveyor-state.json (сердцебиение на каждом шаге, pid для
проверки живости): монитор читает через GET /api/conveyor-state и показывает
честный статус вместо ручного баннера «режим стройки».

Запуск:
  python core/conveyor_loop.py                 # бой, цикл каждые 40 мин
  python core/conveyor_loop.py --once          # один цикл и выйти
  python core/conveyor_loop.py --dry           # прогон без сабмита
  python core/conveyor_loop.py --stop          # остановить живой демон
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import time
from datetime import datetime
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

STATE = BASE / "data" / "conveyor-state.json"
STOP_FLAG = BASE / "data" / "conveyor-stop.flag"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # без консолей
EVENTS_PATH = BASE / "data" / "events.jsonl"  # путь из bootstrap

# sentinel-обработчик: спим «по-настоящему», но сигнал будит раньше
_stop = {"flag": False}


def _on_stop(signum, frame):
    _stop["flag"] = True


def _stop_requested() -> bool:
    """Сигнал ИЛИ стоп-файл (API-кнопка пишет флаг: сигналы из чужой
    консоли на Windows не доходят, флаг — детерминированный канал)."""
    return _stop["flag"] or STOP_FLAG.exists()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write_state(**kw) -> None:
    st = {"running": False, "updated": _now()}
    if STATE.exists():
        try:
            st.update(json.loads(STATE.read_text(encoding="utf-8")))
        except ValueError:
            pass
    st.update(kw)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8")
    os.replace(tmp, STATE)


def _pid_alive(pid: int | None) -> bool:
    # os.kill(pid, 0) на Windows — не зонд (см. core/procutil.py)
    from core.procutil import pid_alive
    return pid_alive(pid)


def _captcha_queue_len() -> int:
    """Свежая капча-очередь hh: waiting_human моложе 7 дней.

    Протухшие записи (вакансия давно закрыта — 23.11 и старше) не
    считаются: они навсегда вешали блок «17 ≥ 15» на hh-волны, хотя
    решать там уже нечего."""
    try:
        from engine.core.events import Events
        rows = Events(EVENTS_PATH).waiting_human("hh")
    except Exception:
        return 0
    from datetime import datetime, timedelta
    horizon = datetime.now() - timedelta(days=7)
    n = 0
    for r in rows:
        try:
            if datetime.strptime(str(r.get("ts") or ""), "%Y-%m-%d %H:%M:%S")                     > horizon:
                n += 1
        except ValueError:
            n += 1  # кривая дата — считаем свежей (безопаснее)
    return n


def _chat_lock_alive() -> bool:
    f = BASE / "profiles" / "browser-profile-hh" / ".lock-chat"
    if not f.exists():
        return False
    try:
        return _pid_alive(int(f.read_text(encoding="utf-8").strip()))
    except ValueError:
        return False


def _applied_total() -> int:
    """Всего боевых откликов в журнале events.jsonl (event=applied)."""
    n = 0
    try:
        with open(EVENTS_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("event") == "applied":
                    n += 1
    except FileNotFoundError:
        pass
    return n


def _applied_rows_since(started_iso: str) -> list[dict]:
    """Боевые отклики ПОСЛЕ момента старта демона (ts-фильтр):
    [{platform, title}] — для счётчика сеанса и TG-сводки.

    Раньше счётчик считался дельтой базы — импорт истории в
    events.jsonl (22 старых отклика 05.12) накрутил его до 22 при
    нуле реальных: дельта не отличает «случилось» от «дописали
    задним числом». Ts-фильтр — честная семантика."""
    out: list[dict] = []
    try:
        with open(EVENTS_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("event") == "applied" \
                        and str(r.get("ts") or "") >= started_iso:
                    out.append({"platform": r.get("platform") or "?",
                                "title": r.get("title") or ""})
    except FileNotFoundError:
        pass
    return out


def _run_step(cmd: list[str], label: str, cycle: list) -> bool:
    from core import oplog
    print(f"\n{'=' * 52}\n  {label}\n{'=' * 52}", flush=True)
    _write_state(current_step=label)
    t0 = time.time()
    # -X utf8 обязателен: демон под pythonw спавнит шаги без консоли,
    # без флага воркер умирает на импорте (36 циклов 15.12 умерли
    # на «0/8 сессии» мгновенно; с флагом — подтверждено exit 0)
    r = subprocess.run([sys.executable, "-X", "utf8"] + cmd,
                       cwd=str(BASE),
                       creationflags=_NO_WINDOW)
    ok = r.returncode == 0
    oplog.log("step", step=label, ok=ok, code=r.returncode,
              seconds=round(time.time() - t0))
    if not ok:
        oplog.warn("step-failed", step=label, code=r.returncode)
    cycle.append({"step": label, "ok": ok})
    _write_state(last_cycle=cycle)
    return ok


def _negotiations() -> list[dict]:
    """Переговоры из reply-candidates.json (собрал шаг 7/8)."""
    try:
        d = json.loads((BASE / "data" / "reply-candidates.json")
                       .read_text(encoding="utf-8"))
        return d.get("negotiations") or [] if isinstance(d, dict) else []
    except (FileNotFoundError, ValueError):
        return []


def one_cycle(waves: list[tuple[str, int]], jd_limit: int, dry: bool,
               started_iso: str = "") -> dict:
    """Полный такт: скан → JD → триаж → волны. Возвращает сводку шагов."""
    cycle: list[dict] = []
    _write_state(last_cycle_at=_now(), last_cycle=[])
    steps = [
        # сессии — нулевым шагом: hh роняет сессию (TTL/скачки между
        # профилями), волны тогда молча гоняют not_applied (сожжённый
        # день 05.12); keeper входит сам по кредам из профиля
        # сессию hh проверяем ТОЛЬКО когда демон сам ведёт hh: два
        # живых браузера на одних куках (наш keeper + чужой движок на
        # трансплантате) hh воспринимает как угон и роняет сессию —
        # боевой урок 09.12 (сессия умирала за минуты)
        *([(["core/session_keeper.py"], "0/8 сессии")]
          if any(b == "hh" for b, _ in waves) else []),
        (["core/scan.py"], "1/8 скан бордов"),
        (["core/fetch_jds.py", str(jd_limit)], "2/8 загрузка JD"),
        (["core/auto_triage.py", "--rebuild-index"], "3/8 авто-триаж"),
        # liveness: мёртвые вакансии НЕ занимают слоты волн (боевой
        # урок 05.12: топ-4 strong_apply оказались архивом, движок
        # сжигал слоты и паузы на пустых страницах отклика)
        # лимит 80: без кэпа шаг шёл ВЕСЬ пайп (300+, до часа) —
        # freshest-80 это ровно зона отбора волн (боевой тайминг 09.12)
        (["core/check_liveness.py", "--limit", "80"], "4/8 актуальность"),
    ]
    for cmd, label in steps:
        if _stop_requested():
            return {"cycle": cycle, "broken": None, "stopped": True}
        if not _run_step(cmd, label, cycle):
            return {"cycle": cycle, "broken": label}

    for board, n in waves:
        cap = _captcha_queue_len()
        if board == "hh":
            # сессия мертва и keeper не поднял → hh-волну скипаем честно
            # (воркер бы тоже сказал login_dead — но слот и паузу жаль)
            try:
                ss = json.loads((BASE / "data" / "session-state.json")
                                .read_text(encoding="utf-8"))
                if ss.get("hh", {}).get("ok") is False:
                    note = ("сессия hh мертва — волна скип "
                            "(профиль → креды hh_login/hh_password)")
                    print(f"\n!! {note}")
                    cycle.append({"step": f"волна hh ×{n}", "ok": True,
                                  "skipped": note})
                    _write_state(last_cycle=cycle)
                    continue
            except (FileNotFoundError, ValueError):
                pass
        if board == "hh" and cap >= 15:
            note = f"капча-очередь hh = {cap} ≥ 15 — hh-волну скипаем"
            print(f"\n!! {note}")
            cycle.append({"step": f"волна hh ×{n}", "ok": True,
                          "skipped": note})
            _write_state(last_cycle=cycle)
            continue
        if board == "hh" and _chat_lock_alive():
            note = "профиль hh занят чат-адаптером — hh-волну скипаем"
            cycle.append({"step": f"волна hh ×{n}", "ok": True,
                          "skipped": note})
            _write_state(last_cycle=cycle)
            continue
        if _stop_requested():
            return {"cycle": cycle, "broken": None, "stopped": True}
        cmd = (["core/wave_rabota.py"] if board == "rabota"
               else ["core/wave.py"])
        cmd += [str(n)] + (["--dry"] if dry else [])
        if not _run_step(cmd, f"{'5' if board == 'hh' else '6'}/8 "
                              f"волна {board} ×{n}"
                          f"{' (dry)' if dry else ' (бой)'}", cycle):
            return {"cycle": cycle, "broken": f"волна {board}"}

    # 7/8: сбор переговоров/чатов hh (read-only; локи внутри адаптера,
    # занятость волной невозможна — мы и есть волна; exit 9 = профиль
    # занят → шаг считается пропущенным, не ошибкой). Пропускаем, когда
    # демон не ведёт hh (профиль hh занят другим движком — сессию
    # перекрывать нельзя, 09.12: старый движок на hh, наш — rabota)
    if not any(b == "hh" for b, _ in waves):
        cycle.append({"step": "7/8 сбор чатов hh", "ok": True,
                      "skipped": "демон без hh-волн — профиль hh не трогаем"})
        _write_state(last_cycle=cycle)
        return {"cycle": cycle, "broken": None}
    if _stop_requested():
        return {"cycle": cycle, "broken": None, "stopped": True}
    _write_state(current_step="7/8 сбор чатов")
    print("\n" + "=" * 52 + "\n  7/8 сбор чатов hh\n" + "=" * 52,
          flush=True)
    r = subprocess.run([sys.executable, "core/chat_adapter.py"],
                       cwd=str(BASE), creationflags=_NO_WINDOW)
    cycle.append({"step": "7/8 сбор чатов hh", "ok": r.returncode == 0,
                  "skipped": "профиль занят — скип" if r.returncode == 9
                  else None})
    _write_state(last_cycle=cycle)

    # уведомления (rm-tg-notify): отклики такта + живые капчи + новые
    # ответы работодателей; без токена в secrets.yml — тихий пропуск
    try:
        from core import tg_notify
        from core.dashboard_api import captcha_queue
        applies = _applied_rows_since(started_iso)
        fresh_cap = len(captcha_queue()[0])
        negs = _negotiations()
        tg_notify.notify_all(applies=applies, captcha_fresh=fresh_cap,
                             negotiations=negs)
    except Exception as e:  # телеграм не роняет конвейер
        print(f"tg-уведомления пропущены: {str(e)[:80]}")
    return {"cycle": cycle, "broken": None}


def stop_daemon() -> int:
    if not STATE.exists():
        print("демона не было (state-файла нет)")
        return 1
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except ValueError:
        print("state-файл повреждён")
        return 1
    pid = st.get("pid")
    if not st.get("running") or not _pid_alive(pid):
        STOP_FLAG.unlink(missing_ok=True)
        _write_state(running=False, note="демон уже не работал")
        print("демон уже не работал")
        return 0
    # мягкий стоп: флаг — демон дочитывает текущий шаг и выходит сам;
    # ждём до 180 с (волна с паузами длинная), потом жестоко
    STOP_FLAG.write_text(str(pid), encoding="utf-8")
    print(f"стоп-флаг записан, жду pid={pid} (до 180 с)…")
    for _ in range(360):
        if not _pid_alive(pid):
            break
        time.sleep(0.5)
    STOP_FLAG.unlink(missing_ok=True)
    _write_state(running=False, stopped_at=_now(),
                 note="остановлен --stop (текущий шаг дочитан)")
    print(f"демон pid={pid} остановлен")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="демон автоконвейера: циклы скан→JD→триаж→волна(бой)")
    ap.add_argument("--interval-min", type=float, default=30,
                    help="пауза между циклами, мин (по умолчанию 30)")
    ap.add_argument("--waves", default="hh:4,rabota:4",
                    help="волны на цикл, формат hh:3,rabota:2")
    ap.add_argument("--jd-limit", type=int, default=100)
    ap.add_argument("--dry", action="store_true",
                    help="волны без сабмита (прогон)")
    ap.add_argument("--once", action="store_true",
                    help="один цикл и выйти")
    ap.add_argument("--stop", action="store_true",
                    help="остановить живой демон")
    a = ap.parse_args(argv)

    if a.stop:
        return stop_daemon()

    waves = []
    for part in a.waves.split(","):
        board, _, n = part.strip().partition(":")
        if board:
            waves.append((board.strip(), int(n or 2)))

    signal.signal(signal.SIGINT, _on_stop)
    signal.signal(signal.SIGTERM, _on_stop)
    try:
        signal.signal(signal.SIGBREAK, _on_stop)  # windows Ctrl+Break
    except (AttributeError, ValueError):
        pass

    started_iso = _now()
    _write_state(running=True, pid=os.getpid(), mode="dry" if a.dry else "live",
                 started=started_iso, cycles=0, applies=0)
    print(f"демон автоконвейера: pid={os.getpid()}, режим="
          f"{'dry' if a.dry else 'БОЕВОЙ'}, волны={a.waves}, "
          f"пауза {a.interval_min} мин", flush=True)

    cycles = 0
    while not _stop_requested():
        res = one_cycle(waves, a.jd_limit, a.dry, started_iso)
        cycles += 1
        applied = len(_applied_rows_since(started_iso))
        _write_state(cycles=cycles, applies=applied,
                     last_error=res["broken"],
                     current_step=None)
        print(f"\n== цикл {cycles} завершён, откликов с старта: {applied}",
              flush=True)
        from core import oplog
        oplog.log("cycle", n=cycles, applies_total=applied,
                  broken=res.get("broken"))
        if a.once or _stop_requested():
            break
        pause = a.interval_min * 60
        slept = 0.0
        while slept < pause and not _stop_requested():
            time.sleep(min(5, pause - slept))
            slept += 5
        if _stop_requested():
            break
        # пока спали — кто-то мог решить капчи: пересчитаем перед циклом
        _write_state(next_cycle_at=_now())

    STOP_FLAG.unlink(missing_ok=True)
    _write_state(running=False, stopped_at=_now(),
                 note="остановлен оператором" if _stop_requested()
                 else "выход")
    print("демон остановлен")
    return 0


if __name__ == "__main__":
    sys.exit(main())
