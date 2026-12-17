# -*- coding: utf-8 -*-
"""hh_worker.py — воркер отклика hh: 1 ВАКАНСИЯ = 1 ПРОЦЕСС (правило №7).

    python engine/hh_worker.py <vid> [--full] [--dry]

Выход: JSON на stdout + exit-код (правило №15):
    0 applied | 1 not_applied | 2 captcha | 3 login_dead
    4 anti_ai | 5 blocked | 6 already | 7 invalid
    8 нет personal-конфига (заполни из examples/, браузер не стартует)

Порт rebuild/hh_worker.py (боевая обкатка): автомат состояний — БЕЗ
изменений (25 итераций, стемы, alreadyLink, скрины неизвестных состояний).
Отличия порта: пути/конфиг — engine.core.bootstrap; ANSWERS и resume-id —
из личного конфига (в коде личного НЕТ); PREF_RE — сырая альтернация.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # консоль Windows (cp1251)
sys.stderr.reconfigure(encoding="utf-8")  # порт: в логе кириллица и «→»

# запуск скриптом (python engine/hh_worker.py): движок — пакет engine,
# корень репо должен быть в sys.path (при import engine.hh_worker уже есть)
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from playwright.sync_api import sync_playwright

from engine.core.bootstrap import (EVENTS_PATH, PROFILE_HH, ROOT,
                                   SCREENSHOTS, load_engine_config,
                                   personal_missing)
from engine.core.detectors import (JS_BOXES, JS_LETTER, JS_OPEN,
                                   JS_OVERLAYS, JS_PICK_RESUME,
                                   JS_PICK_RESUME_OPTION, JS_SUBMIT,
                                   JS_TASKS, JS_VACANCY_QUESTIONS,
                                   in_negotiations, state)
from engine.core.events import Events
from engine.core.letters import build as build_letter

# канон отправленных писем (личные тексты — data/ вне git)
LETTERS_DIR = ROOT / "data" / "letters"

EV = Events(EVENTS_PATH)

# структурные ключи анкеты (JS_TASKS читает C.<ключ>); сами значения —
# ТОЛЬКО из personal-конфига, личных литералов в коде нет
ANSWER_KEYS = ("tg", "city", "salary", "format", "phone",
               "experience", "why", "age")


def log(msg):
    print(msg, file=sys.stderr, flush=True)  # человекочитаемое — в stderr


def emit(status, **kw):
    print(json.dumps({"status": status, **kw}, ensure_ascii=False),
          flush=True)  # машинный результат — stdout


def require_personal() -> list:
    """Гейт личного конфига: [] = можно работать, непустой = не стартуем.

    Чистый клон без config/engine-personal.yml и profile.yml не запускает
    браузер: печатает подсказку, main() выходит кодом 8 (не traceback).
    """
    miss = personal_missing()
    if miss:
        log("нет личного конфига: " + ", ".join(miss))
        log("заполни config из examples/engine-personal.yml и profile.yml")
    return miss


def _pref_re(cfg: dict) -> str:
    """СЫРАЯ альтернация radio_pref_re (как hh_worker.py:33 оригинала).

    Экранированный _PREF из detectors передавать НЕЛЬЗЯ — удвоится \\b
    (интерфейсная заметка волны 2).
    """
    return "|".join(cfg["radio_pref_re"])


def _answers(cfg: dict) -> dict:
    """ANSWERS — полностью из конфига: dict(personal.answers).

    Недозаполненные структурные ключи → "" (в JS_TASKS не должен прийти
    undefined — иначе в текстarea уедет строка «undefined»).
    """
    answers = dict((cfg.get("personal") or {}).get("answers") or {})
    for k in ANSWER_KEYS:
        answers.setdefault(k, "")
    return answers


def _resume_id(cfg: dict, fullstack: bool) -> str:
    """hex-id резюме hh из profile.yml (через load_engine_config)."""
    return cfg["hh_resume_full" if fullstack else "hh_resume_front"]


def detect_scam(title, body_text, cfg):
    for pat in cfg["scam_title_re"]:
        if re.search(pat, title, re.I):
            return f"scam_title:{pat[:30]}"
    for pat in cfg["skip_context_re"]:
        if re.search(pat, body_text[:3000], re.I):
            return f"context:{pat[:30]}"
    return None


def run(vid: str, fullstack: bool, dry: bool):
    vid = str(vid)
    cfg = load_engine_config()
    pref_re = _pref_re(cfg)
    answers = _answers(cfg)
    resume_id = _resume_id(cfg, fullstack)

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE_HH), headless=True,
            viewport={"width": 1280, "height": 900}, locale="ru-RU")
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()

        # --- сессия (позитивная проба: applicant-меню = жива;
        # ложные «Войти» стопили волны весь вечер 13.12) ---
        pg.goto("https://tyumen.hh.ru/", wait_until="domcontentloaded",
                timeout=30000)
        pg.wait_for_timeout(3000)
        probe = pg.evaluate("""() => {
  // позитивная проба: applicant-меню ЕСТЬ = жива (ложняки «Войти»-в-href
  // стопили hh-волны весь вечер 13.12 при живой сессии)
  const app = document.querySelector(
    'a[href*="/applicant/negotiations"], ' +
    'a[href*="/applicant/resumes"], [data-qa="mainmenu_applicant"]');
  if (app && app.offsetParent !== null) return 'alive';
  const enter = [...document.querySelectorAll('button, a')].some(
    e => (e.textContent || '').trim() === 'Войти' && e.offsetParent !== null);
  return enter ? 'dead' : 'unknown';
}""")
        if probe == "dead" or probe == "unknown":
            pg.wait_for_timeout(4000)  # мог не догрузиться
            probe = pg.evaluate("""() => {
  // позитивная проба: applicant-меню ЕСТЬ = жива (ложняки «Войти»-в-href
  // стопили hh-волны весь вечер 13.12 при живой сессии)
  const app = document.querySelector(
    'a[href*="/applicant/negotiations"], ' +
    'a[href*="/applicant/resumes"], [data-qa="mainmenu_applicant"]');
  if (app && app.offsetParent !== null) return 'alive';
  const enter = [...document.querySelectorAll('button, a')].some(
    e => (e.textContent || '').trim() === 'Войти' && e.offsetParent !== null);
  return enter ? 'dead' : 'unknown';
}""")
        if probe == "dead":
            ctx.close()
            emit("login_dead")
            return 3

        # --- открытие вакансии ---
        pg.goto(f"https://tyumen.hh.ru/vacancy/{vid}",
                wait_until="domcontentloaded", timeout=30000)
        pg.wait_for_timeout(2500)
        # ГВАРД НАЗВАНИЯ (урок Газизова: «по вакансии «вакансию»» — позор):
        # извлекаем из h1 (надёжнее <title>), проверяем осмысленность
        title = pg.evaluate("""() => {
            const h1 = document.querySelector('h1[data-qa="vacancy-title"], h1');
            return h1 ? (h1.textContent || '').trim().slice(0, 80) : '';
        }""")
        if not title or len(title) < 4 or title.lower() in (
                "вакансию", "вакансия", "headhunter"):
            # fallback: <title> в кавычках
            t2 = pg.title()
            if "«" in t2 and "»" in t2:
                title = t2.split("«")[1].split("»")[0]
        if not title or len(title) < 4:
            # НЕТ НАЗВАНИЯ → НЕ отправляем письмо-калеку (лучше без письма)
            title = ""
            log(f"!! название не извлеклось — письмо отключено для {vid}")
        body_txt = pg.evaluate("document.body.innerText")

        # вопросы работодателя на странице вакансии (разведка §2:
        # виджет vacancy-response-question_*). ТОЛЬКО сбор в events —
        # для витрины/подготовки; автомат отклика ниже это НЕ читает
        try:
            questions = pg.evaluate(JS_VACANCY_QUESTIONS) or []
        except Exception as e:
            log(f"вопросы вакансии не собраны: {str(e)[:80]}")
            questions = []

        if pg.evaluate("/вы откликнулись/i.test(document.body.innerText)"):
            EV.append("hh", vid, "applied", status="applied",
                      how="already", title=title[:50], questions=questions)
            ctx.close()
            emit("already", title=title)
            return 6

        scam = detect_scam(title, body_txt, cfg)
        if scam:
            EV.append("hh", vid, "skipped", status="skipped",
                      reason=scam, title=title[:50], questions=questions)
            ctx.close()
            emit("skipped", reason=scam)
            return 7

        if dry:
            ctx.close()
            emit("dry_ok", title=title, scam=None)
            return 0

        # --- развилка: попап или полноэкран (каталог разведки) ---
        r = pg.evaluate(JS_OPEN)
        log(f"open: {r}")
        if r == "already":
            EV.append("hh", vid, "applied", status="applied",
                      how="already-on-page", title=title[:50])
            ctx.close()
            emit("already", title=title)
            return 6
        if r == "no-button":
            EV.append("hh", vid, "skipped", status="skipped",
                      reason="no_apply_button")
            ctx.close()
            emit("skipped", reason="no-button")
            return 7
        target_url = None
        for _ in range(8):
            pg.wait_for_timeout(1000)
            if pg.locator('[role="dialog"]').count():
                log("ветка: ПОПАП")
                break
            if "/applicant/vacancy_response" in pg.url:
                log("ветка: ПОЛНОЭКРАН")
                break
        else:
            # оверлей-ловушка → прямой URL (состояние 4 каталога)
            log("ловушка оверлея → прямой URL")
            target_url = (f"https://tyumen.hh.ru/applicant/"
                          f"vacancy_response?vacancyId={vid}")
            pg.goto(target_url, wait_until="domcontentloaded",
                    timeout=30000)
            pg.wait_for_timeout(3000)

        # письмо только если название ДОСТОВЕРНО извлечено (гвард);
        # тексты письма — из personal-конфига (letters.build)
        letter = build_letter(title, seed=int(vid) % 3) if title else ""

        # --- АВТОМАТ (максимум 25 итераций) ---
        outcome = "blocked"
        warn_hidden = False
        no_dialog_page = False  # формы не было вовсе — страница мертва
        stall = {}  # защита от цикла: действие без эффекта 2 раза → пропуск
        for step in range(25):
            st = state(pg)
            s = st.get("state")

            if s in ("ALREADY", "NO_DIALOG"):
                if s == "ALREADY":
                    outcome = "already"
                else:
                    outcome = "submitted"
                    no_dialog_page = True  # форму не нашли: applying некуда
                break
            if s == "CAPTCHA":
                outcome = "captcha"
                break
            if s == "ANTI_AI":
                outcome = "anti_ai"
                break
            if s == "ERROR":
                log(f"зонд упал: {st.get('error')}")
                outcome = "blocked"
                break

            if st.get("hiddenWarning"):
                warn_hidden = True  # фиксируем, не блокируем (пока)

            # оверлеи → закрыть
            if st.get("geoVisible") or st.get("relocVisible"):
                did = pg.evaluate(JS_OVERLAYS)
                if did:
                    log(f"[{step}] оверлеи: {did}")
                    pg.wait_for_timeout(1500)
                    continue

            # резюме → выбрать нужное
            if st.get("resumeLabelVisible") and st.get("resumeChecked") \
                    != resume_id:
                pg.evaluate(JS_PICK_RESUME, [resume_id])
                pg.wait_for_timeout(1200)
                r2 = pg.evaluate(JS_PICK_RESUME_OPTION, [resume_id])
                log(f"[{step}] резюме: {r2}")
                pg.wait_for_timeout(800)
                continue

            # анкета (с защитой от цикла: 0 действий ×2 → идём дальше)
            if st.get("tasks"):
                n = pg.evaluate(JS_TASKS, [pref_re, answers])
                log(f"[{step}] анкета: {st['tasks']} задач, {n} действий")
                pg.wait_for_timeout(800)
                if n == 0:
                    stall["tasks"] = stall.get("tasks", 0) + 1
                    if stall["tasks"] >= 2:
                        log("анкета не двигается (черновик?) — "
                            "пробуем сабмит напрямую")
                        stall["tasks"] = 0
                        r4 = pg.evaluate(JS_SUBMIT)
                        log(f"[{step}] прямой сабмит: {r4}")
                        pg.wait_for_timeout(4500)
                        st2 = state(pg)
                        if st2.get("state") == "ALREADY":
                            outcome = "submitted"
                            break
                        if st2.get("state") == "CAPTCHA":
                            outcome = "captcha"
                            break
                continue

            # чекбоксы (только dialog)
            if st.get("freeBoxes"):
                n = pg.evaluate(JS_BOXES)
                log(f"[{step}] чекбоксы: {n}")
                pg.wait_for_timeout(600)
                continue

            # письмо (только при валидном названии — гвард Газизова)
            if letter and ((st.get("letterVisible")
                            and st.get("letterEmpty"))
                           or st.get("addLetterVisible")
                           or st.get("letterToggleVisible")):
                r3 = pg.evaluate(JS_LETTER, [letter])
                log(f"[{step}] письмо: {r3}")
                pg.wait_for_timeout(800)
                continue

            # сабмит
            if st.get("submitVisible") and st.get("submitEnabled"):
                r4 = pg.evaluate(JS_SUBMIT)
                log(f"[{step}] сабмит: {r4}")
                pg.wait_for_timeout(4500)
                st2 = state(pg)
                if st2.get("state") in ("ALREADY",):
                    outcome = "submitted"
                    break
                if st2.get("state") == "CAPTCHA":
                    outcome = "captcha"
                    break
                continue

            # alreadyLink без сабмита = уже откликнут (кейс из боевой
            # обкатки: id вакансии — в журнале events)
            if st.get("alreadyLink") and not st.get("submitVisible"):
                outcome = "already"
                break

            # ничего не узнали — скрин и стоп (правило №19)
            log(f"[{step}] неизвестно: {json.dumps(st, ensure_ascii=False)}")
            SCREENSHOTS.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(
                SCREENSHOTS / f"unk_{vid}_{step}.png"))
            outcome = "need_human"
            break
        else:
            outcome = "blocked"

        # --- ИСТИНА (правило №14) ---
        final_status = outcome
        ev_name = outcome
        if outcome in ("submitted", "already"):
            truth = in_negotiations(pg, vid)
            log(f"истина: {truth}")
            if truth == "found":
                final_status = "applied"
                ev_name = "applied"
            elif truth.startswith("check_failed"):
                final_status = "check_failed"
            else:
                final_status = "not_applied"

        EV.append("hh", vid, ev_name, status=final_status,
                  title=title[:50], hidden_warning=warn_hidden,
                  questions=questions,
                  evidence=truth if outcome in ("submitted", "already")
                  else None)
        # форма не открылась вовсе (NO_DIALOG на прямой странице отклика):
        # вакансия мертва/архивна — отмечаем done, чтобы волна не сжигала
        # слоты и паузы на ней каждый цикл (боевой урок 05.12: топ-4
        # strong_apply были архивом, ИТОГ волны = 0)
        if no_dialog_page and final_status == "not_applied":
            EV.append("hh", vid, "skipped", status="skipped",
                      reason="dead_apply_page", title=title[:50])
        # канон письма: что реально ушло работодателю (показывается в
        # карточке вакансии — «какое сопроводительное было написано»).
        # Только факт-отклик: dry-прогоны канон не засоряют
        if final_status in ("applied", "already") and letter:
            LETTERS_DIR.mkdir(parents=True, exist_ok=True)
            (LETTERS_DIR / f"hh-{vid}.md").write_text(
                f"# hh:{vid} — {title}\n\n"
                f"- дата: {time.strftime('%Y-%m-%d %H:%M')}\n"
                f"- статус: {final_status}\n\n---\n\n{letter}\n",
                encoding="utf-8")
        ctx.close()

        code = {"applied": 0, "already": 6, "captcha": 2,
                "login_dead": 3, "anti_ai": 4, "blocked": 5,
                "not_applied": 1, "check_failed": 1,
                "need_human": 4}.get(final_status, 5)
        emit(final_status, title=title, hidden_warning=warn_hidden)
        return code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("vid")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    if require_personal():  # чистый клон: браузер не стартует
        return 8
    return run(a.vid, a.full, a.dry)


if __name__ == "__main__":
    sys.exit(main())
