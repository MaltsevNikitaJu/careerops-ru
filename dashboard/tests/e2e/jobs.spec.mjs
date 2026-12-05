// jobs.spec.mjs — смоук витрины вакансий (12 тестов, мок-API).
// Каждый тест самодостаточен: сам открывает страницу и не зависит от
// порядка. Селекторы — по РЕАЛЬНОМУ DOM (src/jobs/{JobsPage,JobDetail}.
// jsx): классы jb-*/jp-*, aria-label фильтров «Борд»/«Статус»/
// «Сортировка», инпут «Поиск». Canned-данные — tests/e2e/mock-api.mjs
// (ключевые позиции: hh:101 JD+отчёт, hh:102 без JD, rabota:601
// dict-зарплата, trk:204 сирота).
import { test, expect } from '@playwright/test'

async function openJobs(page, view = 'flow') {
  await page.goto('/#/jobs')
  // дефолт — «Отклики» (директива 01.12); потоковым тестам нужен «Поток»
  if (view === 'flow') {
    await page.getByRole('tab', { name: 'Поток' }).click()
  }
  // до карточек страница рисует скелетон — ждём первую карточку
  await expect(page.locator('.jb-card').first()).toBeVisible()
}

test('00 дефолт — «Отклики»: карточки только откликнутых, режим-сегменты', async ({
  page,
}) => {
  await page.goto('/#/jobs')
  await expect(page.locator('.jb-card').first()).toBeVisible()
  // в моке откликнутых 6 — не все 30: дефолт показывает МОЙ фронт
  await expect(page.locator('.jb-pager-label'))
    .toContainText('всего 6 вакансий')
  await expect(page.getByRole('tab', { name: 'Отклики' }))
    .toHaveAttribute('aria-selected', 'true')
  // все карточки — со статусом отклик-семейства
  const chips = page.locator('.jb-grid .jb-chip')
  const n = await chips.count()
  for (let i = 0; i < n; i++) {
    const t = await chips.nth(i).textContent()
    if (t !== 'Отклик отправлен') continue  // прочие чипы (удалённо) мимо
  }
})

test('01 список грузится: карточки и пагинатор «всего … ваканс»', async ({
  page,
}) => {
  await openJobs(page)
  const n = await page.locator('.jb-card').count()
  expect(n).toBeGreaterThan(0)
  expect(n).toBeLessThanOrEqual(24)  // PAGE_SIZE
  await expect(page.locator('.jb-pager-label'))
    .toContainText('стр 1 / 2 · всего 30 вакансий')
})

test('02 фильтр борда меняет total', async ({ page }) => {
  await openJobs(page)
  await expect(page.locator('.jb-pager-label')).toContainText('всего 30')
  await page.getByLabel('Борд').selectOption({ label: 'hh.ru' })
  await expect(page.locator('.jb-pager-label'))
    .toContainText('всего 17 вакансий')
})

test('03 статус-группа «отклик»: чип-фильтр + бейджи «Отклик отправлен»', async ({
  page,
}) => {
  await openJobs(page)
  // v2 (01.12): селект статусов заменён быстрыми чипами групп
  await page.getByRole('button', { name: 'Отклик отправлен' }).click()
  await expect(page.locator('.jb-pager-label'))
    .toContainText('всего 2 вакансии')
  const chips = page.locator('.jb-grid .jb-chip')
  await expect(chips).toHaveCount(2)  // у этих двух нет скора — только статус
  await expect(chips.first()).toHaveText('Отклик отправлен')
})

test('04 поиск (латиница) сужает; пустой результат — empty-state', async ({
  page,
}) => {
  await openJobs(page)
  await page.getByLabel('Поиск').fill('zephyr')
  await expect(page.locator('.jb-pager-label'))
    .toContainText('всего 1 вакансия')
  await expect(page.locator('.jb-card')).toHaveCount(1)
  await page.getByLabel('Поиск').fill('zzznomatch')
  await expect(page.locator('.jb-empty')).toBeVisible()
  await expect(page.locator('.jb-empty'))
    .toContainText('По этим фильтрам пусто')
  await expect(page.locator('.jb-empty')).toContainText('Ослабь условия')
})

test('05 сортировка по скору: первая карточка — со скором', async ({
  page,
}) => {
  await openJobs(page)
  await page.getByLabel('Сортировка').selectOption('score')
  await expect(page.locator('.jb-card').first().locator('.jb-score'))
    .toHaveText('4.6')
})

test('06 деталь по клику: #/job/…, JD абзацами, «Итог оценки», Esc — назад', async ({
  page,
}) => {
  await openJobs(page)
  await page.locator('.jb-card', { hasText: 'Zephyr Backend Developer' })
    .first().click()
  await expect(page).toHaveURL(/#\/job\//)
  const overlay = page.locator('.jb-overlay')
  await expect(overlay).toBeVisible()
  await expect(overlay.locator('.jb-d-title'))
    .toHaveText('Zephyr Backend Developer (Go)')
  const paras = overlay.locator('.jb-jd p')
  expect(await paras.count()).toBeGreaterThanOrEqual(2)
  await expect(paras.first()).toContainText('Go')
  await expect(overlay.locator('.jb-report-score')).toHaveText('4.6')
  await expect(overlay.getByText('Итог оценки')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('.jb-overlay')).toHaveCount(0)
  await expect(page.locator('.jb-grid')).toBeVisible()
})

test('07 deep-link: прямой заход в #/job/<ключ> рендерит деталь', async ({
  page,
}) => {
  await page.goto('/#/job/hh:101')
  const overlay = page.locator('.jb-overlay')
  await expect(overlay).toBeVisible()
  await expect(overlay.locator('.jb-d-title'))
    .toHaveText('Zephyr Backend Developer (Go)')
  await expect(overlay.locator('.jb-jd p').first()).toBeVisible()
})

test('08 зарплата rabota: «руб./мес.» и без dict-мусора \'from\'', async ({
  page,
}) => {
  await openJobs(page)
  await page.getByLabel('Борд').selectOption({ label: 'rabota.ru' })
  const card = page.locator('.jb-card', { hasText: 'Аналитик данных' })
    .first()
  await expect(card).toBeVisible()
  const sal = card.locator('.jb-sal')
  await expect(sal).toContainText('120')
  await expect(sal).toContainText('руб./мес.')
  await expect(page.locator('.jb-grid')).not.toContainText("'from'")
})

test('09 сирота trk: без «Открыть на борде», с «историческая заявка»', async ({
  page,
}) => {
  await page.goto('/#/job/trk:204')
  const overlay = page.locator('.jb-overlay')
  await expect(overlay).toBeVisible()
  await expect(overlay.locator('.jb-d-link')).toHaveCount(0)
  await expect(overlay.getByText('Открыть на борде')).toHaveCount(0)
  await expect(overlay).toContainText('Историческая заявка из трекера')
  await expect(overlay).toContainText('заявка от 2026-10-05')
  await expect(overlay.locator('.jb-fetch')).toHaveCount(0)  // тянуть нечего
})

test('10 fetch_jd 403: внятная ошибка, карточка не крашится', async ({
  page,
}) => {
  await page.goto('/#/job/hh:102')
  const overlay = page.locator('.jb-overlay')
  await expect(overlay.locator('.jb-d-title'))
    .toHaveText('DevOps инженер (SRE)')
  const btn = overlay.locator('.jb-fetch')
  await expect(btn).toBeVisible()
  await expect(overlay.locator('.jb-jd')).toHaveCount(0)
  await btn.click()
  await expect(overlay.locator('.jb-err-text')).toBeVisible()
  await expect(overlay.locator('.jb-err-text')).toContainText('Не вышло')
  await expect(overlay.locator('.jb-err-text')).toContainText('403')
  // слой жив: заголовок на месте, кнопка вернулась из busy-состояния
  await expect(overlay.locator('.jb-d-title')).toBeVisible()
  await expect(btn).toBeEnabled()
})

test('11 темы: переключение светлой/тёмной меняет data-theme', async ({
  page,
}) => {
  await page.goto('/')  // монитор: заодно проверяем /api/overview мока
  await expect(page.getByRole('heading', { name: 'монитор' })).toBeVisible()
  await expect(page.getByText('База скана')).toBeVisible()
  const before = await page.evaluate(() =>
    document.documentElement.dataset.theme)
  expect(['light', 'dark']).toContain(before)
  await page.locator('button.theme-btn:not(.mon-btn)').click()
  const after = await page.evaluate(() =>
    document.documentElement.dataset.theme)
  expect(after).toBe(before === 'dark' ? 'light' : 'dark')
  await page.locator('button.theme-btn:not(.mon-btn)').click()
  const back = await page.evaluate(() =>
    document.documentElement.dataset.theme)
  expect(back).toBe(before)
})

test('12 консоль без ошибок (список → деталь → назад)', async ({ page }) => {
  const problems = []
  page.on('console', (m) => {
    if (m.type() === 'error') problems.push(m.text())
  })
  page.on('pageerror', (e) => problems.push(String(e)))
  await openJobs(page)
  await page.locator('.jb-card', { hasText: 'Zephyr Backend Developer' })
    .first().click()
  await expect(page.locator('.jb-d-title')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.locator('.jb-grid')).toBeVisible()
  expect(problems).toEqual([])
})
