import { useLocation } from 'react-router-dom'
import { getSession } from '../api'
import { SECTIONS } from './Sidebar'

export default function Header() {
  const { pathname } = useLocation()
  const { username } = getSession()

  const current = SECTIONS.find((s) => (s.end ? pathname === s.to : pathname.startsWith(s.to)))
  const title = current ? current.label : 'Dashboard'
  const initial = (username || '?').slice(0, 1).toUpperCase()

  return (
    <header className="app-header">
      <div className="app-header-title">{title}</div>
      <div className="app-header-right">
        <span style={{ color: 'var(--text-dim)', fontSize: 14 }}>Hello, <strong style={{ color: 'var(--text)' }}>{username}</strong></span>
        <div className="app-header-avatar">{initial}</div>
      </div>
    </header>
  )
}
