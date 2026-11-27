# -*- coding: utf-8 -*-
"""init_workspace.py — развернуть пустой рабочий каталог из examples/.

Для чистого клона репозитория: создаёт конфиги из шаблонов и пустые
data-файлы с правильными заголовками. Ничего не перезаписывает
(существующие файлы не трогает — откат безопасен).

Запуск: python core/init_workspace.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).parent.parent

# (источник-шаблон, назначение)
COPY = [
    ("examples/profile.example.yml", "config/profile.yml"),
    ("examples/secrets.example.yml", "config/secrets.yml"),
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
     "# Follow-ups: пины, retire и лог отправленных\n"),
    ("data/blacklist.md",
     "# blacklist.md — компании/домены/паттерны, с которыми не работаем\n"),
    ("data/report-counter", "0\n"),
    ("jds/.gitkeep", ""),
    ("reports/.gitkeep", ""),
    ("output/.gitkeep", ""),
    ("interview-prep/.gitkeep", ""),
]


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
    if made:
        print(f"создано {len(made)} файлов:")
        for m in made:
            print(f"  + {m}")
        print("\nДальше: заполни config/profile.yml, config/secrets.yml, "
              "cv.md\nи прогони validate.py")
    else:
        print("рабочий каталог уже развёрнут — ничего не делал")
    return 0


if __name__ == "__main__":
    sys.exit(main())
