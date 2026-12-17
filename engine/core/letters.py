# -*- coding: utf-8 -*-
"""letters.py — единственный генератор писем движка откликов (порт).

Перенесено из rebuild/core/letters.py:
  * правило «один генератор писем» — этот модуль и есть генератор;
  * ГВАРД названия: титул короче 4 символов или литеральный мусор
    («вакансия», «headhunter») → письма нет (лучше без письма);
  * ГВАРД №13: название вакансии обязано попасть в текст письма.

Отличие порта: личных текстов в коде НЕТ. Абзацы и клоузеры приходят
из конфига (config/engine-personal.yml → personal.letters, заполняется
из examples/) либо инжекцией параметром texts = {"paras": {...},
"closers": [...]} (тесты/сухой прогон). Нет ни того ни другого →
build возвращает "" — письмо отключено: чистый клон не пишет писем,
пока личное не заполнено (fail-soft, как bootstrap._read_yaml).
"""
from __future__ import annotations

import re

from .bootstrap import load_engine_config

# Паттерны стека — публичная политика, в коде (не личное).
# Порядок важен: побеждает первый матч (bitrix раньше php и т.д.).
STACKS = [
    (r"bitrix|битрикс|1с-битрикс", "bitrix"),
    (r"laravel|symfony|yii", "php"),
    (r"php", "php"),
    (r"vue|nuxt", "vue"),
    (r"react|next\.?js", "react"),
    (r"node", "node"),
    (r"python|django|fastapi|flask", "python"),
    (r"fullstack|фулстек|full-stack", "full"),
    (r"frontend|фронтенд|javascript|typescript", "front"),
]

# Литеральный мусор вместо названия вакансии → письма нет
_JUNK_TITLES = ("вакансию", "вакансия", "headhunter")


def _texts_from_config() -> dict:
    """personal.letters из load_engine_config(); нет личного → {}."""
    personal = load_engine_config().get("personal") or {}
    letters = personal.get("letters")
    return letters if isinstance(letters, dict) else {}


def build(title: str, seed: int = 0, texts: dict | None = None) -> str:
    """Собрать сопроводительное письмо; "" = письма нет.

    texts = {"paras": {стек: абзац}, "closers": [строки]}; при texts=None
    берётся personal.letters из конфига. Гварды названия и попадания
    титула в текст — как в источнике порта.
    """
    t = (title or "").strip()[:70]
    # ГВАРД: нет достоверного названия → НЕТ письма (лучше без него)
    if len(t) < 4 or t.lower() in _JUNK_TITLES:
        return ""
    if texts is None:
        texts = _texts_from_config()
    paras = texts.get("paras") or {}
    closers = texts.get("closers") or []
    if not paras or not closers:
        return ""  # личные тексты не заполнены → письмо отключено
    para = paras.get("front")  # фолбэк для нераспознанного стека
    for pat, key in STACKS:
        if re.search(pat, t.lower()):
            para = paras.get(key)
            break
    if not para:
        # абзац стека (и front-фолбэк) не заполнен — НЕ молчим: half-конфиг
        # иначе целый класс вакансий тихо уходит без писем (ревью Task 4)
        import sys
        matched = next((k for p, k in STACKS if re.search(p, t.lower())), "front")
        print(f"letters: в personal-конфиге нет абзаца «{matched}» "
              f"— письмо отключено для «{t[:40]}»", file=sys.stderr)
        return ""
    closer = closers[seed % len(closers)]
    letter = f"Здравствуйте! Пишу по вакансии «{t}».\n\n{para}\n\n{closer}"
    # ГВАРД (правило №13): название обязано быть в письме
    core = re.sub(r"[«»]", "", t)[:30]
    assert core.lower() in letter.lower() or len(t) < 5, \
        "ГУАРД письма: название не попало в текст!"
    return letter


if __name__ == "__main__":  # смоук из корня: python -m engine.core.letters
    # на заполненной машине пишет, на чистом клоне — OFF
    import sys
    if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # консоль Windows (cp1251)
    for t in ("Full stack разработчик Bitrix", "Senior Python Developer",
              "Frontend (Vue)"):
        letter = build(t, seed=len(t))
        print(("OK: " if letter else "OFF: ") + f"{t[:40]} → {len(letter)} знаков")
