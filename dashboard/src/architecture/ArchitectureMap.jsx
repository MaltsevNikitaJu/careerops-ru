// ArchitectureMap.jsx — страница «Карта архитектуры + дорожная карта».
// Весь контент берётся из mapData.js (единственный источник правды).
// Роутинг: hash #/arch (переключение — в App.jsx).
import React from 'react'
import {
  META, LAYERS, STATES, NODES, EDGES, CYCLES, SEAMS,
  ROADMAP, ROADMAP_STATUS, DECISIONS,
} from './mapData.js'
import { useDocTitle } from '../jobs/lang.js'
import './map.css'

// ---------- геометрия схемы -------------------------------------------------
const RAIL = 74        // левый рейл с индексами слоёв
const CONTENT_W = 1060 // целевая ширина полотна
const GAP = 18         // зазор между узлами ряда
const ROWGAP = 46      // вертикальный зазор между рядами (место рёбер)
const PAD = 14

function textW(s) { return (s || '').length }

function nodeW(n) {
  const by = n.kind === 'module' || n.kind === 'external'
    ? Math.max(textW(n.title) * 7.4, textW(n.mono) * 6.1) + 30
    : Math.max(textW(n.title) * 6.4, textW(n.mono) * 6.1) + 30
  return Math.max(92, by)
}
function nodeH(n) { return (n.kind === 'module' || n.kind === 'external') ? 52 : 40 }

// раскладка: позиции узлов, размеры рядов и полотна
const L = (() => {
  const pos = {}
  const rows = []
  let y = PAD + 8
  let maxRight = 0
  for (const layer of LAYERS) {
    const nodes = NODES.filter((n) => n.row === layer.id)
    if (!nodes.length) continue
    const ws = nodes.map(nodeW)
    const total = ws.reduce((a, b) => a + b, 0) + GAP * (nodes.length - 1)
    const h = Math.max(...nodes.map(nodeH))
    const rowTop = y
    let x = RAIL + Math.max(6, (CONTENT_W - total) / 2)
    nodes.forEach((n, i) => {
      pos[n.id] = { x, y: rowTop + 22, w: ws[i], h: nodeH(n) }
      x += ws[i] + GAP
    })
    maxRight = Math.max(maxRight, x - GAP + PAD)
    rows.push({ id: layer.id, rail: layer.rail, title: layer.title, top: rowTop,
      h: h + 22, external: layer.id === 'EXT' })
    y = rowTop + 22 + h + ROWGAP
  }
  return { pos, rows, W: maxRight, H: y - ROWGAP + PAD }
})()

const byId = Object.fromEntries(NODES.map((n) => [n.id, n]))
const rowOf = {}
L.rows.forEach((r) => { rowOf[r.id] = r })

// путь ребра: вниз / вверх / под-рядом (same-row)
function edgePath(e) {
  const a = L.pos[e.from], b = L.pos[e.to]
  if (!a || !b) return null
  const ax = a.x + a.w / 2, bx = b.x + b.w / 2
  const aBottom = a.y + a.h, bBottom = b.y + b.h
  if (Math.abs(a.y - b.y) < 2) { // один ряд — обход снизу
    return `M ${ax} ${aBottom} C ${ax} ${aBottom + 36}, ${bx} ${bBottom + 36}, ${bx} ${bBottom + 2}`
  }
  if (b.y > a.y) { // вниз
    const dy = Math.max(24, (b.y - aBottom) / 2)
    return `M ${ax} ${aBottom} C ${ax} ${aBottom + dy}, ${bx} ${b.y - dy}, ${bx} ${b.y - 2}`
  }
  // вверх
  const dy = Math.max(24, (a.y - bBottom) / 2)
  return `M ${ax} ${a.y} C ${ax} ${a.y - dy}, ${bx} ${bBottom + dy}, ${bx} ${bBottom + 2}`
}
function edgeMid(e) {
  const a = L.pos[e.from], b = L.pos[e.to]
  const ax = a.x + a.w / 2, bx = b.x + b.w / 2
  const aB = a.y + a.h, bB = b.y + b.h
  if (Math.abs(a.y - b.y) < 2) return { x: (ax + bx) / 2, y: Math.max(aB, bB) + 30 }
  if (b.y > a.y) return { x: (ax + bx) / 2, y: (aB + b.y) / 2 }
  return { x: (ax + bx) / 2, y: (a.y + bB) / 2 }
}

// ---------- маленькие UI-детали ---------------------------------------------
function Badge({ tone, children }) {
  return <span className={`am-badge tone-${tone}`}>{children}</span>
}

function NodeDetails({ node, onSeam }) {
  const st = STATES[node.state] || {}
  const seamIds = node.seams || []
  const kindRu = { module: 'модуль', store: 'хранилище', external: 'внешний блок',
    board: 'борд' }[node.kind]
  return (
    <div className="am-details">
      <div className="am-dt-title">{node.title}</div>
      <div className="am-dt-mono">{node.mono}</div>
      <div className="am-dt-badges">
        <Badge tone="neutral">{kindRu}</Badge>
        <Badge tone={st.tone}>{st.label}</Badge>
      </div>
      <p className="am-dt-desc">{node.desc}</p>
      {node.files?.length > 0 && (
        <div className="am-dt-sec">Файлы
          <ul className="am-mono-list">{node.files.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      )}
      {node.writes?.length > 0 && (
        <div className="am-dt-sec">Пишет
          <ul className="am-mono-list">{node.writes.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      )}
      {node.reads?.length > 0 && (
        <div className="am-dt-sec">Читает
          <ul className="am-mono-list">{node.reads.map((f) => <li key={f}>{f}</li>)}</ul>
        </div>
      )}
      {seamIds.length > 0 && (
        <div className="am-dt-sec">Связанные швы
          <div className="am-dt-seams">
            {seamIds.map((sid) => {
              const s = SEAMS.find((x) => x.id === sid)
              return s ? <button key={sid} className="am-seam-chip"
                onClick={() => onSeam(sid)}>{s.title}</button> : null
            })}
          </div>
        </div>
      )}
    </div>
  )
}

// ---------- SVG-узел ---------------------------------------------------------
function SvgNode({ n, dim, onPick, onHover, selected }) {
  const p = L.pos[n.id]
  if (!p) return null
  const st = STATES[n.state] || {}
  const cls = [
    'am-node', `am-k-${n.kind}`, `am-st-${n.state}`,
    dim ? 'am-dim' : '', selected ? 'am-sel' : '',
  ].join(' ')
  const twoLine = n.kind === 'module' || n.kind === 'external'
  return (
    <g className={cls} transform={`translate(${p.x} ${p.y})`}
      tabIndex={0} role="button" aria-label={`${n.title} — ${st.label}`}
      onClick={() => onPick(n)} onFocus={() => onPick(n)}
      onMouseEnter={() => onHover(n.id)} onMouseLeave={() => onHover(null)}>
      <rect className="am-node-box" width={p.w} height={p.h} rx={
        n.kind === 'board' ? p.h / 2 : 10} />
      {n.kind === 'module' && <rect className="am-node-accent" width={3}
        height={p.h} rx={1.5} />}
      <circle className={`am-dot tone-${st.tone}`} cx={p.w - 9} cy={9} r={3.4} />
      {twoLine ? (
        <>
          <text className="am-node-title" x={p.w / 2 + 2}
            y={p.h / 2 - 5}>{n.title}</text>
          <text className="am-node-mono" x={p.w / 2 + 2}
            y={p.h / 2 + 12}>{n.mono}</text>
        </>
      ) : (
        <text className="am-node-store" x={p.w / 2} y={p.h / 2 + 4}>{n.title}</text>
      )}
    </g>
  )
}

// ---------- вкладка «Схема» ---------------------------------------------------
function MapTab({ sel, setSel, cycle, setCycle }) {
  const [hover, setHover] = React.useState(null)
  const member = cycle ? new Set((CYCLES.find((c) => c.id === cycle)?.nodes) || []) : null
  const pick = (n) => setSel(n.id)
  const onSeam = () => {} // заменяется на уровне страницы
  return (
    <div className="am-maptab">
      <div className="am-cycles">
        <span className="am-cycles-label">Циклы:</span>
        {CYCLES.map((c) => (
          <button key={c.id}
            className={`am-cycle-chip ${cycle === c.id ? 'am-on' : ''}`}
            onClick={() => setCycle(cycle === c.id ? null : c.id)}>{c.title}</button>
        ))}
        {cycle && (
          <span className="am-cycle-desc">
            {CYCLES.find((c) => c.id === cycle)?.desc}
          </span>
        )}
      </div>

      <div className="am-layout">
        <div className="am-canvas">
          <div className="am-scroll">
            <svg viewBox={`0 0 ${L.W} ${L.H}`} width={L.W} height={L.H}
              className="am-svg" role="img"
              aria-label="Схема архитектуры careerops-ru">
              <defs>
                <marker id="ah-data" viewBox="0 0 10 10" refX="8" refY="5"
                  markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 9 5 L 0 9 z" className="am-arrow data" />
                </marker>
                <marker id="ah-ctrl" viewBox="0 0 10 10" refX="8" refY="5"
                  markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 9 5 L 0 9 z" className="am-arrow ctrl" />
                </marker>
                <marker id="ah-ext" viewBox="0 0 10 10" refX="8" refY="5"
                  markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 9 5 L 0 9 z" className="am-arrow ext" />
                </marker>
              </defs>

              {L.rows.map((r) => (
                <g key={r.id} className={`am-row ${r.external ? 'am-row-ext' : ''}`}>
                  {r.external && (
                    <rect className="am-ext-band" x={RAIL - 8} y={r.top - 4}
                      width={L.W - RAIL - PAD + 4} height={r.h + 10} rx={12} />
                  )}
                  <text className="am-rail" x={8}
                    y={r.top + 14}>{r.rail}</text>
                  <text className="am-row-title" x={RAIL + 4}
                    y={r.top + 6}>{r.title}</text>
                </g>
              ))}

              {EDGES.map((e, i) => {
                const d = edgePath(e)
                if (!d) return null
                const kind = e.kind || 'data'
                const inCycle = !member || (member.has(e.from) && member.has(e.to))
                const hl = hover && (e.from === hover || e.to === hover)
                const cls = [
                  'am-edge', `am-e-${kind}`,
                  member ? (inCycle ? 'am-cycle' : 'am-dim') : '',
                  hl ? 'am-hl' : '',
                ].join(' ')
                const m = edgeMid(e)
                return (
                  <g key={i} className={cls}>
                    <path d={d} markerEnd={`url(#ah-${kind === 'data' ? 'data' : kind === 'control' ? 'ctrl' : 'ext'})`} />
                    {e.label && (
                      <text className="am-edge-label" x={m.x} y={m.y - 3}
                        textAnchor="middle">{e.label}</text>
                    )}
                  </g>
                )
              })}

              {NODES.map((n) => (
                <SvgNode key={n.id} n={n} selected={sel === n.id}
                  dim={member ? !member.has(n.id) : false}
                  onPick={pick} onHover={setHover} />
              ))}
            </svg>
          </div>

          <div className="am-legend">
            <span className="am-lg"><i className="am-lg-module" /> модуль</span>
            <span className="am-lg"><i className="am-lg-store" /> хранилище</span>
            <span className="am-lg"><i className="am-lg-ext" /> внешний</span>
            <span className="am-lg"><i className="am-lg-board" /> борд</span>
            <span className="am-lg-sep" />
            <span className="am-lg"><i className="am-lg-dot tone-good" /> живой</span>
            <span className="am-lg"><i className="am-lg-dot tone-info" /> готов</span>
            <span className="am-lg"><i className="am-lg-dot tone-warn" /> ждёт / внешний</span>
            <span className="am-lg"><i className="am-lg-dot tone-muted" /> выключен</span>
            <span className="am-lg-sep" />
            <span className="am-lg"><i className="am-lg-e data" /> поток данных</span>
            <span className="am-lg"><i className="am-lg-e ctrl" /> управление</span>
            <span className="am-lg"><i className="am-lg-e ext" /> через границу репо</span>
          </div>
        </div>

        <aside className="am-side">
          {sel ? <NodeDetails node={byId[sel]} onSeam={onSeam} /> : (
            <div className="am-details am-details-empty">
              <div className="am-dt-title">Карта «как есть»</div>
              <p className="am-dt-desc">
                Клик по блоку — детали: что делает, файлы, что пишет и читает,
                открытые вопросы и связанные швы.
              </p>
              <p className="am-dt-desc">
                Чипы циклов подсвечивают один рабочий такт системы и
                приглушают остальное.
              </p>
              <div className="am-dt-sec">Слои
                <ul className="am-mono-list">
                  {LAYERS.map((l) => <li key={l.id}>{l.rail} — {l.title}</li>)}
                </ul>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

// ---------- вкладка «Дорожная карта» ------------------------------------------
function RoadmapTab({ seamFocus }) {
  const groups = ['inwork', 'discuss', 'open', 'queued', 'done']
  return (
    <div className="am-roadmap">
      <section className="am-rm-sec">
        <h2 className="am-h2">Стратегические швы</h2>
        <p className="am-sub">места, где архитектура «швартована» и потребует решений</p>
        <div className="am-seams">
          {SEAMS.map((s) => (
            <div key={s.id} id={`seam-${s.id}`}
              className={`am-seam ${seamFocus === s.id ? 'am-seam-focus' : ''}`}>
              <div className="am-seam-title">{s.title}</div>
              <p>{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="am-rm-sec">
        <h2 className="am-h2">Дорожная карта</h2>
        <p className="am-sub">статусы меняем по ходу сессий; содержимое — в mapData.js</p>
        {groups.map((g) => {
          const items = ROADMAP.filter((r) => r.status === g)
          if (!items.length) return null
          return (
            <div key={g} className="am-rm-group">
              <div className="am-rm-group-title">
                <Badge tone={ROADMAP_STATUS[g].tone}>{ROADMAP_STATUS[g].label}</Badge>
              </div>
              {items.map((r) => {
                const seam = SEAMS.find((s) => s.id === r.seam)
                return (
                  <div key={r.id} className="am-rm-item">
                    <div className="am-rm-item-title">{r.title}</div>
                    <p className="am-rm-item-desc">{r.desc}</p>
                    {seam && <a className="am-rm-seam" href={`#seam-${seam.id}`}>шов: {seam.title}</a>}
                  </div>
                )
              })}
            </div>
          )
        })}
      </section>

      <section className="am-rm-sec">
        <h2 className="am-h2">Журнал решений</h2>
        <p className="am-sub">только зафиксированное; новые — сверху</p>
        <ul className="am-decisions">
          {DECISIONS.map((d, i) => (
            <li key={i}><span className="am-dec-date">{d.date}</span> {d.text}</li>
          ))}
        </ul>
      </section>
    </div>
  )
}

// ---------- страница -----------------------------------------------------------
export default function ArchitectureMap() {
  useDocTitle('Карта архитектуры · careerops-ru')
  const [tab, setTab] = React.useState('map')
  const [sel, setSel] = React.useState(null)
  const [cycle, setCycle] = React.useState(null)
  const [seamFocus, setSeamFocus] = React.useState(null)
  const [theme, setTheme] = React.useState(() =>
    localStorage.getItem('theme') ||
    (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  React.useEffect(() => {
    if (theme === 'system') document.documentElement.removeAttribute('data-theme')
    else document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])

  const openSeam = (sid) => {
    setSeamFocus(sid)
    setTab('roadmap')
    requestAnimationFrame(() => {
      document.getElementById(`seam-${sid}`)?.scrollIntoView(
        { behavior: 'smooth', block: 'center' })
    })
  }

  return (
    <div className="app am-app">
      <div className="topbar">
        <a className="am-back" href="#/">Монитор</a>
        <a className="am-back" href="#/jobs">Вакансии</a>
        <a className="am-back" href="#/profile">Профиль</a>
        <h1>careerops-ru · карта архитектуры</h1>
        <span className="sub">стратегическая сессия · v{META.version} · {META.updated}</span>
        <span className="spacer" />
        <div className="am-tabs">
          <button className={`am-tab ${tab === 'map' ? 'am-on' : ''}`}
            onClick={() => setTab('map')}>Схема</button>
          <button className={`am-tab ${tab === 'roadmap' ? 'am-on' : ''}`}
            onClick={() => setTab('roadmap')}>Дорожная карта</button>
        </div>
        <button className="theme-btn" onClick={() =>
          setTheme(theme === 'dark' ? 'light' : 'dark')}>
          {theme === 'dark' ? 'Светлая' : 'Тёмная'}
        </button>
      </div>

      {tab === 'map'
        ? <MapTab sel={sel} setSel={setSel} cycle={cycle} setCycle={setCycle} />
        : <RoadmapTab seamFocus={seamFocus} />}

      <footer className="f">
        страница стратегии: {META.note} · контент — dashboard/src/architecture/mapData.js
      </footer>
    </div>
  )
}
