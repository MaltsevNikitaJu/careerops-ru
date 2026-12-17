# -*- coding: utf-8 -*-
"""profile_admin.py — страница профиля: чтение конфигов и управляемые правки.

Три зоны профиля (спека 2026-11-28 profile-page), данные — ТОЛЬКО конфиги:
  * креды бордов  → config/secrets.yml (вне git); GET отдаёт маски,
    PUT заменяет ключ целиком (пустое значение = удалить ключ);
  * где ищем      → config/engine.yml: boards.{id} вкл/выкл (скан читает
    реестр), {board}.queries — запросы поиска (hh — бывшие зашитые);
  * кто я         → config/profile.yml: базовые поля кандидата (имя/город/
    флор/удалёнка) правятся пультом (put_candidate), пороги/каденция —
    только чтение; ID резюме — маской первые 6 симв; tg/phone →
    engine-personal.yml answers (merge ветки);

Безопасность (правила волны):
  * полные значения кредов НИКОГДА не покидают модуль в GET-ответах —
    только mask_secret ('…' + последние 4 симв; короче 8 — '****');
  * yaml-запись — merge существующего dict с правкой ОДНОЙ ветки,
    dump с sort_keys=False (порядок ключей как в файле), сверху
    автогенерированная шапка-комментарей (исходные комментарии — в
    git-истории; secrets.yml вне git, но шапка та же идея);
  * каждая PUT пишет строку в журнал data/profile-actions.log
    (append-only, вне git): ts TAB action TAB key/detail;
  * CSRF-гвард живёт в API-слое (dashboard_api._same_site), модуль
    только валидирует и пишет.

root — параметр всех функций (по умолчанию bootstrap.ROOT, ссылка на
модуль — патчится в тестах как в секциях 26/31 validate.py).
"""
from __future__ import annotations

import os
import sys
import threading
from datetime import datetime
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import yaml

from engine.core import bootstrap as bs  # модуль-ссылка: bs.ROOT патчится

# Известные креды (реестр расширяем): ключ secrets.yml → подпись в UI.
# Пока один реально используется (providers/rabota.py); новые борды
# добавляются сюда + при необходимости в secrets.ENV_KEYS.
CRED_LABELS = {
    "rabota_x_token": "rabota.ru — X-Token",
    "tg_bot_token": "Telegram — токен бота",
    "tg_chat_id": "Telegram — id чата",
    "hh_login": "hh.ru — логин (email/телефон)",
    "hh_password": "hh.ru — пароль",
}

# Инструкции к кредам (всплывающие подсказки в профиле): как добыть
# значение. Живут рядом с реестром, отдаются в GET /api/profile —
# личных данных нет, только пути получения.
CRED_HINTS = {
    "rabota_x_token": (
        "Зайди на rabota.ru в обычном браузере, открой DevTools (F12) →"
        " Network, обнови страницу со списком вакансий и найди запрос к"
        " api-web/v5 — заголовок x-token. Скопируй целиком."),
    "tg_bot_token": (
        "В Telegram напиши @BotFather → /newbot → имя и username бота."
        " Получишь токен вида 123456:ABC-DEF… — вставь его сюда."
        " Уведомления конвейера (отклики/капчи/ответы работодателей)"
        " придут от этого бота."),
    "tg_chat_id": (
        "В Telegram напиши @userinfobot → он ответит твоим Id."
        " Вставь число сюда. Сначала нажми Start у своего нового бота,"
        " иначе он не сможет писать первым."),
    "hh_login": (
        "Email или телефон аккаунта hh.ru. Нужен автологину сессий"
        " (core/session_keeper.py): конвейер сам проверяет сессию перед"
        " волнами и входит, если hh её уронил."),
    "hh_password": (
        "Пароль аккаунта hh.ru. Хранится только в config/secrets.yml"
        " (вне git), в интерфейсе показывается маской."),
}

# Подписи бортов для UI (id = ключи реестра PORTALS в core/scan.py)
BOARD_LABELS = {
    "hh": "hh.ru",
    "hirehi": "HireHi",
    "rabota": "rabota.ru",
    "habr": "Хабр Карьера",
    "vakradar": "VakRadar",
}

# Борта, у которых профиль управляет запросами поиска
QUERY_BOARDS = ("hh", "rabota")

ENGINE_HEADER = (
    "# engine.yml — управляется профилем UI (см. examples/).\n"
    "# Ветки дописаны поверх прежней структуры; исходные комментарии —"
    " в git-истории.\n"
)
SECRETS_HEADER = (
    "# secrets.yml — управляется профилем UI (см. examples/); вне git.\n"
    "# Полные значения не отдаются API — только маски (последние 4 симв).\n"
)
# engine-personal.yml вне git И без копии в git-истории (только шаблон
# examples/) — при правке с пульта yaml-дамп снимает комментарии файла;
# шапка отправляет за полной версией к шаблону
PERSONAL_HEADER = (
    "# engine-personal.yml — правится пультом профиля (ветка answers);\n"
    "# вне git. Полный шаблон с подсказками — examples/engine-personal.yml\n"
    "# (комментарии исходника при машинной записи не сохраняются).\n"
)

# Кандидат: редактируемые поля пульта (спека 2026-11-29 pult-design).
# name/city/salary_floor/remote_only — profile.yml (канон: их читают
# evaluate и воронка), tg/phone — engine-personal.yml personal.answers.*
# (анкета hh-воркера берёт их оттуда — engine/hh_worker._answers).
CANDIDATE_LABELS = {
    "name": "Имя",
    "city": "Город",
    "salary_floor": "Минимальная зарплата",
    "remote_only": "Только удалёнка",
    "tg": "Telegram",
    "phone": "Телефон",
}

# Сериализация правок конфигов: PUT редки, но сервер многопоточный —
# read-modify-write + журнал под одним локом, затереть ветку гонкой нельзя
_WRITE_LOCK = threading.Lock()


def _root(root=None) -> Path:
    """Корень репо: явный параметр либо bootstrap.ROOT (патчится в тестах)."""
    return Path(root) if root is not None else bs.ROOT


def _read_yaml(r: Path, rel: str) -> dict:
    """YAML относительно корня; нет файла/пусто/кривой → {} (не падаем)."""
    f = r / rel
    if not f.exists():
        return {}
    try:
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def _write_yaml(r: Path, rel: str, data: dict, header: str) -> None:
    """Атомарная запись (tmp + os.replace): merge-результат + шапка."""
    f = r / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False,
                          default_flow_style=False)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(header + text, encoding="utf-8")
    os.replace(tmp, f)


def _log_action(r: Path, action: str, detail: str) -> None:
    """Журнал действий профиля: append-only TSV ts/action/key-detail."""
    f = r / "data" / "profile-actions.log"
    f.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().isoformat(timespec="seconds")
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"{ts}\t{action}\t{detail}\n")


# ---------- маски (полные значения не покидают модуль в GET) ----------

def mask_secret(value: str) -> str:
    """Кред: '…' + последние 4 символа; короче 8 — глухая маска '****'
    (короткое значение целиком не раскрываем никогда)."""
    v = (value or "").strip()
    if len(v) < 8:
        return "****"
    return "…" + v[-4:]


def mask_resume(value: str) -> str:
    """ID резюме: первые 6 симв + '…'; пусто → ''; короче 7 — '****'
    (симметрия mask_secret: целиком короткое не показываем)."""
    v = (value or "").strip()
    if not v:
        return ""
    if len(v) <= 6:
        return "****"
    return v[:6] + "…"


# ---------- чтение (GET /api/profile) ----------

def load_engine(root=None) -> dict:
    """config/engine.yml как dict (нет файла → {}; для волн/скана)."""
    return _read_yaml(_root(root), "config/engine.yml")


def board_enabled(pid: str, engine: dict | None = None) -> bool:
    """Борд включен? engine.yml boards.{pid} если задан, иначе True."""
    boards = (engine or {}).get("boards") or {}
    return bool(boards.get(pid, True))


def queries_override(pid: str, engine: dict | None = None) -> list | None:
    """Запросы борта из engine.yml: {pid}.queries непустым списком строк,
    иначе None (нет перекрытия — работает дефолт реестра PORTALS)."""
    branch = (engine or {}).get(pid)
    lst = branch.get("queries") if isinstance(branch, dict) else None
    if isinstance(lst, list) and lst and all(isinstance(x, str) for x in lst):
        return list(lst)
    return None


def board_queries(pid: str, entry: dict | None = None,
                  engine: dict | None = None) -> list:
    """Запросы борта в приоритете: entry (реестр скана) → engine.yml
    {pid}.queries → дефолт реестра PORTALS (hh — 4 запроса RSS)."""
    lst = (entry or {}).get("queries")
    if isinstance(lst, list) and lst and all(isinstance(x, str) for x in lst):
        return list(lst)
    lst = queries_override(
        pid, engine if engine is not None else load_engine())
    if lst is not None:
        return lst
    from core.scan import PORTALS  # лениво: scan тянет провайдеров
    return list((PORTALS.get(pid) or {}).get("queries") or [])


def _creds_view(r: Path) -> list:
    secrets = _read_yaml(r, "config/secrets.yml")
    keys = list(CRED_LABELS) + [k for k in secrets if k not in CRED_LABELS]
    out = []
    for k in keys:
        v = secrets.get(k)
        v = str(v) if v not in (None, "") else ""
        out.append({"key": k, "label": CRED_LABELS.get(k, k),
                    "masked": mask_secret(v) if v else "",
                    "set": bool(v),
                    "hint": CRED_HINTS.get(k, "")})
    return out


def _boards_view(engine: dict) -> list:
    from core.scan import PORTALS  # лениво: единый реестр бортов
    boards = engine.get("boards") or {}
    return [{"id": pid,
             "label": BOARD_LABELS.get(pid, pid),
             "enabled": bool(boards.get(pid, True)),
             "source": "engine.yml" if pid in boards else "default"}
            for pid in PORTALS]


def read_profile(root=None) -> dict:
    """Контракт GET /api/profile: who / creds / boards / queries.

    who — profile.yml (резюме масками, cv.md — наличие) + tg/phone
    (engine-personal.yml answers — туда же их пишет пульт; personal
    пуст → фолбэк на candidate профиля); creds — реестр CRED_LABELS +
    фактические ключи secrets.yml, только маски; boards — PORTALS с
    флагом engine.yml; queries — действующие запросы hh/rabota (то же
    разрешение, что у скана).
    """
    r = _root(root)
    engine = load_engine(r)
    prof = _read_yaml(r, "config/profile.yml")
    cand = prof.get("candidate") or {}
    answers = _read_yaml(r, "config/engine-personal.yml").get("answers") \
        or {}
    who = {
        "name": cand.get("full_name") or "",
        "city": cand.get("city") or "",
        "salary_floor": (prof.get("compensation") or {}).get("minimum"),
        "remote_only": bool((prof.get("location") or {}).get("remote_only")),
        "tg": str(answers.get("tg") or cand.get("telegram") or ""),
        "phone": str(answers.get("phone") or cand.get("phone") or ""),
        "thresholds": prof.get("score_thresholds") or {},
        "cadence": prof.get("followup_cadence") or {},
        "resumes": {
            "front_masked": mask_resume(cand.get("hh_resume_front") or ""),
            "full_masked": mask_resume(cand.get("hh_resume_full") or ""),
        },
        "cv_exists": (r / "cv.md").is_file(),
    }
    return {
        "who": who,
        "creds": _creds_view(r),
        "boards": _boards_view(engine),
        "queries": {b: board_queries(b, engine=engine)
                    for b in QUERY_BOARDS},
    }


# ---------- правки (PUT /api/profile/*) ----------

def put_threshold(apply_value, root=None) -> dict:
    """Порог отклика (пульт): profile.yml score_thresholds.apply.

    Гейт-лестница читает порог на каждом такте (короткоживущие процессы
    gate_runner/воркеров), так что смена применяется со следующей волны.
    Гварды: число (не bool), диапазон 3.5–4.5 — ниже 3.5 откликать
    откровенный мусор, выше 4.5 перехлёстывает strong_apply (порядок
    порогов сохраняем: maybe ≤ triage_pass ≤ apply ≤ strong_apply).
    """
    if isinstance(apply_value, bool) or not isinstance(apply_value,
                                                       (int, float))             or apply_value != apply_value:
        raise ValueError("apply — число (не bool/строка)")
    if not 3.5 <= float(apply_value) <= 4.5:
        raise ValueError("порог отклика — от 3.5 до 4.5")
    apply_value = round(float(apply_value), 2)
    r = _root(root)
    with _WRITE_LOCK:
        prof = _read_yaml(r, "config/profile.yml")
        th = dict(prof.get("score_thresholds") or {})
        th["apply"] = apply_value
        if float(th.get("strong_apply", 4.5)) < apply_value:
            th["strong_apply"] = apply_value  # порядок порогов не ломаем
        if float(th.get("triage_pass", 3.5)) > apply_value:
            th["triage_pass"] = 3.5
        prof["score_thresholds"] = th
        _write_yaml(r, "config/profile.yml", prof,
                    "# profile.yml — правится пультом профиля (базовые"
                    " поля кандидата, порог отклика);\n# полный шаблон —"
                    " examples/profile.example.yml.\n")
        _log_action(r, "put_threshold", f"apply={apply_value}")
    return {"ok": True, "apply": apply_value}


def put_cred(key: str, value: str, root=None) -> dict:
    """Заменить кред целиком; пустое value = удалить ключ.

    Возвращает {ok, masked} — маску нового значения (или '' при удалении).
    Неизвестный ключ (вне реестра CRED_LABELS) → ValueError → 400 в API.
    """
    if key not in CRED_LABELS:
        raise ValueError(f"неизвестный ключ креда: {key}")
    if not isinstance(value, str):
        raise ValueError("value — строка (пустая = удалить ключ)")
    r = _root(root)
    value = value.strip()
    with _WRITE_LOCK:
        secrets = _read_yaml(r, "config/secrets.yml")
        if value:
            secrets[key] = value          # merge: прочие ключи не трогаем
            detail, masked = f"{key} set", mask_secret(value)
        else:
            secrets.pop(key, None)        # только затронутый ключ
            detail, masked = f"{key} removed", ""
        _write_yaml(r, "config/secrets.yml", secrets, SECRETS_HEADER)
        _log_action(r, "put_cred", detail)
    return {"ok": True, "masked": masked}


def put_board(pid: str, enabled: bool, root=None) -> dict:
    """Вкл/выкл борта: engine.yml boards.{pid} = enabled (merge ветки)."""
    from core.scan import PORTALS
    if pid not in PORTALS:
        raise ValueError(f"неизвестный борд: {pid}")
    if not isinstance(enabled, bool):
        raise ValueError("enabled — bool")
    r = _root(root)
    with _WRITE_LOCK:
        engine = load_engine(r)
        boards = engine.get("boards")
        if not isinstance(boards, dict):
            boards = {}
        boards[pid] = enabled
        engine["boards"] = boards         # прочие ветки engine.yml целы
        _write_yaml(r, "config/engine.yml", engine, ENGINE_HEADER)
        _log_action(r, "put_board", f"{pid} {'on' if enabled else 'off'}")
    return {"ok": True}


def put_queries(board: str, queries: list, root=None) -> dict:
    """Запросы поиска борта: engine.yml {board}.queries = список строк."""
    if board not in QUERY_BOARDS:
        raise ValueError(f"неизвестный борд запросов: {board}")
    if not isinstance(queries, list) or \
            not all(isinstance(q, str) for q in queries):
        raise ValueError("queries — список строк")
    cleaned = [q.strip() for q in queries if q.strip()]
    if not cleaned:
        raise ValueError("queries: нужен хотя бы один непустой запрос")
    if any(len(q) > 200 for q in cleaned):
        raise ValueError("queries: запрос длиннее 200 символов")
    r = _root(root)
    with _WRITE_LOCK:
        engine = load_engine(r)
        branch = engine.get(board)
        if not isinstance(branch, dict):
            branch = {}
        branch["queries"] = cleaned
        engine[board] = branch            # merge: {board}.pages и др. целы
        _write_yaml(r, "config/engine.yml", engine, ENGINE_HEADER)
        _log_action(r, "put_queries", f"{board} n={len(cleaned)}")
    return {"ok": True}


def put_candidate(field: str, value, root=None) -> dict:
    """Поле кандидата (пульт, спека 2026-11-29): whitelist CANDIDATE_LABELS.

    name/city/salary_floor/remote_only → profile.yml (merge одной ветки:
    candidate.full_name/city, compensation.minimum, location.remote_only);
    tg/phone → engine-personal.yml personal.answers (merge ветки answers,
    прочее — письма/ответы — не трогаем). Гварды: имя/город/тг/телефон —
    строки (имя непустое, ≤200 симв), флор — число ≥ 0 (не bool),
    remote_only — строго bool. Возвращает {ok}.
    """
    if field not in CANDIDATE_LABELS:
        raise ValueError(f"неизвестное поле кандидата: {field}")
    r = _root(root)
    # --- валидация до записи: мусор не должен оставлять полуфайл ---
    if field in ("name", "city", "tg", "phone"):
        if not isinstance(value, str):
            raise ValueError(f"{field} — строка")
        value = value.strip()
        if field == "name" and not value:
            raise ValueError("name: имя — непустая строка")
        if len(value) > 200:
            raise ValueError(f"{field}: длиннее 200 символов")
    elif field == "salary_floor":
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or value != value or value in (float("inf"), float("-inf")):
            raise ValueError("salary_floor — число (не bool/строка)")
        if not 0 <= value <= 10 ** 9:
            raise ValueError("salary_floor — число от 0 до 10^9")
        value = int(value) if float(value).is_integer() else float(value)
    elif field == "remote_only":
        if not isinstance(value, bool):
            raise ValueError("remote_only — bool (true/false)")
    with _WRITE_LOCK:
        if field in ("tg", "phone"):
            personal = _read_yaml(r, "config/engine-personal.yml")
            answers = personal.get("answers")
            if not isinstance(answers, dict):
                answers = {}
            answers[field] = value        # merge: letters/прочее целы
            personal["answers"] = answers
            _write_yaml(r, "config/engine-personal.yml", personal,
                        PERSONAL_HEADER)
        else:  # name/city/salary_floor/remote_only → profile.yml
            prof = _read_yaml(r, "config/profile.yml")
            if field == "name":
                cand = prof.get("candidate")
                if not isinstance(cand, dict):
                    cand = {}
                cand["full_name"] = value
                prof["candidate"] = cand
            elif field == "city":
                cand = prof.get("candidate")
                if not isinstance(cand, dict):
                    cand = {}
                cand["city"] = value
                prof["candidate"] = cand
            elif field == "salary_floor":
                comp = prof.get("compensation")
                if not isinstance(comp, dict):
                    comp = {}
                comp["minimum"] = value
                prof["compensation"] = comp
            else:  # remote_only
                loc = prof.get("location")
                if not isinstance(loc, dict):
                    loc = {}
                loc["remote_only"] = value
                prof["location"] = loc
            _write_yaml(r, "config/profile.yml", prof,
                        "# profile.yml — правится пультом профиля (базовые"
                        " поля кандидата);\n# полный шаблон —"
                        " examples/profile.example.yml.\n")
        _log_action(r, "put_candidate", field)
    return {"ok": True}
