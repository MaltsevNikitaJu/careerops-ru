# -*- coding: utf-8 -*-
"""import_history.py — перенос истории откликов в канонический трекер.

Два источника:
  * старый CSV-трекер (hh-история до миграции; колонки
    vacancy_id,date,company,position,salary,score,link,status,notes) —
    map_row() маппит строку в tracker-строку: статус через константу
    IMPORT_STATUS_MAP (канон-алиасы states.yml как есть + разрешение
    немапящихся), оригинальный статус сохраняется в notes
    ``import_status=<оригинал>``, score не-формата ``X/5`` → 'N/A',
    дата «04.11 15:25» → канонический ISO (год 2026 — месяц истории);
  * events-режим (--from-events): строки ``platform=rabota,
    status=applied`` из канонического events.jsonl → tracker-строки
    source='import-events' (без них аналитика теряет целую платформу).

Идемпотентность: vid, уже упомянутый в notes существующих строк как
``hh:{vid}`` / ``rabota:{vid}``, пропускается — повторный прогон 0 новых.

Пишет ТОЛЬКО через core.tracker.add_row + set_status(source='import'):
трекер — единственный писатель applications.md/status-log.tsv.
Исторический импорт follow-up-пины НЕ сеет (пин «напомнить через 7 дней»
на отклике трёхнедельной давности — шум), поэтому seed_followup на время
импорта подменяется на no-op с восстановлением.

Запуск:
  python core/import_history.py [--dry-run] [--csv PATH] [--from-events PATH]

CSV по умолчанию — старый трекер ассистента вне репо (или переменная
окружения CAREEROPS_IMPORT_CSV); на чистом клоне его нет → подсказка,
не traceback.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import yaml

from engine.core.bootstrap import EVENTS_PATH, ROOT

# Год истории в старом CSV («04.11 15:25» года не несёт) — месяц миграции.
IMPORT_YEAR = 2026

# Разрешение статусов, которые не являются ни каноном, ни алиасом states.yml
# (точный список из плана миграции; оригинал всегда сохраняется в notes).
_EXTRA_STATUS_MAP = {
    "no_answer": "applied",
    "просмотрен": "applied",
    "в работе": "applied",
    "скрининг_пройден": "assessment",
    "закрыто": "rejected",
    "закрыта": "rejected",
    "отозван!": "discarded",
    "пуш": "applied",
    "живой!": "responded",
    "приглашение!": "interview",
    "отклик?": "applied",
    "урок": "applied",
    "блокер": "applied",
    "инфра": "applied",
    "pending": "applied",
    "": "applied",          # пустой статус
    "отклик": "applied",    # ru-имя канона applied (массовый случай CSV)
}

_SCORE_RE = re.compile(r"^\d(?:[.,]\d)?\s*/\s*5$")   # «4/5», «4.2/5»
_CSV_DATE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})")  # «04.11 15:25»
_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Маркер vid в notes: «hh:…» / «rabota:…» с числовым vid; в старом CSV бывают
# и слаги не из цифр («oko-пуш», «habr_…») — берём буквенно-цифровой
# токен, иначе повторный прогон их дублирует.
_VID_MARKER_RE = re.compile(r"\b(hh|rabota):([0-9A-Za-zА-Яа-яЁё_-]+)")
_VID_FROM_LINK_RE = re.compile(r"/vacancy/(\d+)")


def _states_yml() -> dict:
    y = yaml.safe_load(
        (BASE / "templates" / "states.yml").read_text(encoding="utf-8"))
    return y if isinstance(y, dict) else {}


# Канон-статусы (проходят как есть) и канон-алиасы states.yml (входят
# в IMPORT_STATUS_MAP «как есть» — контракт плана миграции).
_STATUSES = set(_states_yml().get("states") or {})
IMPORT_STATUS_MAP: dict = {**(_states_yml().get("aliases") or {}),
                           **_EXTRA_STATUS_MAP}


def _canon_status(orig: str) -> str:
    """Канон → как есть; алиас/немапящийся → IMPORT_STATUS_MAP; прочее → applied."""
    s = (orig or "").strip()
    if s in _STATUSES:
        return s
    return IMPORT_STATUS_MAP.get(s, "applied")


def _canon_score(raw) -> str:
    """Score только формата X/5; всё прочее (23, 17, пусто) → 'N/A'."""
    s = str(raw or "").strip()
    return s if _SCORE_RE.match(s) else "N/A"


def _canon_date(raw: str) -> str:
    """«04.11 15:25» → «2026-11-04» (формат дат трекера — ISO-дата);
    ISO-дата проходит как есть (формат строк «date,vid,...» старого CSV)."""
    s = (raw or "").strip()
    if _ISO_RE.match(s):
        return s
    m = _CSV_DATE_RE.match(s)
    if not m:
        return ""
    d, mo = int(m.group(1)), int(m.group(2))
    if not (1 <= d <= 31 and 1 <= mo <= 12):
        return ""
    return f"{IMPORT_YEAR:04d}-{mo:02d}-{d:02d}"


def map_row(csv_row: dict) -> dict:
    """Строка старого CSV → tracker-строка (pure, без записи)."""
    vid = str(csv_row.get("vacancy_id") or "").strip()
    link = (csv_row.get("link") or "").strip()
    if not vid:
        m = _VID_FROM_LINK_RE.search(link)
        vid = m.group(1) if m else ""
    orig = (csv_row.get("status") or "").strip()
    dt = _canon_date(csv_row.get("date") or "")
    notes = [f"import_status={orig}"]
    if dt:
        notes.append(f"import_date={dt}")
    if vid:
        notes.append(f"hh:{vid}")
    extra = " ".join(str(csv_row.get("notes") or "").split())
    if extra:
        # оригинальный контекст не теряем; в одну строку — markdown-таблица
        notes.append(f"note={extra[:80]}")
    return {
        "platform": "hh",
        "vid": vid,
        "company": (csv_row.get("company") or "").strip() or "—",
        "role": (csv_row.get("position") or "").strip() or "—",
        "score": _canon_score(csv_row.get("score")),
        "status": _canon_status(orig),
        "date": dt,
        "url": link,
        "notes": "; ".join(notes),
    }


def _normalize(row: dict) -> dict:
    """Часть строк старого CSV писалась колонками «date,vid,platform,role,
    status» (без шапки): под шапкой это выглядит как vacancy_id=ISO-дата,
    date=vid, company='hh'. Приводим к каноническим колонкам, иначе
    vid/дата меняются местами и маркер идемпотентности врёт."""
    vid = str(row.get("vacancy_id") or "").strip()
    dt = str(row.get("date") or "").strip()
    if _ISO_RE.match(vid) and dt.isdigit():
        return {
            "vacancy_id": dt,
            "date": vid,
            "company": "",   # в этом формате компании не было
            "position": str(row.get("position") or ""),
            "salary": "",
            "score": "",
            "link": "",
            "status": str(row.get("salary") or ""),  # статус съехал в salary
            "notes": str(row.get("notes") or ""),
        }
    return row


def load_csv(path: Path) -> list:
    """Старый CSV (utf-8-sig, BOM в первой строке) → список tracker-строк."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [map_row(_normalize(r)) for r in csv.DictReader(f)]


def _map_event(ev: dict) -> dict:
    """events.jsonl (rabota, applied) → tracker-строка source='import-events'."""
    vid = str(ev.get("vid") or "")
    ts = str(ev.get("ts") or "")
    dt = ts[:10] if re.match(r"^\d{4}-\d{2}-\d{2}\b", ts) else ""
    notes = ["import_status=applied"]
    if dt:
        notes.append(f"import_date={dt}")
    if vid:
        notes.append(f"rabota:{vid}")
    return {
        "platform": "rabota",
        "vid": vid,
        "company": "—",  # компании в журнале нет — только title вакансии
        "role": str(ev.get("title") or "").strip() or "—",
        "score": "N/A",
        "status": "applied",
        "date": dt,
        "url": "",
        "notes": "; ".join(notes),
    }


def _known_markers() -> set:
    """Маркеры ``hh:vid``/``rabota:vid`` из notes существующих строк трекера."""
    from core import tracker
    if not tracker.APPS.exists():
        return set()
    out = set()
    for r in tracker._load_rows():
        for plat, vid in _VID_MARKER_RE.findall(r[8] if len(r) > 8 else ""):
            out.add(f"{plat}:{vid}")
    return out


def add_rows(mapped: list, source: str = "import", dry: bool = False) -> int:
    """Дописать замапленные строки в трекер (через tracker.add_row/set_status).

    Идемпотентен: маркер ``{platform}:{vid}`` из notes уже существующих
    строк (и добавленных в этом же прогоне) → строка пропускается.
    dry=True — только печать плана, без записи. Возвращает число добавлений.
    """
    from core import tracker
    seen = _known_markers()
    # исторический импорт не сеет follow-up-пины (шум на старых откликах)
    saved_seed = tracker.seed_followup
    tracker.seed_followup = lambda *a, **k: None
    added = 0
    try:
        for m in mapped:
            marker = (f"{m.get('platform')}:{m.get('vid')}"
                      if m.get("vid") else None)
            if marker and marker in seen:
                continue
            print(f"{'DRY ' if dry else ''}{marker or '—':>14} "
                  f"{m['company'][:28]:28} | {m['role'][:36]:36} -> "
                  f"{m['status']} ({m['score']})")
            if marker:
                seen.add(marker)
            added += 1
            if dry:
                continue
            num = tracker.add_row(m["company"], m["role"], m["score"], source,
                                  notes=m["notes"], url=m.get("url", ""))
            tracker.set_status(num, m["status"], source="import")
    finally:
        tracker.seed_followup = saved_seed
    return added


def import_events(path: Path, dry: bool = False) -> int:
    """events-режим: rabota/applied из events.jsonl → строки import-events."""
    mapped = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            ev = json.loads(ln)
        except ValueError:
            continue  # мусорная строка журнала — не наша забота
        if not isinstance(ev, dict):
            continue
        if ev.get("platform") != "rabota" or ev.get("status") != "applied":
            continue
        mapped.append(_map_event(ev))
    return add_rows(mapped, source="import-events", dry=dry)


def _default_csv() -> Path:
    """Старый CSV-трекер: перемена CAREEROPS_IMPORT_CSV или соседняя
    папка старого ассистента (вне репо; на чистом клоне её нет — CLI
    подскажет передать --csv)."""
    env = os.environ.get("CAREEROPS_IMPORT_CSV")
    if env:
        return Path(env)
    return (ROOT.parent / "pythonTrain" / "job-hunt" / "assistant"
            / "data" / "tracker.csv")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Импорт истории откликов в канонический трекер")
    ap.add_argument("--dry-run", action="store_true",
                    help="только печать плана, без записи в трекер")
    ap.add_argument("--csv", type=Path, default=None,
                    help="старый CSV-трекер (по умолчанию — старая папка "
                         "ассистента или перемена CAREEROPS_IMPORT_CSV)")
    ap.add_argument("--from-events", type=Path, nargs="?", const=EVENTS_PATH,
                    default=None,
                    help="events-режим: брать rabota/applied из этого "
                         "events.jsonl (без значения — канонический "
                         "data/events.jsonl)")
    a = ap.parse_args(argv)

    if a.from_events:
        if not a.from_events.exists():
            print(f"events-файл не найден: {a.from_events}")
            return 2
        n = import_events(a.from_events, dry=a.dry_run)
        print(f"events: {'к добавлению' if a.dry_run else 'добавлено'} {n} "
              f"(source=import-events)")
        return 0

    csv_path = a.csv or _default_csv()
    if not csv_path.exists():
        print(f"CSV не найден: {csv_path}\n"
              f"передай --csv PATH или выставь CAREEROPS_IMPORT_CSV")
        return 2
    mapped = load_csv(csv_path)
    n = add_rows(mapped, source="import", dry=a.dry_run)
    print(f"csv: прочитано {len(mapped)}, "
          f"{'к добавлению' if a.dry_run else 'добавлено'} {n}, "
          f"пропущено {len(mapped) - n} (уже в трекере)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
