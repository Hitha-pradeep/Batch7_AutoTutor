import { useEffect, useState } from 'react'
import { api } from '../api'
import { getSession } from '../api'

export default function Performance() {
  const [perf, setPerf] = useState(null)
  const [board, setBoard] = useState([])
  const [error, setError] = useState('')
  const { username } = getSession()

  useEffect(() => {
    load()
  }, [])

  async function load() {
    setError('')
    try {
      const [p, b] = await Promise.all([api.myPerformance(), api.leaderboard()])
      setPerf(p)
      setBoard(b)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Performance</h1>
      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}
      {!perf ? (
        <p style={{ color: 'var(--text-dim)' }}>Loading...</p>
      ) : (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 14, marginBottom: 20 }}>
            <Stat label="Overall Score" value={`${perf.overall_score}%`} />
            <Stat label="Quiz Accuracy" value={`${perf.quiz.accuracy_pct}%`} sub={`${perf.quiz.correct}/${perf.quiz.total_answered}`} />
            <Stat label="Avg Practice Score" value={`${perf.practice.avg_score}/5`} sub={`${perf.practice.total_submitted} submitted`} />
            <Stat label="Debug Sessions" value={perf.debugging.total_sessions} />
            <Stat label="Logins" value={perf.login_count ?? 0} />
          </div>

          <div className="card" style={{ marginBottom: 20 }}>
            <h3 style={{ marginTop: 0 }}>Detailed Score Summary</h3>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  <th style={{ textAlign: 'left', padding: '8px 4px', borderBottom: '1px solid var(--border)', color: 'var(--text-dim)' }}>Section</th>
                  <th style={{ textAlign: 'left', padding: '8px 4px', borderBottom: '1px solid var(--border)', color: 'var(--text-dim)' }}>Marks Obtained</th>
                  <th style={{ textAlign: 'left', padding: '8px 4px', borderBottom: '1px solid var(--border)', color: 'var(--text-dim)' }}>Max Marks</th>
                  <th style={{ textAlign: 'left', padding: '8px 4px', borderBottom: '1px solid var(--border)', color: 'var(--text-dim)' }}>Percentage</th>
                </tr>
              </thead>
              <tbody>
                {perf.section_summary.map((s) => (
                  <tr key={s.section}>
                    <td style={{ padding: '8px 4px', borderBottom: '1px solid var(--border)' }}>{s.section}</td>
                    <td style={{ padding: '8px 4px', borderBottom: '1px solid var(--border)' }}>{s.marks_obtained}</td>
                    <td style={{ padding: '8px 4px', borderBottom: '1px solid var(--border)' }}>{s.max_marks}</td>
                    <td style={{ padding: '8px 4px', borderBottom: '1px solid var(--border)' }}>{s.percentage}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, marginBottom: 20 }}>
            <div className="card">
              <h3 style={{ marginTop: 0, color: 'var(--red)' }}>Weak Areas</h3>
              {perf.weak_topics.length === 0 && <p style={{ color: 'var(--text-dim)' }}>Not enough data yet — keep practicing.</p>}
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

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Leaderboard</h3>
            {board.map((b) => (
              <div
                key={b.username}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  padding: '8px 0',
                  borderBottom: '1px solid var(--border)',
                  fontWeight: b.username === username ? 700 : 400,
                  color: b.username === username ? 'var(--amber)' : 'var(--text)',
                }}
              >
                <span>#{b.rank} {b.username}</span>
                <span>{b.score}%</span>
              </div>
            ))}
          </div>
        </>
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
