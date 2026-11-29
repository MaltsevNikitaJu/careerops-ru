// pult.spec.mjs — смоук управления (пульт, спека 2026-11-29): форма
// кандидата в #/profile, селект статуса в #/job/:key, кнопки тактов +
// капча-очередь на мониторе. Canned-PUT/POST — как у профиля: пишущие
// запросы мока отвечают 403 CSRF (проверяем внятный инлайн фронта, не
// запись в конфиги), POST-такты — успех {started} («запущено»).
// Селекторы — по РЕАЛЬНОМУ DOM: pf-cand-* (ProfilePage), jb-st-*
// (JobDetail), mon-* (App/монитор).
import { test, expect } from '@playwright/test'

test('01 кандидат: форма с текущими значениями, PUT-ошибка инлайн (CSRF)', async ({
  page,
}) => {
  await page.goto('/#/profile')
  const form = page.locator('.pf-cand')
  await expect(page.getByRole('heading', { name: 'Данные кандидата' }))
    .toBeVisible()
  // текущие значения из who — в полях формы
  await expect(form.getByLabel('Имя')).toHaveValue('Алекс Конвейер')
  await expect(form.getByLabel('Город')).toHaveValue('Москва')
  await expect(form.getByLabel('Минимальная зарплата')).toHaveValue('100000')
  await expect(form.getByLabel('Telegram')).toHaveValue('@alex_conv')
  await expect(form.getByLabel('Только удалёнка')).toBeChecked()
  // правка города → «Сохранить» → внятная инлайн-ошибка, не баннер
  await form.getByLabel('Город').fill('Санкт-Петербург')
  await form.getByRole('button', { name: 'Сохранить' }).click()
  await expect(form.locator('.pf-err')).toBeVisible()
  await expect(form.locator('.pf-err'))
    .toContainText('нет прав (CSRF) — открой из интерфейса')
  // страница жива: секции на месте, кнопка вернулась из busy
  await expect(page.getByRole('heading', { name: 'Кто я' })).toBeVisible()
  await expect(form.getByRole('button', { name: 'Сохранить' }))
    .toBeEnabled()
})

test('02 деталь: селект статуса + «Обновить статус» → инлайн-ошибка CSRF', async ({
  page,
}) => {
  await page.goto('/#/job/hh:110')  // responded — канонический статус заявки
  const overlay = page.locator('.jb-overlay')
  await expect(overlay.locator('.jb-d-title'))
    .toHaveText('Руководитель разработки')
  const st = overlay.locator('.jb-st')
  await expect(st).toBeVisible()
  // селект стартует с текущего статуса заявки (responded)
  await expect(st.getByLabel('Статус заявки')).toHaveValue('responded')
  await st.getByLabel('Статус заявки').selectOption('interview')
  await st.getByLabel('Заметка к статусу').fill('созвон в среду')
  await st.getByRole('button', { name: 'Обновить статус' }).click()
  await expect(st.locator('.jb-st-err')).toBeVisible()
  await expect(st.locator('.jb-st-err'))
    .toContainText('нет прав (CSRF) — открой из интерфейса')
  // слой жив: карточка и таймлайн на месте, кнопка не зависла
  await expect(overlay.locator('.jb-d-title')).toBeVisible()
  await expect(overlay.getByText('Таймлайн статусов')).toBeVisible()
  await expect(st.getByRole('button', { name: 'Обновить статус' }))
    .toBeEnabled()
})

test('03 монитор: кнопки тактов («запущено») + панель «Ждут тебя»', async ({
  page,
}) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Пульт действий' }))
    .toBeVisible()
  const pult = page.locator('.mon-pult')
  await pult.getByRole('button', { name: 'Сканировать' }).click()
  await expect(pult.locator('.mon-ok')).toBeVisible()
  await expect(pult.locator('.mon-ok')).toContainText('запущено')
  await expect(pult.getByRole('button', { name: 'Сканировать' }))
    .toBeEnabled()
  await pult.getByRole('button', { name: 'Проверить актуальность' }).click()
  await expect(pult.locator('.mon-ok')).toContainText('запущено')
  // капча-очередь: панель с числом, ссылкой на hh и титулом вакансии
  const wait = page.locator('.mon-wait')
  await expect(wait.getByRole('heading', { name: 'Ждут тебя: 2' }))
    .toBeVisible()
  const link = wait.locator('a[href="https://hh.ru/vacancy/556001"]')
  await expect(link).toBeVisible()
  await expect(link).toContainText('Frontend-разработчик (Vue)')
  // вакансия без титула не молчит: показываем идентификатор vid
  await expect(wait.locator('a[href="https://hh.ru/vacancy/556002"]'))
    .toContainText('hh:556002')
})
