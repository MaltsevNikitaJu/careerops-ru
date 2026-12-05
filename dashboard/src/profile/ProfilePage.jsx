// ProfilePage.jsx — пульт настроек конвейера (#/profile).
// Данные: GET /api/profile; изменения — PUT /api/profile/{creds,
// boards, queries, candidate} (контракты — specs/2026-11-28-profile-
// page.md и 2026-11-29-pult-design.md).
// Пульт, а не источник истины: значение креда целиком никогда не
// возвращается (GET отдаёт маску); «кто я» — просмотр канона,
// базовые поля кандидата правятся «Данными кандидата» ниже.
// Подтверждения — инлайн «да/нет» (не window.confirm), успех/ошибка —
// строкой у действия: 403 → CSRF-текст, сетевой фейл → «API недоступен».
import React from 'react'
import { get, put } from '../api.js'
import { useDocTitle } from '../jobs/lang.js'
import './ProfilePage.css'

// Текст PUT-ошибки: 403 — внятный CSRF-текст (гвард _same_site);
// ответа нет вообще (сеть/сервер вниз) — «API недоступен»; прочие
// статусы — как пришли (fail-visible: детали бэка видны сразу).
function putErrText(e) {
  if (e && e.status === 403) return 'нет прав (CSRF) — открой из интерфейса'
  if (!e || e.status == null) return 'API недоступен'
  return String(e.message || e)
}

// узкий неразрывный пробел: тысячи не рвутся при переносе
// (как formatSalary в jobs)
const THIN = String.fromCharCode(0x202f)
const rub = (n) => (n == null || n === '' ? '—'
  : `${String(n).replace(/\B(?=(\d{3})+(?!\d))/g, THIN)} ₽`)

// thresholds/cadence — словари profile.yml; ключи показываем как есть
// (моно, это канон), значения через « · ». Чужая форма (строка/массив)
// — тоже как есть: страница не молчит под «???».
const dictRu = (d) => {
  if (d == null) return '—'
  if (typeof d !== 'object') return String(d)
  const rows = Object.entries(d).map(([k, v]) => `${k} ${v}`)
  return rows.length ? rows.join(' · ') : '—'
}

const queriesRu = (n) => {
  const a = Math.abs(n) % 100
  const b = a % 10
  if (a > 10 && a < 20) return 'запросов'
  if (b === 1) return 'запрос'
  if (b > 1 && b < 5) return 'запроса'
  return 'запросов'
}

// источник флага борда: конфиг engine.yml или дефолт реестра;
// незнакомое слово — как есть
const SOURCE_RU = { 'engine.yml': 'конфиг', config: 'конфиг', default: 'дефолт' }
const sourceRu = (s) => (s == null || s === '' ? '?' : SOURCE_RU[s] ?? s)

function Msg({ m }) {
  if (!m) return null
  return (
    <span className={`pf-msg ${m.kind === 'ok' ? 'pf-ok' : 'pf-err'}`}
      role="status">{m.text}</span>
  )
}

// Заголовок группы профиля (директива 05.12: «нормальные разделения»):
// крупные смысловые блоки с воздухом, карточки — внутри своей группы.
function SectionTitle({ n, title, sub }) {
  return (
    <div className="pf-section">
      <h2 className="pf-section-title">
        <span className="pf-section-n">{n}</span> {title}
      </h2>
      {sub && <p className="pf-section-sub">{sub}</p>}
    </div>
  )
}

// Подсказка-инструкция (директива 05.12): ⓘ напротив поля, всплывашка
// по hover/focus — инструкции не загромождают страницу. Доступность:
// кнопка с aria-label, содержимое связано через aria-describedby.
export function Hint({ text, label = 'подсказка' }) {
  if (!text) return null
  const id = React.useId()
  return (
    <span className="pf-hint">
      <button type="button" className="pf-hint-btn" aria-label={label}
        aria-describedby={id} tabIndex={0}>ⓘ</button>
      <span className="pf-hint-pop" role="tooltip" id={id}>{text}</span>
    </span>
  )
}

// Кред борда: маска или «не задан», инпут «новое значение» +
// «Сохранить». Пустой инпут на заданном креде = «Удалить» —
// сначала инлайн-подтверждение «да/нет», только потом PUT.
function CredRow({ cred, putCred }) {
  const [value, setValue] = React.useState('')
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState(null)
  const [ask, setAsk] = React.useState(false)
  const [reveal, setReveal] = React.useState(false)  // 👁: ввод видим

  const doPut = async (v) => {
    setAsk(false)
    setBusy(true)
    setMsg(null)
    try {
      await putCred(cred.key, v)
      setValue('')
      setMsg(v ? { kind: 'ok', text: 'Сохранено' }
        : { kind: 'ok', text: 'Кред удалён' })
    } catch (e) {
      setMsg({ kind: 'err', text: putErrText(e) })
    } finally {
      setBusy(false)
    }
  }

  const onSave = () => {
    const v = value.trim()
    if (!v) {
      // пусто на заданном креде — удаление, переспросить;
      // на незаданном — сохранять нечего
      if (cred.set) setAsk(true)
      return
    }
    doPut(v)
  }

  return (
    <div className="pf-cred">
      <div className="pf-cred-head">
        <span className="pf-cred-label">{cred.label || cred.key}</span>
        <Hint text={cred.hint}
          label={`как получить: ${cred.label || cred.key}`} />
        <span className={cred.set ? 'pf-cred-mask' : 'pf-cred-unset'}>
          {cred.set ? (cred.masked || 'задан') : 'не задан'}
        </span>
      </div>
      <div className="pf-cred-form">
        <input type={reveal ? 'text' : 'password'} autoComplete="off"
          spellCheck="false"
          value={value} disabled={busy}
          aria-label={`${cred.label || cred.key} — новое значение`}
          placeholder="новое значение…"
          onChange={(e) => {
            setValue(e.target.value)
            setAsk(false)
            setMsg(null)
          }} />
        <button type="button" className="pf-reveal"
          aria-label={reveal ? 'скрыть ввод' : 'показать ввод'}
          aria-pressed={reveal}
          title={reveal ? 'скрыть ввод' : 'показать ввод'}
          disabled={busy} onClick={() => setReveal((v) => !v)}>
          {reveal ? '🙈' : '👁'}
        </button>
        <button type="button" className="pf-btn" onClick={onSave}
          disabled={busy}>
          {busy ? 'Сохраняю…' : 'Сохранить'}
        </button>
        {ask && (
          <span className="pf-confirm">
            удалить кред?
            <button type="button" className="pf-btn pf-danger"
              disabled={busy} onClick={() => doPut('')}>да</button>
            <button type="button" className="pf-btn"
              disabled={busy} onClick={() => setAsk(false)}>нет</button>
          </span>
        )}
        <Msg m={msg} />
      </div>
    </div>
  )
}

// Борд: переключатель вкл/выкл + подпись + бейдж источника флага.
// Состояние меняем только после подтверждения бэка — страница не
// врёт оптимизмом; ошибка возвращается инлайн к строке.
function BoardRow({ board, putBoard }) {
  const [busy, setBusy] = React.useState(false)
  const [err, setErr] = React.useState(null)
  const flip = async () => {
    setBusy(true)
    setErr(null)
    try {
      await putBoard(board.id, !board.enabled)
    } catch (e) {
      setErr(putErrText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="pf-board">
      <button type="button" role="switch"
        aria-checked={board.enabled ? 'true' : 'false'}
        aria-label={board.label || board.id}
        className={`pf-switch${board.enabled ? ' pf-on' : ''}`}
        disabled={busy} onClick={flip}>
        <span className="pf-knob" />
      </button>
      <span className="pf-board-label">{board.label || board.id}</span>
      <span className="pf-chip">{sourceRu(board.source)}</span>
      {err && <span className="pf-msg pf-err" role="alert">{err}</span>}
    </div>
  )
}

// Запросы одного борда: textarea, строка = запрос. «Сохранить»
// шлёт массив (трим + без пустых); после успеха бокс приводится
// к канонической форме — одна строка на запрос. Подсказка под полем —
// формат запросов конкретного борда (разведка board-intel).
function QueriesBox({ board, label, queries, putQueries, hint }) {
  const [text, setText] = React.useState((queries ?? []).join('\n'))
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState(null)
  const dirty = text !== (queries ?? []).join('\n')

  const save = async () => {
    const list = text.split('\n').map((s) => s.trim()).filter(Boolean)
    setBusy(true)
    setMsg(null)
    try {
      await putQueries(board, list)
      setText(list.join('\n'))
      setMsg({ kind: 'ok',
        text: `Сохранено: ${list.length} ${queriesRu(list.length)}` })
    } catch (e) {
      setMsg({ kind: 'err', text: putErrText(e) })
    } finally {
      setBusy(false)
    }
  }

  const rows = Math.min(8, Math.max(3, text.split('\n').length + 1))
  return (
    <div className="pf-q">
      <div className="pf-q-head">
        <span className="pf-q-label">{label}</span>
        <Hint text="Один поисковый запрос в строке — как на борде. Синонимы расширяют охват: «frontend удаленно», «vue разработчик». Читается сканом на каждом такте конвейера." />
        <button type="button" className="pf-btn" onClick={save}
          disabled={busy || !dirty}>
          {busy ? 'Сохраняю…' : 'Сохранить'}
        </button>
        <Msg m={msg} />
      </div>
      <textarea aria-label={`Запросы ${label}`} rows={rows}
        spellCheck="false" value={text} disabled={busy}
        placeholder="один запрос в строке"
        onChange={(e) => { setText(e.target.value); setMsg(null) }} />
      {hint && <p className="pf-q-hint">{hint}</p>}
    </div>
  )
}

// Порог отбора (пульт, 01.12): с какого скора конвейер делает отклики.
// Гейт-лестница (lib/score_action) читает profile.yml score_thresholds
// на каждом такте — смена применяется со следующей волны автоматически.
function ThresholdCard({ th, onSaved }) {
  const [val, setVal] = React.useState(String(th?.apply ?? 4.0))
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState(null)
  const cur = String(th?.apply ?? 4.0)
  const save = async () => {
    const n = Number(val)
    if (!Number.isFinite(n) || n < 3.5 || n > 4.5) {
      setMsg({ kind: 'err', text: 'Порог — число от 3.5 до 4.5' })
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      const r = await put('/api/profile/threshold', { apply: n })
      setMsg({ kind: 'ok', text: `Применится со следующей волны (${r.apply})` })
      onSaved({ apply: r.apply })
    } catch (e) {
      setMsg({ kind: 'err', text: putErrText(e) })
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="pf-card">
      <h2>Порог отбора
        <Hint text="Минимальный скор, с которого конвейер отправляет отклики. Скор ставит авто-триаж по стеку из описания вакансии: Vue/Bitrix поднимают, Java/QA топят. Порог применяется со следующей волны — воркеры перечитывают его на каждом такте." /></h2>
      <p className="sub">минимальный скор, с которого конвейер откликается;
        ниже 3.5 — откровенный мусор, выше 4.5 — перехлёстывает
        «полный приоритет». Действует со следующей волны</p>
      <div className="pf-th">
        <input type="number" min="3.5" max="4.5" step="0.1" value={val}
          aria-label="Порог отклика" disabled={busy}
          onChange={(e) => { setVal(e.target.value); setMsg(null) }} />
        <span className="pf-th-scale" aria-hidden="true">
          <i style={{ left: `${((Number(val) || 4) - 3.5) / 1 * 100}%` }} />
        </span>
        <button type="button" className="pf-btn" onClick={save}
          disabled={busy || val === cur}>
          {busy ? 'Сохраняю…' : 'Сохранить'}
        </button>
        <Msg m={msg} />
      </div>
    </section>
  )
}

// Данные кандидата (пульт, спека 2026-11-29): базовые поля профиля
// правятся отсюда. name/city/salary_floor/remote_only → profile.yml,
// tg/phone → engine-personal.yml (анкета откликов). Одна кнопка на
// форму: PUT уходит только по изменившимся полям, успех/ошибка —
// инлайн у кнопки (после ошибки страница не перезагружается).
function CandidateForm({ who, onSaved }) {
  const init = () => ({
    name: String(who?.name ?? ''),
    city: String(who?.city ?? ''),
    salary_floor: who?.salary_floor ?? '',
    remote_only: Boolean(who?.remote_only),
    tg: String(who?.tg ?? ''),
    phone: String(who?.phone ?? ''),
  })
  const [form, setForm] = React.useState(init)
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState(null)

  const setF = (k) => (e) => {
    setForm((f) => ({
      ...f,
      [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value,
    }))
    setMsg(null)
  }

  const save = async () => {
    const orig = init()
    const text = (v) => String(v ?? '').trim()
    const changes = []
    for (const f of ['name', 'city', 'tg', 'phone']) {
      if (text(form[f]) !== text(orig[f])) changes.push([f, text(form[f])])
    }
    if (String(form.salary_floor) !== String(orig.salary_floor)) {
      const n = Number(form.salary_floor)
      if (!Number.isFinite(n) || n < 0) {
        setMsg({ kind: 'err', text: 'Минимальная зарплата — число от 0' })
        return
      }
      changes.push(['salary_floor', n])
    }
    if (form.remote_only !== orig.remote_only) {
      changes.push(['remote_only', form.remote_only])
    }
    if (changes.length === 0) {
      setMsg({ kind: 'err', text: 'Нет изменений' })
      return
    }
    setBusy(true)
    setMsg(null)
    try {
      for (const [field, value] of changes) {
        await put('/api/profile/candidate', { field, value })
      }
      setMsg({ kind: 'ok',
        text: `Сохранено: ${changes.length} ${changes.length === 1 ? 'поле' : 'поля'}` })
      onSaved(Object.fromEntries(changes))
    } catch (e) {
      setMsg({ kind: 'err', text: putErrText(e) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="pf-cand">
      <label className="pf-cand-field">
        <span>Имя</span>
        <input type="text" value={form.name} disabled={busy}
          aria-label="Имя" onChange={setF('name')} />
      </label>
      <label className="pf-cand-field">
        <span>Город</span>
        <input type="text" value={form.city} disabled={busy}
          aria-label="Город" onChange={setF('city')} />
      </label>
      <label className="pf-cand-field">
        <span>Минимальная зарплата, ₽</span>
        <input type="number" min="0" step="1000"
          value={form.salary_floor} disabled={busy}
          aria-label="Минимальная зарплата" onChange={setF('salary_floor')} />
      </label>
      <label className="pf-cand-field">
        <span>Telegram</span>
        <input type="text" value={form.tg} disabled={busy}
          aria-label="Telegram" onChange={setF('tg')} />
      </label>
      <label className="pf-cand-field">
        <span>Телефон</span>
        <input type="tel" value={form.phone} disabled={busy}
          aria-label="Телефон" onChange={setF('phone')} />
      </label>
      <label className="pf-cand-check">
        <input type="checkbox" checked={form.remote_only} disabled={busy}
          aria-label="Только удалёнка" onChange={setF('remote_only')} />
        <span>только удалёнка</span>
      </label>
      <div className="pf-cand-save">
        <button type="button" className="pf-btn" onClick={save}
          disabled={busy}>
          {busy ? 'Сохраняю…' : 'Сохранить'}
        </button>
        <Msg m={msg} />
      </div>
    </div>
  )
}

function WhoTile({ label, value, note, mono, small }) {
  return (
    <div className="pf-tile">
      <div className="label">{label}</div>
      <div className={`value${mono ? ' pf-mono' : ''}${small ? ' pf-small' : ''}`}>
        {value}
      </div>
      {note ? <div className="note">{note}</div> : null}
    </div>
  )
}

export default function ProfilePage() {
  useDocTitle('Профиль · careerops-ru')
  const [data, setData] = React.useState(null)
  const [err, setErr] = React.useState(null)
  const [loading, setLoading] = React.useState(true)
  // бэк — источник истины: после PUT его ответ фиксируется
  // в рабочей копии (маска/флаг/список), без перечитывания страницы
  const [creds, setCreds] = React.useState([])
  const [boards, setBoards] = React.useState([])
  const [queries, setQueries] = React.useState({})

  React.useEffect(() => {
    let live = true
    get('/api/profile')
      .then((d) => {
        if (!live) return
        // рабочие копии для правок — в том же batch, что и data:
        // секции маунтятся сразу с данными (QueriesBox снимает
        // снапшот текста при маунте, опоздание эффектом = пусто)
        setData(d)
        setCreds(d.creds ?? [])
        setBoards(d.boards ?? [])
        setQueries(d.queries ?? {})
        setLoading(false)
      })
      .catch((e) => { if (live) { setErr(String(e)); setLoading(false) } })
    return () => { live = false }
  }, [])

  const putCred = async (key, value) => {
    const r = await put('/api/profile/creds', { key, value })
    setCreds((cs) => cs.map((c) => (c.key === key
      ? { ...c, masked: r.masked ?? '', set: value !== '' } : c)))
    return r
  }
  const putBoard = async (id, enabled) => {
    const r = await put('/api/profile/boards', { id, enabled })
    setBoards((bs) => bs.map((b) => (b.id === id ? { ...b, enabled } : b)))
    return r
  }
  const putQueries = async (board, list) => {
    const r = await put('/api/profile/queries', { board, queries: list })
    setQueries((q) => ({ ...q, [board]: list }))
    return r
  }

  const who = data?.who
  const resumes = who?.resumes ?? {}

  return (
    <>
      <div className="page-head">
        <h1>Профиль</h1>
        <span className="sub">пульт настроек: креды, борды,
          запросы, кто я</span>
      </div>

      {err && (
        <div className="pf-banner"><b>API недоступен:</b> {err}<br />
          Запусти <b>python core/dashboard_api.py</b></div>
      )}

      {loading && !err && (
        <div className="pf-loading">Тяну профиль из конфигов…</div>
      )}

      {data && (
        <>
          <SectionTitle n="1" title="Доступы к сайтам"
            sub="креды бордов и уведомлений: движок сам заходит по ним
              (хранитель сессии hh входит при падении)" />
          <section className="pf-card">
            <h2>Креды бордов</h2>
            <p className="sub">токены живут в config/secrets.yml (вне git);
              GET отдаёт только маску (последние 4 символа), новое
              значение заменяет кред целиком; пустое значение
              на заданном креде = удалить</p>
            {creds.length === 0 ? (
              <div className="empty">креды пока не заведены</div>
            ) : creds.map((c) => (
              <CredRow key={c.key} cred={c} putCred={putCred} />
            ))}
          </section>

          <SectionTitle n="2" title="Где ищем"
            sub="какие борды сканирует конвейер и по каким запросам" />
          <section className="pf-card">
            <h2>Борды</h2>
            <p className="sub">выключенный борд не сканируется и в волны
              не попадает; бейдж — откуда флаг: конфиг (engine.yml)
              или дефолт реестра</p>
            {boards.length === 0 ? (
              <div className="empty">реестр бордов пуст</div>
            ) : boards.map((b) => (
              <BoardRow key={b.id} board={b} putBoard={putBoard} />
            ))}
            <div className="pf-qrow">
              <QueriesBox board="hh" label="hh.ru"
                queries={queries.hh ?? []} putQueries={putQueries}
                hint={'Фильтры URL hh: text= (поиск), area= (город), '
                  + 'schedule=remote. Пример: "frontend vue" — один '
                  + 'запрос на строку'} />
              <QueriesBox board="rabota" label="rabota.ru"
                queries={queries.rabota ?? []} putQueries={putQueries}
                hint="Запросы = поисковые строки rabota.ru, одна на строку" />
            </div>
          </section>

          <SectionTitle n="3" title="Кто я"
            sub="канон профиля кандидата: контакты, планка, пороги
              отбора — движок подставляет это в отклики и письма" />
          <section className="pf-card">
            <h2>Паспорт</h2>
            <p className="sub">канон профиля: базовые поля правятся в
              «Данных кандидата» ниже, пороги/каденция — только в файле</p>
            <div className="pf-who">
              <WhoTile label="Имя" value={who?.name || '—'} />
              <WhoTile label="Город" value={who?.city || '—'} />
              <WhoTile label="Флор" value={rub(who?.salary_floor)}
                note="ниже — не откликаемся" mono />
              <WhoTile label="Удалёнка"
                value={who?.remote_only ? 'только удалёнка' : 'не обязательна'} />
              <WhoTile label="Пороги скора" value={dictRu(who?.thresholds)}
                mono small />
              <WhoTile label="Каденция напоминаний"
                value={dictRu(who?.cadence)} note="дни" mono small />
              <WhoTile label="Резюме hh" mono small
                value={`фронтенд ${resumes.front_masked || '—'} · `
                  + `фулстек ${resumes.full_masked || '—'}`}
                note="маски: первые 6 символов" />
              <WhoTile label="cv.md"
                value={who?.cv_exists ? 'есть' : 'нет'}
                note="база для тайлоренных CV" />
            </div>
          </section>

          <section className="pf-card">
            <h2>Данные кандидата</h2>
            <p className="sub">имя/город/флор/удалёнка — config/profile.yml,
              Telegram/телефон — config/engine-personal.yml (анкета
              откликов); «Сохранить» шлёт только изменившиеся поля</p>
            <CandidateForm who={who}
              onSaved={(patch) => setData((d) => (d
                ? { ...d, who: { ...d.who, ...patch } } : d))} />
          </section>

          <ThresholdCard th={who?.thresholds}
            onSaved={(patch) => setData((d) => (d
              ? { ...d, who: { ...d.who,
                thresholds: { ...d.who.thresholds, ...patch } } } : d))} />
        </>
      )}

      <footer className="f">
        настройки: config/profile.yml · config/engine.yml ·
        config/engine-personal.yml · config/secrets.yml (маски) —
        через core/dashboard_api.py · каждое изменение пишется в
        data/profile-actions.log
      </footer>
    </>
  )
}
