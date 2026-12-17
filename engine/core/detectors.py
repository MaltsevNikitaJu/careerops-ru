# -*- coding: utf-8 -*-
"""detectors.py — ЕДИНЫЕ детекторы состояний (правило №10).

Инлайн-копии JS в волнах ЗАПРЕЩЕНЫ. Каждый инструмент импортирует отсюда.

JS_STATE — один зонд, полный снимок попапа за один evaluate
(урок: несколько evaluate = гонки с DOM).
Учитывает каталог состояний hh-разведки 23.11:
- развилка попап [role=dialog] / полноэкран /applicant/vacancy_response
- резюме: label[data-qa=cell] с input[name=resumeId][value=<id>]
- textarea анкет БЕЗ data-qa — name^="task_" внутри [data-qa=task-body]
- радио: сиблинг task-question внутри task-body, value=числовой id
- виджет «Задайте вопрос работодателю» — НЕ анкета, игнорируем

Конфиг (anti_ai_re/radio_pref_re) — из bootstrap.load_engine_config()
(послойный merge публичного config/engine.yml + personal), не из
соседнего config.yaml — единственное отличие порта от оригинала.
"""
import sys

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

from .bootstrap import load_engine_config

_CFG = load_engine_config()
_ANTI = "|".join(_CFG["anti_ai_re"]).replace("\\", "\\\\")
_PREF = "|".join(_CFG["radio_pref_re"]).replace("\\", "\\\\")

# Один зонд — полный снимок. scoping: только dialog ИЛИ полноэкран.
JS_STATE = """() => {
    const vis = e => !!e && e.offsetParent !== null;
    const txt = document.body.innerText || '';
    const q = s => document.querySelector(s);
    const qa = s => [...document.querySelectorAll(s)];

    // --- где мы ---
    const isFullscreen = location.href.includes('/applicant/vacancy_response');
    const dialog = q('[role="dialog"]');
    const scope = isFullscreen ? document.body : dialog;
    if (!isFullscreen && !dialog) return {state: 'NO_DIALOG'};

    // --- приговоры (порядок важен) ---
    if (/вы откликнулись|отклик отправлен/i.test(txt))
        return {state: 'ALREADY'};
    if (vis(q('iframe[src*="captcha"]')) || vis(q('[data-qa*="captcha"]'))
        || /подтвердите, что вы не робот|введите текст с картинки/i.test(txt))
        return {state: 'CAPTCHA', fullscreen: isFullscreen};
    const antiRe = new RegExp('""" + _ANTI + """', 'i');
    if (antiRe.test(txt)) return {state: 'ANTI_AI', fullscreen: isFullscreen};

    // --- поля (только в скоупе!) ---
    const inScope = e => scope.contains(e);
    const letterTa = q('[data-qa="vacancy-response-popup-form-letter-'
                    + 'input"]');
    const addLetter = q('[data-qa="add-cover-letter"]');
    const letterToggle = q('[data-qa="vacancy-response-letter-toggle"]');
    const tasks = qa('[data-qa="task-body"]').filter(e => vis(e) && inScope(e));
    const radios = qa('input[type=radio]').filter(
        r => vis(r) && inScope(r) && !r.checked);
    // чекбоксы в скоупе, исключая «Задайте вопрос работодателю» (виджет
    // страницы, не попап — правило №11)
    const boxes = qa('input[type=checkbox]').filter(
        c => vis(c) && inScope(c) && !c.checked
        && !/задайте вопрос/i.test(
            (c.closest('[data-qa]') || {getAttribute: () => ''})
                .getAttribute('data-qa') || ''));
    const submit = q('[data-qa="vacancy-response-submit-popup"]');
    const resumeLbl = qa('label[data-qa="cell"]').find(
        l => vis(l) && l.querySelector('input[name="resumeId"]'));
    const hiddenWarn = q('[data-qa="hidden-resume-warning"]');
    const geoBtn = qa('button').find(b => vis(b)
        && /сохранить и продолжить/i.test(b.innerText || ''));
    const reloc = q('[data-qa="relocation-warning-confirm"]');
    const again = q('[data-qa="vacancy-response-link-top-again"]');

    return {
        state: 'FORM', fullscreen: isFullscreen,
        letterVisible: vis(letterTa) && inScope(letterTa),
        letterEmpty: vis(letterTa) && !(letterTa.value || '').trim(),
        addLetterVisible: vis(addLetter),
        letterToggleVisible: vis(letterToggle),
        tasks: tasks.length,
        freeRadios: radios.length,
        freeBoxes: boxes.length,
        submitVisible: vis(submit),
        submitEnabled: vis(submit) && !submit.disabled,
        resumeLabelVisible: !!resumeLbl,
        resumeChecked: resumeLbl
            ? (resumeLbl.querySelector('input[name="resumeId"]') || {})
                .value : null,
        hiddenWarning: vis(hiddenWarn),
        geoVisible: !!geoBtn, relocVisible: vis(reloc),
        alreadyLink: vis(again)
    };
}"""


def state(pg):
    """Снимок состояния. Никогда не падает — возвращает NO_DIALOG при ошибке."""
    try:
        return pg.evaluate(JS_STATE)
    except Exception as e:
        return {"state": "ERROR", "error": str(e)[:120]}


# ============ ДЕЙСТВИЯ (в скоупе!) ============

JS_OPEN = """() => {
    const b = document.querySelector(
        '[data-qa="vacancy-response-link-top"]');
    if (b) { b.click(); return 'clicked'; }
    if (document.querySelector(
            '[data-qa="vacancy-response-link-top-again"]')) return 'already';
    return 'no-button';
}"""

JS_PICK_RESUME = """([wantId]) => {
    // Новый UI: клик по label[data-qa=cell] блока резюме раскрывает список,
    // каждый пункт = label с input[name=resumeId][value=<id>]
    const cells = [...document.querySelectorAll('label[data-qa="cell"]')];
    const withResume = cells.filter(c =>
        c.querySelector('input[name="resumeId"]'));
    if (!withResume.length) return 'no-resume-block';
    const current = withResume.find(c =>
        c.querySelector('input[name="resumeId"]:checked'));
    if (current && current.querySelector('input[name="resumeId"]').value
            === wantId) return 'already-correct';
    // раскрыть список
    withResume[0].click();
    return 'list-opened';
}"""

JS_PICK_RESUME_OPTION = """([wantId]) => {
    const opt = [...document.querySelectorAll('label[data-qa="cell"]')]
        .find(c => {
            const i = c.querySelector('input[name="resumeId"]');
            return i && i.value === wantId
                && c.offsetParent !== null;
        });
    if (opt) { opt.click(); return 'picked'; }
    return 'option-not-found';
}"""

JS_LETTER = """([txt]) => {
    const q = s => document.querySelector(s);
    // попап: кнопка добавить
    const add = q('[data-qa="add-cover-letter"]');
    const ta = q('[data-qa="vacancy-response-popup-form-letter-input"]');
    if (!ta && add && add.offsetParent !== null) {
        add.click();
        return 'clicked-add';
    }
    // полноэкран: тумблер
    const tog = q('[data-qa="vacancy-response-letter-toggle"]');
    if (!ta && tog && tog.offsetParent !== null) {
        tog.click();
        return 'clicked-toggle';
    }
    if (!ta) return 'no-field';
    if ((ta.value || '').trim().length > 20) return 'already-filled';
    const proto = ta.tagName === 'TEXTAREA'
        ? window.HTMLTextAreaElement.prototype
        : window.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(ta, txt);
    ta.dispatchEvent(new Event('input', {bubbles: true}));
    return 'filled';
}"""

JS_TASKS = """([PREF_RE_STR, C]) => {
    // Анкеты: textarea по name^="task_", радио label-клик в task-body
    const vis = e => !!e && e.offsetParent !== null;
    const PREF = new RegExp(PREF_RE_STR, 'i');
    let acted = 0;
    document.querySelectorAll('[data-qa="task-body"]').forEach(tb => {
        if (!vis(tb)) return;
        // textarea: name^="task_" (БЕЗ data-qa — разведка!)
        tb.querySelectorAll('textarea[name^="task_"]').forEach(t => {
            if ((t.value || '').trim()) return;
            const ctx = ((tb.innerText || '') + ' '
                         + (t.placeholder || '')).toLowerCase();
            let val = 'Готов обсудить детали в чате.';
            if (/почему|интерес|заинтерес/i.test(ctx))
                val = C.why;
            else if (/опыт/i.test(ctx)) val = C.experience;
            else if (/зарплат|доход|ожидан|уровень/i.test(ctx))
                val = C.salary;
            else if (/город|прожива/i.test(ctx)) val = C.city;
            else if (/график|занятост|формат/i.test(ctx)) val = C.format;
            else if (/телефон|phone/i.test(ctx)) val = C.phone;
            else if (/telegram|тг|username/i.test(ctx)) val = C.tg;
            else if (/возраст/i.test(ctx)) {
                // возраст-гвард (разведка 28.11): C.age может быть
                // undefined (недозаполненный конфиг) — НЕ писать ничего
                // и НЕ инкрементировать acted: пустое поле хуже
                // пропущенного вопроса
                if (C.age === undefined || C.age === null
                        || !String(C.age).trim()) return;
                val = C.age;
            }
            const proto = window.HTMLTextAreaElement.prototype;
            Object.getOwnPropertyDescriptor(proto, 'value').set.call(t, val);
            t.dispatchEvent(new Event('input', {bubbles: true}));
            acted++;
        });
        // чекбоксы-согласия (name^="task_"): неотмеченные — отметить
        // (боевой урок 09.12: «офис м.Сокол…» + 2 чекбокса → форма
        // невалидна, сабмит пусто кликал, волна blocked; textarea к
        // тому моменту уже заполнены черновиком hh — acted=0 честно)
        tb.querySelectorAll('input[type=checkbox][name^="task_"]')
            .forEach(cb => {
                if (!cb.checked) { cb.click(); acted++; }
            });
        // радио: label[data-qa=cell] с input (value=числовой id варианта)
        const radios = [...tb.querySelectorAll(
            'label[data-qa="cell"] input[type=radio]')];
        const labels = radios.map(r => ({
            r, lbl: r.closest('label'),
            t: (r.closest('label') || {}).innerText || ''}));
        if (labels.length && !labels.some(x => x.r.checked)) {
            let pick = labels.find(x => PREF.test(x.t));
            if (!pick) pick = labels[labels.length - 1];
            pick.lbl.click();
            acted++;
        }
    });
    return acted;
}"""

JS_BOXES = """() => {
    // Только в dialog (правило №11); label-клик (magritte перехватывает)
    let n = 0;
    const dlg = document.querySelector('[role="dialog"]');
    const scope = dlg || document.body;
    scope.querySelectorAll('input[type=checkbox]').forEach(c => {
        if (!c.offsetParent || c.checked) return;
        const qa = (c.closest('[data-qa]') || {getAttribute: () => ''})
            .getAttribute('data-qa') || '';
        if (/задайте вопрос|vacancy-response-question/i.test(qa)) return;
        const lbl = (c.closest('label, div') || {}).innerText || '';
        if (/не согласен|against/i.test(lbl)) return;
        const target = c.closest('label')
            || c.parentElement.querySelector('span') || c;
        target.click();
        if (!c.checked) c.click();
        n++;
    });
    return n;
}"""

JS_OVERLAYS = """() => {
    const vis = e => !!e && e.offsetParent !== null;
    const qa = s => [...document.querySelectorAll(s)];
    let did = [];
    const geo = qa('button').find(b => vis(b)
        && /сохранить и продолжить/i.test(b.innerText || ''));
    if (geo) { geo.click(); did.push('geo'); }
    const rel = document.querySelector(
        '[data-qa="relocation-warning-confirm"]');
    if (vis(rel)) { rel.click(); did.push('reloc'); }
    return did;
}"""

# Вопросы работодателя на СТРАНИЦЕ вакансии, до отклика (разведка §2/§6:
# виджет [data-qa^="vacancy-response-question_"]: work_place_location,
# employment_and_work_mode, is_vacancy_open, salary_options, how_to_contact,
# other). ТОЛЬКО сбор (enrichment для витрины/подготовки) — автомат отклика
# это НЕ читает и на решения не влияет. Document-order: первый элемент
# с данным data-qa — внешний контейнер, вложенные не дублируем.
JS_VACANCY_QUESTIONS = """() => {
    const out = [];
    const seen = {};
    document.querySelectorAll(
        '[data-qa^="vacancy-response-question_"]').forEach(el => {
        const qa = el.getAttribute('data-qa') || '';
        if (!qa || seen[qa]) return;
        seen[qa] = true;
        const text = (el.innerText || '').trim();
        if (!text) return;
        out.push({id: qa.replace('vacancy-response-question_', ''),
                  text: text.slice(0, 300)});
    });
    return out;
}"""

JS_SUBMIT = """() => {
    const b = document.querySelector(
        '[data-qa="vacancy-response-submit-popup"]');
    if (b && !b.disabled) { b.click(); return 'ok'; }
    if (b && b.disabled) return 'disabled';
    return 'no-button';
}"""


def in_negotiations(pg, vid: str) -> str:
    """Истина отклика: точный матч id в negotiations (правило №14).
    Возвращает: found | not_found | check_failed.

    Боевой урок 09.12: сразу после сабмита список мог ещё не
    прогрузиться (или рендерился анонимным при смене кук) — один
    ретрай с паузой спасает от ложного not_applied."""
    for attempt in range(2):
        try:
            pg.goto("https://tyumen.hh.ru/applicant/negotiations",
                    wait_until="domcontentloaded", timeout=25000)
            pg.wait_for_timeout(4000 if attempt else 3000)
            for page_n in range(3):  # первые 3 страницы = 60 свежих
                found = pg.evaluate(
                    """(v) => !!document.querySelector(
                        'a[href*="/vacancy/' + v + '?"]')""", str(vid))
                if found:
                    return "found"
                if page_n < 2:
                    pg.goto(f"https://tyumen.hh.ru/applicant/negotiations"
                            f"?page={page_n + 1}",
                            wait_until="domcontentloaded", timeout=20000)
                    pg.wait_for_timeout(2500)
        except Exception as e:
            if attempt:
                return f"check_failed:{str(e)[:80]}"
            pg.wait_for_timeout(3000)
    return "not_found"
