import { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { clearSession } from '../api'

export const SECTIONS = [
  { to: '/dashboard', label: 'Dashboard', icon: '⌂', end: true },
  { to: '/dashboard/practice', label: 'Practice & Evaluation', icon: '✎' },
  { to: '/dashboard/debug', label: 'Debugging', icon: '🐞' },
  { to: '/dashboard/code', label: 'Code Understanding', icon: '{ }' },
  { to: '/dashboard/quiz', label: 'Quiz', icon: '?' },
  { to: '/dashboard/core', label: 'Core Subjects', icon: '📚' },
  { to: '/dashboard/history', label: 'History', icon: '🕘' },
  { to: '/dashboard/performance', label: 'Performance', icon: '📈' },
]

export default function Sidebar({ collapsed, onToggleCollapse }) {
  const navigate = useNavigate()

  function logout() {
    clearSession()
    navigate('/')
  }

  return (
    <aside className={`sidebar${collapsed ? ' collapsed' : ''}`}>
      <div className="sidebar-brand">
        <span className="logo-dot" />
        {!collapsed && <span>auto-tutor</span>}
      </div>

      <button className="sidebar-collapse-btn" onClick={onToggleCollapse} title={collapsed ? 'Expand' : 'Collapse'}>
        <span className="icon">{collapsed ? '»' : '«'}</span>
        {!collapsed && <span>Collapse</span>}
      </button>

      <nav className="sidebar-nav">
        {SECTIONS.map((s) => (
          <NavLink
            key={s.to}
            to={s.to}
            end={s.end}
            className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}
            title={collapsed ? s.label : undefined}
          >
            <span className="icon">{s.icon}</span>
            {!collapsed && <span>{s.label}</span>}
          </NavLink>
        ))}
      </nav>

      <button className="sidebar-logout" onClick={logout}>
        <span className="icon">⏻</span>
        {!collapsed && <span>Log out</span>}
      </button>
    </aside>
  )
}
