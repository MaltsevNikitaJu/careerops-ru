// Данные — только из локального API (core/dashboard_api.py). Всегда
// same-origin (аудит C-6): dev/preview ходят через vite-прокси на 8765,
// собранный бандл раздаёт сам API из dashboard/dist — абсолютный адрес
// не нужен (зашитый ломал UI при кастомном порте сервера).
import React from 'react'

const BASE = ''

export async function get(path) {
  const r = await fetch(`${BASE}${path}`)
  if (!r.ok) {
    // как в put(): несём статус (e.status) и текст error из тела —
    // 404 карточки показывает «нет вакансии», а не сырой код
    let detail = ''
    try { detail = String((await r.json())?.error || '') } catch { /* тело не JSON */ }
    const e = new Error(`${path}: ${r.status}${detail ? ` — ${detail}` : ''}`)
    e.status = r.status
    throw e
  }
  return r.json()
}

// PUT с JSON-телом (профиль-пульт: creds/boards/queries/candidate,
// статусы заявок). Ошибка несёт статус (e.status: 403 CSRF-гвард и
// т.п.) и текст error из тела, если бэк его прислал, — страница
// показывает внятный инлайн, а не сырой fetch-мусор.
export async function put(path, body) {
  const r = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    let detail = ''
    try { detail = String((await r.json())?.error || '') } catch { /* тело не JSON */ }
    const e = new Error(`${path}: ${r.status}${detail ? ` — ${detail}` : ''}`)
    e.status = r.status
    throw e
  }
  return r.json()
}

// POST с JSON-телом (такты пульта: /api/action/scan|liveness) — та же
// семантика ошибок, что у put() (429 rate-limit тоже приходит текстом).
export async function post(path, body) {
  const r = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  })
  if (!r.ok) {
    let detail = ''
    try { detail = String((await r.json())?.error || '') } catch { /* тело не JSON */ }
    const e = new Error(`${path}: ${r.status}${detail ? ` — ${detail}` : ''}`)
    e.status = r.status
    throw e
  }
  return r.json()
}

export function useApi(paths, liveTick = 0) {
  const [data, setData] = React.useReducer(
    (s, a) => ({ ...s, ...a }), {})
  const [err, setErr] = React.useState(null)
  React.useEffect(() => {
    let live = true
    setErr(null)
    Promise.all(paths.map((p) => get(p).then(
      (d) => [p, d], (e) => { throw e })))
      .then((pairs) => {
        if (live) setData(Object.fromEntries(pairs))
      })
      .catch((e) => live && setErr(String(e)))
    return () => { live = false }
  }, [paths.join(','), liveTick])
  return [data, err]
}
