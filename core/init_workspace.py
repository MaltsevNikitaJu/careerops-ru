# -*- coding: utf-8 -*-
"""init_workspace.py — развернуть пустой рабочий каталог из examples/.

Для чистого клона репозитория: создаёт конфиги из шаблонов и пустые
data-файлы с правильными заголовками. Ничего не перезаписывает
(существующие файлы не трогает — откат безопасен).

Шаблоны несут валидные по ФОРМЕ заглушки (hex-длины, ключи, пороги) —
чистый клон после init проходит validate.py целиком (кроме секций,
которым нужны боевые прогоны конвейера). Содержательное (реальные id,
токены, истории) заменяется владельцем.

Запуск: python core/init_workspace.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent

# (источник-шаблон, назначение)
COPY = [
    ("examples/profile.example.yml", "config/profile.yml"),
    ("examples/secrets.example.yml", "config/secrets.yml"),
    ("examples/engine-personal.yml", "config/engine-personal.yml"),
    ("examples/cv.example.md", "cv.md"),
    ("examples/story-seeds.example.yml", "data/story-seeds.yml"),
    ("examples/cv-facts.example.json", "config/cv-facts.json"),
]

# (путь, содержимое-болванка)
CREATE = [
    ("data/scan-history.tsv",
     "url\tfirst_seen\tportal\ttitle\tcompany\tstatus\tlocation\t"
     "fingerprint\tposted_at\ttrust_score\ttrust_flags\t"
     "normalized_company\trequisition_id\tlanguage\tlisting_key\t"
     "closes_at\temployment_type\n"),
    ("data/liveness-checks.tsv", "url\tchecked_at\tresult\n"),
    ("data/triage-log.tsv", ""),
    ("data/pipeline.md",
     "# Инбокс вакансий (Pending → оценка → Processed)\n\n"
     "## Pending\n\n## Processed\n"),
    ("data/applications.md",
     "# Трекер заявок\n\n| # | Date | Company | Role | Score | Status | "
     "Source | Report | Notes |\n|---|------|---------|------|-------|"
     "--------|--------|--------|-------|\n"),
    ("data/status-log.tsv",
     "tracker#\tdate\tfrom\tto\tsource\tnote\n"),
    ("data/follow-ups.md",
     "# Follow-ups: пины, retire и лог отправленных\n\n"
     "Пины: «- next #N YYYY-MM-DD» (директивы ниже шапки).\n"),
    ("data/blacklist.md",
     "# blacklist.md — компании/домены/паттерны, с которыми не работаем\n\n"
     "- Aston\n\n"
     "Маски-regex (по одной в строке):\n"
     "```\n"
     "test.*placeholder\n"
     "```\n"),
    ("data/report-counter", "0\n"),
    ("jds/.gitkeep", ""),
    ("reports/.gitkeep", ""),
    ("output/.gitkeep", ""),
    ("interview-prep/.gitkeep", ""),
    # письмо-заглушка: без цифр/процентов/работодателей — честный PASS
    # факт-гварда (core/verify_facts.py) на чистом клоне
    ("output/letter_001.txt",
     "Здравствуйте!\n\n"
     "Пишу по этой вакансии: фронтенд на Vue — мой основной стек.\n"
     "Опыт коммерческой разработки, адаптивная вёрстка, интеграции с API.\n\n"
     "Резюме приложил, буду рад обсудить задачи.\n"),
    # письмо-нарушитель: обязано БЛОКИРОВАТЬСЯ гардом (метрика не из cv +
    # запрет-фраза) — это фикстура секции 17 validate.py
    ("output/letter_fake.txt",
     "Здравствуйте! У меня десятки проектов и огромный опыт.\n"
     "Рост конверсии на 5000 проектов. Старт сразу!\n"),
]


def _run(script: str, *args: str) -> bool:
    """Прогнать генератор (make_brief/story_bank); True — если создали."""
    r = subprocess.run([sys.executable, script, *args], cwd=BASE,
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        print(f"  ! {script}: {r.stdout}{r.stderr}".strip()[:200])
        return False
    tail = (r.stdout or "").strip().splitlines()
    if tail:
        print(f"    {tail[-1]}")
    return True


def main() -> int:
    made = []
    for src, dst in COPY:
        s, d = BASE / src, BASE / dst
        if d.exists():
            print(f"  = {dst} (уже есть, не трогаю)")
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(s, d)
        made.append(dst)
    for path, content in CREATE:
        d = BASE / path
        if d.exists():
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(content, encoding="utf-8")
        made.append(path)
    # производные артефакты: бриф триажа и story-bank (генерятся из
    # скопированных шаблонов; руками их править нельзя)
    if not (BASE / "modes" / "_brief.md").exists():
        if _run("core/make_brief.py"):
            made.append("modes/_brief.md")
    if not (BASE / "interview-prep" / "story-bank.md").exists():
        if _run("core/story_bank.py", "build"):
            made.append("interview-prep/story-bank.md")
    if made:
        print(f"создано {len(made)} файлов:")
        for m in made:
            print(f"  + {m}")
        print("\nДальше: заполни config/profile.yml, config/secrets.yml, "
              "cv.md\nсвоими данными и прогони validate.py")
    else:
        print("рабочий каталог уже развёрнут — ничего не делал")
    return 0


if __name__ == "__main__":
    sys.exit(main())
