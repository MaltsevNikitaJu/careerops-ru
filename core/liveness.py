# -*- coding: utf-8 -*-
"""liveness.py — каскад классификации живости вакансии (порт liveness-core).

Асимметрия ошибок (АРХИТЕКТУРА.md): ложный expired необратим (дедуп навсегда)
→ нечитаемое/бот-стена/5xx = uncertain, НЕ expired. Маркеры смерти ищем
ТОЛЬКО в видимых текстовых узлах (h1/блоки), не в JS-словарях страниц
(грабля hh: «неактуальные» в i18n-словаре есть и на живых).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ACTIVE, EXPIRED, UNCERTAIN = "active", "expired", "uncertain"

# Смерть — только явные фразы заголовка/блока (RU)
HARD_EXPIRED = [
    r"такой\s+страницы\s+нет",
    r"страница\s+не\s+найдена",
    r"ваканси[яи]\s+не\s+актуальн",
    r"ваканси[яи]\s+закрыт",
    r"ваканси[яи]\s+не\s+найдена",
    r"позиция\s+закрыт",
]
# Мягкие (тело страницы, вне JS-словарей)
SOFT_EXPIRED = [
    r"больше\s+не\s+принимает\s+отклики",
    r"приём\s+откликов\s+окончен",
    r"вакансия\s+находится\s+в\s+архиве",
]
# Клаузный гард: матч + «до/после/если/когда/начиная» в ≤10 словах после —
# это будущий дедлайн, не баннер смерти
CONDITION_WORDS = r"(до|после|если|когда|начиная|составляет|истек[ае]т)"

BOT_WALL = re.compile(r"доступ\s+ограничен|antibot|checking your browser|"
                      r"подтвердите, что вы не робот|403 Forbidden", re.I)


@dataclass
class Verdict:
    result: str          # active | expired | uncertain
    reason: str = ""

    @property
    def closure_evidence(self) -> bool:
        """Только этот флаг даёт право на skipped_expired в scan-history."""
        return self.result == EXPIRED and self.reason.startswith(
            ("http_gone", "hard_pattern", "soft_pattern", "deadline_passed",
             "api_status"))


def _strip_js_dicts(html: str) -> str:
    """Вырезаем инлайн JS/i18n-словари — источник ложных маркеров."""
    out = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", out)


def _h1(html: str) -> str:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    if not m:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()


def _deadline_guard(text: str, match_end: int) -> bool:
    """True, если после матча идёт клауза срока → не смерть."""
    tail = text[match_end:match_end + 90]
    words = re.split(r"\s+", tail)[:10]
    return bool(re.search(CONDITION_WORDS, " ".join(words), re.I))


def classify_html(status_code: int, html: str, *,
                  active_marker: str = r'data-qa="vacancy-title"') -> Verdict:
    """Ранг-2 браузерный/SSR-каскад (hh, rabota, habr)."""
    if status_code in (404, 410):
        return Verdict(EXPIRED, "http_gone")
    if status_code in (403, 429, 503) or BOT_WALL.search(html[:4000]):
        return Verdict(UNCERTAIN, "bot_or_access")
    if status_code >= 500 or status_code == 401:
        return Verdict(UNCERTAIN, f"http_{status_code}")
    h1 = _h1(html)
    for pat in HARD_EXPIRED:
        m = re.search(pat, h1, re.I)
        if m:  # h1-матч — клаузный гард не нужен (заголовок не бывает «до»)
            return Verdict(EXPIRED, f"hard_pattern:{pat[:20]}")
    if re.search(active_marker, html):
        return Verdict(ACTIVE, "active_marker")
    body = _strip_js_dicts(html)
    for pat in HARD_EXPIRED + SOFT_EXPIRED:
        for m in re.finditer(pat, body, re.I):
            if not _deadline_guard(body, m.end()):
                return Verdict(EXPIRED, f"soft_pattern:{pat[:20]}")
    if len(body.strip()) < 300:
        return Verdict(UNCERTAIN, "insufficient_content")
    return Verdict(UNCERTAIN, "no_active_marker")


def classify_hirehi(api_json: dict) -> Verdict:
    """Ранг-1: GET hirehi.ru/api/jobs/{id} → {status: active|...}."""
    resp = api_json.get("response") or api_json.get("data") or api_json
    st = str(resp.get("status", "")).lower() if isinstance(resp, dict) else ""
    if st == "active":
        return Verdict(ACTIVE, "api_status")
    if st in ("closed", "expired", "archived", "inactive"):
        return Verdict(EXPIRED, "api_status")
    return Verdict(UNCERTAIN, f"api_unknown:{st[:20]}")
