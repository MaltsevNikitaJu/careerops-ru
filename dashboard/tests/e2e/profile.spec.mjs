// profile.spec.mjs — смоук страницы профиля (#/profile, мок-API).
// Селекторы — по РЕАЛЬНОМУ DOM src/profile/ProfilePage.jsx: классы
// pf-*, aria-label инпутов («<кред> — новое значение», «Запросы
// <борд>»), role=switch у бордов. Canned-данные —
// tests/e2e/mock-api.mjs (rabota_x_token задан с маской …9f2a,
// hirehi_token не задан; hh вкл из engine.yml, rabota/hirehi — дефолт
// выключен по дефолту; PUT всегда 403 CSRF — canned-кейс).
import { test, expect } from '@playwright/test'

async function openProfile(page) {
  await page.goto('/#/profile')
  await expect(page.getByRole('heading', { name: 'Креды бордов' }))
    .toBeVisible()
}

test('01 профиль грузится: три секции, креды с маской, борды, запросы, кто я', async ({
  page,
}) => {
  await openProfile(page)
  // три секции страницы
  for (const h of ['Креды бордов', 'Где ищем', 'Кто я']) {
    await expect(page.getByRole('heading', { name: h })).toBeVisible()
  }
  // креды: заданный — маска (моно), незаданный — «не задан»
  await expect(page.locator('.pf-cred')).toHaveCount(2)
  const rabota = page.locator('.pf-cred', { hasText: 'rabota.ru' })
  await expect(rabota.locator('.pf-cred-mask')).toHaveText('…9f2a')
  await expect(page.locator('.pf-cred-unset'))
    .toHaveText('не задан')
  // борды: hh включён, бейджи источник конфиг/дефолт
  const hh = page.locator('.pf-board', { hasText: 'hh.ru' })
  await expect(hh.locator('.pf-switch'))
    .toHaveAttribute('aria-checked', 'true')
  await expect(page.locator('.pf-chip', { hasText: 'дефолт' }).first())
    .toBeVisible()
  await expect(page.locator('.pf-chip', { hasText: 'конфиг' }).first())
    .toBeVisible()
  // запросы: обе textarea с canned-строками
  await expect(page.getByLabel('Запросы hh.ru'))
    .toHaveValue(/frontend разработчик/)
  await expect(page.getByLabel('Запросы rabota.ru'))
    .toHaveValue(/разработчик удаленно/)
  // кто я: плитки с флором и удалёнкой
  const flor = page.locator('.pf-tile', { hasText: 'Флор' })
  await expect(flor).toBeVisible()
  await expect(flor).toContainText('100')
  await expect(page.locator('.pf-tile', { hasText: 'Удалёнка' }))
    .toContainText('только удалёнка')
})

test('02 PUT creds 403 (CSRF): инлайн-ошибка, страница не крашится', async ({
  page,
}) => {
  await openProfile(page)
  const row = page.locator('.pf-cred', { hasText: 'rabota.ru' })
  await row.locator('input').fill('brand-new-token-value')
  await row.getByRole('button', { name: 'Сохранить' }).click()
  // внятная инлайн-ошибка у действия, не баннер и не падение
  await expect(row.locator('.pf-err')).toBeVisible()
  await expect(row.locator('.pf-err'))
    .toContainText('нет прав (CSRF) — открой из интерфейса')
  // страница жива: секции на месте, инпут и кнопка вернулись из busy
  await expect(page.getByRole('heading', { name: 'Кто я' })).toBeVisible()
  await expect(row.locator('input')).toBeEnabled()
  await expect(row.getByRole('button', { name: 'Сохранить' }))
    .toBeEnabled()
  // маска не «слетела» — GET-данные на месте
  await expect(row.locator('.pf-cred-mask')).toHaveText('…9f2a')
})
