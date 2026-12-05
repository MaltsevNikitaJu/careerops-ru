// JobDetail.jsx — полноэкранный слой карточки вакансии (#/job/:key).
// Данные: GET /api/job/<key>, JD по требованию — ?fetch_jd=1;
// статус заявки — PUT /api/job/<key>/status (канонические коды из
// states.yml, селект TRACKER_STATES; после успеха карточка
// перечитывается — индекс лениво пересоберётся на этом же GET).
// Закрытие: Esc или крестик; пришли из списка — history.back(),
// открыли ссылку напрямую — на #/jobs.
import React from 'react'
import { get, put } from '../api.js'
import { PORTAL_RU, StatusChip, ScoreChip } from './JobsPage.jsx'
import { DECISION_TONE, decisionRu, normalizeJd, formatSalary, questionsOf,
  statusRu, useDocTitle, TRACKER_STATES, TRACKER_CODES } from './lang.js'
import './JobsPage.css'

// Текст PUT-ошибки — тот же канон, что в ProfilePage (403 → CSRF-текст,
// нет ответа → «API недоступен», прочее — как пришло, fail-visible)
function putErrText(e) {
  if (e && e.status === 403) return 'нет прав (CSRF) — открой из интерфейса'
  if (!e || e.status == null) return 'API недоступен'
  return String(e.message || e)
}

function TlStatus({ s }) {
  if (!s || s === '-') return <span className="jb-tl-arrow">—</span>
  return <StatusChip status={s} />
}

export default function JobDetail({ jobKey }) {
  const [data, setData] = React.useState(null)
  const [err, setErr] = React.useState(null)
  const [jdBusy, setJdBusy] = React.useState(false)
  const [jdErr, setJdErr] = React.useState(null)
  const [stBusy, setStBusy] = React.useState(false)
  const [stMsg, setStMsg] = React.useState(null)
  const [st, setSt] = React.useState('evaluated')
  const [note, setNote] = React.useState('')
  const closeRef = React.useRef(null)

  const close = React.useCallback(() => {
    if (sessionStorage.getItem('jobs-nav') === '1') {
      sessionStorage.removeItem('jobs-nav')
      history.back()
    } else {
      window.location.hash = '#/jobs'
    }
  }, [])

  React.useEffect(() => {
    closeRef.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') close() }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  }, [close])

  React.useEffect(() => {
    let live = true
    setData(null)
    setErr(null)
    setJdErr(null)
    get(`/api/job/${encodeURIComponent(jobKey)}`)
      .then((d) => { if (live) setData(d) })
      .catch((e) => { if (live) setErr(e) })  // Error с e.status (api.get)
    return () => { live = false }
  }, [jobKey])

  // селект стартует с текущего статуса, если он канонический для заявки;
  // статусы скана (added/pending…) каноном не являются — их не подставляем
  // молча: селект стоит на заглушке «— текущий: X —», пользователь
  // выбирает статус сам (кнопка обновления до выбора заблокирована)
  React.useEffect(() => {
    setSt(TRACKER_CODES.has(data?.status) ? data.status : '')
  }, [data])

  const saveStatus = async () => {
    setStBusy(true)
    setStMsg(null)
    try {
      await put(`/api/job/${encodeURIComponent(jobKey)}/status`,
        { status: st, note: note.trim() })
      setNote('')
      // перечитываем карточку: ленивая свежесть индекса подхватит
      // изменившийся applications.md, таймлайн и чип обновятся сами
      const d = await get(`/api/job/${encodeURIComponent(jobKey)}`)
      setData(d)
      setStMsg({ kind: 'ok', text: 'Статус обновлён' })
    } catch (e) {
      setStMsg({ kind: 'err', text: putErrText(e) })
    } finally {
      setStBusy(false)
    }
  }

  const fetchJd = async () => {
    setJdBusy(true)
    setJdErr(null)
    try {
      const d = await get(
        `/api/job/${encodeURIComponent(jobKey)}?fetch_jd=1`)
      setData(d)
    } catch (e) {
      setJdErr(String(e))
    } finally {
      setJdBusy(false)
    }
  }

  // автофетч JD (rm-jd-autofetch, 05.12): описания нет и карточка с
  // борда — тянем один раз сразу, не дожидаясь кнопки. Тихо: ошибка
  // не всплывает (кнопка остаётся для повтора), гонки нет — один
  // выстрел на загрузку карточки (jd_autofired memory-гвард)
  const autofired = React.useRef(null)
  React.useEffect(() => {
    if (!data || autofired.current === jobKey) return
    if (data.jd_text || !data.url) return
    autofired.current = jobKey
    get(`/api/job/${encodeURIComponent(jobKey)}?fetch_jd=1`)
      .then((d) => setData(d))
      .catch(() => { /* тихо: кнопка «Подтянуть» остаётся */ })
  }, [data, jobKey])

  const j = data
  const sal = formatSalary(j?.salary)
  // заголовок вкладки — титул вакансии; возврат на список восстановит
  // «N вакансий · …» (useDocTitle возвращает прежний при размонтировании)
  useDocTitle(j ? `${j.title || 'вакансия'} · careerops-ru`
    : 'Вакансия · careerops-ru')
  return (
    <div className="jb-overlay" role="dialog" aria-modal="true"
      aria-label={j?.title || 'Карточка вакансии'}>
      <div className="jb-closebar">
        <button ref={closeRef} className="jb-close" onClick={close}
          aria-label="Закрыть" title="Закрыть (Esc)">✕</button>
      </div>
      <div className="jb-d-in">
        {err && (
          <div className="jb-error">
            {err.status === 404 ? (
              <><b>Нет такой вакансии:</b> ключ {jobKey} в индексе не
                найден — она могла уйти из канона.</>
            ) : (
              <><b>Не загрузилось:</b> {String(err)}<br />
                Проверь, что поднят <b>python core/dashboard_api.py</b></>
            )}
          </div>
        )}
        {!data && !err && (
          <div className="jb-empty">Тяну карточку из индекса…</div>
        )}
        {j && (
          <>
            <header className="jb-d-head">
              <h2 className="jb-d-title">{j.title || 'без названия'}</h2>
              <div className="jb-d-sub">
                <span className="jb-co">{j.company || 'компания не указана'}</span>
                {sal
                  ? <span className="jb-sal" title={sal}>{sal}</span>
                  : <span className="jb-sal-none">зарплата не указана</span>}
              </div>
              <div className="jb-d-chips">
                <span className="jb-portal">
                  {PORTAL_RU[j.portal] ?? j.portal ?? '?'}
                </span>
                <StatusChip status={j.status} />
                <ScoreChip score={j.score} />
                {j.decision && (
                  <span className={`jb-chip jb-decision tone-${DECISION_TONE[j.decision] ?? 'neutral'}`}>
                    {decisionRu(j.decision)}
                  </span>
                )}
                {j.tracker_num && (
                  <span className="jb-tag">заявка #{j.tracker_num}</span>
                )}
                {j.url && (
                  <a className="jb-d-link" href={j.url} target="_blank"
                    rel="noopener noreferrer">Открыть на борде
                    <span aria-hidden="true" className="jb-d-link-ico">↗</span>
                  </a>
                )}
              </div>
              <div className="jb-d-meta">
                {j.posted && (
                  <span>{(j.job_key || '').startsWith('trk:')
                    ? `заявка от ${j.posted}` : `опубликована ${j.posted}`}</span>
                )}
                {j.first_seen && <span>в индексе с {j.first_seen}</span>}
              </div>
            </header>

            {/* Управление статусом (пульт): канонический писатель
                tracker.py — статус заявки меняется здесь, таймлайн
                ниже перечитывается после успеха */}
            <section className="jb-d-sec">
              <h3>Управление статусом{j.tracker_num
                ? ` — заявка #${j.tracker_num}`
                : ' — заявки ещё нет, будет создана'}</h3>
              <div className="jb-st">
                <select aria-label="Статус заявки" value={st}
                  disabled={stBusy}
                  onChange={(e) => { setSt(e.target.value); setStMsg(null) }}>
                  {/* заглушка-ориентир: текущий статус записи виден прямо
                      в селекте (для не-канонических — единственный способ
                      его увидеть), выбрать её нельзя */}
                  <option value="" disabled>
                    — текущий: {j.status ? statusRu(j.status) : '—'} —
                  </option>
                  {TRACKER_STATES.map(([code, ru]) => (
                    <option key={code} value={code}>{ru}</option>
                  ))}
                </select>
                <input type="text" aria-label="Заметка к статусу"
                  placeholder="заметка (необязательно)" value={note}
                  disabled={stBusy} spellCheck="false"
                  onChange={(e) => { setNote(e.target.value); setStMsg(null) }} />
                <button type="button" className="jp-btn jb-st-btn"
                  onClick={saveStatus} disabled={stBusy || !st}>
                  {stBusy ? 'Обновляю…' : 'Обновить статус'}
                </button>
                {stMsg && (
                  <span className={stMsg.kind === 'ok'
                    ? 'jb-st-ok' : 'jb-st-err'} role="status">
                    {stMsg.text}
                  </span>
                )}
              </div>
            </section>

            {/* Вопросы работодателя (hh-виджет анкеты на странице
                вакансии): поле questions в ответе кладёт движок;
                нет вопросов — секции нет */}
            {questionsOf(j).length > 0 && (
              <section className="jb-d-sec">
                <h3>Вопросы работодателя</h3>
                <div className="jb-q-list">
                  {questionsOf(j).map((q) => (
                    <span key={q} className="jb-chip jb-q">{q}</span>
                  ))}
                </div>
              </section>
            )}

            {j.letter && (
              <section className="jb-d-sec">
                <h3>Сопроводительное (ушло работодателю)</h3>
                <div className="jb-letter">
                  {/* канон-файл: шапка «# … / - дата…», текст — после --- */}
                  {j.letter.split('\n---\n').pop().split('\n')
                    .filter(Boolean).map((p, i) => <p key={i}>{p}</p>)}
                </div>
              </section>
            )}

            <section className="jb-d-sec">
              <h3>Таймлайн статусов</h3>
              {(j.timeline?.length ?? 0) === 0 ? (
                <p className="jb-d-note jb-tl-empty">
                  <span className="jb-tl-ico" aria-hidden="true">∅</span>
                  событий по этой заявке нет
                </p>
              ) : (
                <ul className="jb-tl">
                  {j.timeline.map((t, i) => (
                    <li key={i}>
                      <span className="jb-date">{t.date}</span>
                      <span className="jb-tl-move">
                        <TlStatus s={t.from} />
                        <span className="jb-tl-arrow">→</span>
                        <TlStatus s={t.to} />
                      </span>
                      <span className="jb-tl-src">{t.source}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="jb-d-sec">
              <h3>Описание
                {j.jd_fetched && (
                  <span className="jb-tag" style={{ marginLeft: 8 }}>
                    подтянуто с борда только что
                  </span>
                )}
              </h3>
              {j.jd_text ? (
                <div className="jb-jd">
                  {normalizeJd(j.jd_text).map((p, i) => <p key={i}>{p}</p>)}
                </div>
              ) : (
                <div className="jb-jd-miss">
                  <p className="jb-d-note">
                    {j.url
                      ? 'В архиве описания нет — карточка пришла из скана.'
                      : 'Историческая заявка из трекера — ссылки на борде нет.'}
                  </p>
                  {j.url && (
                    <button className="jp-btn jb-fetch" onClick={fetchJd}
                      disabled={jdBusy}>
                      {jdBusy ? 'Тяну с борда…' : 'Подтянуть описание'}
                    </button>
                  )}
                  {jdErr && (
                    <p className="jb-err-text">
                      Не вышло: {jdErr}. Борд мог не отдать страницу —
                      попробуй ещё раз или открой вакансию на борде.
                    </p>
                  )}
                </div>
              )}
            </section>

            {j.report && (
              <section className="jb-d-sec">
                <h3>Итог оценки</h3>
                <div className="jb-report">
                  <span className="jb-report-score">{j.report.score}</span>
                  <span className={`jb-chip jb-decision tone-${DECISION_TONE[j.report.decision] ?? 'neutral'}`}>
                    {decisionRu(j.report.decision)}
                  </span>
                  <span className="jb-tag">отчёт #{j.report.num}</span>
                </div>
              </section>
            )}

            {/* hex-ключ — только мелким моно-подвалом детали (на
                карточках его нет) */}
            <footer className="jb-d-key">{j.job_key}</footer>
          </>
        )}
      </div>
    </div>
  )
}
