import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { api } from '../api'

const MODULES = [
  { to: '/dashboard/practice', label: 'Practice & Evaluation', icon: '✎', color: 'var(--purple)' },
  { to: '/dashboard/debug', label: 'Debugging', icon: '🐞', color: 'var(--teal)' },
  { to: '/dashboard/code', label: 'Code Understanding', icon: '{ }', color: 'var(--blue)' },
  { to: '/dashboard/quiz', label: 'Quiz', icon: '?', color: 'var(--amber)' },
  { to: '/dashboard/core', label: 'Core Subjects', icon: '📚', color: 'var(--red)' },
]

export default function DashboardHome() {
  const [perf, setPerf] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.myPerformance().then(setPerf).catch((e) => setError(e.message))
  }, [])

  return (
    <div>
      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 20, alignItems: 'start' }}>
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <h3 style={{ margin: 0 }}>Modules</h3>
            <NavLink to="/dashboard/history" style={{ fontSize: 13, fontWeight: 600, textDecoration: 'none' }}>View history →</NavLink>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 16 }}>
            {MODULES.map((m) => (
              <NavLink key={m.to} to={m.to} className="module-card">
                <div className="module-icon" style={{ background: m.color }}>{m.icon}</div>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 14 }}>{m.label}</div>
                  <div style={{ fontSize: 12, color: 'var(--text-dim)', marginTop: 3 }}>
                    <span className="status-dot" style={{ background: 'var(--green)' }} />
                    Ready
                  </div>
                </div>
              </NavLink>
            ))}
          </div>
        </div>

        <div className="card stat-card-accent">
          <div className="label">Overall Score</div>
          <div style={{ fontSize: 40, fontWeight: 800 }}>{perf ? `${perf.overall_score}%` : '—'}</div>
          <div style={{ fontSize: 13, opacity: 0.9, marginTop: 4 }}>Across all sections</div>
        </div>
      </div>

      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginTop: 20 }}>{error}</div>}

      {perf && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16, marginTop: 20 }}>
          <Stat label="Quiz Accuracy" value={`${perf.quiz.accuracy_pct}%`} sub={`${perf.quiz.correct}/${perf.quiz.total_answered}`} />
          <Stat label="Avg Practice Score" value={`${perf.practice.avg_score}/5`} sub={`${perf.practice.total_submitted} submitted`} />
          <Stat label="Debug Sessions" value={perf.debugging.total_sessions} />
          <Stat label="Logins" value={perf.login_count ?? 0} />
        </div>
      )}

      {perf && (perf.weak_topics.length > 0 || perf.strong_topics.length > 0) && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, marginTop: 20 }}>
          <div className="card">
            <h3 style={{ marginTop: 0, color: 'var(--red)' }}>Weak Areas</h3>
            {perf.weak_topics.length === 0 && <p style={{ color: 'var(--text-dim)' }}>Not enough data yet.</p>}
            {perf.weak_topics.map((t) => (
              <div key={t.topic} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                <span>{t.topic}</span>
                <span style={{ color: 'var(--text-dim)' }}>{t.correct}/{t.attempts}</span>
              </div>
            ))}
          </div>
          <div className="card">
            <h3 style={{ marginTop: 0, color: 'var(--green)' }}>Strong Areas</h3>
            {perf.strong_topics.length === 0 && <p style={{ color: 'var(--text-dim)' }}>Not enough data yet.</p>}
            {perf.strong_topics.map((t) => (
              <div key={t.topic} style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                <span>{t.topic}</span>
                <span style={{ color: 'var(--text-dim)' }}>{t.correct}/{t.attempts}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function Stat({ label, value, sub }) {
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div style={{ fontSize: 24, fontWeight: 800 }}>{value}</div>
      {sub && <div style={{ color: 'var(--text-dim)', fontSize: 12 }}>{sub}</div>}
    </div>
  )
}
