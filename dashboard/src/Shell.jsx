// Shell.jsx — общая оболочка всех страниц: липкая шапка-диспетчер
// (вордмарк · навигация · тема). Единственное место, где живёт тема:
// до v2 каждая страница таскала свой useState+useEffect с тем же кодом.
import React from 'react'

const NAV = [
  ['#/', 'Монитор'],
  ['#/jobs', 'Вакансии'],
  ['#/profile', 'Профиль'],
  ['#/arch', 'Карта'],
]

function useTheme() {
  const [theme, setTheme] = React.useState(() =>
    localStorage.getItem('theme') ||
    (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  React.useEffect(() => {
    if (theme === 'system') document.documentElement
      .removeAttribute('data-theme')
    else document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])
  return [theme, setTheme]
}

export default function Shell({ route, children }) {
  const [theme, setTheme] = useTheme()
  const isCurrent = (href) => (href === '#/'
    ? !/^#\/(jobs|profile|arch|job)/.test(route)
    : route.startsWith(href))
  return (
    <div className="shell">
      <header className="shell-head">
        <div className="shell-head-in">
          <a className="shell-mark" href="#/">careerops<i>·ру</i></a>
          <nav className="shell-nav" aria-label="Разделы">
            {NAV.map(([href, label]) => (
              <a key={href} href={href}
                aria-current={isCurrent(href) ? 'page' : undefined}>
                {label}
              </a>
            ))}
          </nav>
          <span className="shell-spacer" />
          <button className="theme-btn" onClick={() =>
            setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? 'Светлая' : 'Тёмная'}
          </button>
        </div>
      </header>
      <main className="shell-main">{children}</main>
    </div>
  )
}
