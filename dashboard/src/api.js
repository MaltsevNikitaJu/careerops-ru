// Данные — только из локального API (core/dashboard_api.py, порт 8765).
// Через vite-proxy в dev; статика билда ходит туда же напрямую.
import React from 'react'

const BASE = import.meta.env.DEV ? '' : 'http://127.0.0.1:8765'

export async function get(path) {
  const r = await fetch(`${BASE}${path}`)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r.json()
}

// PUT с JSON-телом (профиль-пульт: creds/boards/queries). Ошибка
// несёт статус (e.status: 403 CSRF-гвард и т.п.) и текст error из
// тела, если бэк его прислал, — страница показывает внятный инлайн,
// а не сырой fetch-мусор.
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

export function useApi(paths) {
  const [data, setData] = React.useReducer(
    (s, a) => ({ ...s, ...a }), {})
  const [err, setErr] = React.useState(null)
  React.useEffect(() => {
    let live = true
    Promise.all(paths.map((p) => get(p).then(
      (d) => [p, d], (e) => { throw e })))
      .then((pairs) => {
        if (live) setData(Object.fromEntries(pairs))
      })
      .catch((e) => live && setErr(String(e)))
    return () => { live = false }
  }, [paths.join(',')])
  return [data, err]
}
