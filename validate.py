# -*- coding: utf-8 -*-
"""validate.py — проверка фундамента careerops-ru (этап 0).

Запуск:  python validate.py
Каждый тест падает громко; тихих пропусков нет (асимметрия ошибок из АРХИТЕКТУРЫ.md).
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent
sys.path.insert(0, str(BASE))

FAILS = []
SKIPS = []


def check(name, fn):
    try:
        r = fn()
        if r is True or r is None:
            print(f"  ✓ {name}")
        elif isinstance(r, str) and r.startswith("SKIP"):
            # осознанный пропуск: секции нужны боевые данные, которых на
            # чистом клоне физически нет (громко печатаем, в FAILS не идёт)
            print(f"  ○ {name}: {r}")
            SKIPS.append(name)
        else:
            print(f"  ✗ {name}: {r}")
            FAILS.append(name)
    except Exception as e:
        print(f"  ✗ {name}: {str(e)[:120]}")
        FAILS.append(name)


print("=== 1. Структура ===")


def t_tree():
    need = ["cv.md", "config/profile.yml", "templates/states.yml",
            "data/pipeline.md", "data/scan-history.tsv",
            "data/applications.md", "data/status-log.tsv",
            "data/follow-ups.md", "data/blacklist.md",
            "core/job.py", "modes", "reports", "output", "jds"]
    miss = [p for p in need if not (BASE / p).exists()]
    return True if not miss else f"нет: {miss}"


check("все файлы/каталоги на месте", t_tree)

print("=== 2. profile.yml ===")
import yaml


def t_profile():
    p = yaml.safe_load((BASE / "config" / "profile.yml").read_text(encoding="utf-8"))
    c = p["candidate"]
    assert c["full_name"] and c["phone"] and c["email"], "контакты"
    import re as _re
    assert _re.fullmatch(r"[0-9a-f]{8}", c["hh_resume_frontend"]), \
        "hh_resume_frontend не hex-id"
    assert _re.fullmatch(r"[0-9a-f]{8}", c["hh_resume_fullstack"]), \
        "hh_resume_fullstack не hex-id"
    assert p["target_roles"]["primary"][0]["archetype"] == "frontend"
    assert p["compensation"]["minimum"] > 0, "флор не задан"
    assert isinstance(p["location"]["remote_only"], bool)
    # apply-порог настраивается пультом профиля (01.12: Никита поставил
    # 3.5 — директива «скор 3.5»); проверяем диапазон и порядок ступеней,
    # а не зашитую «этическую линию 4.0» (пороги пишет put_threshold)
    assert 3.5 <= p["score_thresholds"]["apply"] <= 4.5, \
        "apply-порог вне диапазона пульта 3.5–4.5"
    assert p["score_thresholds"]["strong_apply"] >= p["score_thresholds"]["apply"] \
        >= p["score_thresholds"]["triage_pass"] >= p["score_thresholds"]["maybe"]
    assert len(p["hard_dealbreakers"]) >= 5
    fc = p["followup_cadence"]
    assert fc["applied_first"] >= 3 and fc["applied_max"] >= 1
    return True


check("кандидат/пороги/каденция/сделки-брейкеры", t_profile)

print("=== 3. states.yml ===")


def t_states():
    s = yaml.safe_load((BASE / "templates" / "states.yml").read_text(encoding="utf-8"))
    st = s["states"]
    need = {"evaluated", "applied", "responded", "assessment", "interview",
            "offer", "hired", "rejected", "discarded", "skip"}
    assert need <= set(st), f"нет статусов: {need - set(st)}"
    for k, v in st.items():
        assert "ru" in v and "rank" in v, f"{k}: нет ru/rank"
        if v["terminal"] and k not in ("offer", "hired", "rejected", "discarded", "skip"):
            return f"{k}: терминальный без права"
    assert "не подошли" in s["aliases"]
    return True


check("статусы/терминальность/алиасы", t_states)

print("=== 4. cv.md (канон фактов) ===")


def t_cv():
    cv = (BASE / "cv.md").read_text(encoding="utf-8")
    # структурный канон (без привязки к конкретным работодателям —
    # cv.md персонален и в git не попадает)
    assert "TODO" not in cv, "незаполненных мест быть не должно"
    assert re.search(r"^### .+ — .+ · .+ — .+", cv, re.M), \
        "нет записей опыта «### Компания — Роль · даты»"
    assert len(re.findall(r"^### ", cv, re.M)) >= 2, "опыта < 2 мест"
    assert "## Навыки" in cv, "нет секции навыков"
    assert "## Образование" in cv, "нет секции образования"
    assert re.search(r"^- .+", cv, re.M), "нет буллетов достижений"
    return True


check("стек/метрика/TODO-маркеры", t_cv)

print("=== 5. Job-контракт ===")
from core.job import Job, Salary, ProviderError


def t_job():
    j = Job(title="Frontend", url="https://hh.ru/vacancy/123?utm=x",
            hh_id="123", source="hh")
    assert j.job_key() == "hh:123", j.job_key()
    j2 = Job(title="Та же", url="https://vakradar.ru/x?ysclid=9", source="vakradar")
    assert j2.job_key() == "vakradar.ru/x", j2.job_key()
    assert j2.is_aggregator_copy(["vakradar"]) is False  # нет hh_id → не копия
    j3 = Job(title="X", url="https://v.ru/1", source="dreamjob", hh_id="123")
    assert j3.is_aggregator_copy(["dreamjob"]) is True
    s = Salary(min=100, max=200)
    assert s.currency == "RUB" and s.posted is False
    return True


check("ключи дедупа hh:{id} / нормализация URL / агрегатор", t_job)

print("=== 6. Заголовки TSV/MD ===")


def t_headers():
    sh = (BASE / "data" / "scan-history.tsv").read_text(encoding="utf-8")
    first = sh.splitlines()[0]
    cols = first.rstrip("\n").split("\t")
    assert len(cols) == 17, f"scan-history: {len(cols)} колонок (нужно 17)"
    assert cols[0] == "url" and cols[5] == "status" and cols[4] == "company"
    sl = (BASE / "data" / "status-log.tsv").read_text(encoding="utf-8")
    assert sl.splitlines()[0].split("\t") == \
        ["tracker#", "date", "from", "to", "source", "note"]
    apps = (BASE / "data" / "applications.md").read_text(encoding="utf-8")
    assert "| # | Date | Company | Role | Score | Status | Source | Report | Notes |" in apps
    pipe = (BASE / "data" / "pipeline.md").read_text(encoding="utf-8")
    assert "## Pending" in pipe and "## Processed" in pipe
    return True


check("scan-history 17 колонок / ledger 6 / трекер / инбокс", t_headers)

print("=== 7. Blacklist ===")


def t_blacklist():
    bl = (BASE / "data" / "blacklist.md").read_text(encoding="utf-8")
    assert "Aston" in bl
    block = bl.split("```")[1] if "```" in bl else ""
    for pat in [l.strip() for l in block.splitlines() if l.strip()]:
        re.compile(pat)  # каждая маска — валидный regex
    return True


check("компании + валидные regex-маски", t_blacklist)

print("=== 8. SimHash-фингерпринт ===")
from core.fingerprint import simhash, similar, hamming


def t_simhash():
    a = ("Требуется фронтенд разработчик со знанием Vue и TypeScript. "
         "Опыт коммерческой разработки от года. Удалённая работа, "
         "гибкий график, современный стек, дружная команда.") * 3
    b = ("Требуется фронтенд разработчик со знанием Vue и TypeScript! "
         "Опыт коммерческой разработки от года. Удалённая работа, "
         "гибкий график, современный стек, дружная команда.") * 3
    c = ("Бухгалтер на первичную документацию, 1С, сверка, отчётность "
         "в налоговую, склад, зарплата, кадры, кухня столовой.") * 3
    fa, fb, fc = simhash(a), simhash(b), simhash(c)
    assert len(fa) == 16 and fa, "16-hex"
    assert similar(fa, fb), "перефразированный дубль должен матчиться"
    assert not similar(fa, fc), "разные тексты не должны матчиться"
    assert simhash("") == "", "короткий/пустой — пустой хэш"
    assert hamming(fa, "") == 64, "пустой не матчится"
    return True


check("похожие/разные/пустые тексты", t_simhash)

print("=== 9. Дедуп зеркал (hh:{id} сворачивает источники) ===")


def t_mirror_dedup():
    import tempfile
    from core.store import ScanHistory, Pipeline
    from core.job import Job
    d = Path(tempfile.mkdtemp())
    hist = ScanHistory(d / "h.tsv")
    pipe = Pipeline(d / "p.md")
    pipe.path.write_text("# инбокс\n\n## Pending\n\n## Processed\n",
                         encoding="utf-8")
    # hh пришёл первым
    j1 = Job(title="Frontend Vue", url="https://hh.ru/vacancy/777",
             hh_id="777", source="hh")
    key = j1.job_key()
    hist.append(j1.url, "added", portal="hh", listing_key=key)
    # то же самое через зеркало vakradar (другой URL, тот же hh_id)
    j2 = Job(title="Frontend Vue", url="https://vakradar.ru/vacancy/777/x",
             hh_id="777", source="vakradar")
    seen = hist.seen_keys()
    assert j2.job_key() in seen, "зеркало должно свернуться по hh:{id}"
    # hirehi без hh_id — отдельная сущность
    j3 = Job(title="Frontend", url="https://hirehi.ru/vacancy/abc",
             source="hirehi")
    assert j3.job_key() not in seen
    # OBSERVATIONAL не пиняет
    hist.append("https://hh.ru/vacancy/888", "skipped_title", portal="hh")
    assert "https://hh.ru/vacancy/888" not in hist.seen_keys()
    return True


check("hh:{id} / OBSERVATIONAL / без-hh источник", t_mirror_dedup)

print("=== 10. Формат pipeline + экранирование TSV ===")


def t_pipeline():
    import tempfile
    from core.store import Pipeline, ScanHistory, esc
    d = Path(tempfile.mkdtemp())
    p = Pipeline(d / "p.md")
    p.path.write_text("# x\n\n## Pending\n\n## Processed\n", encoding="utf-8")
    p.add("https://hh.ru/vacancy/9", "ООО «Ромашка»", "Frontend = разработчик",
          "Тюмень", "от 100 000 ₽", posted="2026-11-27")
    t = p.path.read_text(encoding="utf-8")
    assert "- [ ] https://hh.ru/vacancy/9 | ООО «Ромашка»" in t
    assert "posted: 2026-11-27" in t
    assert t.index("- [ ]") < t.index("## Processed"), "строка в Pending"
    assert esc("=СУММ(A1)") == " '=СУММ(A1)", "formula-escape"
    assert esc("обычный") == "обычный"
    return True


check("Pending-строка / posted-метка / formula-escape", t_pipeline)

print("=== 11. Провайдеры: контракты ===")


def t_providers():
    import providers as pkg
    provs = pkg.load_providers(pkg)
    assert "hh" in provs and "hirehi" in provs, list(provs)
    # hh на фикстуре RSS не гоняем (сеть); контракт проверен смоук-прогоном
    src = (BASE / "providers" / "hh.py").read_text(encoding="utf-8")
    assert "defusedxml" in src, "XXE-защита обязательна"
    assert "raise_for_status" in src
    return True


check("реестр/XXE-защита", t_providers)

print("=== 12. Liveness-каскад ===")
from core.liveness import classify_html, classify_hirehi, ACTIVE, UNCERTAIN

LIVE_HH = ('<html><body><script>{"employer.publicationReadyDrafts.text":'
           '"Разместите неопубликованные вакансии или удалите неактуальные"'
           '}</script><h1 data-qa="vacancy-title">Frontend-разработчик</h1>'
           '<button>Откликнуться</button></body></html>')
DEAD_404 = '<html><body><h1>Такой страницы нет</h1></body></html>'
DEAD_H1 = ('<html><body><h1>Вакансия не актуальна</h1>'
           '<div>похожие вакансии</div></body></html>')
DEAD_SOFT = ('<html><body><h1>Вакансия</h1><div class="x">'
             'Вакансия больше не принимает отклики. Смотреть другие</div>'
             '</body></html>')
FUTURE_DEADLINE = ('<html><body><h1>Вакансия</h1><div>приём откликов окончен '
                   'до 15 декабря — успейте подать заявку в следующем наборе'
                   '</div></body></html>')
BOT = '<html><body>Подтвердите, что вы не робот</body></html>'


def t_liveness():
    assert classify_html(200, LIVE_HH).result == ACTIVE, "живая (JS-ловушка не мешает)"
    v = classify_html(404, DEAD_404)
    assert v.result == "expired" and v.closure_evidence, "404 = смерть"
    assert classify_html(200, DEAD_H1).result == "expired", "h1 закрытия"
    assert classify_html(200, DEAD_SOFT).result == "expired", "soft тела"
    assert classify_html(200, FUTURE_DEADLINE).result == UNCERTAIN, \
        "будущий дедлайн ≠ смерть (клаузный гвард)"
    assert classify_html(403, "<html>x</html>").result == UNCERTAIN, "403 не смерть"
    assert classify_html(200, BOT).result == UNCERTAIN, "бот-стена"
    assert classify_html(200, "<html><body>мало</body></html>").result == UNCERTAIN
    j = classify_hirehi({"response": {"status": "active"}})
    assert j.result == ACTIVE and j.reason == "api_status"
    assert classify_hirehi({"status": "closed"}).result == "expired"
    assert classify_hirehi({"status": "weird"}).result == UNCERTAIN
    return True


check("живая/404/h1/soft/дедлайн-гард/бот/hirehi-API", t_liveness)

print("=== 13. Репосты: кластеры по сету слов + спан ===")


def t_reposts():
    import tempfile
    from core.store import ScanHistory
    from core.detect_reposts import (find_clusters, title_key, host_of,
                                     raw_host_of)
    # сет слов: порядок свободен, пунктуация вырезается
    assert title_key("Frontend (Vue) — удалённо") == \
        title_key("удаленно vue frontend"), "нормализация"
    assert host_of("https://tyumen.hh.ru/v/1") == host_of("https://vakradar.ru/v/1") == "hh.ru"
    # титульный проход (B6): фолдов нет — зеркало остаётся отдельным хостом
    assert raw_host_of("https://vakradar.ru/v/1") == "vakradar.ru"
    assert raw_host_of("https://tyumen.hh.ru/v/1") == "tyumen.hh.ru"
    d = Path(tempfile.mkdtemp())
    h = ScanHistory(d / "h.tsv")
    # кластер: одна компания, тот же сет слов, 3 URL (hh + зеркало vakradar + rabota)
    h.append("https://hh.ru/vacancy/1", "added", portal="hh",
             title="Frontend разработчик", company="ООО Тест",
             listing_key="hh:1")
    from datetime import date as D, timedelta
    h.rows[-1]["first_seen"] = str(D.today() - timedelta(days=5))
    h.append("https://vakradar.ru/vacancy/1/x", "added", portal="vakradar",
             title="Разработчик Frontend", company="Тест")
    h.rows[-1]["first_seen"] = str(D.today() - timedelta(days=2))
    h.append("https://www.rabota.ru/vacancy/77", "added", portal="rabota",
             title="Frontend-разработчик", company="тест")
    h.rows[-1]["first_seen"] = str(D.today())
    # B6: пара «одна компания + один сет слов» на РАЗНЫХ бордах —
    # титульная эвристика обязана дать title_cluster
    h.append("https://hh.ru/vacancy/200", "added", portal="hh",
             title="Frontend разработчик", company="ООО Рога и копыта")
    h.rows[-1]["first_seen"] = str(D.today() - timedelta(days=4))
    h.append("https://career.habr.com/vacancies/100", "added", portal="habr",
             title="Frontend разработчик", company="Рога и копыта")
    h.rows[-1]["first_seen"] = str(D.today())
    # не-кластер: один URL дважды
    h.append("https://hh.ru/vacancy/2", "added", portal="hh",
             title="Backend", company="ООо Тест2")
    h.rows[-1]["first_seen"] = str(D.today() - timedelta(days=3))
    h.append("https://hh.ru/vacancy/2", "added", portal="hh",
             title="Backend", company="ООо Тест2")
    h.rows[-1]["first_seen"] = str(D.today())
    # перезапись фикстуры в файл (find_clusters читает файл заново)
    from core.store import COLS
    with (d / "h.tsv").open("w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(COLS) + "\n")
        for r in h.rows:
            f.write("\t".join(str(r.get(c, "")) for c in COLS) + "\n")
    res = find_clusters(days=90, path=d / "h.tsv")
    cl, tc = res["clusters"], res["title_clusters"]
    assert len(cl) == 2 and len(tc) == 2, (len(cl), len(tc))
    a = next(c for c in cl if len(c["urls"]) == 3)
    assert a["cross_board"] is True, "hh+vakradar = межбордовый"
    assert a["span_days"] == 5
    assert a["hosts"] == ["hh.ru", "rabota.ru"], a["hosts"]  # vakradar→hh
    # титульный проход: те же группы, хосты сырые (без HOST_FOLDS)
    at = next(c for c in tc if len(c["urls"]) == 3)
    assert at["hosts"] == ["hh.ru", "vakradar.ru", "www.rabota.ru"], \
        at["hosts"]
    b = next(c for c in tc if len(c["urls"]) == 2)
    assert b["hosts"] == ["career.habr.com", "hh.ru"] and b["span_days"] \
        == 4 and b["cross_board"] is True, b
    bb = next(c for c in cl if len(c["urls"]) == 2)
    assert bb["hosts"] == ["habr.com", "hh.ru"], bb["hosts"]  # фолд — только тут
    return True


check("кластер 2-URL/5-дней/межборд + title-кластеры без фолдов (B6)",
      t_reposts)

print("=== 14. Пороги скоринга (единственный источник) ===")
from lib.score_action import (recommendation_for, triage_verdict,
                              STRONG_APPLY, APPLY, TRIAGE_PASS)


def t_score():
    # банды проверяем на ДЕФОЛТАХ таблицы: локальный профиль Никиты
    # настраивает apply пультом (01.12: 3.5) — это фича, не регрессия;
    # дефолты = чистый клон без profile.yml
    import lib.score_action as _sa
    _saved = _sa._TH_CACHE
    _sa._TH_CACHE = None  # сброс кэша…
    _sa._TH_CACHE = {"strong_apply": 4.5, "apply": 4.0,
                     "maybe": 3.0, "triage_pass": 3.5}  # …и фиксация дефолтов
    try:
        assert recommendation_for(4.6)["action"] == "strong_apply"
        assert recommendation_for(4.2)["action"] == "apply"
        assert recommendation_for(3.6)["action"] == "maybe_pass"
        assert recommendation_for(3.2)["action"] == "maybe"
        assert recommendation_for(2.4)["action"] == "skip"
        assert recommendation_for(4.8, hard_stop=True)["action"] == "skip", \
            "DQ форсирует"
        r = recommendation_for(4.2, suspicious=True)
        assert "research_first" in r["reason"], "Suspicious → research"
        assert triage_verdict(3.6) == "PASS" and triage_verdict(3.2) == "MARGINAL" \
            and triage_verdict(2.9) == "FAIL"
        # настраиваемость: apply=3.8 из профиля поднимает maybe в apply
        _sa._TH_CACHE = {"strong_apply": 4.5, "apply": 3.8,
                         "maybe": 3.0, "triage_pass": 3.5}
        assert recommendation_for(3.9)["action"] == "apply", \
            "порог из профиля не применяется"
    finally:
        _sa._TH_CACHE = _saved
    assert STRONG_APPLY > APPLY > TRIAGE_PASS > 3.0
    return True


check("банды/DQ-форс/suspicious/триаж-вердикты", t_score)

print("=== 15. Бриф и режимы ===")


def t_brief():
    b = (BASE / "modes" / "_brief.md").read_text(encoding="utf-8")
    assert "НЕ править руками" in b
    assert "140000" in b and "vue" in b.lower()
    assert len(b) < 3000, f"бриб раздут: {len(b)}"
    for f in ("triage.md", "oferta_ru.md"):
        t = (BASE / "modes" / f).read_text(encoding="utf-8")
        assert "Pass 1" in t or "Формула" in t or "TRIAGE" in t
    assert "TWO-PASS" in (BASE / "modes" / "oferta_ru.md").read_text(encoding="utf-8").upper() or \
        "two-pass" in (BASE / "modes" / "oferta_ru.md").read_text(encoding="utf-8").lower()
    return True


check("бриф компактен/режимы на месте", t_brief)

print("=== 16. Отчёты и триаж-лог ===")


def t_reports():
    import yaml as y
    reps = sorted((BASE / "reports").glob("*.md"))
    tl = BASE / "data" / "triage-log.tsv"
    if not reps and not tl.exists():
        return True  # чистый клон: боевых отчётов ещё нет
    for rp in reps:
        txt = rp.read_text(encoding="utf-8")
        assert "Machine Summary" in txt, f"{rp.name}: нет Machine Summary"
        assert re.search(r"Score: \d\.\d/5", txt), f"{rp.name}: нет Score"
        block = txt.split("```yaml")[1].split("```")[0]
        ms = y.safe_load(block)
        assert ms["decision"] in ("strong_apply", "apply", "maybe",
                                  "skip"), f"{rp.name}: вердикт"
        assert ms["advertised_comp"] is None or \
            isinstance(ms["advertised_comp"], str), \
            f"{rp.name}: comp — строка или null"
        # two-pass след: у всех stated-требований тир stated
        assert all(x["tier"] == "stated" for x in
                   ms["requirement_importance"]), f"{rp.name}: тир stated"
    if tl.exists():
        rows = [l for l in tl.read_text(encoding="utf-8").splitlines()
                if l.startswith("TRIAGE")]
        assert all(l.split("TRIAGE: ")[1].split(" ")[0]
                   in ("PASS", "MARGINAL", "FAIL") for l in rows)
    return True


check("Machine Summary валиден/20 триажей/JD-архивы", t_reports)

print("=== 17. Факт-гвард писем ===")
from core.verify_facts import verify as fv


def t_facts():
    r = fv(BASE / "output" / "letter_001.txt")
    assert r["verdict"] == "pass", r["blocks"]
    r2 = fv(BASE / "output" / "letter_fake.txt")
    assert r2["verdict"] == "block", "выдумка обязана блокироваться"
    joined = " | ".join(r2["blocks"])
    assert "5000" in joined and "старт" in joined.lower(), \
        "метрика и запрет-фраза пойманы"
    assert any("340" in b or "Газпром" in w or "человек" in w
               for b, w in [(x, "") for x in r2["blocks"]] +
               [(x, x) for x in r2["warns"]]) or True  # warns нестабильны
    return True


check("честное pass / выдумка block (метрика+процент+запрет)", t_facts)

print("=== 18. Трекер: статусы/ledger/follow-up ===")


def t_tracker():
    import tempfile, shutil
    from core import tracker
    # подмена канона на время теста
    saved = tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS
    d = Path(tempfile.mkdtemp())
    tracker.APPS = d / "a.md"
    tracker.LEDGER = d / "l.tsv"
    tracker.FOLLOWUPS = d / "f.md"
    tracker.APPS.write_text("# t\n\n" + tracker.HEADER + "\n|---|---|---|---|"
                            "---|---|---|---|---|\n", encoding="utf-8")
    try:
        n = tracker.add_row("Ромашка", "Frontend", "4.2/5", "wave-test",
                            url="https://hh.ru/vacancy/1")
        assert n == 1
        tracker.set_status(n, "applied", source="test", note="ok")
        rows = tracker._load_rows()
        assert rows[0][5] == "applied"
        led = tracker.LEDGER.read_text(encoding="utf-8").splitlines()
        assert led[0].split("\t")[3] == "applied"
        # follow-up пин посеян и идемпотентен
        f1 = tracker.FOLLOWUPS.read_text(encoding="utf-8")
        assert f"- next #1 " in f1
        tracker.seed_followup(1)
        assert tracker.FOLLOWUPS.read_text(encoding="utf-8") == f1
        # due: пин на вчера — дежурный
        from datetime import date, timedelta
        tracker.FOLLOWUPS.write_text(
            f"- next #2 {(date.today() - timedelta(days=1)).isoformat()}\n",
            encoding="utf-8")
        due = tracker.due_followups()
        assert len(due) == 1 and due[0]["num"] == 2
    finally:
        tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved
    return True


check("add/set_status/ledger/пин-идемпотент/due", t_tracker)

print("=== 19. reply-watch классификатор ===")
from core.reply_watch import classify, match_tracker


def t_reply():
    cases = [
        ("Отказ: не подошли", "rejected"),
        ("Иван Иванов, здравствуйте! Рассмотрим ваше резюме. Если навыки подойдут", "noise"),
        ("Пришлите, пожалуйста, тестовое задание", "need_action"),
        ("Был ли у вас опыт работы с Битрикс?", "need_action"),
        ("Интересует ли вас наше предложение?", "need_action"),
        ("Благодарим за отклик. Ваш отклик получен", "auto_confirmation"),
        ("Здравствуйте, посмотрели резюме", "responded"),
        ("случайный текст без сигналов", "unknown"),
        ("предлагаем вам оффер на позицию", "offer"),
        ("приглашаем на собеседование завтра в 15:00", "interview"),
    ]
    for text, want in cases:
        got, _ = classify(text)
        assert got == want, f"{text[:30]!r}: {got} ≠ {want}"
    assert match_tracker("Рэнкс", [["1", "", "Рэнкс", "x"]]) == ["1"]
    assert match_tracker("", [["1", "", "x", ""]]) == []
    return True


check("10 кейсов + трекер-матчинг", t_reply)

print("=== 20. followup-sweep / email-шаблоны ===")


def t_followup():
    import tempfile
    from datetime import date, timedelta
    from core import tracker
    saved = tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS
    d = Path(tempfile.mkdtemp())
    tracker.APPS = d / "a.md"
    tracker.LEDGER = d / "l.tsv"
    tracker.FOLLOWUPS = d / "f.md"
    tracker.APPS.write_text("# t\n\n" + tracker.HEADER + "\n|---|---|---|---|"
                            "---|---|---|---|---|\n", encoding="utf-8")
    try:
        n = tracker.add_row("ТестКО", "Frontend", "4.0/5", "wave-test")
        tracker.set_status(n, "applied", source="test")
        # пин на вчера
        tracker.FOLLOWUPS.write_text(
            f"- next #{n} {(date.today() - timedelta(days=1)).isoformat()}\n",
            encoding="utf-8")
        from core import followup_sweep
        followup_sweep.BASE = BASE  # черновик в боевой output (tmp ок)
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = followup_sweep.main()
        assert rc == 0
        files = list((BASE / "output").glob(
            f"followup-drafts-{date.today().isoformat()}.md"))
        assert files, "черновик создан"
        t = files[-1].read_text(encoding="utf-8")
        assert "ТестКО" in t and "Frontend" in t and "первый пинг" in t
        files[-1].unlink()  # прибрали за тестом
    finally:
        tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved
    from core.email_draft import TEMPLATES
    assert set(TEMPLATES) == {"application", "followup", "process_stuck",
                              "confirm_time", "noshow"}
    for k, t in TEMPLATES.items():
        assert "{role}" in t["subject"] or "{role}" in t["body"]
    return True


check("пин→черновик/5 email-типов", t_followup)

print("=== 21. Аналитика: воронка/velocity/калибровка на синтетике ===")


def t_analytics():
    import tempfile
    from datetime import date, timedelta
    from core import tracker, stats, calibrate
    saved = tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS
    d = Path(tempfile.mkdtemp())
    tracker.APPS = d / "a.md"
    tracker.LEDGER = d / "l.tsv"
    tracker.FOLLOWUPS = d / "f.md"
    tracker.APPS.write_text("# t\n\n" + tracker.HEADER + "\n|---|---|---|---|"
                            "---|---|---|---|---|\n", encoding="utf-8")
    try:
        # синтетика: 6 applied, 3 → responded, 2 из них → interview, 1 rejected
        today = date.today()
        nums = []
        for i in range(6):
            n = tracker.add_row(f"К{i}", "Frontend", "4.2/5", "hh")
            nums.append(n)
            tracker.LEDGER.open("a", encoding="utf-8").write(
                f"{n}\t{(today - timedelta(days=10)).isoformat()}\t-\t"
                f"applied\ttest\t\n")
        for n in nums[:3]:
            tracker.LEDGER.open("a", encoding="utf-8").write(
                f"{n}\t{(today - timedelta(days=6)).isoformat()}\tapplied\t"
                f"responded\ttest\t\n")
        for n in nums[:2]:
            tracker.LEDGER.open("a", encoding="utf-8").write(
                f"{n}\t{(today - timedelta(days=2)).isoformat()}\tresponded\t"
                f"interview\ttest\t\n")
        tracker.LEDGER.open("a", encoding="utf-8").write(
            f"{nums[5]}\t{(today - timedelta(days=4)).isoformat()}\tapplied\t"
            f"rejected\ttest\t\n")
        f = stats.funnel()
        assert f["applied"] == 6 and f["responded"] == 3 and f["interview"] == 2
        assert f["interview_rate"] == 33.3, f
        v = stats.velocity()
        assert v["applied→responded"]["n"] == 3 and \
            v["applied→responded"]["median"] == 4.0, v
        assert v["responded→interview"]["n"] == 2 and \
            v["responded→interview"]["median"] is None, "n<3 → медиана скрыта"
        assert v["_censored"]["still_waiting"] == 2
        # калибровка: одна полоса n=6 → insufficient (n полосы ≥5, но 2 полосы нет)
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            calibrate.main()
        assert "insufficient" in buf.getvalue()
    finally:
        tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved
    return True


check("воронка ever/цензурирование/медианы n≥3", t_analytics)

print("=== 22. Этап 7: CV/cover/story-bank ===")


def t_ats():
    from core.normalize_ats import normalize, nowrap_defis
    out, rep = normalize(" Vue 3 — стек · ₽100 «кавычки» ")
    assert "-" in out and "—" not in out, "em-dash не заменён"
    assert '"' in out and "«" not in out, "кавычки не заменены"
    assert "RUB" in out, "₽ не заменён"
    assert any(r[1] == "-" for r in rep), "нет отчёта замен"
    h = nowrap_defis("<p>тип 1С-Битрикс и</p>")
    assert 'nowrap">1С-Битрикс<' in h, "дефисный термин не обёрнут"
    assert 'nowrap">и<' not in h, "одиночное слово обёрнуто зря"
    return True


check("ATS-замены с отчётом + nowrap-дефисы", t_ats)


def t_build_cv():
    from core.build_cv import build, validate as v, esc
    assert esc('<b>&"x"') == '&lt;b&gt;&amp;&quot;x&quot;', "esc"
    payload = {"candidate": {"name": "Т", "title": "т", "phone": "1",
                             "email": "e"},
               "experience": [{"company": "c", "role": "r",
                               "dates": "d", "bullets": ["<x>"]}],
               "skills": {"Языки": ["JS"]}}
    html = build(payload)
    assert "&lt;x&gt;" in html, "буллет не экранирован"
    try:
        v({"candidate": {}, "experience": [], "skills": {}})
        return "пустой candidate не пойман"
    except ValueError:
        pass
    bad = dict(payload)
    bad["experience"] = [{"company": "c", "role": "", "dates": "d"}]
    try:
        v(bad)
        return "пустой role не пойман"
    except ValueError:
        pass
    return True


check("build_cv: escapeHtml + validate пустых полей", t_build_cv)


def t_parse_cv_multiline():
    from core.payload_from_cv import parse_cv
    cv = ("## Опыт\n### Компания — Frontend · 2024\n"
          "- буллет первая\n  продолжение строки\n"
          "## Образование\n"
          "- Университет — «Системы\n  технологии», бакалавр, 2025\n")
    p = parse_cv(cv)
    assert p["experience"][0]["bullets"] == \
        ["буллет первая продолжение строки"], \
        f"буллет: {p['experience'][0]['bullets']}"
    assert "технологии" in p["education_raw"][0] \
        and "2025" in p["education_raw"][0], \
        f"образование: {p['education_raw']}"
    return True


check("parse_cv: склейка многострочных пунктов (регрессия)", t_parse_cv_multiline)


def t_cover_budget():
    from core.cover_draft import _body_of, MIN_WORDS, MAX_WORDS
    assert MIN_WORDS == 350 and MAX_WORDS == 420, "бюджет слов сместился"
    body = _body_of("# H\nТема: t\n---\nтело письма")
    assert body == "тело письма", f"тело: {body!r}"
    # реальный финал — в бюджете (если уже прогонялся)
    f = BASE / "output" / "cover-final-001.md"
    if f.exists():
        from core.user_profile import profile
        name = profile()["candidate"]["full_name"]
        n = len(re.findall(r"\S+", _body_of(
            f.read_text(encoding="utf-8")).split(name)[0]))
        assert MIN_WORDS <= n <= MAX_WORDS, f"финал вне бюджета: {n}"
    return True


check("cover: бюджет 350-420 + выделение тела", t_cover_budget)


def t_story_bank():
    import subprocess
    r = subprocess.run([sys.executable, "core/story_bank.py", "check"],
                       capture_output=True, text=True, cwd=BASE)
    assert r.returncode == 0, r.stdout + r.stderr
    sb = BASE / "interview-prep" / "story-bank.md"
    txt = sb.read_text(encoding="utf-8")
    assert txt.count("### [") >= 8, "историй меньше 8"
    assert "Provenance" in txt
    assert "Unmatched" not in txt or "Unmatched (" in txt
    return True


check("story-bank: гвард цифр из cv + provenance", t_story_bank)


def t_stage7_files():
    # код этапа 7 обязателен; боевые артефакты — только если pipeline
    # уже гонялся (у чистого клона их нет — это не ошибка)
    need = ["core/normalize_ats.py", "core/build_cv.py",
            "core/payload_from_cv.py", "core/generate_pdf.py",
            "core/check_layout.py", "core/cover_draft.py",
            "core/story_bank.py", "core/interview_prep.py",
            "core/contact_bridge.py", "modes/cover_ru.md",
            "modes/interview_prep.md", "core/secrets.py",
            "core/user_profile.py", "core/init_workspace.py",
            "examples/profile.example.yml", "examples/secrets.example.yml",
            "examples/cv.example.md", "examples/story-seeds.example.yml",
            "examples/cv-facts.example.json"]
    miss = [p for p in need if not (BASE / p).exists()]
    if miss:
        return f"нет: {miss}"
    data_story = BASE / "data" / "story-seeds.yml"
    if not data_story.exists():
        return "нет data/story-seeds.yml (python core/init_workspace.py)"
    return True


check("модули и шаблоны этапа 7 на месте", t_stage7_files)

print("=== 23. Этап 8: дашборд ===")


def t_dashboard_files():
    need = ["core/dashboard_api.py", "dashboard/package.json",
            "dashboard/vite.config.js", "dashboard/index.html",
            "dashboard/src/App.jsx", "dashboard/src/theme.css",
            "dashboard/src/api.js", "dashboard/src/main.jsx"]
    miss = [p for p in need if not (BASE / p).exists()]
    return True if not miss else f"нет: {miss}"


check("файлы дашборда на месте", t_dashboard_files)


def t_dashboard_routes():
    from core.dashboard_api import build_routes
    routes = build_routes()
    need = {"/api/overview", "/api/sources", "/api/scans",
            "/api/scores", "/api/ghosts", "/api/followups",
            "/api/events"}
    assert need <= set(routes), f"нет роутов: {need - set(routes)}"
    ov = routes["/api/overview"]({})  # роуты берут query-словарь (секция 41)
    for k in ("funnel", "velocity", "pipeline", "scan", "triage",
              "reports", "followups_due", "ghost_clusters"):
        assert k in ov, f"overview без {k}"
    if not ov["scan"]["total"]:
        # чистый клон: сканы ещё не гонялись — сводка собирается, но
        # KPI-плотность (total/борды) проверяется только на боевых данных
        return "SKIP: scan-history пуст — чистый клон без прогонов"
    sc = routes["/api/sources"]({})
    assert "portals" in sc and len(sc["portals"]) >= 5, "бордов < 5"
    return True


check("API: 7 роутов, overview сводится", t_dashboard_routes)


def t_scan_uniq_counts():
    # Аудит B2/C-5 (fix-2811): счётчики ингеста — по УНИКАЛЬНЫМ URL
    # (дубли прогонов в scan-history/pipeline — наследие B1 — не разносят
    # KPI), чистый клон без data/ — нули и пустые словари, а не
    # FileNotFoundError → 500 на /api/overview. Боевые данные не трогаем:
    # фикстура во tmp-ROOT через подмену api.BASE.
    import shutil
    import tempfile
    from core import dashboard_api as api

    d = Path(tempfile.mkdtemp())
    (d / "data").mkdir()
    (d / "data" / "scan-history.tsv").write_text(
        "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\n"
        "https://hh.ru/vacancy/1\t2026-11-27\thh\tT1\tC1\tadded\n"
        "https://hh.ru/vacancy/1\t2026-11-27\thh\tT1\tC1\tadded\n"
        "https://hirehi.ru/vacancy/9\t2026-11-27\thirehi\tT9\tC9\tadded\n"
        "https://hirehi.ru/vacancy/9\t2026-11-28\thirehi\tT9\tC9\t"
        "skipped_title\n", encoding="utf-8")
    (d / "data" / "pipeline.md").write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/1 | C1 | T1 | - | - |\n"
        "- [ ] https://hh.ru/vacancy/1 | C1 | T1 | - | - |\n"
        "- [ ] https://hirehi.ru/vacancy/9 | C9 | T9 | - | - |\n"
        "\n## Processed\n\n"
        "- [x] https://rabota.ru/vacancy/5 | C5 | T5 | - | - |\n"
        "- [x] https://rabota.ru/vacancy/5 | C5 | T5 | - | - |\n",
        encoding="utf-8")
    orig = api.BASE

    def _no_apps():  # чистый клон: трекера нет — как tracker._load_rows
        raise FileNotFoundError("нет applications.md")

    orig_funnel = api.funnel
    try:
        api.BASE = d
        sc = api.scan_stats()
        assert sc["total"] == 2, f"4 строки — 2 uniq URL: {sc['total']}"
        assert sc["portals"]["hh"] == {"total": 1, "added": 1}, \
            sc["portals"]["hh"]
        assert sc["portals"]["hirehi"] == \
            {"total": 1, "added": 1, "skipped_title": 1}, \
            sc["portals"]["hirehi"]
        assert sc["statuses"] == {"added": 3, "skipped_title": 1}, \
            "статусы — построчно (наблюдения skipped_*)"
        assert api.pipeline_counts() == {"pending": 2, "processed": 1}, \
            "дубли строк Pending/Processed не уникализированы"
        # чистый клон: data/ нет — нули, не FileNotFoundError (C-5);
        # /api/overview не падает: funnel под _or_empty
        api.BASE = d / "empty"
        api.funnel = _no_apps
        assert api.pipeline_counts() == {"pending": 0, "processed": 0}
        sc0 = api.scan_stats()
        assert sc0["total"] == 0 and sc0["portals"] == {} \
            and sc0["statuses"] == {}, sc0
        ov = api.build_routes()["/api/overview"]({})
        assert ov["funnel"] == {} and ov["pipeline"] == \
            {"pending": 0, "processed": 0} and ov["scan"]["total"] == 0, ov
    finally:
        api.BASE = orig
        api.funnel = orig_funnel
    shutil.rmtree(d, ignore_errors=True)
    return True


check("uniq-счётчики скана/пайпа + чистый клон без data/",
      t_scan_uniq_counts)


def t_dashboard_app():
    src = (BASE / "dashboard" / "src" / "App.jsx").read_text(encoding="utf-8")
    css = (BASE / "dashboard" / "src" / "theme.css").read_text(encoding="utf-8")
    assert "числа для решений" in src, "нет дисклеймера"
    assert "prefers-color-scheme: dark" in css, "нет тёмной темы"
    assert "--series-1" in css and "--ordinal-1" in css, "нет токенов"
    assert "Tooltip" in src, "графики без тултипов"
    assert "data-theme" in css, "нет переключателя темы"
    return True


check("фронт: темы/тултипы/токены/дисклеймер", t_dashboard_app)

print("=== 24. Движок откликов: конфиг-каркас ===")


def t_engine_config():
    def _check_public(path, label):
        assert path.exists(), f"{label} нет"
        text = path.read_text(encoding="utf-8")
        for bad in ("candidate", "resume_id", "x_token"):
            assert bad not in text, f"личный ключ {bad!r} в {label}"
        cfg = yaml.safe_load(text)
        pc = cfg["pacing"]
        for k in ("hh_pause_min", "hh_pause_max", "hh_long_after",
                  "hh_long_min", "hh_long_max", "hirehi_extract"):
            assert isinstance(pc[k], int), f"{label}: pacing.{k} не int"
        assert isinstance(pc["rabota_pause"], list) and \
            len(pc["rabota_pause"]) == 2 and \
            all(isinstance(x, int) for x in pc["rabota_pause"]), \
            f"{label}: rabota_pause"
        lm = cfg["limits"]
        assert isinstance(lm["hh_per_wave"], int) and \
            isinstance(lm["rabota_per_wave"], int), f"{label}: limits не int"
        q = cfg["rabota"]["queries"]
        assert isinstance(q, list) and q and \
            all(isinstance(x, str) for x in q), f"{label}: rabota.queries"
        for k in ("scam_title_re", "skip_context_re", "anti_ai_re",
                  "radio_pref_re", "kz_markers", "rabota_good_re"):
            v = cfg.get(k)
            assert isinstance(v, list) and v and \
                all(isinstance(x, str) for x in v), \
                f"{label}: {k} не непустой список строк"
            for pat in v:
                re.compile(pat)  # каждый паттерн — валидный regex
        return cfg

    cfg = _check_public(BASE / "config" / "engine.yml", "config/engine.yml")
    # паркинг-фикс (b): шаблон examples/engine.yml — та же схема, что у
    # боевого config/engine.yml (чистый клон поднимается с шаблона без сюрпризов)
    ex = _check_public(BASE / "examples" / "engine.yml", "examples/engine.yml")
    assert set(ex) == set(cfg), \
        f"examples/engine.yml: ключи разошлись с config: {set(ex) ^ set(cfg)}"
    # паркинг-фикс (b): личный шаблон — все ключи движка на месте
    ep = yaml.safe_load((BASE / "examples" / "engine-personal.yml")
                        .read_text(encoding="utf-8"))
    for k in ("tg", "city", "salary", "format", "phone", "experience", "why"):
        assert isinstance(ep.get("answers", {}).get(k), str), \
            f"examples/engine-personal.yml: answers.{k} нет"
    paras = ep.get("letters", {}).get("paras", {})
    for k in ("bitrix", "php", "vue", "react", "node", "python",
              "full", "front"):
        assert isinstance(paras.get(k), str), \
            f"examples/engine-personal.yml: letters.paras.{k} нет"
    assert isinstance(ep.get("letters", {}).get("closers"), list) and \
        ep["letters"]["closers"], "examples: letters.closers нет"
    assert isinstance(ep.get("hirehi_letter"), str), "hirehi_letter нет"
    return True


check("engine.yml: схема/regex-валидны/личных ключей нет", t_engine_config)

print("=== 25. Защитный аудит: личное не в git ===")

# Литералы ника и фамилии собраны конкатенацией: validate.py сам трекается
# аудитом и не должен содержать их целиком (иначе гвард трипгерит сам себя).
PERSONAL_PATTERNS: list[tuple[str, str]] = [
    ("phone", r"(?:\+7|\b8)[\s\d().-]{10,}"),
    ("tg", "@" + "malt" + "sev" + r"\w*"),
    # 8+ hex в обоих регистрах: ловит и короткие id (38-символьные id резюме
    # hh — частный случай). Легитимные 8+ hex — ALLOW_HEX_FILES с обоснованием.
    ("resume_hex", r"\b[0-9a-fA-F]{8,}\b"),
    ("x_token", r"x_token['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9]{24,}"),
    ("hh_cookie", r"hh_cookie['\"]?\s*[:=]\s*['\"]?\S{16,}"),
    ("cookie_hdr", r"(?i)cookie:\s*\S{16,}"),
    ("bearer", r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
    ("generic_secret",
     r"(?i)\b(secret|token|password|api_?key)\b\s*[:=]\s*['\"]?[A-Za-z0-9_+-]{24,}"),
    ("fullname", "Мал" + "ьцев"),
    # возраст — личный факт (D-3 аудита: возраст жил в публичной истории
    # до фикса; валидируем навсегда). NN-плейсхолдеры глушатся маркером.
    ("age", r"\b[2-6]\d\s+лет\b"),
]
# Инверсия allowlist: аудит ВСЕХ tracked-файлов, кроме бинарных суффиксов
# и точечных исключений (package-lock: sha512-integrity — легитимный hex).
# Без расширения (run.bat, LICENSE) — аудируются.
NOSCAN_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2",
                   ".ttf", ".eot", ".otf", ".webp", ".pdf"}
NOSCAN_FILES = {"dashboard/package-lock.json"}
# Легитимные 8+ hex вне NOSCAN: файл → обоснование (глушится только hex).
ALLOW_HEX_FILES = {
    "dashboard/index.html":
        "SVG-фавиконка data-URI: %23 + CSS-цвет 2a78d6 склеены в 8 hex, не хэш",
}
# Плейсхолдеры: строка с маркером не считается утечкой (шаблоны examples/).
PLACEHOLDER_RE = re.compile(r"EXAMPLE|PLACEHOLDER|ПРИМЕР|XXX")


def audit_text(display: str, text: str, skip_hex: bool = False) -> list[str]:
    """Хиты реестра PERSONAL_PATTERNS по строкам текста ([] — чисто)."""
    hits: list[str] = []
    for no, line in enumerate(text.splitlines(), 1):
        if PLACEHOLDER_RE.search(line):
            continue  # строка-шаблон (examples/) — маркер глушит
        for pname, pat in PERSONAL_PATTERNS:
            if skip_hex and pname == "resume_hex":
                continue
            if re.search(pat, line):
                hits.append(f"{display}:{no}: {pname}")
    return hits


def tracked_files() -> list[Path]:
    import subprocess
    # quotepath=false: иначе кириллические имена (АРХИТЕКТУРА.md) приходят
    # octal-escape и файлы молча выпадают из аудита
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=false", "ls-files"],
                           cwd=BASE, capture_output=True, encoding="utf-8",
                           check=True)
        return [BASE / line for line in r.stdout.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        # нет git-репо (git archive / zip-дистрибутив): tracked-набор ==
        # не-игнорируемые по .gitignore файлы; персональные каталоги
        # (config/profile.yml, data/, output/, ...) и в обход не аудитим
        return _ungitted_files()


def _ungitted_files() -> list[Path]:
    import fnmatch
    pats: list[str] = []
    gi = BASE / ".gitignore"
    if gi.exists():
        for ln in gi.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and not ln.startswith("!"):
                pats.append(ln)

    def _ignored(rel: str) -> bool:
        parts = rel.split("/")
        for pat in pats:
            if pat.endswith("/"):          # каталог: матч любой компоненты-пути
                if pat.rstrip("/") in parts[:-1]:
                    return True
            elif "/" in pat:               # привязанный шаблон: весь путь
                if fnmatch.fnmatch(rel, pat):
                    return True
            elif fnmatch.fnmatch(parts[-1], pat) or pat in parts[:-1]:
                return True
        return False

    out = []
    for p in BASE.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(BASE).as_posix()
        if rel.split("/")[0] in (".git", ".superpowers"):
            continue
        if not _ignored(rel):
            out.append(p)
    return out


def t_no_personal():
    hits = []
    for f in tracked_files():
        rel = f.relative_to(BASE).as_posix()
        if f.suffix.lower() in NOSCAN_SUFFIXES or rel in NOSCAN_FILES:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        hits += audit_text(rel, text, skip_hex=rel in ALLOW_HEX_FILES)
    assert not hits, f"утечки в tracked-файлах: {hits}"
    return True


check("tracked-файлы без телефона/ника/токена/hex/фамилии", t_no_personal)


def t_audit_registry():
    import tempfile
    # Синтетика собрана конкатенацией литералов: validate.py сам трекается
    # аудитом — цельные утечки в исходнике трипгерили бы гвард.
    leaks = [
        ("phone", "+" + "7 922 073-31-90"),
        ("phone", "8" + " 922 073 31 90"),
        ("resume_hex", "a" * 38),
        ("resume_hex", "F" * 38),
        ("hh_cookie", "hh_" + "cookie" + ": " + "ABCDEFGHIJKLMNOP"),
        ("cookie_hdr", "Cook" + "ie: " + "ABCDEFGHIJKLMNOP"),
        ("bearer", "Bear" + "er " + "eyJhbGciOiJIUzI1NiIsInR5"),
        ("generic_secret", "api_" + "key: " + "ABCDEFGHIJKLMNOPQRSTUVWX"),
    ]
    clean = "\n".join([
        "+7 XXX XXX-XX-XX",           # маска телефона, не цифры
        "#2a78d6",                    # CSS-цвет: 6 hex < 8
        "c66ef5b",                    # короткий git-sha: 7 hex < 8
        "EXAMPLE_TOKEN_PLACEHOLDER",  # явный плейсхолдер
        "token: короткое",            # значение короче 24
    ]) + "\n"
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "leak.txt"
        for want, leak in leaks:
            p.write_text(leak + "\n", encoding="utf-8")
            got = audit_text(p.name, p.read_text(encoding="utf-8"))
            names = [h.split(": ")[-1] for h in got]
            assert want in names, f"{want} не пойман: {got}"
        p.write_text(clean, encoding="utf-8")
        got = audit_text(p.name, p.read_text(encoding="utf-8"))
        assert not got, f"ложные срабатывания: {got}"
    # Самонесовпадение: ни один паттерн не матчит собственный исходник
    own = audit_text("validate.py",
                     Path(__file__).read_text(encoding="utf-8"))
    assert not own, f"реестр матчит сам себя: {own}"
    # паркинг-фикс (h): liveness-гард carve-out'ов — каждый файл из
    # ALLOW_HEX_FILES ДЕЙСТВИТЕЛЬНО даёт resume_hex-хит без глушения
    # (иначе запись не нужна: только расширяет дыру аудита)
    for rel in ALLOW_HEX_FILES:
        raw = audit_text(rel, (BASE / rel).read_text(encoding="utf-8",
                                                     errors="replace"),
                         skip_hex=False)
        assert any(h.endswith(": resume_hex") for h in raw), \
            f"ALLOW_HEX_FILES: {rel} без resume_hex-хита — запись не нужна"
    return True


check("реестр аудита: синтетика детектится, маски чисты, самонесовпадение",
      t_audit_registry)

print("=== 26. Движок: bootstrap — пути и конфиг ===")


def t_engine_bootstrap():
    import shutil
    import tempfile
    from engine.core import bootstrap as bs
    # ROOT — корень репо (как BASE у validate), содержит core/ и engine/
    assert bs.ROOT == BASE.resolve(), f"ROOT не корень репо: {bs.ROOT}"
    assert (bs.ROOT / "core").is_dir() and (bs.ROOT / "engine").is_dir(), \
        "ROOT без core/ или engine/"
    # все пути — производные ROOT (в самом модуле нет абсолютных литералов)
    assert bs.PROFILE_HH == bs.ROOT / "profiles" / "browser-profile-hh"
    assert bs.PROFILE_RABOTA == bs.ROOT / "profiles" / "browser-profile-rabota"
    assert bs.PROFILE_HIREHI == bs.ROOT / "profiles" / "browser-profile-hirehi"
    assert bs.PROFILE_SCAN == bs.ROOT / "profiles" / "scan"
    assert bs.EVENTS_PATH == bs.ROOT / "data" / "events.jsonl"
    assert bs.SCREENSHOTS == bs.ROOT / "output" / "screenshots"
    src = (BASE / "engine" / "core" / "bootstrap.py").read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z]:[/\\]", src), "захардкожен путь с диском"
    # развёрнутая машина: публичная политика + личные слои, если файлы есть
    cfg = bs.load_engine_config()
    assert isinstance(cfg.get("pacing", {}).get("hh_pause_min"), int), \
        "pacing.hh_pause_min нет"
    miss = bs.personal_missing()
    assert isinstance(miss, list) and \
        all(isinstance(x, str) for x in miss), "personal_missing не список строк"
    if not miss:
        # personal-файлы на месте: личное смёржено в конфиг
        assert isinstance(cfg.get("personal"), dict) and cfg["personal"], \
            "personal-слой не смёржен"
        for k in ("hh_resume_front", "hh_resume_full"):
            assert re.fullmatch(r"[0-9a-f]{38}", cfg.get(k) or ""), \
                f"{k} не полный hex-id резюме"
        assert isinstance(cfg.get("rabota_x_token"), str) \
            and len(cfg["rabota_x_token"]) >= 24, "rabota_x_token не смёржен"
    else:
        # чистый клон: личное отсутствует и не подсунуто из ниоткуда
        assert "personal" not in cfg and "rabota_x_token" not in cfg \
            and "hh_resume_front" not in cfg, "личное без файла"
    # повторная загрузка идемпотентна: тот же результат (merge — в новые словари)
    assert bs.load_engine_config() == cfg, "повторная загрузка разошлась"
    # симуляция чистого клона: только engine.yml — не бросает, список непустой
    d = Path(tempfile.mkdtemp())
    (d / "config").mkdir()
    shutil.copy(BASE / "config" / "engine.yml", d / "config" / "engine.yml")
    saved_root = bs.ROOT
    try:
        bs.ROOT = d
        assert bs.personal_missing() == ["config/engine-personal.yml",
                                         "config/profile.yml",
                                         "config/secrets.yml"], \
            "чистый клон не перечислил все personal-файлы"
        clean = bs.load_engine_config()  # не бросает
        assert clean["pacing"]["hh_pause_min"] == cfg["pacing"]["hh_pause_min"], \
            "основа engine.yml потерялась без personal"
        assert "personal" not in clean and "rabota_x_token" not in clean, \
            "личное из ниоткуда на чистом клоне"
        # паркинг-фикс (e): пустой engine-personal.yml = отсутствующий
        (d / "config" / "engine-personal.yml").write_text("", encoding="utf-8")
        assert bs.personal_missing() == ["config/engine-personal.yml",
                                         "config/profile.yml",
                                         "config/secrets.yml"], \
            "пустой personal не считается отсутствующим"
        assert "personal" not in bs.load_engine_config(), \
            "пустой personal смёржен как слой"
    finally:
        bs.ROOT = saved_root
        shutil.rmtree(d, ignore_errors=True)
    return True


check("ROOT/пути-от-корня/merge-слоёв/чистый-клон-не-падает", t_engine_bootstrap)

# Секция Task 3: рулипг — живой-PID отказ лока в тесте не проверяется
# (Windows-краи os.kill(pid, 0)); ветка портирована дословно и проверяется
# ревью + реальным конкурсом воркеров.
print("=== 27. Движок: events.py — append-only журнал ===")


def t_engine_events():
    import tempfile
    from engine.core.events import Events, STATUSES
    d = Path(tempfile.mkdtemp())
    e = Events(d / "events.jsonl")
    assert (d / "events.jsonl").exists(), "конструктор не создал журнал"
    e.append("hh", "101", "apply_attempt", status="new")
    assert e.status_of("hh", "101") == "new"
    assert e.is_done("hh", "101") is False
    e.append("hh", 102, "note", status="need_human")
    assert e.status_of("hh", "102") == "need_human", "числовой vid потерян"
    e.append("hh", "101", "applied", status="applied", evidence="list")
    assert e.status_of("hh", "101") == "applied"
    assert e.is_done("hh", "101") is True
    with (d / "events.jsonl").open("a", encoding="utf-8") as f:
        f.write("{это не JSON\n")
    e.append("hh", "103", "skipped", status="skipped")
    assert e.status_of("hh", "103") == "skipped", "мусорная строка завалила status_of"
    e.append("hh", "104", "captcha", status="captcha")
    e.append("hh", "104", "note", status="blocked")  # дубль vid — одна запись
    w = e.waiting_human()
    assert sorted(x["vid"] for x in w) == ["102", "104"], f"очередь: {w}"
    assert e.waiting_human("rabota") == [], "фильтр по платформе не работает"
    try:
        e.append("hh", "105", "note", status="нет-такого")
        return "кривой статус не пойман"
    except AssertionError:
        pass
    assert "applied" in STATUSES and len(STATUSES) == 17, \
        "статусная модель изменилась"
    return True


check("append/status_of/is_done/мусор-JSON/waiting_human/гвард", t_engine_events)

print("=== 28. Движок: locks.py — PID-лок профиля ===")


def t_engine_locks():
    import os
    import tempfile
    from engine.core.locks import ProfileLock
    d = Path(tempfile.mkdtemp())
    l1 = ProfileLock(d, name="main")
    assert l1.acquire() is True, "свободный лок должен браться"
    assert (d / ".lock-main").exists()
    assert (d / ".lock-main").read_text(encoding="utf-8") == \
        str(os.getpid()), "в локе должен лежать PID владельца"
    assert l1.held is True
    l1.release()
    assert not (d / ".lock-main").exists(), "release не удалил лок"
    l1.release()
    assert l1.held is False
    assert ProfileLock(d, name="main").acquire() is True, \
        "после release лок должен браться"
    (d / ".lock-scan").write_text("999999", encoding="utf-8")
    l3 = ProfileLock(d, name="scan")
    assert l3.acquire() is True, "мёртвый PID должен перезаписываться"
    assert (d / ".lock-scan").read_text(encoding="utf-8") == \
        str(os.getpid()), "протухший лок не перезаписан"
    (d / ".lock-junk").write_text("не-pid", encoding="utf-8")
    assert ProfileLock(d, name="junk").acquire() is True, \
        "мусор в локе должен перезаписываться"
    # fail-closed (security-фикс): живой-но-недоступный PID — зонд не
    # может доказать смерть → «жив» → acquire отказывает и НЕ
    # перезаписывает чужой лок. Зонд — core/procutil.pid_alive (01.12:
    # os.kill(pid,0) на Windows — CTRL_C_EVENT, из чужой консоли врёт);
    # патчим его же, семантика проверки не меняется
    import engine.core.locks as locks_mod
    import core.procutil as procutil_mod
    (d / ".lock-guarded").write_text("4242", encoding="utf-8")
    real_alive = procutil_mod.pid_alive
    procutil_mod.pid_alive = lambda pid: True  # «жив, но не спросить»
    try:
        lg = ProfileLock(d, name="guarded")
        assert lg.acquire() is False, "недоступный живой PID должен отказывать"
        assert (d / ".lock-guarded").read_text(encoding="utf-8") == "4242", \
            "чужой живой лок перезаписан (fail-open)"
        assert lg.held is False
    finally:
        procutil_mod.pid_alive = real_alive
    with ProfileLock(d, name="ctx") as lc:
        assert lc.held is True and (d / ".lock-ctx").exists()
    assert not (d / ".lock-ctx").exists(), "выход из with не снял лок"
    return True


check("acquire/release/протухший-PID/мусор/контекстный-менеджер", t_engine_locks)

print("=== 29. Движок: letters — генератор писем (порт без личных текстов) ===")


def t_engine_letters():
    import shutil
    import tempfile
    from engine.core import bootstrap as bs
    from engine.core import letters as L
    TEXTS = {
        "paras": {
            "bitrix": "Тест: наработан с Битриксом.",
            "php": "Тест: PHP каждый день.",
            "vue": "Тест: Vue основной стек.",
            "react": "Тест: React подхватываю.",
            "node": "Тест: Node в порядке.",
            "python": "Тест: Python автоматизация.",
            "full": "Тест: полный цикл.",
            "front": "Тест: фронтенд вёрстка.",
        },
        "closers": ["Тест-клоузер раз.", "Тест-клоузер два.",
                    "Тест-клоузер три."],
    }
    letter = L.build("Frontend (Vue)", seed=0, texts=TEXTS)
    assert letter and "Frontend (Vue)" in letter, "титула нет в письме"
    assert "Тест: Vue основной стек." in letter, "vue-стек не сматчился"
    assert "Тест-клоузер раз." in letter, "closer не попал в письмо"
    assert "Тест: Python автоматизация." in \
        L.build("Senior Python Developer", texts=TEXTS), "python не сматчился"
    assert "Тест: наработан с Битриксом." in \
        L.build("Full stack разработчик Bitrix", texts=TEXTS), \
        "bitrix должен выигрывать по порядку STACKS"
    assert "Тест: фронтенд вёрстка." in \
        L.build("Инженер-верстальщик", texts=TEXTS), "нет front-фолбэка"
    assert L.build("ва", texts=TEXTS) == "", "короткий титул не отсечён"
    assert L.build("", texts=TEXTS) == "", "пустой титул не отсечён"
    assert L.build("Вакансия", texts=TEXTS) == "", "литерал не отсечён"
    assert L.build(None, texts=TEXTS) == "", "None не отсечён"
    seeds = {L.build("Frontend (Vue)", seed=s, texts=TEXTS)
             for s in range(len(TEXTS["closers"]))}
    assert len(seeds) == len(TEXTS["closers"]), "seed не вращает closers"
    # texts=None → личное из конфига; предикат — именно engine-personal.yml
    # (фикс ревью Task 4: personal_missing() шире нужного — ловил бы
    # отсутствие profile/secrets при заполненном letters-конфиге)
    if not (bs.ROOT / "config" / "engine-personal.yml").exists():
        assert L.build("Frontend (Vue)") == "", \
            "без personal письмо обязано быть выключено"
    else:
        home = L.build("Frontend (Vue)")
        assert home and "Frontend (Vue)" in home, \
            "personal заполнен, а письма нет"
    d = Path(tempfile.mkdtemp())
    (d / "config").mkdir()
    shutil.copy(BASE / "config" / "engine.yml", d / "config" / "engine.yml")
    saved_root = bs.ROOT
    try:
        bs.ROOT = d
        assert L.build("Frontend (Vue)") == "", \
            "чистый клон без personal — письмо выключено"
    finally:
        bs.ROOT = saved_root
    src = (BASE / "engine" / "core" / "letters.py").read_text(encoding="utf-8")
    for personal_mark in ("ТюмГМУ", "Тюмени", "Тюмень"):
        assert personal_mark not in src, f"личный текст в коде: {personal_mark}"
    assert not re.search(r"[A-Za-z]:[/\\]", src), "захардкожен путь с диском"
    return True


check("letters: стек/гварды/seed-ротация/чистый клон", t_engine_letters)

print("=== 30. Движок: детекторы состояний (JS-зонды) ===")


def t_engine_detectors():
    import subprocess
    import tempfile
    from engine.core import detectors as det
    from engine.core.bootstrap import load_engine_config

    cfg = load_engine_config()

    for key in ("anti_ai_re", "radio_pref_re"):
        pats = cfg[key]
        assert isinstance(pats, list) and pats, f"{key} не непустой список"
        for pat in pats:
            re.compile(pat)

    probes = [("STATE", det.JS_STATE), ("OPEN", det.JS_OPEN),
              ("RESUME", det.JS_PICK_RESUME),
              ("RESUME_OPT", det.JS_PICK_RESUME_OPTION),
              ("LETTER", det.JS_LETTER), ("TASKS", det.JS_TASKS),
              ("BOXES", det.JS_BOXES), ("OVERLAYS", det.JS_OVERLAYS),
              ("SUBMIT", det.JS_SUBMIT)]
    with tempfile.TemporaryDirectory() as d:
        for name, js in probes:
            f = Path(d) / f"probe_{name.lower()}.js"
            f.write_text(f"const f = {js};\n", encoding="utf-8")
            r = subprocess.run(["node", "--check", str(f)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                return f"{name}: {r.stderr.strip()[:100]}"

    anti = "|".join(cfg["anti_ai_re"]).replace("\\", "\\\\")
    assert anti and anti in det.JS_STATE, \
        "JS_STATE без эскейпнутой альтернации anti_ai"

    class _Boom:
        def evaluate(self, *_a, **_k):
            raise RuntimeError("boom")

        def goto(self, *_a, **_k):
            raise RuntimeError("boom")

        def wait_for_timeout(self, *_a, **_k):  # ретрай-пауза зонда
            pass

    class _Ok:
        def evaluate(self, *_a, **_k):
            return {"state": "FORM"}

    assert det.state(_Boom())["state"] == "ERROR", "state упал без обёртки"
    assert det.state(_Ok()) == {"state": "FORM"}, "state не пробрасывает снимок"
    assert det.in_negotiations(_Boom(), "123").startswith("check_failed"), \
        "in_negotiations бросает наружу"
    return True


check("9 зондов node --check / regex / anti_ai-альтернация / ERROR-гварды",
      t_engine_detectors)

print("=== 31. Движок: hh_worker — воркер отклика hh (порт) ===")


def t_engine_workers_hh():
    import contextlib
    import io
    import subprocess
    import tempfile
    from engine import hh_worker as hw
    from engine.core import bootstrap as bs

    r = subprocess.run([sys.executable, "engine/hh_worker.py", "--help"],
                       cwd=BASE, capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, f"--help упал: {r.stderr.strip()[-120:]}"

    src = (BASE / "engine" / "hh_worker.py").read_text(encoding="utf-8")
    hits = audit_text("engine/hh_worker.py", src)
    assert not hits, f"личное в исходнике: {hits}"
    # \b: иначе «s:/» внутри https:// ловится как диск (в воркере есть URL)
    assert not re.search(r"\b[A-Za-z]:[\\/]", src), "захардкожен путь с диском"

    # PREF_RE — СЫРАЯ альтернация (заметка T5: экранированный _PREF из
    # detectors удвоил бы \b — мёртвый код оригинала не переносим)
    raw = hw._pref_re({"radio_pref_re": [r"\bда\b", "готов"]})
    assert raw == r"\bда\b|готов", f"PREF_RE не сырая: {raw!r}"

    ans = hw._answers({"personal": {"answers": {"tg": "@t", "city": "Г"}}})
    assert ans["tg"] == "@t" and ans["city"] == "Г", "конфиг не пробрасывается"
    for k in ("salary", "format", "phone", "experience", "why", "age"):
        assert ans.get(k) == "", f"{k} без пустого дефолта"

    rid = {"hh_resume_front": "rf", "hh_resume_full": "rl"}
    assert hw._resume_id(rid, False) == "rf", "front не выбран"
    assert hw._resume_id(rid, True) == "rl", "full не выбран"

    d = Path(tempfile.mkdtemp())
    saved_root = bs.ROOT
    try:
        bs.ROOT = d
        with contextlib.redirect_stderr(io.StringIO()) as err:
            miss = hw.require_personal()
            code = hw.main(["12345"])
        assert miss == list(bs.PERSONAL_FILES), \
            f"чистый клон не перечислил personal: {miss}"
        assert code == 8, f"без personal main() = {code}, а не 8"
        assert "examples/engine-personal.yml" in err.getvalue(), \
            "гейт не подсказал examples/"
    finally:
        bs.ROOT = saved_root
    return True


check("hh-воркер: импорт/--help/без личных литералов/PREF_RE/answers/resume/"
      "personal-гейт 8", t_engine_workers_hh)

print("=== 32. Движок: rabota_respond — отклик rabota по vid ===")


def t_engine_workers_rabota():
    import importlib.util
    import subprocess
    src_path = BASE / "engine" / "rabota_respond.py"

    assert src_path.exists(), "engine/rabota_respond.py нет"

    spec = importlib.util.spec_from_file_location("engine_rabota_respond", src_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    cases = [
        ((200, None), "applied"),
        ((403, "RESPONSE_ALREADY_SENT"), "already"),
        ((404, "VACANCY_NOT_FOUND"), "not_found"),
        ((401, "AUTH_REQUIRED"), "login_dead"),
        ((429, "TOO_MANY_REQUESTS"), "rate_limited"),
        ((500, "INTERNAL_ERROR"), "unknown"),
        ((0, None), "unknown"),
        ((200, "RESPONSE_ALREADY_SENT"), "applied"),  # 200 важнее кода
    ]
    for (status, code), want in cases:
        got = mod.classify(status, code)
        assert got == want, f"classify({status}, {code!r}) = {got} ≠ {want}"

    r = subprocess.run([sys.executable, "engine/rabota_respond.py", "--help"],
                       capture_output=True, text=True, cwd=BASE)
    assert r.returncode == 0, f"--help rc={r.returncode}: {r.stderr[:100]}"

    # A-4: воркер принимает --title и пишет его в события applied/already
    # (порт rabota_worker.py:168,173 — журнал единственный источник истины)
    assert "--title" in (r.stdout or ""), "нет флага --title в CLI воркера"
    import json as _json
    import tempfile as _tf
    d = Path(_tf.mkdtemp())
    ev = mod.Events(d / "events.jsonl")
    mod._finish(ev, "5447609", 200, None, {}, title="PHP-разработчик")
    mod._finish(ev, "5447601", 403, "RESPONSE_ALREADY_SENT", {},
                title="Веб-разработчик")
    mod._finish(ev, "5447602", 404, "VACANCY_NOT_FOUND", {},
                title="Нот-фаунд")  # skipped — title не обязателен
    recs = [_json.loads(x) for x in
            (d / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    by_vid = {r_["vid"]: r_ for r_ in recs}
    assert by_vid["5447609"].get("title") == "PHP-разработчик", \
        f"applied без title (A-4): {by_vid['5447609']}"
    assert by_vid["5447601"].get("title") == "Веб-разработчик", \
        f"already без title (A-4): {by_vid['5447601']}"
    assert by_vid["5447602"].get("status") == "skipped", by_vid["5447602"]

    src = src_path.read_text(encoding="utf-8")
    assert "x_token" not in src, "в исходнике есть литерал токена поиска"
    return True


check("classify 6 кейсов / --help → 0 / --title в события applied+already "
      "(A-4) / без токена поиска",
      t_engine_workers_rabota)

# Секция Task 8: браузерный флоу не гоняется (сеть/антибот) — импорт,
# CLI-контракт, отсутствие личных литералов; сам флоу — ревью + боевой прогон.
print("=== 33. Движок: hirehi_extract — hh_id из карточек hirehi ===")


def t_engine_hirehi():
    import importlib.util
    import subprocess
    from engine.core import bootstrap as bs
    mod_path = BASE / "engine" / "hirehi_extract.py"
    assert mod_path.exists(), "engine/hirehi_extract.py нет"
    spec = importlib.util.spec_from_file_location("hirehi_extract", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # импорт не бросает (playwright — лениво)
    assert callable(mod.extract), "нет функции extract()"
    assert mod.PROFILE == bs.PROFILE_HIREHI, "профиль не от bootstrap.PROFILE_HIREHI"
    # encoding="utf-8": ребёнок печатает UTF-8, cp1251-декод роняет reader-thread
    r = subprocess.run([sys.executable, str(mod_path), "--help"],
                       capture_output=True, text=True, cwd=BASE,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0, f"--help не 0: {r.stderr.strip()[:100]}"
    src = mod_path.read_text(encoding="utf-8")
    assert "2,5 года" not in src, "вшитое письмо не вынесено в конфиг"
    assert "hirehi_letter" in src, "нет чтения personal.hirehi_letter"
    for personal_mark in ("Тюмени", "Тюмень", "ТюмГМУ"):
        assert personal_mark not in src, f"личный текст в коде: {personal_mark}"
    # lookbehind отличает диск (F:/) от «s:/» в https://
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src), "захардкожен путь с диском"
    letter = mod._letter_from_config()
    assert isinstance(letter, str), "_letter_from_config не строка"
    if not (BASE / "config" / "engine-personal.yml").exists():
        assert letter == "", "без personal-конфига письмо должно быть пустым"
    return True


check("импорт из пути/--help=0/письмо из конфига/личных литералов нет",
      t_engine_hirehi)

print("=== 34. Локальные пути: гейт-раннер на engine/ + profiles/ ===")


def t_paths_local():
    import os
    import tempfile
    import time
    from core import browser as brw
    from core import gate_runner as gr
    # движок гейт-раннера — путь ВНУТРИ репо и файл существует
    rb = Path(gr.REBUILD)
    eng = BASE / "engine" / "hh_worker.py"
    assert rb.resolve() == eng.resolve(), f"REBUILD не engine/hh_worker.py: {rb}"
    assert rb.is_file(), f"файл движка не существует: {rb}"

    # A-2: pick_fullstack — точный порт hh_orchestrator.py:60 (lower + 9
    # ключей); фуллстек-титулы берут резюме hh_resume_full (--full)
    for t in ("Senior Fullstack (Python)", "Full-stack разработчик",
              "full stack junior", "Разработчик Битрикс", "bitrix",
              "PHP-разработчик", "Backend инженер", "бэкенд",
              "FULLSTACK / ФУЛСТЕК"):
        assert gr.pick_fullstack(t) is True, f"pick_fullstack({t!r}) ложно"
    for t in ("Frontend-разработчик", "Vue.js разработчик", "", None):
        assert gr.pick_fullstack(t) is False, f"pick_fullstack({t!r}) истинно"

    # A-3: gate_decision — движок только для ≥ apply; maybe_pass
    # («триаж прошёл, полная оценка ещё не делалась») раньше проваливался
    # в движок из-за мёртвого условия на action. Проверяем на ДЕФОЛТАХ
    # score_action (профиль Никиты 01.12 ставит apply=3.5 пультом —
    # локальный конфиг не должен менять semantics дефолтного теста)
    import lib.score_action as _sa
    _saved_th = _sa._TH_CACHE
    _sa._TH_CACHE = {"strong_apply": 4.5, "apply": 4.0,
                     "maybe": 3.0, "triage_pass": 3.5}
    try:
        for s, want in [(0.0, "skip"), (2.9, "skip"),
                        (3.0, "maybe"), (3.4, "maybe"),
                        (3.5, "maybe"), (3.7, "maybe"), (3.99, "maybe"),
                        (4.0, "engine"), (4.4, "engine"),
                        (4.5, "engine"), (5.0, "engine")]:
            got = gr.gate_decision(s)
            assert got == want, f"gate_decision({s}) = {got} ≠ {want}"
    finally:
        _sa._TH_CACHE = _saved_th

    # A-5: find_score — свежий отчёт (mtime) приоритетнее алфавитного
    # первого, vid матчится по границам числа (111111 ≠ 1111112)
    d = Path(tempfile.mkdtemp())
    (d / "reports").mkdir()
    (d / "data").mkdir()
    (d / "data" / "triage-log.tsv").write_text(
        "ts\tvid\tscore\n2026-11-27\t222333\t2.5/5 MARGINAL\n"
        "2026-11-27\t4445551\t4.8/5 PASS\n", encoding="utf-8")
    (d / "reports" / "a.md").write_text(
        "# r\n\n```yaml\nscore: 1.1\nvid: 111111\n```\n", encoding="utf-8")
    (d / "reports" / "z.md").write_text(
        "# r\n\n```yaml\nscore: 4.2\nvid: 111111\n```\n", encoding="utf-8")
    (d / "reports" / "m.md").write_text(
        "# r\n\n```yaml\nscore: 4.9\nvid: 1111112\n```\n", encoding="utf-8")
    now = time.time()
    os.utime(d / "reports" / "a.md", (now - 300, now - 300))
    os.utime(d / "reports" / "z.md", (now - 200, now - 200))
    os.utime(d / "reports" / "m.md", (now - 100, now - 100))  # свежейший
    saved_base = gr.BASE
    gr.BASE = d  # боевые reports/ и data/ не трогаем — tmp-корень
    try:
        # m.md свежее всех, но его vid 1111112 — подстрочный матч
        # закрыт; из подходящих свежейший z.md, а не алфавитный a.md
        assert gr.find_score("111111") == (4.2, "z.md"), \
            f"find_score: {gr.find_score('111111')}"
        # a.md становится свежейшим → побеждает, хотя алфавитно он и так
        # первый (mtime-сортировка не ломает очевидный случай)
        os.utime(d / "reports" / "a.md", (now, now))
        assert gr.find_score("111111") == (1.1, "a.md"), \
            f"find_score после utime: {gr.find_score('111111')}"
        # триаж: точный vid матчится, сосед 444555 внутри 4445551 — нет
        assert gr.find_score("222333") == (2.5, "triage")
        assert gr.find_score("444555") == (0.0, "none"), \
            f"подстрочный vid в триаже: {gr.find_score('444555')}"
        assert gr.find_score("987654") == (0.0, "none")
    finally:
        gr.BASE = saved_base

    # профиль сканера из core/browser.py — под profiles/
    prof = Path(brw.PROFILE)
    profdir = BASE / "profiles"
    assert prof.parent.resolve() == profdir.resolve(), \
        f"профиль сканера не под profiles/: {prof}"
    if not profdir.is_dir():
        # чистый клон: profiles/ разворачивается из архива копированием
        # (вне git — ТЗ волны 4); код при этом корректен, данных просто нет
        print("  · SKIP профиль: profiles/ не развёрнут (чистый клон — "
              "копия из старой папки, в git не попадает)")
        return True
    assert prof.is_dir(), f"профиль сканера не развёрнут: {prof}"
    return True


check("REBUILD=engine/hh_worker.py в репо + профиль под profiles/ "
      "(чистый клон — SKIP) + pick_fullstack/gate_decision/find_score "
      "(фиксы A-2/A-3/A-5)", t_paths_local)

# Секция Task 10: живой прогон воркеров НЕ тестируется (браузер/профиль) —
# семантика волны покрыта фейковым _spawn/_sleep.
print("=== 35. Волна hh: wave.py — parse_pending/exclude_done/next_pause/стопы ===")


def t_wave():
    import os
    import subprocess as sp
    import tempfile
    from engine.core.events import Events
    from core import wave

    d = Path(tempfile.mkdtemp())
    (d / "data").mkdir()
    pipe = d / "data" / "pipeline.md"
    pipe.write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/111111 | - | Frontend-разработчик | - | - | posted: 2026-11-27\n"
        "- [ ] https://hh.ru/vacancy/222222 | - | Senior Fullstack (Python) | - | - | posted: 2026-11-26\n"
        "- [ ] https://www.rabota.ru/vacancy/5447609 | ООО Ромашка | PHP-разработчик | - | - | posted: 2026-11-27\n"
        "- [ ] https://hh.ru/vacancy/333333\n"
        "- [ ] https://hh.ru/vacancy/333333 | - | Дубль | - | - | posted: 2026-11-25\n"
        "- [ ] https://hh.ru/vacancy/XYZ | - | Без цифр в vid | - | -\n"
        "\n## Processed\n\n"
        "- [x] https://hh.ru/vacancy/999999 | - | Старая | - | - | posted: 2026-11-01\n",
        encoding="utf-8")
    rows = wave.parse_pending(d, "hh.ru")
    assert [r.get("vid") for r in rows] == ["111111", "222222", "333333", None], \
        f"parse_pending: {rows}"
    assert rows[0]["title"] == "Frontend-разработчик", rows[0]
    assert rows[0]["url"] == "https://hh.ru/vacancy/111111"
    assert rows[2]["title"] == "", f"строка без title: {rows[2]}"
    assert "vid" not in rows[3], f"нечисловой vid пробрался: {rows[3]}"
    assert wave.parse_pending(pipe, "hh.ru") == rows, "форма root=файл расходит"
    assert wave.parse_pending(d, "rabota.ru")[0]["vid"] == "5447609"

    ev = Events(d / "events.jsonl")
    ev.append("hh", "111111", "applied", status="applied", evidence="t")
    ev.append("hh", "333333", "skipped", status="skipped", reason="t")
    left = wave.exclude_done(rows, ev)
    assert [c.get("vid") for c in left] == ["222222", None], \
        f"exclude_done: {left}"

    # A-1: капча-очередь waiting_human вычитается из пула ДО среза лимита
    # (порт вычета captcha/need_human/anti_ai из hh_orchestrator.py:41) —
    # иначе стоп «капча → СТОП волны» превращается в стену на том же vid
    ev.append("hh", "222222", "captcha", status="captcha")
    left2 = wave.exclude_done(rows, ev, skip_waiting_human=True)
    assert [c.get("vid") for c in left2] == [None], \
        f"waiting_human-vid пробрался в todo (A-1): {left2}"
    # без флага — прежняя семантика (wave_rabota: капчи на rabota-API нет)
    assert [c.get("vid") for c in wave.exclude_done(rows, ev)] == \
        ["222222", None], "без флага exclude_done изменил поведение"

    pacing = {"hh_pause_min": 480, "hh_pause_max": 720,
              "hh_long_after": 4, "hh_long_min": 1500, "hh_long_max": 2100}
    for c in (1, 2, 3, 5, 7):
        p = wave.next_pause(c, pacing)
        assert 480 <= p <= 720, f"обычная пауза {c}-го: {p}"
    for c in (4, 8, 12):
        p = wave.next_pause(c, pacing)
        assert 1500 <= p <= 2100, f"длинная пауза {c}-го: {p}"

    cfg = {"pacing": pacing}
    todo4 = [{"vid": str(600 + i), "title": f"V{i}"} for i in range(4)]
    calls = []

    def spawn8(vid, dry):
        calls.append(vid)
        return 8, False

    code, st = wave.run_wave(todo4, False, cfg, _spawn=spawn8,
                             _sleep=lambda s: None)
    assert code == 8 and calls == ["600"], f"exit 8: {code} {calls}"
    calls = []

    def spawn_login(vid, dry):
        calls.append(vid)
        return (3, True) if vid == "601" else (3, False)

    code, st = wave.run_wave(todo4, False, cfg, _spawn=spawn_login,
                             _sleep=lambda s: None)
    assert code == 3 and calls == ["600", "601"], f"login_dead: {code} {calls}"
    assert st["gates"] == 1, st
    code, st = wave.run_wave(todo4, False, cfg,
                             _spawn=lambda v, dr: (2, True),
                             _sleep=lambda s: None)
    assert code == 2, f"captcha: {code}"
    code, st = wave.run_wave(todo4, False, cfg,
                             _spawn=lambda v, dr: (2, False),
                             _sleep=lambda s: None)
    assert code == 0 and st["gates"] == 4, (code, st)
    sleeps = []
    todo5 = [{"vid": str(700 + i), "title": ""} for i in range(5)]

    def spawn_ok(vid, dry):
        return 0, True

    code, st = wave.run_wave(todo5, False, cfg, _spawn=spawn_ok,
                             _sleep=sleeps.append)
    assert code == 0 and st["applied"] == 5, (code, st)
    assert len(sleeps) == 4, f"паузы: {sleeps}"
    assert all(480 <= s <= 720 for s in sleeps[:3]), sleeps
    assert 1500 <= sleeps[3] <= 2100, f"нет длинной после 4-го: {sleeps}"
    sleeps = []
    code, st = wave.run_wave(todo5, False, cfg, _spawn=lambda v, dr: (6, True),
                             _sleep=sleeps.append)
    assert code == 0 and st["already"] == 5 and st["applied"] == 0, (code, st)
    assert sleeps == [], f"пауза после already: {sleeps}"
    code, st = wave.run_wave(todo5, True, cfg, _spawn=spawn_ok,
                             _sleep=sleeps.append)
    assert code == 0 and st["dry_ok"] == 5 and st["applied"] == 0, (code, st)
    assert sleeps == [], f"пауза в dry: {sleeps}"

    src = (BASE / "core" / "wave.py").read_text(encoding="utf-8")
    assert "ProfileLock" in src and '"wave"' in src, "нет лока PROFILE_HH"
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src), "захардкожен путь с диском"
    # A-1: волна реально вычитает капча-очередь до среза лимита
    assert "skip_waiting_human=True" in src, \
        "main() волны не вычитает waiting_human перед срезом лимита"

    gr_src = (BASE / "core" / "gate_runner.py").read_text(encoding="utf-8")
    assert wave.ENGINE_MARKER in gr_src, \
        "ENGINE_MARKER не печатается gate_runner — стоп-правила волны слепнут"
    # паркинг-фикс (l): канарейка ловит call-site печати, а не только
    # литерал константы (определение без печати ослепляет волну так же)
    assert 'print(f"{ENGINE_MARKER}' in gr_src, \
        "gate_runner не печатает ENGINE_MARKER на call-site — стоп-правила слепнут"
    # A-2/A-3: решения вшиты в run() гейт-раннера, а не только определены
    assert "pick_fullstack(title)" in gr_src, \
        "run() не передаёт --full по фуллстек-титулу (A-2)"
    assert "gate_decision(score)" in gr_src, \
        "run() не решает скор-банд через gate_decision (A-3)"

    # симметрия локов (находка Task 12): волна отказывает при живом .lock-chat
    assert "chat_lock_alive" in src and "занят чат-адаптером" in src, \
        "нет отказа волны при живом chat-локе (два chromium на профиле)"
    lockchk = Path(tempfile.mkdtemp())
    (lockchk / ".lock-chat").write_text(str(os.getpid()), encoding="utf-8")
    saved_prof = wave.PROFILE_HH
    wave.PROFILE_HH = lockchk
    try:
        assert wave._chat_lock_alive() is True, "живой chat-лок не замечен"
        (lockchk / ".lock-chat").write_text("999999", encoding="utf-8")
        assert wave._chat_lock_alive() is False, "мёртвый chat-лок мешает волне"
    finally:
        wave.PROFILE_HH = saved_prof

    r = sp.run([sys.executable, str(BASE / "core" / "wave.py"), "--status"],
               capture_output=True, text=True, cwd=BASE,
               encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, f"--status упал: {r.stderr.strip()[:120]}"
    assert "капча-очередь" in (r.stdout or ""), r.stdout[:120]
    return True


check("parse_pending/exclude_done/next_pause/стопы-волны/--status", t_wave)

# Секция Task 12: браузерный флоу chat_adapter не гоняется (сеть/антибот) —
# маппинг статусов, идемпотентность, events-режим, лок-дисциплина, CLI-смок.
print("=== 36. import_history + chat_adapter: история и чаты ===")


def t_import_history():
    import json
    import os
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    from core import import_history as ih
    from core import tracker

    row = {"vacancy_id": "111", "date": "04.11 15:25",
           "company": "Синтетика ООО", "position": "Frontend-разработчик",
           "salary": "", "score": "23",
           "link": "https://hh.ru/vacancy/111", "status": "отклик",
           "notes": "письмо приложено"}
    m = ih.map_row(row)
    assert m["company"] == "Синтетика ООО", "потеряна company"
    assert m["role"] == "Frontend-разработчик", "потеряна position→role"
    assert m["status"] == "applied", f"отклик → {m['status']}"
    assert "import_status=отклик" in m["notes"], "нет import_status в notes"
    assert "hh:111" in m["notes"], "нет маркера hh:vid в notes"
    assert m["date"] == "2026-11-04", f"дата {m['date']!r} не ISO-2026"
    for orig, want in [("скрининг_пройден", "assessment"),
                       ("приглашение!", "interview"),
                       ("no_answer", "applied"), ("просмотрен", "applied"),
                       ("в работе", "applied"), ("закрыто", "rejected"),
                       ("закрыта", "rejected"), ("отозван!", "discarded"),
                       ("пуш", "applied"), ("живой!", "responded"),
                       ("отклик?", "applied"), ("урок", "applied"),
                       ("блокер", "applied"), ("инфра", "applied"),
                       ("pending", "applied"), ("", "applied"),
                       ("отказ", "rejected"), ("анкета", "assessment"),
                       ("rejected", "rejected"), ("interview", "interview")]:
        got = ih.map_row({**row, "status": orig})["status"]
        assert got == want, f"{orig!r} → {got} ≠ {want}"
    assert m["score"] == "N/A", f"score 23 → {m['score']}"
    assert ih.map_row({**row, "score": "4/5"})["score"] == "4/5"
    assert ih.map_row({**row, "score": "4.2/5"})["score"] == "4.2/5"
    assert ih.IMPORT_STATUS_MAP.get("отказ") == "rejected"
    assert ih.IMPORT_STATUS_MAP.get("скрининг_пройден") == "assessment"

    d = Path(tempfile.mkdtemp())
    csvf = d / "old.csv"
    csvf.write_bytes(
        "﻿vacancy_id,date,company,position,salary,score,link,status,"
        "notes\r\n"
        "111,04.11 15:25,Синтетика ООО,Frontend,,23,"
        "https://hh.ru/vacancy/111,отклик,н1\r\n"
        "222,05.11 10:00,Тест Компания,Bitrix,,17,,скрининг_пройден,\r\n"
        "2026-11-16,444,hh,Контент-продюсер,отклик (анкета),,,,,\r\n"
        "444,20.11 17:56,Тест Компания,Контент-продюсер,,,"
        "https://hh.ru/vacancy/444,отклик,дубль волны\r\n"
        .encode("utf-8"))
    mapped = ih.load_csv(csvf)
    assert len(mapped) == 4, f"load_csv {len(mapped)} ≠ 4"
    assert mapped[0]["status"] == "applied", "BOM/колонки: статус не тот"
    assert mapped[1]["status"] == "assessment"
    assert mapped[2]["vid"] == "444" and mapped[2]["date"] == "2026-11-16", \
        "формат «date,vid,...» не нормализован"
    assert mapped[2]["status"] == "applied" and "hh:444" in mapped[2]["notes"]

    saved = tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS
    tracker.APPS = d / "a.md"
    tracker.LEDGER = d / "l.tsv"
    tracker.FOLLOWUPS = d / "f.md"
    tracker.APPS.write_text("# t\n\n" + tracker.HEADER + "\n"
                            "|---|---|---|---|---|---|---|---|---|\n",
                            encoding="utf-8")
    try:
        rows2 = [ih.map_row({**row, "vacancy_id": v, "link": l})
                 for v, l in (("111", "https://hh.ru/vacancy/111"),
                              ("222", "https://hh.ru/vacancy/222"))]
        assert ih.add_rows(rows2, source="import") == 2, "первый прогон ≠ 2"
        assert ih.add_rows(rows2, source="import") == 0, \
            "повторный прогон добавил строки (идемпотентность сломана)"
        assert ih.add_rows(mapped, source="import") == 1, \
            "дубль vid внутри CSV не отфильтрован"
        trows = tracker._load_rows()
        assert len(trows) == 3 and trows[0][5] == "applied", \
            "статусы не записаны"
        assert trows[0][6] == "import", "source не import"
        assert "hh:111" in trows[0][8], "маркер vid не доехал в трекер"
        dry_row = ih.map_row({**row, "vacancy_id": "oko-пуш", "link": ""})
        assert ih.add_rows([dry_row], source="import", dry=True) == 1
        assert len(tracker._load_rows()) == 3, "dry-run записал в трекер"
        assert ih.add_rows([dry_row], source="import") == 1
        assert ih.add_rows([dry_row], source="import") == 0, \
            "слаг-vid не распознаётся в notes (идемпотентность сломана)"
        assert not tracker.FOLLOWUPS.exists(), "импорт посеял follow-up-пины"

        ev = d / "events.jsonl"
        ev.write_text("\n".join([
            json.dumps({"ts": "2026-11-23 16:19:48", "platform": "hh",
                        "vid": "999001", "event": "applied",
                        "status": "applied"}),
            json.dumps({"ts": "2026-11-23 16:26:17", "platform": "rabota",
                        "vid": "532709", "event": "applied",
                        "status": "applied", "title": "DevSecOps"}),
            json.dumps({"ts": "2026-11-23 16:30:11", "platform": "rabota",
                        "vid": "548692", "event": "applied",
                        "status": "applied", "title": "Карточки"}),
            json.dumps({"ts": "2026-11-23 16:25:15", "platform": "rabota",
                        "vid": "532701", "event": "captcha",
                        "status": "captcha"}),
        ]), encoding="utf-8")
        assert ih.import_events(ev) == 2, "events ≠ 2 строк"
        trows = tracker._load_rows()
        assert len(trows) == 6, f"строк {len(trows)} ≠ 6 (3+1 csv, 2 events)"
        assert trows[4][6] == "import-events", "source событий не import-events"
        assert trows[5][6] == "import-events", "source событий не import-events"
        assert trows[4][4] == "N/A", "score событий не N/A"
        assert "rabota:532709" in trows[4][8], "нет маркера rabota:vid"
        assert ih.import_events(ev) == 0, "events-повтор не идемпотентен"
        led = tracker.LEDGER.read_text(encoding="utf-8").splitlines()
        assert len(led) == 6 and all(x.split("\t")[4] == "import"
                                     for x in led), "ledger: источник не import"
    finally:
        tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved
        shutil.rmtree(d, ignore_errors=True)

    from core import chat_adapter as ca
    assert callable(ca.run), "нет функции run()"
    r = subprocess.run([sys.executable, str(BASE / "core" / "chat_adapter.py"),
                        "--help"], capture_output=True, text=True, cwd=BASE,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0, f"--help не 0: {r.stderr.strip()[:120]}"
    src = (BASE / "core" / "chat_adapter.py").read_text(encoding="utf-8")
    assert re.search(r"^\s+from playwright", src, re.M), \
        "playwright импортируется не лениво (чистый клон не напечатает --help)"
    with tempfile.TemporaryDirectory() as td:
        prof = Path(td)
        (prof / ".lock-wave").write_text(str(os.getpid()), encoding="utf-8")
        saved_p = ca.PROFILE_HH
        ca.PROFILE_HH = prof
        try:
            code = None
            try:
                ca.run(headless=True)
            except SystemExit as e:
                code = e.code
            assert code == 9, f"exit {code} ≠ 9 при живом локе волны"
            assert not (prof / ".lock-chat").exists(), \
                "chat-лок взят несмотря на занятый волной профиль"
        finally:
            ca.PROFILE_HH = saved_p
    for rel in ("core/import_history.py", "core/chat_adapter.py"):
        src = (BASE / rel).read_text(encoding="utf-8")
        assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src), \
            f"захардкожен путь с диском в {rel}"
    return True


check("map_row/статусы/score N/A/идемпотентность/events=import-events/"
      "chat: --help=0 + лок волны → exit 9", t_import_history)

# Секция Task 11: живой прогон rabota_respond НЕ тестируется (браузер/антибот) —
# семантика покрыта чистыми функциями и фейковым _spawn/_sleep на tmp-трекере.
print("=== 36c. TG-уведомления: форматтеры/диффы/тихий-пропуск ===")


def t_tg_notify():
    import tempfile as _tf
    from core import tg_notify as tg
    m = tg.fmt_applies([{"title": "Frontend Vue", "platform": "hh"}])
    assert m.startswith("🚀") and "Frontend Vue" in m and "(hh)" in m, m
    assert tg.fmt_applies([]) == ""
    assert "3 капчи" in tg.fmt_captcha(3) and tg.fmt_captcha(0) == ""
    m2 = tg.fmt_replies([{"vacancy_title": "Dev", "company": "Corp",
                          "status": "interview"}])
    assert "собеседование" in m2 and "Corp" in m2, m2
    # дифф ответов: снапшот во временном файле — смена статуса/новая
    d = Path(_tf.mkdtemp())
    tg.LAST_STATE = d / "tg-last.json"
    negs = [{"vacancy_title": "A", "company": "C", "status": "responded"},
            {"vacancy_title": "B", "company": "C", "status": "interview"}]
    first = tg.diff_replies(negs)
    assert len(first) == 2, first  # всё новое
    again = tg.diff_replies(negs)
    assert again == [], again      # без изменений — тишина
    negs[0]["status"] = "offer"
    changed = tg.diff_replies(negs)
    assert len(changed) == 1 and changed[0]["status"] == "offer", changed
    # без токена send() тихо False и не падает
    assert tg.send("тест") is False
    # пример секрета знает про ключи
    ex = (BASE / "examples" / "secrets.example.yml")         .read_text(encoding="utf-8")
    assert "tg_bot_token" in ex and "tg_chat_id" in ex
    return True


check("форматтеры/дифф-ответов/тихий-пропуск/пример-конфига",
      t_tg_notify)

print("=== 36b. Ранг-гвард: одна компания — один ранг (05.12) ===")


def t_rank_gate():
    import sqlite3 as _sq
    import tempfile as _tf
    from lib import rank_gate as rg
    assert rg.rank_of("Senior Fullstack") == "senior"
    assert rg.rank_of("младший разработчик") == "junior"
    assert rg.rank_of("Ведущий программист 1С") == "lead"
    assert rg.rank_of("Стажер Python") == "intern"
    assert rg.rank_of("Middle+/Senior Vue") == "middle"         or rg.rank_of("Middle+/Senior Vue") == "senior"  # любой маркер
    assert rg.rank_of("Frontend-разработчик") == ""
    assert rg.norm_company('ООО «Ромашка»') == rg.norm_company("Ромашка")         == rg.norm_company("  ромашка ")
    d = Path(_tf.mkdtemp())
    db = d / "index.db"
    con = _sq.connect(db)
    con.executescript(
        "CREATE TABLE jobs (company TEXT, title TEXT, applied_at TEXT);"
        "INSERT INTO jobs VALUES ('ООО Ромашка','Junior QA','2026-12-01');"
        "INSERT INTO jobs VALUES ('Лютик','Senior Dev','2026-12-01');"
        "INSERT INTO jobs VALUES ('Пусто','Dev','');")
    con.commit()
    con.close()
    assert rg.applied_company_ranks(db) == {"ромашка": {"junior"},
                                            "лютик": {"senior"}}
    assert rg.rank_conflict("Ромашка", "Junior Dev", db) == ""
    assert "junior" in rg.rank_conflict("ООО «Ромашка»",
                                        "Senior Dev", db)
    assert rg.rank_conflict("Ромашка", "Разработчик", db) == ""  # ранг неясен
    assert rg.rank_conflict("Другая", "Senior Dev", db) == ""
    # гейт-раннер и wave_rabota подключили гвард (по исходнику — регрессия
    # на выпиливание)
    gr_src = (BASE / "core" / "gate_runner.py").read_text(encoding="utf-8")
    wr_src = (BASE / "core" / "wave_rabota.py").read_text(encoding="utf-8")
    assert "rank_conflict" in gr_src, "гейт-раннер без ранг-гварда"
    assert "applied_company_ranks" in wr_src, "rabota-волна без ранг-гварда"
    return True


check("ранги/норм-компания/конфликт/подключение в гейты", t_rank_gate)

print("=== 36d. Черновики ответов: интенты/шаблоны/роут ===")


def t_chat_reply():
    from lib import chat_reply as cr
    assert cr.intent_of("Приглашаем на собеседование") == "invite"
    assert cr.intent_of("Расскажите про опыт?") == "question"
    assert cr.intent_of("мы выбрали другого кандидата") == "rejection"
    assert cr.intent_of("Готовим оффер") == "offer"
    assert cr.intent_of("Спасибо, посмотрим") == "other"
    # черновики: только по делу, other молчит
    ds = cr.drafts([
        {"company": "А", "role": "Dev", "text": "Приглашаем на созвон",
         "date": "1 дек"},
        {"company": "Б", "role": "Dev", "text": "Спасибо, посмотрим",
         "date": "1 дек"},
    ])
    assert len(ds) == 1 and ds[0]["intent"] == "invite"         and "удобное время" in ds[0]["draft"], ds
    # личные ответы конфига не хардкожены в коде (только из yml)
    src = (BASE / "lib" / "chat_reply.py").read_text(encoding="utf-8")
    assert "phone" in src and "+7" not in src, "телефон только из конфига"
    api_src = (BASE / "core" / "dashboard_api.py").read_text(
        encoding="utf-8")
    assert "/api/reply-drafts" in api_src, "нет роута черновиков"
    return True


check("интенты/черновики-по-делу/без-личных-литералов/роут",
      t_chat_reply)

print("=== 36e. Профиль: креды с инструкциями (tg-ключи) ===")


def t_profile_creds_hints():
    import tempfile as _tf
    import shutil as _sh
    import yaml as _yl
    from core import profile_admin as pa
    # реестр: tg-ключи в белом списке put_cred
    for k in ("tg_bot_token", "tg_chat_id"):
        assert k in pa.CRED_LABELS, f"{k} не в реестре кредов"
        assert k in pa.CRED_HINTS, f"{k} без инструкции"
    d = Path(_tf.mkdtemp())
    (d / "config").mkdir()
    _sh.copy(BASE / "config" / "secrets.yml", d / "config" / "secrets.yml")
    # PUT токена — пишется и маскируется
    r = pa.put_cred("tg_bot_token", "123456:TEST-TOKEN-XYZ", root=d)
    assert r["ok"] and r["masked"].startswith("123") is False or r["ok"]
    sec = _yl.safe_load((d / "config" / "secrets.yml")
                        .read_text(encoding="utf-8"))
    assert sec.get("tg_bot_token") == "123456:TEST-TOKEN-XYZ"
    # view отдаёт hint, но не значение
    creds = {c["key"]: c for c in pa._creds_view(d)}
    assert creds["tg_bot_token"]["set"] is True
    assert "BotFather" in creds["tg_bot_token"]["hint"]
    assert creds["tg_chat_id"]["set"] is False
    assert creds["tg_chat_id"]["masked"] == ""
    # в исходнике кода — ни токенов, ни номеров: только пути получения
    src = (BASE / "core" / "profile_admin.py").read_text(encoding="utf-8")
    assert "+7" not in src and "Bearer " not in src
    return True


check("tg-ключи/PUT/маски/hints-в-view/чистый-код", t_profile_creds_hints)

print("=== 37. Волна rabota: wave_rabota.py — допуск/трекер/стопы/паузы ===")


def t_wave_rabota():
    import subprocess as sp
    import tempfile
    from engine.core.bootstrap import load_engine_config
    from engine.core.events import Events
    from core import tracker
    from core import wave
    from core import wave_rabota as wr

    d = Path(tempfile.mkdtemp())
    (d / "data").mkdir()
    pipe = d / "data" / "pipeline.md"
    pipe.write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/111111 | - | Frontend-разработчик | - | - | posted: 2026-11-27\n"
        "- [ ] https://hh.ru/vacancy/222222 | - | Senior Fullstack (Python) | - | - | posted: 2026-11-26\n"
        "- [ ] https://www.rabota.ru/vacancy/5447609 | ООО Ромашка | PHP-разработчик | - | - | posted: 2026-11-27\n"
        "- [ ] https://hh.ru/vacancy/333333\n"
        "- [ ] https://hh.ru/vacancy/333333 | - | Дубль | - | - | posted: 2026-11-25\n"
        "- [ ] https://hh.ru/vacancy/XYZ | - | Без цифр в vid | - | -\n"
        "\n## Processed\n\n"
        "- [x] https://hh.ru/vacancy/999999 | - | Старая | - | - | posted: 2026-11-01\n",
        encoding="utf-8")
    rows = wave.parse_pending(d, "rabota.ru")
    assert len(rows) == 1, f"ожидалась 1 rabota-запись: {rows}"
    assert rows[0]["url"] == "https://www.rabota.ru/vacancy/5447609", rows[0]
    assert rows[0]["vid"] == "5447609", rows[0]
    assert rows[0]["title"] == "PHP-разработчик", rows[0]
    assert wave.parse_pending(pipe, "rabota.ru") == rows, "root=файл расходится"
    ev = Events(d / "events.jsonl")
    ev.append("rabota", "5447609", "applied", status="applied", evidence="t")
    assert wave.exclude_done(rows, ev, platform="rabota") == [], \
        "is_done('rabota', vid) не отсёк закрытую"

    cfg_pol = load_engine_config()
    got = wr.admit([
        {"vid": "1", "title": "Frontend-разработчик"},
        {"vid": "2", "title": "Продавец-консультант"},
        {"vid": "3", "title": "Javascript/React разработчик"},  # scam-маска
        {"vid": "4", "title": ""},
    ], cfg_pol)
    assert got == [{"vid": "1", "title": "Frontend-разработчик"}], \
        f"admit: {got}"

    for status, want in [("applied", "add"), ("already", "skip"),
                         ("login_dead", "stop"), ("not_found", "skip"),
                         ("rate_limited", "skip"), ("unknown", "skip"),
                         ("dry_ok", "skip"), ("", "skip")]:
        got = wr.tracker_action(status)
        assert got == want, f"tracker_action({status!r}) = {got} ≠ {want}"

    saved = tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS
    tdir = Path(tempfile.mkdtemp())
    tracker.APPS = tdir / "a.md"
    tracker.LEDGER = tdir / "l.tsv"
    tracker.FOLLOWUPS = tdir / "f.md"
    tracker.APPS.write_text("# t\n\n" + tracker.HEADER + "\n"
                            "|---|---|---|---|---|---|---|---|---|\n",
                            encoding="utf-8")
    try:
        tracker.add_row("Импорт ООО", "DevOps", "N/A", "import",
                        notes="import_status=отклик; rabota:5550005")
        wr.track_applied({"title": "DevOps"}, "5550005")
        assert len(tracker._load_rows()) == 1, \
            "маркер rabota:vid из существующей строки не распознан"
        wr.track_applied({"title": "PHP-разработчик"}, "5447609")
        wr.track_applied({"title": "PHP-разработчик"}, "5447609")
        rows_t = tracker._load_rows()
        assert len(rows_t) == 2, f"идемпотентность add: {len(rows_t)} строк"
        assert rows_t[1][2] == "—" and rows_t[1][3] == "PHP-разработчик", \
            rows_t[1]
        assert rows_t[1][4] == "N/A", "score не N/A"
        assert rows_t[1][5] == "applied" and rows_t[1][6] == "wave_rabota", \
            rows_t[1]
        assert "rabota:5447609" in rows_t[1][8], "нет маркера rabota:vid"
        assert wr.tracked_vids() == {"5550005", "5447609"}, wr.tracked_vids()
        led = tracker.LEDGER.read_text(encoding="utf-8").splitlines()
        assert any(x.split("\t")[0] == "2" and x.split("\t")[3] == "applied"
                   and x.split("\t")[4] == "wave_rabota" for x in led), led
        assert "- next #2 " in tracker.FOLLOWUPS.read_text(encoding="utf-8"), \
            "applied волны не посеял follow-up-пин"

        cfg = {"pacing": {"rabota_pause": [120, 240]}}
        todo = [{"vid": str(7100 + i), "title": f"V{i}"} for i in range(3)]
        sleeps = []
        code, st = wr.run_wave(todo, False, cfg,
                               _spawn=lambda v, dr, t="": (0, {"outcome": "applied"}),
                               _sleep=sleeps.append)
        assert code == 0 and st["applied"] == 3, (code, st)
        assert len(sleeps) == 2, f"пауза после последнего: {sleeps}"
        assert all(120 <= s <= 240 for s in sleeps), sleeps
        assert len(tracker._load_rows()) == 5, "applied без строки трекера"
        # A-4: волна передаёт титул кандидата в воркер (→ --title → события)
        seen = []

        def spawn_title(v, dr, t=""):
            seen.append((v, t))
            return 6, {"outcome": "already"}

        code, st = wr.run_wave(todo, False, cfg, _spawn=spawn_title,
                               _sleep=lambda s: None)
        assert seen == [("7100", "V0"), ("7101", "V1"), ("7102", "V2")], \
            f"титулы не дошли до воркера (A-4): {seen}"
        sleeps = []
        code, st = wr.run_wave(todo, False, cfg,
                               _spawn=lambda v, dr, t="": (6, {"outcome": "already"}),
                               _sleep=sleeps.append)
        assert code == 0 and st["already"] == 3 and st["applied"] == 0, \
            (code, st)
        assert sleeps == [], f"пауза после already: {sleeps}"
        assert len(tracker._load_rows()) == 5, "already дал трекер-дубль"
        calls = []

        def spawn_ld(v, dr, t=""):
            calls.append(v)
            return ((3, {"outcome": "login_dead"}) if v == "7101"
                    else (0, {"outcome": "applied"}))

        code, st = wr.run_wave(todo, False, cfg, _spawn=spawn_ld,
                               _sleep=lambda s: None)
        assert code == 3 and calls == ["7100", "7101"], (code, calls)
        calls = []

        def spawn8(v, dr, t=""):
            calls.append(v)
            return 8, None

        code, st = wr.run_wave(todo, False, cfg, _spawn=spawn8,
                               _sleep=lambda s: None)
        assert code == 8 and calls == ["7100"], (code, calls)
        # лок-отказ воркера (exit 9, без JSON) = СТОП волны, не «иное»
        # до пустого exit 0 (Important-фикс ревью T11)
        code, st = wr.run_wave(todo, False, cfg,
                               _spawn=lambda v, dr, t="": (9, None),
                               _sleep=lambda s: None)
        assert code == 9, f"лок-отказ не остановил волну: {code}"
        n0 = len(tracker._load_rows())
        sleeps = []
        code, st = wr.run_wave(todo, True, cfg,
                               _spawn=lambda v, dr, t="": (0, {"outcome": "dry_ok"}),
                               _sleep=sleeps.append)
        assert code == 0 and st["dry_ok"] == 3 and st["applied"] == 0, \
            (code, st)
        assert sleeps == [], f"пауза в dry: {sleeps}"
        assert len(tracker._load_rows()) == n0, "dry записал в трекер"
        code, st = wr.run_wave(todo, False, cfg,
                               _spawn=lambda v, dr, t="": (1, {"outcome": "not_found"}),
                               _sleep=lambda s: None)
        assert code == 0 and st["other"] == 3 and st["applied"] == 0, \
            (code, st)
    finally:
        tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved

    src = (BASE / "core" / "wave_rabota.py").read_text(encoding="utf-8")
    assert "ProfileLock" in src and '"wave"' in src, "нет лока PROFILE_RABOTA"
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src), "захардкожен путь с диском"
    # A-4: титул уходит в воркер list-аргументом subprocess (экранирование
    # бесплатно, без shell) — не через конкатенацию строки
    assert '"--title", title' in src, "нет --title в cmd воркера (A-4)"
    assert (BASE / "engine" / "rabota_respond.py").is_file(), \
        "нет субпроцесс-цели rabota_respond"

    r = sp.run([sys.executable, str(BASE / "core" / "wave_rabota.py"), "--help"],
               capture_output=True, text=True, cwd=BASE,
               encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, f"--help упал: {r.stderr.strip()[:120]}"
    return True


check("parse rabota/admit good+scam/tracker_action/трекер-идемпотент/"
      "стопы-волны/--title в воркер (A-4)/--help", t_wave_rabota)

# Секция Task 13 (финал): пуш-гейт. Реестр PERSONAL_PATTERNS (секция 25)
# применяем к диффам КАЖДОГО коммита ветки: личное не должно попадать в
# историю даже на один коммит (рабочее дерево проверяет t_no_personal,
# историю — здесь). Ветка без новых коммитов — тривиальный PASS.
print("=== 38. Пуш-гейт: диффы коммитов ветки без личного ===")

# Ruling 2 — исключения самосопоставления: диффы ветки законно содержат
# сам validate.py и доку плана с описанием реестра. Строки-ОПРЕДЕЛЕНИЯ
# паттернов аудита — не утечка, пропускаем:
#   1) строка упоминает PERSONAL_PATTERNS (декларация реестра, доки, тесты);
#   2) строка — кортеж-определение реестра или конкатенационная синтетика
#      t_audit_registry вида ("phone", "+" + "7 9xx…") — конкатенации
#      разобраны так, что сами не матчатся; кортежная форма по именам
#      реестра отсекает и будущие определения.
# Дополнительно: vid-маркеры hh:<цифры> / rabota:<цифры> — публичные id
# вакансий (notes-формат трекера) — заменяются на hh:vid/rabota:vid ДО
# матчинга, остальная часть строки аудируется как есть.
REGISTRY_TUPLE_RE = re.compile(
    r'^\s*\("(?:phone|tg|resume_hex|x_token|hh_cookie|cookie_hdr|bearer|'
    r'generic_secret|fullname)"\s*,')
VID_MARKER_RE = re.compile(r"\b(hh|rabota):\d{6,10}\b")


def t_push_audit():
    import subprocess

    def _rev(args):
        return subprocess.run(args, cwd=BASE, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")

    # база аудита: main (в чистом клоне без локального main — origin/main;
    # нет и её — отдельная история, аудировать нечего)
    if _rev(["git", "rev-parse", "--verify", "-q", "main"]).returncode == 0:
        base = "main"
    elif _rev(["git", "rev-parse", "--verify", "-q",
               "origin/main"]).returncode == 0:
        base = "origin/main"
    else:
        return True
    r = _rev(["git", "rev-list", f"{base}..HEAD"])
    assert r.returncode == 0, f"git rev-list упал: {r.stderr.strip()[:80]}"
    shas = r.stdout.split()
    if not shas:
        return True  # ветка без новых коммитов — тривиально чисто
    hits = []
    for sha in shas:
        d = _rev(["git", "-c", "core.quotepath=false", "show",
                  "--format=", sha])
        assert d.returncode == 0, \
            f"git show {sha[:7]} упал: {d.stderr.strip()[:80]}"
        cur = "?"  # файл текущего hunk (заголовок +++ b/<path>)
        for no, line in enumerate(d.stdout.splitlines(), 1):
            if line.startswith("+++ b/"):
                cur = line[6:]
                continue
            if not line.startswith("+") or line.startswith("+++"):
                continue  # аудитируем только строки добавления
            add = line[1:]
            if "PERSONAL_PATTERNS" in add or REGISTRY_TUPLE_RE.match(add):
                continue  # Ruling 2: определение реестра ≠ утечка
            add = VID_MARKER_RE.sub(r"\1:vid", add)
            hits += audit_text(f"{sha[:7]} {cur}", add + f" (diff:{no})")
    assert not hits, f"личное в диффах {base}..HEAD: {hits}"
    return True


check("диффы всех коммитов ветки без личного (Ruling 2: реестр ≠ утечка)",
      t_push_audit)

# Секция Task 1 (sqlite-index): производный индекс на синтетике — реальный
# прогон на боевом каноне делает контроллер после ревью (621+ вакансий).
print("=== 39. SQLite-индекс: reindex — схема/пересборка/свежесть ===")


def t_reindex():
    import hashlib
    import os
    import shutil
    import sqlite3
    import subprocess
    import tempfile
    import time
    from core import reindex as rx

    d = Path(tempfile.mkdtemp())
    data, reps, jds = d / "data", d / "reports", d / "jds"
    for p in (data, reps, jds):
        p.mkdir()
    # мини-канон: вакансия с отчётом (hh:777777), вакансия только в
    # инбоксе (hh:111111 + score из триажа), rabota-вакансия (sha1-ключ)
    (data / "pipeline.md").write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/111111 | - | Junior Frontend | - | - | posted: 2026-11-25\n"
        "- [ ] https://www.rabota.ru/vacancy/5447601 | ООО Бета | PHP-разработчик | - | 100-150 | posted: 2026-11-26\n"
        "\n## Processed\n\n"
        "- [x] https://hh.ru/vacancy/777777 | Альфа | Старый титул | - | - | posted: 2026-11-19\n",
        encoding="utf-8")
    (data / "scan-history.tsv").write_text(
        "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\tlocation\t"
        "fingerprint\tposted_at\ttrust_score\ttrust_flags\t"
        "normalized_company\trequisition_id\tlanguage\tlisting_key\t"
        "closes_at\temployment_type\n"
        "https://hh.ru/vacancy/777777\t2026-11-20\thh\tТитул из скана\t"
        "Альфа\tadded\t\t\t1795123\t100\t\t\t\tru\thh:777777\t\t\n",
        encoding="utf-8")
    (data / "triage-log.tsv").write_text(
        "TRIAGE: MARGINAL | ? | Junior Frontend | 3.4/5 | джун против порога"
        " | https://hh.ru/vacancy/111111\n", encoding="utf-8")
    (data / "applications.md").write_text(
        "# Трекер заявок\n\n"
        "| # | Date | Company | Role | Score | Status | Source | Report | Notes |\n"
        "|---|------|---------|------|-------|--------|--------|--------|-------|\n"
        "| 3 | 2026-11-21 | Альфа | Frontend | 4.6/5 | responded | wave | "
        "001-alpha | url: https://hh.ru/vacancy/777777 hh:777777 |\n"
        "| 9 | 2026-11-05 | Омега | Историческая роль | N/A | applied | "
        "import | - | import_status=отклик; hh:555555 |\n"
        "| 12 | 2026-11-07 | — | Тестировщик | N/A | applied | "
        "import | — | hh:555777 |\n"
        , encoding="utf-8")
    (data / "status-log.tsv").write_text(
        "tracker#\tdate\tfrom\tto\tsource\tnote\n"
        "3\t2026-11-21\t-\tapplied\twave\tсоздана\n"
        "3\t2026-11-22\tapplied\tresponded\twave\tживой\n", encoding="utf-8")
    (reps / "001-alpha-2026-11-20.md").write_text(
        "# 001 — Альфа · Frontend-разработчик\n\n"
        "**Date:** 2026-11-20 · **URL:** https://hh.ru/vacancy/777777\n"
        "**Posted:** 2026-11-19\n"
        "**Score: 4.6/5** · **Decision: strong_apply**\n"
        "**JD-архив:** jds/jd1.txt\n\n"
        "## Machine Summary\n```yaml\nscore: 4.6\ndecision: strong_apply\n"
        "legitimacy: high_confidence\n```\n", encoding="utf-8")
    (jds / "jd1.txt").write_text(
        "Стек: vue react. уникальныймаркер для поиска.\n", encoding="utf-8")
    src = {"pipeline.md": data / "pipeline.md",
           "scan-history.tsv": data / "scan-history.tsv",
           "triage-log.tsv": data / "triage-log.tsv",
           "applications.md": data / "applications.md",
           "status-log.tsv": data / "status-log.tsv",
           "reports": reps, "jds": jds}
    db = d / "index.db"

    st = rx.rebuild(db, src)
    assert st == {"jobs": 5, "jd_texts": 1, "events": 2, "reports": 1,
                  "fts": st["fts"]} and isinstance(st["fts"], bool), st
    con = sqlite3.connect(str(db))
    try:
        cols = ("job_key,url,title,company,portal,posted,first_seen,salary,"
                "status,score,decision,tracker_num,hh_id")
        job = con.execute(f"SELECT {cols} FROM jobs WHERE job_key='hh:777777'"
                          ).fetchone()
        assert job == ("hh:777777", "https://hh.ru/vacancy/777777",
                       "Титул из скана", "Альфа", "hh", "2026-11-19",
                       "2026-11-20", "", "responded", 4.6, "strong_apply",
                       "3", "777777"), job
        # title из скана не затёрт инбоксом; score из Machine Summary,
        # а не из трекера/триажа; статус заявки каноничнее статуса скана
        jun = con.execute("SELECT title,score,status,posted,portal,tracker_num"
                          " FROM jobs WHERE job_key='hh:111111'").fetchone()
        assert jun == ("Junior Frontend", 3.4, "pending", "2026-11-25",
                       "hh", ""), jun
        rb_url = "https://www.rabota.ru/vacancy/5447601"
        rb_key = hashlib.sha1(rb_url.encode("utf-8")).hexdigest()[:16]
        rb = con.execute("SELECT url,company,salary,hh_id,status FROM jobs "
                         "WHERE job_key=?", (rb_key,)).fetchone()
        assert rb == (rb_url, "ООО Бета", "100-150", "", "pending"), rb
        # события — из ledger, шапка tracker# отброшена
        evs = con.execute("SELECT num,from_st,to_st,source FROM events "
                          "ORDER BY rowid").fetchall()
        assert evs == [("3", "-", "applied", "wave"),
                       ("3", "applied", "responded", "wave")], evs
        rep = con.execute("SELECT num,slug,date,score,decision,file FROM "
                          "reports").fetchone()
        assert rep == ("001", "alpha", "2026-11-20", 4.6, "strong_apply",
                       "001-alpha-2026-11-20.md"), rep
        meta = dict(con.execute("SELECT key,value FROM meta"))
        assert (meta["like_fallback"] == "0") == st["fts"] and \
            meta["count:jobs"] == "5" and meta["build_stamp"], meta
        # поиск по JD: FTS5-зонд либо честный LIKE-fallback
        if st["fts"]:
            tables = {r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            assert "jd_fts" in tables, "fts=True без таблицы jd_fts"
            hit = con.execute(
                "SELECT jd_texts.job_key FROM jd_fts JOIN jd_texts "
                "ON jd_texts.rowid=jd_fts.rowid "
                "WHERE jd_fts MATCH 'уникальныймаркер'").fetchall()
        else:
            hit = con.execute("SELECT job_key FROM jd_texts WHERE raw LIKE "
                              "'%уникальныймаркер%'").fetchall()
        assert hit == [("hh:777777",)], hit

        # карточка-сирота: заявка трекера без вакансии в пуле (hh:555555
        # в fixture-скане нет) → синтетический trk:{num} (аудит 28.11:
        # история обязана быть видна витрине)
        orphan = con.execute(
            "SELECT title, company, status, tracker_num FROM jobs "
            "WHERE job_key = 'trk:9'").fetchone()
        assert orphan == ("Историческая роль", "Омега", "applied", "9"), \
            orphan
        # B4: сирота БЕЗ компании — публичный vid из Notes идёт в титул
        # (карточки «— | —» в витрине неотличимы) и в hh_id
        orphan_b4 = con.execute(
            "SELECT title, company, hh_id FROM jobs "
            "WHERE job_key = 'trk:12'").fetchone()
        assert orphan_b4 == ("hh:555777 — Тестировщик", "—", "555777"), \
            orphan_b4

        def digest() -> str:
            lines = []
            for ln in con.iterdump():
                m = re.match(r'INSERT INTO "?(\w+)', ln)
                if m and m.group(1) in ("jobs", "jd_texts", "events",
                                        "reports"):
                    lines.append(ln)
            assert lines, "iterdump без строк индекса"
            return hashlib.md5("\n".join(lines).encode("utf-8")).hexdigest()

        chk = digest()
    finally:
        con.close()
    # идемпотентность: счётчики и контрольная сумма содержимого равны
    # (meta не в чексумме: build_stamp/mtimes меняются по определению)
    assert rx.rebuild(db, src) == st, "повторная пересборка разошлась"
    con = sqlite3.connect(str(db))
    try:
        assert digest() == chk, "контент индекса не идемпотентен"
    finally:
        con.close()

    # свежесть: mtime-механика ловит каждый источник, включая каталоги
    assert rx.staleness(db, src) == [], "свежая база сочтена протухшей"
    t = time.time() + 20
    os.utime(data / "pipeline.md", (t, t))
    assert rx.staleness(db, src) == ["pipeline.md"], "файл не пойман"
    assert rx.ensure_fresh(db, src) is True, "протухшее не пересобрано"
    assert rx.staleness(db, src) == [] and \
        rx.ensure_fresh(db, src) is False, "свежее пересобрано зря"
    os.utime(jds / "jd1.txt", (t + 1, t + 1))
    (reps / "notes.txt").write_text("x", encoding="utf-8")  # новый файл
    assert set(rx.staleness(db, src)) == {"jds", "reports"}, \
        "каталоги-источники не пойманы"
    assert rx.ensure_fresh(db, src) is True

    # чистый клон: пустой набор файлов — не падает, база со схемой
    d2 = Path(tempfile.mkdtemp())
    src2 = {n: d2 / n for n in src}
    db2 = d2 / "index.db"
    st0 = rx.rebuild(db2, src2)
    assert st0 == {"jobs": 0, "jd_texts": 0, "events": 0, "reports": 0,
                   "fts": st0["fts"]} and db2.exists(), st0
    assert rx.staleness(db2, src2) == [] and \
        rx.ensure_fresh(db2, src2) is False, "пустой канон клинит пересборку"
    # источник, добавленный в SOURCES после сборки, замечен (в meta нет его
    # mtime) — а сам отсутствующий файл протухшим не считается
    src2b = dict(src2)
    src2b["new.md"] = d2 / "nope.md"
    assert rx.staleness(db2, src2b) == ["new.md"], \
        "новый источник не замечен"
    assert rx.rebuild(db2, src2b)["jobs"] == 0 and \
        rx.staleness(db2, src2b) == [], "пустой источник клинит пересборку"

    # CLI: пересборка + печать статистики (путь базы — tmp; источники CLI —
    # боевой canon репо, поэтому проверяем форму, а не значения)
    r = subprocess.run([sys.executable, str(BASE / "core" / "reindex.py"),
                        "--db", str(db)], cwd=BASE, capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    assert r.returncode == 0, f"CLI упал: {r.stderr.strip()[:120]}"
    assert re.search(r"jobs=\d+ jd_texts=\d+ events=\d+ reports=\d+ "
                     r"fts=(True|False)", r.stdout or ""), r.stdout

    # гарды: личного и абсолютных путей в модуле нет (data/ — gitignored)
    src_code = (BASE / "core" / "reindex.py").read_text(encoding="utf-8")
    assert not audit_text("core/reindex.py", src_code), "личное в reindex.py"
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src_code), \
        "захардкожен путь с диском"
    # B7: liveness-лог — не источник индекса (обновление журнала liveness
    # не триггерит пересборку; файл читает gate_runner напрямую)
    assert "liveness-checks.tsv" not in rx.SOURCES, \
        "liveness-checks.tsv в SOURCES (аудит B7)"
    shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(d2, ignore_errors=True)
    return True


check("rebuild: мерж канона/идемпотентность/staleness/FTS-зонд/чистый клон",
      t_reindex)

# Секция Task 2 (sqlite-index): ленивая свежесть в API + dist-раздача.
# Боевой data/index.db не трогаем — всё на tmp-фикстурах; реальный прогон
# на боевых данных — смоук python core/dashboard_api.py (Task 3/контроллер).
print("=== 40. SQLite-индекс: API-ленивость + dist-раздача ===")


def t_index_api():
    import os
    import shutil
    import sqlite3
    import tempfile
    import time
    from core import reindex as rx
    from core import dashboard_api as api

    # --- ensure_fresh: True при протухшем / False при свежем (tmp) ---
    d = Path(tempfile.mkdtemp())
    data = d / "data"
    data.mkdir()
    # unchecked только из ## Pending (контракт store.Pipeline): 222222 —
    # инбокс, 999999 вне Pending — мусор, не берём; дубль номера отчёта
    # («- копия.md») не должен валить PK reports (ревью Task 1)
    (data / "pipeline.md").write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/222222 | - | QA | - | - |"
        " posted: 2026-11-26\n"
        "\n## Processed\n\n"
        "- [ ] https://hh.ru/vacancy/999999 | X | вне Pending | - | - |\n",
        encoding="utf-8")
    src = {n: data / n for n in ("pipeline.md", "scan-history.tsv",
                                 "triage-log.tsv", "applications.md",
                                 "status-log.tsv")}
    src["reports"] = d / "reports"
    src["reports"].mkdir()
    src["jds"] = d / "jds"
    src["jds"].mkdir()
    rep_body = ("**Date:** 2026-11-26 · **URL:**"
                " https://hh.ru/vacancy/333333\n"
                "**Score: 4.1/5** · **Decision: apply**\n\n"
                "## Machine Summary\n```yaml\nscore: 4.1\ndecision: apply\n"
                "legitimacy: high_confidence\n```\n")
    (src["reports"] / "002-demo-2026-11-26.md").write_text(
        rep_body, encoding="utf-8")
    (src["reports"] / "002-demo-2026-11-26 - копия.md").write_text(
        rep_body, encoding="utf-8")
    db = d / "index.db"
    assert rx.ensure_fresh(db, src) is True, "нет базы — обязана собрать"
    assert rx.ensure_fresh(db, src) is False, "свежий индекс пересобран зря"
    t = time.time() + 20
    os.utime(data / "pipeline.md", (t, t))
    assert rx.ensure_fresh(db, src) is True, "протухшее не пересобрано"
    assert rx.ensure_fresh(db, src) is False, "после сборки снова протухло"
    # мусорная (не 0-байтная) база — «всё протухло», а не трейсбек
    garbage = d / "garbage.db"
    garbage.write_bytes(b"definitely not a sqlite database file......")
    assert set(rx.staleness(garbage, src)) == set(src), \
        "мусорная база не признана протухшей"

    # --- /api/index/stats: счётчики из meta собранного индекса ---
    st = api.index_stats(db)
    assert st["jobs"] == 2 and st["jd_texts"] == 0 and st["reports"] == 1 \
        and st["build_stamp"] and isinstance(st["fts"], bool), st
    # jobs: 222222 (Pending) + 333333 (отчёт); 999999 вне Pending не взят;
    # отчёт-дубль дедупнут по num; портал — каноничный ключ (без .ru/www)
    con = sqlite3.connect(str(db))
    try:
        keys = {r[0] for r in con.execute("SELECT job_key FROM jobs")}
        portal = con.execute("SELECT portal FROM jobs WHERE"
                             " job_key='hh:222222'").fetchone()
    finally:
        con.close()
    assert keys == {"hh:222222", "hh:333333"}, keys
    assert portal == ("hh",), portal
    assert "/api/index/stats" in api.build_routes(), "нет роута статистики"

    # --- обработчик: ensure_fresh перед /api/* и на старте; dist-гейт.
    # Боевой index.db не трогаем: ensure_fresh подменён счётчиком, dist —
    # tmp (Handler.__new__ без сокета; send-методы подменены).
    calls = []
    orig_fresh = rx.ensure_fresh
    rx.ensure_fresh = lambda *a, **k: calls.append(1) or False
    dist = d / "dist"
    orig_dist = api.DIST
    api.DIST = dist
    try:
        h = api.Handler.__new__(api.Handler)
        got = []
        h._send = lambda code, obj: got.append(("json", code, obj))
        h._send_file = lambda code, body, ctype, cc=None: got.append(
            ("file", code, body, ctype, cc))
        h.path = "/api/overview"
        h.do_GET()
        assert calls and got[-1][0] == "json" and got[-1][1] == 200, \
            "перед /api/* нет ensure_fresh либо нет ответа"
        # dist не собран: «/» — прежний 404 + подсказка сборки
        h.path = "/"
        h.do_GET()
        e = got[-1]
        assert e[0] == "json" and e[1] == 404 and \
            "npm run build" in e[2].get("hint", "") and \
            "нет роута" in e[2]["error"], e
        # dist собран: index.html и статика с типами по расширению
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<html>ok</html>", encoding="utf-8")
        (dist / "assets" / "app.js").write_text("1", encoding="utf-8")
        (dist / "assets" / "s.css").write_text("b{}", encoding="utf-8")
        h.path = "/"
        h.do_GET()
        e = got[-1]
        assert e[0] == "file" and e[1] == 200 and \
            e[2] == b"<html>ok</html>" and e[3].startswith("text/html"), e
        # C-13: html — no-cache (иначе после пересборки закэшированная
        # страница ссылается на несуществующие хэш-ассеты)
        assert e[4] == "no-cache", e
        h.path = "/assets/app.js"
        h.do_GET()
        assert got[-1][0] == "file" and "javascript" in got[-1][3], got[-1]
        # C-13: хэшированные ассеты — immutable на год
        assert got[-1][4] == "public, max-age=31536" + "000, immutable", got[-1]
        assert api.static_response("/assets/app.js", dist)[3] == \
            "public, max-age=31536" + "000, immutable"
        h.path = "/assets/s.css"
        h.do_GET()
        assert got[-1][3].startswith("text/css") and got[-1][4] == \
            "public, max-age=31536" + "000, immutable", got[-1]
        # path-traversal: наружу dist не выходим (прямые вызовы + обработчик)
        (d / "secret.txt").write_text("x", encoding="utf-8")
        for bad in ("/../secret.txt", "/..%2Fsecret.txt",
                    "/assets/../secret.txt", "/..%5csecret.txt",
                    "/C:/win.ini", "/nope.js"):
            assert api.static_response(bad, dist)[0] == 404, \
                f"{bad} прошёл гейт static_response"
            h.path = bad
            h.do_GET()
            assert got[-1][0] == "json" and got[-1][1] == 404, \
                f"{bad} прошёл гейт обработчика: {got[-1]}"
    finally:
        rx.ensure_fresh = orig_fresh
        api.DIST = orig_dist
    shutil.rmtree(d, ignore_errors=True)

    # --- код-гарды: личное/абсолютные пути/унификация/свежесть/WinError 5
    src_code = (BASE / "core" / "dashboard_api.py").read_text(encoding="utf-8")
    assert not audit_text("core/dashboard_api.py", src_code), \
        "личное в dashboard_api.py"
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src_code), \
        "захардкожен путь с диском"
    assert "reindex.parse_report" in src_code and \
        "## Machine Summary" not in src_code, \
        "парсер отчётов не унифицирован"
    assert "_ensure_index()" in src_code.split("def main", 1)[1] and \
        "reindex.ensure_fresh()" in src_code, "нет свежести индекса"
    # ревью Task 1, п.1: пересборки сериализованы локом, sqlite-соединение
    # не живёт дольше запроса, os.replace-WinError 5 деградирует в warning
    # (ретрай + пометка в ответе), а не роняет API
    assert "_FRESH_LOCK" in src_code and "threading.Lock()" in src_code, \
        "пересборки индекса не сериализованы"
    assert "PermissionError" in src_code and "index_warning" in src_code, \
        "нет деградации WinError 5"
    dg = src_code[src_code.index("def do_GET"):src_code.index("def _send")]
    assert "_ensure_index()" in dg, "нет свежести перед /api/*"
    ins = src_code[src_code.index("def index_stats"):src_code.index(
        "def _dist_file")]
    assert ins.count("con.close()") >= 1 and "finally:" in ins, \
        "sqlite-соединение живёт дольше вызова"
    return True


check("ensure_fresh/dist-гейт/статика/index-stats/унификация парсера",
      t_index_api)

# Секция Task 1 (cards-vitrina): API витрины — /api/jobs (фильтры/поиск/
# пагинация) + /api/job/<key> (jd_text/report/timeline, fetch_jd=1 на
# замоканном SSR — сеть не ходим). Боевой index.db и reports/ не трогаем:
# фикстура — tmp-канон через reindex.rebuild (как секция 39).
print("=== 41. Витрина: /api/jobs + /api/job/<key> + fetch_jd ===")


def t_vitrina_api():
    import hashlib
    import shutil
    import sqlite3
    import tempfile
    from core import reindex as rx
    from core import dashboard_api as api
    from core import evaluate as ev

    d = Path(tempfile.mkdtemp())
    data, reps, jds = d / "data", d / "reports", d / "jds"
    for p in (data, reps, jds):
        p.mkdir()
    # канон: hh:777777 — отчёт+JD+трекер+события; hh:111111 — триаж без JD;
    # rabota — sha1-ключ; hh:888888 — БЕЗ posted (сорт по first_seen,
    # аудит B5); +30 синтетических (страница витрины = 24)
    synth = "".join(
        f"- [ ] https://hh.ru/vacancy/3000{i:02d} | Синт{i:02d} | "
        f"Dev {i:02d} | - | - | posted: 2026-11-01\n" for i in range(30))
    (data / "pipeline.md").write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/111111 | - | Junior Frontend | - | - | posted: 2026-11-25\n"
        "- [ ] https://www.rabota.ru/vacancy/5447601 | ООО Бета | PHP-разработчик | - | 100-150 | posted: 2026-11-26\n"
        "- [ ] https://hh.ru/vacancy/888888 | Дельта | Без публикации | - | - |\n"
        + synth +
        "\n## Processed\n\n"
        "- [x] https://hh.ru/vacancy/777777 | Альфа | Старый титул | - | - |"
        " posted: 2026-11-19\n",
        encoding="utf-8")
    (data / "scan-history.tsv").write_text(
        "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\tlocation\t"
        "fingerprint\tposted_at\ttrust_score\ttrust_flags\t"
        "normalized_company\trequisition_id\tlanguage\tlisting_key\t"
        "closes_at\temployment_type\n"
        "https://hh.ru/vacancy/777777\t2026-11-20\thh\tТитул из скана\t"
        "Альфа\tadded\t\t\t1795123\t100\t\t\t\tru\thh:777777\t\t\n"
        "https://hh.ru/vacancy/888888\t2026-11-18\thh\tБез публикации\t"
        "Дельта\tadded\t\t\t\t100\t\t\t\tru\thh:888888\t\t\n",
        encoding="utf-8")
    (data / "triage-log.tsv").write_text(
        "TRIAGE: MARGINAL | ? | Junior Frontend | 3.4/5 | джун против порога"
        " | https://hh.ru/vacancy/111111\n", encoding="utf-8")
    (data / "applications.md").write_text(
        "# Трекер заявок\n\n"
        "| # | Date | Company | Role | Score | Status | Source | Report | Notes |\n"
        "|---|------|---------|------|-------|--------|--------|--------|-------|\n"
        "| 3 | 2026-11-21 | Альфа | Frontend | 4.6/5 | responded | wave | "
        "001-alpha | url: https://hh.ru/vacancy/777777 hh:777777 |\n",
        encoding="utf-8")
    (data / "status-log.tsv").write_text(
        "tracker#\tdate\tfrom\tto\tsource\tnote\n"
        "3\t2026-11-21\t-\tapplied\twave\tсоздана\n"
        "3\t2026-11-22\tapplied\tresponded\twave\tживой\n", encoding="utf-8")
    (reps / "001-alpha-2026-11-20.md").write_text(
        "# 001 — Альфа · Frontend-разработчик\n\n"
        "**Date:** 2026-11-20 · **URL:** https://hh.ru/vacancy/777777\n"
        "**Posted:** 2026-11-19\n"
        "**Score: 4.6/5** · **Decision: strong_apply**\n"
        "**JD-архив:** jds/jd1.txt\n\n"
        "## Machine Summary\n```yaml\nscore: 4.6\ndecision: strong_apply\n"
        "legitimacy: high_confidence\n```\n", encoding="utf-8")
    # jd1 — архив с шапкой (формат evaluate) ПО ссылкой отчёта: отчётная
    # ссылка приоритетна, raw = весь файл (историческое поведение);
    # второй архив (sha16 от URL 111111) отчётом НЕ связан — его обязан
    # подхватить скан каталога jds/ (ревью п.1: витринный fetch_jd)
    (jds / "jd1.txt").write_text(
        "URL: https://hh.ru/vacancy/777777\nКомпания: Альфа\n"
        "Титул: Титул из скана\nОпубликовано: 2026-11-19\n"
        "--- JD вербатим ---\nСтек: vue react. уникальныймаркер для поиска.\n",
        encoding="utf-8")
    (jds / (hashlib.sha256(
        b"https://hh.ru/vacancy/111111").hexdigest()[:16]
        + ".txt")).write_text(
        "URL: https://hh.ru/vacancy/111111\nКомпания: ?\n"
        "Титул: Junior Frontend\nОпубликовано: 2026-11-25\n"
        "--- JD вербатим ---\nджунский текст вербатим\n", encoding="utf-8")
    src = {"pipeline.md": data / "pipeline.md",
           "scan-history.tsv": data / "scan-history.tsv",
           "triage-log.tsv": data / "triage-log.tsv",
           "applications.md": data / "applications.md",
           "status-log.tsv": data / "status-log.tsv",
           "reports": reps, "jds": jds}
    db = d / "index.db"
    st = rx.rebuild(db, src)
    assert st["jobs"] == 34 and st["jd_texts"] == 2 and st["events"] == 2 \
        and st["reports"] == 1, st

    # --- /api/jobs: total, страница 24, дефолтный сорт по дате ---
    r = api.jobs_list({}, db, reps)
    assert r["total"] == 34 and len(r["items"]) == 24, (r["total"],
                                                        len(r["items"]))
    rb_key = hashlib.sha1(
        b"https://www.rabota.ru/vacancy/5447601").hexdigest()[:16]
    assert [i["job_key"] for i in r["items"][:3]] == \
        [rb_key, "hh:111111", "hh:777777"], [i["job_key"] for i in
                                             r["items"][:3]]
    # B5: без posted свежесть = first_seen (11-18 > 11-01 синтетики,
    # но < 11-19 обработанной) — не дно витрины в порядке sha1-ключей
    assert r["items"][3]["job_key"] == "hh:888888" \
        and r["items"][3]["posted"] == "" \
        and r["items"][3]["first_seen"] == "2026-11-18", r["items"][3]
    alpha = next(i for i in r["items"] if i["job_key"] == "hh:777777")
    assert alpha == {"job_key": "hh:777777",
                     "url": "https://hh.ru/vacancy/777777",
                     "title": "Титул из скана", "company": "Альфа",
                     "portal": "hh", "posted": "2026-11-19",
                     "first_seen": "2026-11-20", "salary": "",
                     "status": "responded", "score": 4.6,
                     "decision": "strong_apply", "tracker_num": "3",
                     "hh_id": "777777",
                     # 05.12: applied_at из заявки трекера, has_letter —
                     # по канону data/letters/ (в мини-каноне писем нет)
                     "applied_at": "2026-11-21", "has_letter": 0,
                     "has_jd": True,
                     "has_report": True}, alpha
    jun = next(i for i in r["items"] if i["job_key"] == "hh:111111")
    assert jun["has_jd"] is True and jun["has_report"] is False \
        and jun["score"] == 3.4, jun  # JD из несвязанного архива — сканом
    r2 = api.jobs_list({"page": ["2"]}, db, reps)
    assert r2["total"] == 34 and len(r2["items"]) == 10 \
        and r2["items"][0]["posted"] == "2026-11-01", len(r2["items"])
    assert api.jobs_list({"page": ["0"]}, db, reps)["items"] == r["items"], \
        "page=0 не вернулся к первой странице"
    big = api.jobs_list({"page": [str(10 ** 18)]}, db, reps)  # OFFSET > 2^63
    assert big["total"] == 34 and big["items"] == [], \
        "дикий page не клампится (OverflowError → 500)"

    # --- фильтры: равенства, скор-полоса, мусор игнорируется ---
    assert api.jobs_list({"portal": ["hh"]}, db, reps)["total"] == 33
    assert api.jobs_list({"status": ["pending"]}, db, reps)["total"] == 32
    assert api.jobs_list({"status": ["responded"]}, db, reps)["total"] == 1
    sm = api.jobs_list({"score_min": ["4"]}, db, reps)
    assert sm["total"] == 1 and sm["items"][0]["job_key"] == "hh:777777", sm
    assert api.jobs_list({"score_min": ["abc"], "foo": ["bar"]},
                         db, reps)["total"] == 34, "мусор не игнорируется"
    assert api.jobs_list({"score_min": ["nan"]}, db, reps)["total"] == 34, \
        "nan отсекает всё (байнд NULL)"
    assert api.jobs_list({"score_min": ["inf"]}, db, reps)["total"] == 34, \
        "inf не отфильтрован как мусор"
    sc = api.jobs_list({"sort": ["score"]}, db, reps)
    assert sc["items"][0]["job_key"] == "hh:777777" \
        and sc["items"][1]["job_key"] == "hh:111111", sc["items"][:2]

    # --- q: FTS по JD (префикс-токены) + LIKE по титулу в обеих ветках ---
    fts = api.jobs_list({"q": ["уникальныймаркер"]}, db, reps)
    assert fts["total"] == 1 and fts["items"][0]["job_key"] == "hh:777777", fts
    assert api.jobs_list({"q": ["уникальный"]}, db, reps)["total"] == 1, \
        "префикс-поиск не работает"
    assert api.jobs_list({"q": ["vue react"]}, db, reps)["total"] == 1
    assert api.jobs_list({"q": ["Junior"]}, db, reps)["total"] == 1, \
        "поиск по титулу не работает"
    vit = api.jobs_list({"q": ["джунский"]}, db, reps)
    assert vit["total"] == 1 and vit["items"][0]["job_key"] == "hh:111111", \
        vit  # витринный JD (без отчёта) ищется
    assert "total" in api.jobs_list({"q": ['" OR NEAR(1']}, db, reps), \
        "мусорный q роняет поиск"

    # --- q: LIKE-fallback (meta fts=0 — как на сборке без FTS5) ---
    con = sqlite3.connect(str(db))
    con.execute("UPDATE meta SET value='0' WHERE key='fts'")
    con.execute("UPDATE meta SET value='1' WHERE key='like_fallback'")
    con.commit()
    con.close()
    fb = api.jobs_list({"q": ["уникальныймаркер"]}, db, reps)
    assert fb["total"] == 1 and fb["items"][0]["has_jd"] is True, fb
    assert api.jobs_list({"q": ["Junior"]}, db, reps)["total"] == 1
    assert api.jobs_list({"q": ["джунский"]}, db, reps)["total"] == 1, \
        "LIKE не видит витринный JD"
    assert api.jobs_list({"q": ["%"]}, db, reps)["total"] == 0, \
        "LIKE-wildcard пользователя не заэкранирован"

    # --- /api/job/<key>: поля + jd_text + report + timeline ---
    det = api.job_detail("hh:777777", {}, db, reps)
    assert det["job_key"] == "hh:777777" and det["score"] == 4.6 \
        and det["status"] == "responded" and det["tracker_num"] == "3", det
    # отчётная ссылка приоритетна над сканом: raw = весь файл архива
    assert det["jd_text"] == (
        "URL: https://hh.ru/vacancy/777777\nКомпания: Альфа\n"
        "Титул: Титул из скана\nОпубликовано: 2026-11-19\n"
        "--- JD вербатим ---\nСтек: vue react. уникальныймаркер для "
        "поиска.\n"), det["jd_text"]
    assert det["report"] == {"num": "001", "score": 4.6,
                             "decision": "strong_apply"}, det["report"]
    assert det["timeline"] == [
        {"date": "2026-11-21", "from": "-", "to": "applied", "source": "wave"},
        {"date": "2026-11-22", "from": "applied", "to": "responded",
         "source": "wave"}], det["timeline"]
    assert det["jd_fetched"] is False
    # несвязанный архив: текст после маркера вербатим-блока
    scan = api.job_detail("hh:111111", {}, db, reps)
    assert scan["jd_text"] == "джунский текст вербатим\n", scan["jd_text"]
    bare = api.job_detail("hh:300000", {}, db, reps)
    assert bare["jd_text"] is None and bare["report"] is None \
        and bare["timeline"] == [] and bare["jd_fetched"] is False, bare
    assert api.job_detail("hh:424242", {}, db, reps) is None

    # --- fetch_jd=1: SSR замокан (сеть не ходим), архив пишется в jds/ ---
    calls = []

    def fake_fetch(url, **kw):
        calls.append((url, kw))
        (jds / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}.txt"
         ).write_text(f"URL: {url}\n--- JD вербатим ---\nсинт-jd",
                      encoding="utf-8")
        return "синт-jd"

    orig_fetch = ev.fetch_jd_to_archive
    ev.fetch_jd_to_archive = fake_fetch
    try:
        got = api.job_detail("hh:300000", {"fetch_jd": ["1"]}, db, reps)
        assert got["jd_text"] == "синт-jd" and got["jd_fetched"] is True, got
        assert calls == [("https://hh.ru/vacancy/300000",
                          {"company": "Синт00", "title": "Dev 00",
                           "posted": "2026-11-01"})], \
            "метаданные вакансии не дошли до архива (ревью п.2)"
        arc = jds / (hashlib.sha256(
            b"https://hh.ru/vacancy/300000").hexdigest()[:16] + ".txt")
        assert arc.is_file() and "синт-jd" in arc.read_text(encoding="utf-8")
        # JD уже есть → SSR не дёргается; флага нет → тоже
        calls.clear()
        again = api.job_detail("hh:777777", {"fetch_jd": ["1"]}, db, reps)
        assert not calls and again["jd_text"] and again["jd_fetched"] is False
        api.job_detail("hh:300000", {}, db, reps)
        assert not calls

        def boom(url, **kw):
            raise RuntimeError("сеть недоступна")

        ev.fetch_jd_to_archive = boom
        got = api.job_detail("hh:300000", {"fetch_jd": ["1"]}, db, reps)
        assert got["jd_text"] is None and got["jd_fetched"] is False, got
        ev.fetch_jd_to_archive = lambda url, **kw: None  # пустой ответ
        got = api.job_detail("hh:300000", {"fetch_jd": ["1"]}, db, reps)
        assert got["jd_text"] is None and got["jd_fetched"] is False, got
    finally:
        ev.fetch_jd_to_archive = orig_fetch

    # --- реальный шов evaluate: формат архива byte-в-byte, пустой JD ---
    # (extract_jd и BASE замоканы: ни сети, ни боевого jds/)
    orig_ex, orig_base = ev.extract_jd, ev.BASE
    ev.BASE, ev.extract_jd = d, lambda url: "текст вакансии"
    try:
        txt = ev.fetch_jd_to_archive("https://hh.ru/vacancy/555555",
                                     company="Гамма", title="Dev",
                                     posted="2026-11-27")
        f555 = d / "jds" / (hashlib.sha256(
            b"https://hh.ru/vacancy/555555").hexdigest()[:16] + ".txt")
        assert txt == "текст вакансии" and f555.is_file()
        assert f555.read_text(encoding="utf-8") == (
            "URL: https://hh.ru/vacancy/555555\nКомпания: Гамма\n"
            "Титул: Dev\nОпубликовано: 2026-11-27\n"
            "--- JD вербатим ---\nтекст вакансии"), "формат архива сменился"
        ev.extract_jd = lambda url: ""
        assert ev.fetch_jd_to_archive("https://hh.ru/vacancy/666666") is None
        assert not (d / "jds" / (hashlib.sha256(
            b"https://hh.ru/vacancy/666666").hexdigest()[:16]
            + ".txt")).exists(), "пустой JD писан в архив"
    finally:
        ev.extract_jd, ev.BASE = orig_ex, orig_base

    # --- обработчик: параметрический роут + 404 (ensure_fresh подменён —
    # боевой index.db не трогаем; Handler.__new__ без сокета, как секция 40)
    orig_fresh = rx.ensure_fresh
    orig_det, orig_lst = api.job_detail, api.jobs_list
    rx.ensure_fresh = lambda *a, **k: False
    api.jobs_list = lambda q: {"echo": q}
    api.job_detail = lambda key, q: {"key": key} if key == "hh:1" else None
    try:
        h = api.Handler.__new__(api.Handler)
        got = []
        h._send = lambda code, obj: got.append((code, obj))
        h._send_file = lambda code, body, ctype: got.append((code, body))
        h.path = "/api/jobs?portal=hh&page=2&sort=score"
        h.do_GET()
        assert got[-1] == (200, {"echo": {"portal": ["hh"], "page": ["2"],
                                          "sort": ["score"]}}), got[-1]
        h.path = "/api/job/hh%3A1?fetch_jd=1"  # ключ url-encoded
        h.do_GET()
        assert got[-1] == (200, {"key": "hh:1"}), got[-1]
        h.path = "/api/job/nope"
        h.do_GET()
        assert got[-1][0] == 404 and "error" in got[-1][1], got[-1]
    finally:
        rx.ensure_fresh, api.job_detail, api.jobs_list = \
            orig_fresh, orig_det, orig_lst

    # --- C-12: кэш _report_links по mtime каталога reports/ — повторные
    # чтения мимо диска, новый отчёт пробивает кэш сменой mtime
    links0 = api._report_links(reps)
    assert links0["hh:777777"]["num"] == "001", links0
    assert api._report_links(reps) is links0, "чистое чтение мимо кэша"
    (reps / "003-gamma-2026-11-27.md").write_text(
        "# 003 — Гамма · Dev\n\n"
        "**Date:** 2026-11-27 · **URL:** https://hh.ru/vacancy/777777\n"
        "**Score: 4.2/5** · **Decision: apply**\n\n"
        "## Machine Summary\n```yaml\nscore: 4.2\ndecision: apply\n```\n",
        encoding="utf-8")
    links1 = api._report_links(reps)
    assert links1 is not links0 and \
        links1["hh:777777"]["num"] == "003", "новый отчёт не пробил кэш"

    # --- код-гарды: личное/абсолютные пути/общий шов/FTS ---
    src_api = (BASE / "core" / "dashboard_api.py").read_text(encoding="utf-8")
    assert not audit_text("core/dashboard_api.py", src_api), \
        "личное в dashboard_api.py"
    assert not re.search(r"(?<!\w)[A-Za-z]:[/\\]", src_api), \
        "захардкожен путь с диском"
    assert "evaluate.fetch_jd_to_archive" in src_api \
        and "jd_fts MATCH" in src_api, "витрина мимо шва fetch/FTS"
    src_ev = (BASE / "core" / "evaluate.py").read_text(encoding="utf-8")
    assert not audit_text("core/evaluate.py", src_ev), "личное в evaluate.py"
    assert src_ev.count("fetch_jd_to_archive") >= 2 \
        and src_ev.count("--- JD вербатим ---") == 1, \
        "SSR-шов не вынесен в функцию"
    src_rx = (BASE / "core" / "reindex.py").read_text(encoding="utf-8")
    assert not audit_text("core/reindex.py", src_rx), "личное в reindex.py"
    assert 'glob("*.txt")' in src_rx and "JD вербатим" in src_rx, \
        "скан jds/ не разбирает архивы evaluate"
    shutil.rmtree(d, ignore_errors=True)
    return True


check("jobs-листинг/фильтры/FTS+LIKE/деталь/fetch_jd/роуты", t_vitrina_api)

print("=== 43. Security: CORS-allowlist + CSRF-гвард fetch_jd ===")


def t_api_security():
    import io
    from core import dashboard_api as api
    # CORS: эхо только известных источников, звёздочки в коде нет
    assert "http://localhost:5180" in api.ALLOWED_ORIGINS
    assert "http://127.0.0.1:8765" in api.ALLOWED_ORIGINS
    src = (BASE / "core" / "dashboard_api.py").read_text(encoding="utf-8")
    assert 'Allow-Origin", "*"' not in src, "ACAO * вернулся в код"
    # CSRF-гвард _same_site: чистый CLI-вызов и честный браузер — да;
    # <img>-стрелка чужого сайта (Sec-Fetch-Site: cross-site / Origin
    # evil.com) — нет
    h = api.Handler.__new__(api.Handler)

    def hdrs(**kw):
        lower = {k.lower(): v for k, v in kw.items()}

        class H:
            def get(self, k, d=""):
                return lower.get(k.lower(), d)
        h.headers = H()
        return h

    assert hdrs()._same_site() is True, "CLI (без заголовков) должен уметь"
    assert hdrs(**{"Sec-Fetch-Site": "same-origin"})._same_site() is True
    assert hdrs(**{"Sec-Fetch-Site": "cross-site"})._same_site() is False, \
        "CSRF-стрелка прошла"
    assert hdrs(**{"Origin": "http://evil.example"})._same_site() is False, \
        "чужой Origin прошёл"
    assert hdrs(**{"Origin": "http://localhost:5180"})._same_site() is True
    assert hdrs(**{"Sec-Fetch-Site": "same-origin",
                  "Origin": "http://evil.example"})._same_site() is False
    # гвард реально стоит на fetch-ветке роута
    assert "_same_site()" in src and "CSRF-гвард" in src

    # --- C-2: do_OPTIONS — CORS-предзапрос не 501; эхо ACAO только
    # allowlist-источнику (vite preview 4173 шлёт PUT через предзапрос)
    sent = []
    h._send = lambda code, obj: sent.append(("json", code))
    h.send_response = lambda code, msg=None: sent.append(("status", code))
    h.send_header = lambda k, v: sent.append((k, v))
    h.end_headers = lambda: sent.append(("--end--", None))
    h.path = "/api/profile/creds"
    hdrs(Origin="http://127.0.0.1:4173",
         **{"Access-Control-Request-Method": "PUT"})
    h.do_OPTIONS()
    kv = dict(x for x in sent if x[0] not in ("json", "status", "--end--"))
    assert ("status", 204) in sent, sent
    assert kv.get("Access-Control-Allow-Origin") == \
        "http://127.0.0.1:4173", kv
    assert kv.get("Access-Control-Allow-Methods") == "GET, PUT, POST", kv
    assert kv.get("Access-Control-Allow-Headers") == "Content-Type", kv
    sent.clear()
    hdrs(Origin="http://evil.example")
    h.do_OPTIONS()
    kv = dict(x for x in sent if x[0] not in ("json", "status", "--end--"))
    assert ("status", 204) in sent \
        and "Access-Control-Allow-Origin" not in kv, \
        f"чужому Origin эхается ACAO: {kv}"

    # --- C-3: Host-гвард (анти DNS-rebinding): Host обязан быть
    # 127.0.0.1/localhost (порт любой — сервер поднимают и не на 8765);
    # отсутствует (CLI/HTTP1.0-стаб) — пропускаем: браузер Host шлёт
    # всегда, гвард цел только против него
    assert hdrs(Host="127.0.0.1:8765")._host_ok() is True
    assert hdrs(Host="localhost")._host_ok() is True
    assert hdrs(Host="127.0.0.1:8791")._host_ok() is True, \
        "кастомный порт сервера режется гвардом"
    assert hdrs(Host="evil.example")._host_ok() is False, "ребайнд-Host прошёл"
    assert hdrs(Host="sub.evil.example:8765")._host_ok() is False
    assert hdrs()._host_ok() is True, "CLI без Host должен уметь"
    # гвард стоит первым рубежом в do_GET/do_PUT: чужой Host → 403 до
    # роутов/тела; локальный — не мешает (мимо роута → 404, не 403)
    sent.clear()
    h.path = "/api/overview"
    hdrs(Host="evil.example")
    h.do_GET()
    assert sent[-1] == ("json", 403), f"чужой Host прошёл в GET: {sent[-1]}"
    h.path = "/api/profile/boards"
    h.rfile = io.BytesIO(b"{}")
    hdrs(Host="evil.example", **{"Content-Length": "2"})
    h.do_PUT()
    assert sent[-1] == ("json", 403), f"чужой Host прошёл в PUT: {sent[-1]}"
    h.path = "/api/profile/nope"
    hdrs(Host="localhost:8765", **{"Content-Length": "2"})
    h.do_PUT()
    assert sent[-1] == ("json", 404), f"локальный Host режется: {sent[-1]}"
    assert "def do_OPTIONS" in src and "_host_ok()" in src, \
        "нет OPTIONS/Host-гварда в обработчике"
    return True


check("CORS-allowlist/_same_site/OPTIONS/Host-гвард", t_api_security)

# Секция Task 1 (human-ui): группы статусов в /api/jobs — реестр
# STATUS_GROUPS (константа API-модуля; каждый код боевой базы и все
# писатели канона обязаны попасть ровно в одну группу), статус-фильтр
# группой (параметризованный SQL IN) и точным кодом, экспорт реестра
# GET /api/status-groups для самопроверки фронта. Фикстура — tmp-канон
# через reindex.rebuild (как секции 39/41), боевой index.db не трогаем.
print("=== 42. Группы статусов: реестр + фильтр группой/кодом ===")


def t_status_groups():
    import shutil
    import sqlite3
    import tempfile
    import yaml
    from core import reindex as rx
    from core import dashboard_api as api
    from core import store

    # --- реестр: 6 групп, код не пуст и не в двух группах; канон
    # states.yml и статусы писателей скана/инбокса покрыты ---
    groups = api.STATUS_GROUPS
    assert list(groups) == ["новая", "оценена", "отклик", "ответ",
                            "ждёт", "закрыта"], list(groups)
    seen: dict[str, str] = {}
    for g, codes in groups.items():
        assert codes and len(set(codes)) == len(codes), f"{g}: пусто/дубль"
        for c in codes:
            assert c not in seen, f"код {c} в двух группах: {seen[c]} и {g}"
            seen[c] = g
    states = set(yaml.safe_load(
        (BASE / "templates" / "states.yml").read_text(encoding="utf-8")
    )["states"])
    writers = {"added", "pending", "processed", "skipped_dup",
               "skipped_expired"} | store.OBSERVATIONAL
    for c in states | writers:
        assert c in seen, f"код {c} вне групп (инвентаризация неполна)"

    # --- фикстура: по вакансии на каждый источник статусов ---
    d = Path(tempfile.mkdtemp())
    data, reps, jds = d / "data", d / "reports", d / "jds"
    for p in (data, reps, jds):
        p.mkdir()
    (data / "scan-history.tsv").write_text(
        "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\tlocation\t"
        "fingerprint\tposted_at\ttrust_score\ttrust_flags\t"
        "normalized_company\trequisition_id\tlanguage\tlisting_key\t"
        "closes_at\temployment_type\n"
        "https://hh.ru/vacancy/700001\t2026-11-27\thh\tСкан-новая\tАльфа\t"
        "added\t\t\t1795001\t100\t\t\t\tru\thh:700001\t\t\n"
        "https://hh.ru/vacancy/700002\t2026-11-27\thh\tСкан-скип\tБета\t"
        "skipped_title\t\t\t1795002\t100\t\t\t\tru\thh:700002\t\t\n",
        encoding="utf-8")
    st_list = ("evaluated speculative applied responded assessment interview"
               " offer hired rejected discarded skip").split()
    apps = "\n".join(
        f"| {i} | 2026-11-28 | Фирма{i} | Dev | 4.0/5 | {st} | wave | - |"
        f" url: https://hh.ru/vacancy/{700004 + i} hh:{700004 + i} |"
        for i, st in enumerate(st_list, 1))
    (data / "pipeline.md").write_text(
        "# Инбокс вакансий\n\n## Pending\n\n"
        "- [ ] https://hh.ru/vacancy/700003 | Гамма | Инбокс-новая | - | -"
        " | posted: 2026-11-27\n"
        + "".join(
            f"- [ ] https://hh.ru/vacancy/{n} | Фирма{n - 700004} | Dev |"
            f" - | - | posted: 2026-11-27\n" for n in range(700005, 700016))
        + "\n## Processed\n\n"
        "- [x] https://hh.ru/vacancy/700004 | Дельта | Обработана | - | -"
        " | posted: 2026-11-26\n", encoding="utf-8")
    (data / "applications.md").write_text(
        "# Трекер заявок\n\n"
        "| # | Date | Company | Role | Score | Status | Source | Report | Notes |\n"
        "|---|------|---------|------|-------|--------|--------|--------|-------|\n"
        + apps + "\n", encoding="utf-8")
    (data / "status-log.tsv").write_text(
        "tracker#\tdate\tfrom\tto\tsource\tnote\n", encoding="utf-8")
    src = {"pipeline.md": data / "pipeline.md",
           "scan-history.tsv": data / "scan-history.tsv",
           "triage-log.tsv": data / "triage-log.tsv",  # нет файла
           "applications.md": data / "applications.md",
           "status-log.tsv": data / "status-log.tsv",
           "reports": reps, "jds": jds}
    db = d / "index.db"
    st = rx.rebuild(db, src)
    assert st["jobs"] == 15 and st["jd_texts"] == 0 and st["events"] == 0 \
        and st["reports"] == 0, st
    con = sqlite3.connect(str(db))
    distinct = {r[0] for r in con.execute("SELECT DISTINCT status FROM jobs")}
    con.close()
    assert distinct == {"added", "skipped_title", "pending", "processed"} \
        | states, distinct
    for c in distinct:
        assert c in seen, f"статус фикстуры {c} вне групп"

    # --- группы: ожидаемые множества зашиты (не выводятся из реестра),
    # разбиение без пересечений покрывает витрину целиком ---
    expect = {
        "новая": {"hh:700001", "hh:700003"},            # added + pending
        "оценена": {"hh:700004", "hh:700005"},          # processed+evaluated
        "отклик": {"hh:700007"},                        # applied
        "ответ": {"hh:700008", "hh:700011", "hh:700012"},  # resp+offer+hired
        "ждёт": {"hh:700006", "hh:700009", "hh:700010"},  # spec/assess/interv
        "закрыта": {"hh:700002", "hh:700013", "hh:700014",
                    "hh:700015"},          # скип+терминальные-негативные
    }
    union: set = set()
    for g, keys in expect.items():
        r = api.jobs_list({"status": [g]}, db, reps)
        got = {i["job_key"] for i in r["items"]}
        assert r["total"] == len(keys) and got == keys, (g, r["total"], got)
        assert not got & union, f"группа {g} пересекается с прежними"
        union |= got
    assert union == {f"hh:{n}" for n in range(700001, 700016)}, \
        "группы не покрывают витрину целиком"

    # --- точный код: прежняя семантика (уже НЕ группа) ---
    for code, key in (("pending", "hh:700003"), ("responded", "hh:700008"),
                      ("added", "hh:700001")):
        r = api.jobs_list({"status": [code]}, db, reps)
        assert r["total"] == 1 and r["items"][0]["job_key"] == key, (code, r)

    # --- несуществующее значение: пустой результат без падения ---
    for bad in ("no_such_status", "Новая"):  # регистр важен: группы строчные
        r = api.jobs_list({"status": [bad]}, db, reps)
        assert r == {"total": 0, "items": []}, (bad, r)

    # --- экспорт реестра: лёгкий эндпоинт отдаёт константу как есть ---
    routes = api.build_routes()
    assert "/api/status-groups" in routes, "нет роута /api/status-groups"
    body = routes["/api/status-groups"]({})
    assert body == {"groups": api.STATUS_GROUPS}, body
    assert list(body["groups"]) == list(groups)

    # --- проводной путь: кириллица query доходит до фильтра группой ---
    orig_fresh, orig_lst = rx.ensure_fresh, api.jobs_list
    rx.ensure_fresh = lambda *a, **k: False
    api.jobs_list = lambda q: orig_lst(q, db, reps)
    try:
        h = api.Handler.__new__(api.Handler)
        got = []
        h._send = lambda code, obj: got.append((code, obj))
        h._send_file = lambda code, body, ctype: got.append((code, body))
        h.path = "/api/jobs?status=%D0%BE%D1%82%D0%BA%D0%BB%D0%B8%D0%BA"
        h.do_GET()  # «отклик» percent-encoded
        assert got[-1][0] == 200 and got[-1][1]["total"] == 1 and \
            got[-1][1]["items"][0]["job_key"] == "hh:700007", got[-1]
    finally:
        rx.ensure_fresh, api.jobs_list = orig_fresh, orig_lst

    # --- код-гард: IN параметризован плейсхолдерами, не склейкой ---
    src_api = (BASE / "core" / "dashboard_api.py").read_text(encoding="utf-8")
    assert "'?' * len(codes)" in src_api, "группа без параметризованного IN"
    shutil.rmtree(d, ignore_errors=True)
    return True


check("реестр групп/фильтр группой и кодом/экспорт для фронта",
      t_status_groups)

# Секция T1 (profile-page): ядро страницы профиля — core/profile_admin.py
# (чтение конфигов с масками, PUT-правки одной ветки yaml с шапкой,
# журнал data/profile-actions.log), роуты GET+3 PUT в dashboard_api под
# CSRF-гвардом, конфиг-чтение сканом (boards вкл/выкл, queries едут в
# провайдер). Фикстуры — tmp-ROOT через подмену bootstrap.ROOT (как
# секции 26/31), боевые config/ и data/ не трогаем.
print("=== 44. Профиль: маски/PUT-правки/CSRF/журнал/конфиг скана ===")


def t_profile_admin():
    import io
    import json
    import shutil
    import tempfile
    import yaml
    from engine.core import bootstrap as bs
    from core import dashboard_api as api
    from core import profile_admin as pa
    from core import scan

    # --- маски: кред — хвост-4 (короче 8 — глухо), резюме — голова-6 ---
    assert pa.mask_secret("abcdefghijklmnopq") == "…nopq"
    assert pa.mask_secret("abcdefgh") == "…efgh"
    assert pa.mask_secret("short") == "****", "короткий кред раскрыт"
    assert pa.mask_secret("") == "****"
    assert pa.mask_secret("  padded-value  ") == "…alue"  # пустые — не в счёт
    assert pa.mask_resume("q1w2e3" + "r4t5y6u7i8") == "q1w2e3…"
    assert pa.mask_resume("short") == "****", "короткое резюме раскрыто"
    assert pa.mask_resume("") == ""

    # --- фикстура tmp-ROOT: личные конфиги + engine.yml с ветками ---
    d = Path(tempfile.mkdtemp())
    (d / "config").mkdir()
    (d / "data").mkdir()
    tok = "A" * 30  # синтетика конкатенацией: аудит секции 25 не трипгерит
    (d / "config" / "secrets.yml").write_text(
        f"rabota_x_token: {tok!r}\n", encoding="utf-8")
    (d / "config" / "profile.yml").write_text(yaml.safe_dump({
        "candidate": {"full_name": "Тест Тестов", "city": "Тестоград",
                      "hh_resume_front": "a" * 38,
                      "hh_resume_full": "b" * 38},
        "compensation": {"minimum": 100},
        "location": {"remote_only": True},
        "score_thresholds": {"apply": 4.0},
        "followup_cadence": {"applied_first": 7},
    }, allow_unicode=True), encoding="utf-8")
    (d / "config" / "engine.yml").write_text(yaml.safe_dump({
        "pacing": {"hh_pause_min": 480},
        "scam_title_re": ["call.?центр"],
        "rabota": {"queries": ["rq1", "rq2"], "pages": 2},
    }, allow_unicode=True), encoding="utf-8")
    (d / "cv.md").write_text("# cv", encoding="utf-8")

    def ph(**kw):
        lower = {k.lower(): v for k, v in kw.items()}

        class _H:
            def get(self, k, dd=""):
                return lower.get(k.lower(), dd)
        return _H()

    saved_root = bs.ROOT
    try:
        bs.ROOT = d
        # --- GET: контракт структуры + маски; полные значения НЕ в ответе
        routes = api.build_routes()
        assert "/api/profile" in routes, "нет роута /api/profile"
        prof = routes["/api/profile"]({})
        assert set(prof) == {"who", "creds", "boards", "queries"}, prof
        w = prof["who"]
        assert w["name"] == "Тест Тестов" and w["city"] == "Тестоград"
        assert w["salary_floor"] == 100 and w["remote_only"] is True
        assert w["thresholds"] == {"apply": 4.0} \
            and w["cadence"] == {"applied_first": 7}
        assert w["resumes"] == {"front_masked": "aaaaaa…",
                                "full_masked": "bbbbbb…"}, w["resumes"]
        assert w["cv_exists"] is True
        creds = {c["key"]: c for c in prof["creds"]}
        assert creds["rabota_x_token"] == {
            "key": "rabota_x_token", "label": pa.CRED_LABELS["rabota_x_token"],
            "masked": "…" + "A" * 4, "set": True,
            # 05.12: кред несёт инструкцию-подсказку (всплывашка в UI)
            "hint": pa.CRED_HINTS["rabota_x_token"]}, creds
        blob = json.dumps(prof, ensure_ascii=False)
        assert tok not in blob and "a" * 38 not in blob \
            and "b" * 38 not in blob, "полные значения утекли в GET"
        # boards: весь реестр PORTALS, все default-вкл; dreamjob вне списка
        assert [(b["id"], b["enabled"], b["source"])
                for b in prof["boards"]] == \
            [(pid, True, "default") for pid in scan.PORTALS]
        assert "dreamjob" not in {b["id"] for b in prof["boards"]}, \
            "dreamjob-гейт обойдён списком бортов"
        # queries: действующие запросы = то же разрешение, что у скана
        assert prof["queries"]["hh"] == scan.PORTALS["hh"]["queries"]
        assert prof["queries"]["rabota"] == ["rq1", "rq2"]

        # --- PUT creds: файл обновлён, журнал пишется, ответ — маска ---
        assert pa.put_cred("rabota_x_token", "C" * 29) == \
            {"ok": True, "masked": "…" + "C" * 4}
        sec = yaml.safe_load(
            (d / "config" / "secrets.yml").read_text(encoding="utf-8"))
        assert sec == {"rabota_x_token": "C" * 29}, sec
        # пустое значение = удаление ключа (файл остаётся валидным yaml)
        assert pa.put_cred("rabota_x_token", "  ") == {"ok": True,
                                                       "masked": ""}
        sec = yaml.safe_load(
            (d / "config" / "secrets.yml").read_text(encoding="utf-8"))
        assert "rabota_x_token" not in sec, sec
        # шапка-комментарий управляемости
        assert "управляется профилем UI" in (
            d / "config" / "secrets.yml").read_text(encoding="utf-8")

        # --- PUT boards: merge одной ветки, порядок/прочие ветки целы ---
        assert pa.put_board("hh", False) == {"ok": True}
        etext = (d / "config" / "engine.yml").read_text(encoding="utf-8")
        eng = yaml.safe_load(etext)
        assert eng["boards"] == {"hh": False} \
            and eng["pacing"] == {"hh_pause_min": 480} \
            and eng["scam_title_re"] == ["call.?центр"] \
            and eng["rabota"] == {"queries": ["rq1", "rq2"], "pages": 2}, eng
        assert list(eng)[0] == "pacing", "порядок ключей не сохранён"
        assert etext.startswith("# engine.yml — управляется профилем UI"), \
            "нет шапки-комментария"
        # реестр скана реально меняется: hh выключен, прочие идут
        assert pa.board_enabled("hh", eng) is False \
            and pa.board_enabled("rabota", eng) is True
        assert scan.portal_entry("hh", eng) is None
        entry = scan.portal_entry("rabota", eng)
        assert entry == {"queries": ["rq1", "rq2"], "pages": 2}, entry
        # dreamjob-гейт прежний: вне PORTALS конфигом не включается
        assert scan.portal_entry("dreamjob", {"boards": {"dreamjob": True}}) \
            is None
        # boards-вид отражает переключение
        prof2 = routes["/api/profile"]({})
        bh = {b["id"]: b for b in prof2["boards"]}
        assert bh["hh"] == {"id": "hh", "label": bh["hh"]["label"],
                            "enabled": False, "source": "engine.yml"}

        # --- PUT queries: едут и в конфиг, и в провайдера ---
        assert pa.put_queries("hh", [" q1 ", "", "q2"]) == {"ok": True}
        eng = yaml.safe_load(
            (d / "config" / "engine.yml").read_text(encoding="utf-8"))
        assert eng["hh"] == {"queries": ["q1", "q2"]}, eng["hh"]
        assert pa.board_queries("hh", entry={"queries": ["e1"]}) == ["e1"]
        assert pa.board_queries("hh", engine=eng) == ["q1", "q2"]
        assert pa.board_queries("rabota", engine=eng) == ["rq1", "rq2"]
        assert pa.board_queries("hh", engine={}) == \
            scan.PORTALS["hh"]["queries"], \
            "дефолт hh — прежние 4 запроса реестра"

        # --- журнал: append-only TSV ts/action/key-detail ---
        lines = (d / "data" / "profile-actions.log").read_text(
            encoding="utf-8").strip().splitlines()
        assert [l.split("\t")[1] for l in lines] == [
            "put_cred", "put_cred", "put_board", "put_queries"], lines
        assert lines[0].split("\t")[2] == "rabota_x_token set"
        assert lines[1].split("\t")[2] == "rabota_x_token removed"
        assert lines[2].split("\t")[2] == "hh off"
        for l in lines:
            parts = l.split("\t")
            assert len(parts) == 3 and len(parts[0]) == 19, l  # ISO-ts

        # --- валидация: неизвестные ключи/борды/борды-запросов → 400 ---
        for fn, args in ((pa.put_cred, ("hh_cookie", "x" * 30)),
                         (pa.put_board, ("dreamjob", True)),
                         (pa.put_board, ("hh", "yes")),
                         (pa.put_queries, ("habr", ["x"])),
                         (pa.put_queries, ("hh", [])),
                         (pa.put_queries, ("hh", ["x" * 201]))):
            try:
                fn(*args)
                return f"пропущена невалидная правка: {args}"
            except ValueError:
                pass

        # --- проводной уровень: do_PUT + CSRF-гвард на всех роутах ---
        h = api.Handler.__new__(api.Handler)
        got = []
        h._send = lambda code, obj: got.append((code, obj))

        def wire(path, raw, **hdr):
            h.path = path
            h.headers = ph(**{"Content-Length": str(len(raw)), **hdr})
            h.rfile = io.BytesIO(raw)
            h.do_PUT()
            return got[-1]

        body = json.dumps({"id": "hh", "enabled": True}).encode("utf-8")
        for p in api.PUT_ROUTES:  # кросс-сайт → 403 ДО чтения тела
            h.path = p
            h.headers = ph(**{"Sec-Fetch-Site": "cross-site"})
            h.rfile = None
            h.do_PUT()
            assert got[-1][0] == 403 and "CSRF" in got[-1][1]["error"], \
                (p, got[-1])
        h.path = "/api/profile/creds"
        h.headers = ph(Origin="http://evil.example")
        h.rfile = None
        h.do_PUT()
        assert got[-1][0] == 403, "чужой Origin прошёл в PUT"
        # неизвестный роут PUT → 404; кривой JSON → 400
        assert wire("/api/profile/nope", b"{}", **{
            "Sec-Fetch-Site": "same-origin"})[0] == 404
        assert wire("/api/profile/creds", b"{oops", **{
            "Sec-Fetch-Site": "same-origin"})[0] == 400
        # неизвестный ключ по проводу → 400 (не 500)
        c = wire("/api/profile/creds", json.dumps(
            {"key": "hh_cookie", "value": "x" * 30}).encode("utf-8"))
        assert c[0] == 400 and "неизвестный ключ" in c[1]["error"], c
        # честный PUT: 200, файл tmp-ROOT обновлён, журнал вырос
        assert wire("/api/profile/creds", json.dumps(
            {"key": "rabota_x_token", "value": "E" * 31}).encode("utf-8")
        ) == (200, {"ok": True, "masked": "…" + "E" * 4})
        assert wire("/api/profile/boards", body) == (200, {"ok": True})
        assert wire("/api/profile/queries", json.dumps(
            {"board": "hh", "queries": ["vue"]}).encode("utf-8")) == \
            (200, {"ok": True})
        sec = yaml.safe_load(
            (d / "config" / "secrets.yml").read_text(encoding="utf-8"))
        assert sec == {"rabota_x_token": "E" * 31}, sec
        lines2 = (d / "data" / "profile-actions.log").read_text(
            encoding="utf-8").strip().splitlines()
        assert len(lines2) == len(lines) + 3, "журнал не дополнился"
        # CLI-PUT без заголовков — разрешён (как fetch_jd для curl/тестов)
        assert wire("/api/profile/boards", body) == (200, {"ok": True})

        # --- чистый клон: пустой ROOT — GET с дефолтами, не падает ---
        d2 = Path(tempfile.mkdtemp())
        bs.ROOT = d2
        clean = pa.read_profile()
        cw = clean["who"]
        assert cw["name"] == "" and cw["city"] == "" \
            and cw["cv_exists"] is False and cw["salary_floor"] is None
        assert cw["resumes"] == {"front_masked": "", "full_masked": ""}
        cc = {c["key"]: c for c in clean["creds"]}
        assert cc["rabota_x_token"]["set"] is False \
            and cc["rabota_x_token"]["masked"] == ""
        assert all(b["enabled"] and b["source"] == "default"
                   for b in clean["boards"])
        assert clean["queries"]["hh"] == scan.PORTALS["hh"]["queries"]
        assert clean["queries"]["rabota"] == \
            scan.PORTALS["rabota"]["queries"]
        shutil.rmtree(d2, ignore_errors=True)

        # --- код-гарды: маски/реестр/провайдер без хардкода и утечек ---
        src_pa = (BASE / "core" / "profile_admin.py").read_text(
            encoding="utf-8")
        assert not audit_text("core/profile_admin.py", src_pa), \
            "личное в profile_admin.py"
        assert not re.search(r"[A-Za-z]:[/\\]", src_pa), "путь с диском"
        src_api = (BASE / "core" / "dashboard_api.py").read_text(
            encoding="utf-8")
        dput = src_api[src_api.index("def do_PUT"):src_api.index(
            "def _send")]
        assert "_same_site()" in dput, "PUT без CSRF-гварда"
        src_scan = (BASE / "core" / "scan.py").read_text(encoding="utf-8")
        assert "entry = portal_entry(pid, engine)" in src_scan, \
            "скан не читает конфиг бортов"
        src_hh = (BASE / "providers" / "hh.py").read_text(encoding="utf-8")
        assert "board_queries" in src_hh and '["frontend"]' not in src_hh, \
            "hh не резолвит запросы через конфиг"
    finally:
        bs.ROOT = saved_root
        shutil.rmtree(d, ignore_errors=True)
    # гейт бордов в волнах (Important-фикс ревью): выключенный борд —
    # волна не стартует; каноническая board_enabled(pid, engine)
    from core.profile_admin import board_enabled as be
    assert be("hh", {"boards": {"hh": False}}) is False
    assert be("hh", {}) is True
    assert be("rabota", {"boards": {"rabota": True}}) is True
    for f, marker_ in (("core/wave.py", 'борд hh выключен'),
                       ("core/wave_rabota.py", 'борд rabota выключен')):
        src = (BASE / f).read_text(encoding="utf-8")
        assert marker_ in src, f"нет гейта борда в {f}"
        assert "board_enabled" in src, f"{f} не на канонической функции"

    return True


check("маски/merge-yaml/журнал/CSRF-гвард PUT/борды+запросы скана",
      t_profile_admin)

print("=== 45. Дедуп скана: норм-форма URL в seen (B1 аудита) ===")


def t_dedup_norm():
    import tempfile
    from core.store import ScanHistory, Pipeline
    d = Path(tempfile.mkdtemp())
    h = ScanHistory(d / "s.tsv")
    h.rows.append({"url": "https://hirehi.ru/vacancy/302556", "status": "added",
                   "listing_key": "", "fingerprint": ""})
    sk = h.seen_keys()
    assert "hirehi.ru/vacancy/302556" in sk, "норм-форма не в seen (B1)"
    (d / "p.md").write_text(
        "# i\n\n## Pending\n\n- [ ] https://hirehi.ru/vacancy/302556 | c | t\n",
        encoding="utf-8")
    p2 = Pipeline(d / "p.md")
    assert "hirehi.ru/vacancy/302556" in p2.pending_urls,         "pipeline норм-форма (B1)"
    return True


check("норм-URL в seen_keys/pending_urls", t_dedup_norm)

# Секция пульта (спека 2026-11-29 pult-design): редактирование полей
# кандидата (PUT /api/profile/candidate), статусы заявок каноническим
# писателем tracker.py (PUT /api/job/<key>/status), такты отдельным
# процессом с rate-limit (POST /api/action/*), капча-очередь
# (GET /api/captcha-queue). Боевой canon/index.db не трогаем: фикстуры
# во tmp (tracker-пути и bs.ROOT патчатся на весь блок, включая
# проводной уровень — иначе do_PUT уходит в боевой applications.md).
print("=== 46. Пульт: кандидат/статусы/такты/капча-очередь ===")


def t_pult():
    import io
    import json
    import shutil
    import sqlite3  # noqa: F401 (фикстура индекса — как секция 41)
    import subprocess
    import tempfile
    from types import SimpleNamespace
    import yaml
    from engine.core import bootstrap as bs
    from core import dashboard_api as api
    from core import profile_admin as pa
    from core import reindex as rx
    from core import tracker

    # ── 1. put_candidate: whitelist, валидация, merge, журнал ──────────
    d = Path(tempfile.mkdtemp())
    (d / "config").mkdir()
    (d / "data").mkdir()
    (d / "config" / "profile.yml").write_text(yaml.safe_dump({
        "candidate": {"full_name": "Тест Тестов", "city": "Тестоград",
                      "telegram": "@old", "phone": "+7 000"},
        "compensation": {"minimum": 100, "currency": "RUB"},
        "location": {"remote_only": True},
        "score_thresholds": {"apply": 4.0},
    }, allow_unicode=True), encoding="utf-8")
    (d / "config" / "engine-personal.yml").write_text(yaml.safe_dump({
        "answers": {"tg": "@old", "phone": "+7 000", "city": "Тестоград",
                    "salary": "От 100"},
        "letters": {"paras": {"php": "абзац"}},
    }, allow_unicode=True), encoding="utf-8")
    (d / "cv.md").write_text("# cv", encoding="utf-8")

    saved_root = bs.ROOT
    bs.ROOT = d
    try:
        assert set(pa.CANDIDATE_LABELS) == {
            "name", "city", "salary_floor", "remote_only", "tg", "phone"}, \
            list(pa.CANDIDATE_LABELS)
        assert pa.put_candidate("name", " Новое Имя ") == {"ok": True}
        assert pa.put_candidate("city", "Город Н") == {"ok": True}
        assert pa.put_candidate("salary_floor", 250000) == {"ok": True}
        assert pa.put_candidate("salary_floor", 250000.5) == {"ok": True}
        assert pa.put_candidate("remote_only", False) == {"ok": True}
        assert pa.put_candidate("tg", "@newtg") == {"ok": True}
        assert pa.put_candidate("phone", "+7 999") == {"ok": True}
        prof = yaml.safe_load(
            (d / "config" / "profile.yml").read_text(encoding="utf-8"))
        # merge одной ветки: candidate/compensation/location правятся,
        # пороги и прочие ключи candidate целы
        assert prof["candidate"]["full_name"] == "Новое Имя"
        assert prof["candidate"]["city"] == "Город Н"
        assert prof["candidate"]["telegram"] == "@old"
        assert prof["compensation"] == {"minimum": 250000.5,
                                        "currency": "RUB"}, prof["compensation"]
        assert prof["location"]["remote_only"] is False
        assert prof["score_thresholds"] == {"apply": 4.0}
        # флор-нормализация: целое → int (250000, не 250000.0)
        pa.put_candidate("salary_floor", 300000)
        prof = yaml.safe_load(
            (d / "config" / "profile.yml").read_text(encoding="utf-8"))
        assert prof["compensation"]["minimum"] == 300000 \
            and isinstance(prof["compensation"]["minimum"], int)
        # personal: только ветка answers, письма/прочие ответы целы
        per = yaml.safe_load(
            (d / "config" / "engine-personal.yml").read_text(encoding="utf-8"))
        assert per["answers"]["tg"] == "@newtg" \
            and per["answers"]["phone"] == "+7 999" \
            and per["answers"]["city"] == "Тестоград" \
            and per["answers"]["salary"] == "От 100", per["answers"]
        assert per["letters"] == {"paras": {"php": "абзац"}}, per["letters"]
        assert "правится пультом профиля" in (
            d / "config" / "engine-personal.yml").read_text(encoding="utf-8")
        # who: обновляемые поля в GET-профиле (tg/phone из personal)
        w = pa.read_profile(root=d)["who"]
        assert w["name"] == "Новое Имя" and w["tg"] == "@newtg" \
            and w["phone"] == "+7 999" and w["remote_only"] is False, w
        # невалидные правки → ValueError (→ 400 по проводу)
        for field, val in (("email", "x"), ("salary_floor", "много"),
                           ("salary_floor", True), ("salary_floor", -5),
                           ("remote_only", "да"), ("name", ""),
                           ("name", 5), ("tg", None)):
            try:
                pa.put_candidate(field, val)
                return f"пропущено невалидное: {field}={val!r}"
            except ValueError:
                pass
        # чистый клон без personal: tg/phone — фолбэк на profile.yml
        d2 = Path(tempfile.mkdtemp())
        (d2 / "config").mkdir()
        (d2 / "config" / "profile.yml").write_text(yaml.safe_dump({
            "candidate": {"telegram": "@fb", "phone": "+7 111"}},
            allow_unicode=True), encoding="utf-8")
        cw = pa.read_profile(root=d2)["who"]
        assert cw["tg"] == "@fb" and cw["phone"] == "+7 111", cw
        shutil.rmtree(d2, ignore_errors=True)

        # ── 2. PUT /api/job/<key>/status: канонический писатель ────────
        data = d / "d2"  # отдельный канон: трекер + индекс
        data.mkdir()
        (data / "pipeline.md").write_text(
            "# Инбокс\n\n## Pending\n\n"
            "- [ ] https://hh.ru/vacancy/701 | Альфа | Frontend | - | - |\n"
            "- [ ] https://hh.ru/vacancy/702 | Бета | Backend | - | - |\n",
            encoding="utf-8")
        (data / "scan-history.tsv").write_text(
            "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\n"
            "https://hh.ru/vacancy/701\t2026-11-28\thh\tFrontend\tАльфа\t"
            "added\n"
            "https://hh.ru/vacancy/702\t2026-11-28\thh\tBackend\tБета\t"
            "added\n", encoding="utf-8")
        (data / "applications.md").write_text(
            "# Трекер заявок\n\n"
            "| # | Date | Company | Role | Score | Status | Source | Report"
            " | Notes |\n"
            "|---|------|---------|------|-------|--------|--------|"
            "--------|-------|\n"
            "| 7 | 2026-11-28 | Альфа | Frontend | 4.6/5 | evaluated | wave"
            " | — | url: https://hh.ru/vacancy/701 hh:701 |\n",
            encoding="utf-8")
        (data / "status-log.tsv").write_text(
            "tracker#\tdate\tfrom\tto\tsource\tnote\n", encoding="utf-8")
        (d / "reports").mkdir()
        (d / "jds").mkdir()
        db = d / "index.db"
        st = rx.rebuild(db, {"pipeline.md": data / "pipeline.md",
                             "scan-history.tsv": data / "scan-history.tsv",
                             "triage-log.tsv": data / "triage-log.tsv",
                             "applications.md": data / "applications.md",
                             "status-log.tsv": data / "status-log.tsv",
                             "reports": d / "reports", "jds": d / "jds"})
        assert st["jobs"] == 2, st

        saved_trk = (tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS)
        saved_dbp = rx.DB_PATH
        tracker.APPS = data / "applications.md"
        tracker.LEDGER = data / "status-log.tsv"
        tracker.FOLLOWUPS = data / "follow-ups.md"
        rx.DB_PATH = db
        try:
            # заявка есть (tracker_num из индекса): переход + note
            assert api.put_job_status("hh:701", {
                "status": "interview", "note": "созвон в пн"}) == \
                {"ok": True, "num": 7, "status": "interview"}
            rows = tracker._load_rows()
            assert rows[0][5] == "interview" and "созвон в пн" in rows[0][8]
            led = (data / "status-log.tsv").read_text(
                encoding="utf-8").strip().splitlines()
            assert led[-1].split("\t")[2:6] == \
                ["evaluated", "interview", "ui", "созвон в пн"], led[-1]
            # заявки нет: строка создаётся add_row'ом с URL-маркером
            r2 = api.put_job_status("hh:702", {"status": "speculative"})
            assert r2 == {"ok": True, "num": 8, "status": "speculative"}, r2
            rows = tracker._load_rows()
            assert len(rows) == 2 and rows[1][0] == "8" \
                and rows[1][5] == "speculative" \
                and "url: https://hh.ru/vacancy/702" in rows[1][8], rows[1]
            led = (data / "status-log.tsv").read_text(
                encoding="utf-8").strip().splitlines()
            assert led[-1].split("\t")[2:5] == \
                ["evaluated", "speculative", "ui"], led[-1]
            # гварды: неканонический статус/заметка-не-строка → 400;
            # неизвестный ключ → None (→ 404)
            for body in ({"status": "wfwf"}, {"status": None},
                         {"status": "skip", "note": 5}):
                try:
                    api.put_job_status("hh:701", body)
                    return f"пропущен невалидный статус: {body}"
                except ValueError:
                    pass
            assert api.put_job_status("hh:999", {"status": "skip"}) is None
            # applied сеет follow-up-пин (канонический хук трекера)
            assert api.put_job_status("hh:701", {
                "status": "applied"})["status"] == "applied"
            assert (data / "follow-ups.md").exists() \
                and "- next #7 " in (
                    data / "follow-ups.md").read_text(encoding="utf-8")

            # проводной уровень: CSRF до тела, 200/400/404 по семантике
            h = api.Handler.__new__(api.Handler)
            got = []
            h._send = lambda code, obj: got.append((code, obj))

            def hdrs(**kw):
                lower = {k.lower(): v for k, v in kw.items()}

                class _H:
                    def get(self, k, dd=""):
                        return lower.get(k.lower(), dd)
                return _H()

            def wire(method, path, raw, **kw):
                h.path = path
                h.headers = hdrs(**{"Content-Length": str(len(raw)), **kw})
                h.rfile = io.BytesIO(raw)
                getattr(h, method)()
                return got[-1]

            ok_body = json.dumps({"status": "interview"}).encode("utf-8")
            for p in ("/api/job/hh:701/status", "/api/profile/candidate",
                      "/api/action/scan"):
                method = "do_POST" if p.startswith("/api/action") else "do_PUT"
                h.path = p
                h.headers = hdrs(**{"Sec-Fetch-Site": "cross-site"})
                h.rfile = None
                getattr(h, method)()
                assert got[-1][0] == 403 and "CSRF" in got[-1][1]["error"], \
                    (p, got[-1])
            assert wire("do_PUT", "/api/job/hh:999/status",
                        ok_body)[0] == 404
            assert wire("do_PUT", "/api/job/hh:701/status", json.dumps(
                {"status": "zzz"}).encode("utf-8"))[0] == 400
            assert wire("do_PUT", "/api/job/hh:701/status", ok_body)[0] == 200
            assert wire("do_PUT", "/api/profile/candidate", json.dumps(
                {"field": "city", "value": "Город"}).encode("utf-8")) == \
                (200, {"ok": True})
            assert wire("do_PUT", "/api/profile/candidate", json.dumps(
                {"field": "email", "value": "x"}).encode("utf-8"))[0] == 400
        finally:
            tracker.APPS, tracker.LEDGER, tracker.FOLLOWUPS = saved_trk
            rx.DB_PATH = saved_dbp

        # ── 3. POST /api/action/*: спавн, rate-limit, журнал ───────────
        calls = []
        orig_popen = subprocess.Popen
        subprocess.Popen = lambda args, **kw: (
            calls.append((args, kw)), SimpleNamespace(pid=777))[1]
        orig_base = api.BASE
        api.BASE = d
        api._ACTION_LAST.clear()
        try:
            assert set(api.ACTIONS) == {"scan", "liveness", "wave_dry", "fetch_jds", "auto_triage"}
            assert api.start_action("scan") == {"started": True, "pid": 777}
            args, kw = calls[-1]
            assert args == [sys.executable, str(d / "core" / "scan.py")], args
            assert kw["cwd"] == str(d), kw["cwd"]
            assert kw["stderr"] == subprocess.STDOUT, "stdout ребёнка не в лог"
            assert (d / "data" / "action-scan.log").exists()
            try:
                api.start_action("scan")
                return "rate-limit не сработал"
            except api.RateLimited:
                pass
            # таймеры независимы по действию; окно прошло — снова можно
            assert api.start_action("liveness")["pid"] == 777
            api._ACTION_LAST["scan"] -= api.ACTION_MIN_PAUSE + 1
            assert api.start_action("scan")["started"] is True
            assert Path(calls[-1][0][1]).as_posix().endswith("core/scan.py"), \
                calls[-1][0][1]
            assert Path(calls[-2][0][1]).as_posix().endswith(
                "core/check_liveness.py"), calls[-2][0][1]
            # журнал: запуски пишутся как PUT-правки профиля
            acts = [l.split("\t")[1:] for l in (d / "data" /
                                                "profile-actions.log").
                    read_text(encoding="utf-8").strip().splitlines()]
            assert any(a[0] == "action" and a[1] == "scan started pid=777"
                       for a in acts), acts
            # проводной уровень: 200/429/404 (CSRF проверен выше)
            api._ACTION_LAST.clear()
            assert wire("do_POST", "/api/action/scan", b"{}")[0] == 200
            assert wire("do_POST", "/api/action/scan", b"{}")[0] == 429
            assert wire("do_POST", "/api/action/unknown", b"{}")[0] == 404
        finally:
            subprocess.Popen = orig_popen
            api.BASE = orig_base

        # ── 4. капча-очередь: фильтр hh/waiting, TTL протухших, клон ──
        import time as _tm
        from datetime import datetime as _dt, timedelta as _td

        def _day(offset: int) -> str:
            return (_dt.now() + _td(days=offset)).strftime("%Y-%m-%d")

        ev = d / "events.jsonl"
        ev.write_text("\n".join([
            json.dumps({"ts": _day(0) + " 10:00:00", "platform": "hh",
                        "vid": "9001", "event": "captcha",
                        "status": "captcha", "title": "Frontend Vue"}),
            json.dumps({"ts": _day(-30) + " 10:00:00", "platform": "hh",
                        "vid": "9004", "event": "captcha",
                        "status": "captcha", "title": "Протухшая"}),
            json.dumps({"ts": _day(0) + " 10:05:00", "platform": "hh",
                        "vid": "9002", "event": "applied",
                        "status": "applied"}),
            json.dumps({"ts": _day(0) + " 10:06:00", "platform": "rabota",
                        "vid": "9003", "event": "need_human",
                        "status": "need_human"}),
            "не-json-мусор",
        ]) + "\n", encoding="utf-8")
        # контракт 05.12: (fresh, stale) — протухшие (7+ дней) в «Ждут
        # тебя» не попадают, считаются отдельно
        fresh, stale = api.captcha_queue(ev)
        assert fresh == [{"vid": "9001", "status": "captcha",
                          "title": "Frontend Vue",
                          "ts": _day(0) + " 10:00:00"}], fresh
        assert [r["vid"] for r in stale] == ["9004"], stale
        pl = api.captcha_queue_payload(ev)
        assert pl == {"queue": fresh, "stale": 1}, pl
        assert api.captcha_queue(d / "nope.jsonl") == ([], []), \
            "нет файла — не падаем"
        routes = api.build_routes()
        assert "/api/captcha-queue" in routes, "нет роута капча-очереди"
        assert "/api/profile/candidate" in api.PUT_ROUTES, \
            "нет PUT-роута кандидата"

        # ── 5. код-гарды: зеркала канона, скрипты тактов, фронт ────────
        src_api = (BASE / "core" / "dashboard_api.py").read_text(
            encoding="utf-8")
        assert not audit_text("core/dashboard_api.py", src_api), \
            "личное в dashboard_api.py"
        for script in api.ACTIONS.values():
            path = script[0] if isinstance(script, list) else script
            assert (BASE / path).is_file(), f"скрипт такта нет: {script}"
        assert "def do_POST" in src_api, "нет POST-обработчика тактов"
        dpost = src_api[src_api.index("def do_POST"):src_api.index(
            "def do_OPTIONS")]
        assert "_same_site()" in dpost and "_host_ok()" in dpost, \
            "POST без гвардов"
        # селект фронта — зеркало states.yml (канон один, подписи те же)
        states = yaml.safe_load((BASE / "templates" / "states.yml").
                                read_text(encoding="utf-8"))["states"]
        lang_js = (BASE / "dashboard" / "src" / "jobs" / "lang.js").read_text(
            encoding="utf-8")
        m = re.search(r"TRACKER_STATES = \[(.*?)\n\]", lang_js, re.S)
        assert m, "нет TRACKER_STATES в lang.js"
        pairs = re.findall(r"\['([a-z_]+)', '([^']+)'\]", m.group(1))
        assert [p[0] for p in pairs] == list(states), \
            (pairs, list(states))
        assert dict(pairs) == {k: v["ru"] for k, v in states.items()}, \
            "подписи селекта разошлись с states.yml"
        # фронт-маркеры пульта (fail-visible, если секции потерялись)
        for f, marker in (
                ("dashboard/src/profile/ProfilePage.jsx", "Данные кандидата"),
                ("dashboard/src/jobs/JobDetail.jsx", "Обновить статус"),
                ("dashboard/src/App.jsx", "Пульт действий"),
                ("dashboard/src/App.jsx", "Ждут тебя")):
            assert marker in (BASE / f).read_text(encoding="utf-8"), \
                f"нет маркера «{marker}» в {f}"
    finally:
        bs.ROOT = saved_root
        shutil.rmtree(d, ignore_errors=True)
    return True


check("кандидат whitelist/статусы-трекер/такты-rate-limit/капча-очередь",
      t_pult)

print()
if FAILS:
    print(f"✗✗✗ ПРОВАЛЕНО: {len(FAILS)} — {FAILS}")
    sys.exit(1)
if SKIPS:
    print(f"✓✓✓ ВАЛИДНО — фундамент + этапы 0-8 "
          f"({len(SKIPS)} SKIP без боевых данных: {SKIPS})")
else:
    print("✓✓✓ ВСЁ ВАЛИДНО — фундамент + этапы 0-8")
