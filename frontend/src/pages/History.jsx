import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

const TABS = [
  { key: 'practice', label: 'Practice', loader: api.practiceHistory },
  { key: 'debug', label: 'Debugging', loader: api.debugHistory },
  { key: 'code', label: 'Code Understanding', loader: api.codeHistory },
  { key: 'quiz', label: 'Quiz', loader: api.quizHistory },
  { key: 'core', label: 'Core Subjects', loader: api.coreHistory },
]

export default function History() {
  const navigate = useNavigate()
  const [active, setActive] = useState('practice')
  const [rows, setRows] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    load(active)
  }, [active])

  async function load(key) {
    setLoading(true)
    setError('')
    setRows(null)
    try {
      const tab = TABS.find((t) => t.key === key)
      const data = await tab.loader()
      setRows(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>History</h1>

      <div style={{ display: 'flex', gap: 8, marginBottom: 20, flexWrap: 'wrap' }}>
        {TABS.map((t) => (
          <button
            key={t.key}
            className={active === t.key ? 'btn' : 'btn-ghost'}
            onClick={() => setActive(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading && <p style={{ color: 'var(--text-dim)' }}>Loading...</p>}
      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}

      {rows && rows.length === 0 && (
        <div className="card">
          <p style={{ color: 'var(--text-dim)', margin: 0 }}>No history yet for this section — try it out and it'll show up here.</p>
        </div>
      )}

      {rows && rows.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {rows.map((row) => (
            <HistoryRow
              key={row.id}
              kind={active}
              row={row}
              onClick={active === 'practice' ? () => navigate(`/dashboard/practice?view=${row.id}`) : undefined}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function HistoryRow({ kind, row, onClick }) {
  return (
    <div
      className="card"
      onClick={onClick}
      style={onClick ? { cursor: 'pointer' } : undefined}
      title={onClick ? 'View this submission in Practice' : undefined}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
        <div style={{ minWidth: 0 }}>{renderSummary(kind, row)}</div>
        <span style={{ color: 'var(--text-dim)', fontSize: 12, whiteSpace: 'nowrap' }}>{formatDate(row.created_at)}</span>
      </div>
    </div>
  )
}

function renderSummary(kind, row) {
  switch (kind) {
    case 'practice':
      return (
        <>
          <div style={{ fontWeight: 700 }}>{row.problem_title} <span className="pill" style={{ background: 'var(--panel-raised)', marginLeft: 8 }}>{row.language}</span></div>
          <div style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 4 }}>
            {row.score != null ? `Score: ${row.score}/5` : 'Not submitted yet'} · {row.difficulty} · {row.topic || 'general'}
          </div>
        </>
      )
    case 'debug':
      return (
        <>
          <div style={{ fontWeight: 700 }}>{row.language} debugging session</div>
          <pre className="code" style={{ background: 'var(--panel-raised)', padding: 10, borderRadius: 8, margin: '6px 0 0', fontSize: 12, maxHeight: 80, overflow: 'hidden' }}>
            {row.buggy_code}
          </pre>
        </>
      )
    case 'code':
      return (
        <>
          <div style={{ fontWeight: 700 }}>{row.language} code explanation</div>
          <pre className="code" style={{ background: 'var(--panel-raised)', padding: 10, borderRadius: 8, margin: '6px 0 0', fontSize: 12, maxHeight: 80, overflow: 'hidden' }}>
            {row.code}
          </pre>
        </>
      )
    case 'quiz':
      return (
        <>
          <div style={{ fontWeight: 700 }}>{row.question}</div>
          <div style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 4 }}>
            {row.language} · {row.difficulty} · {row.question_type}
            {row.is_correct != null && (
              <span style={{ marginLeft: 8, color: row.is_correct ? 'var(--green)' : 'var(--red)', fontWeight: 700 }}>
                {row.is_correct ? '✓ Correct' : '✗ Incorrect'}
              </span>
            )}
          </div>
          {row.user_answer && (
            <div style={{ fontSize: 13, marginTop: 6 }}>
              <span style={{ color: 'var(--text-dim)' }}>Your answer: </span>
              <strong>{row.user_answer}</strong>
              {!row.is_correct && row.correct_answer && (
                <span style={{ color: 'var(--text-dim)' }}> · Correct answer: <strong style={{ color: 'var(--green)' }}>{row.correct_answer}</strong></span>
              )}
            </div>
          )}
        </>
      )
    case 'core':
      return (
        <>
          <div style={{ fontWeight: 700 }}>{row.question}</div>
          <div style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 4 }}>
            {row.subject} · {row.difficulty} · {row.question_type}
            {row.is_correct != null && (
              <span style={{ marginLeft: 8, color: row.is_correct ? 'var(--green)' : 'var(--red)', fontWeight: 700 }}>
                {row.is_correct ? '✓ Correct' : '✗ Incorrect'}
              </span>
            )}
          </div>
          {row.user_answer && (
            <div style={{ fontSize: 13, marginTop: 6 }}>
              <span style={{ color: 'var(--text-dim)' }}>Your answer: </span>
              <strong>{row.user_answer}</strong>
              {!row.is_correct && row.correct_answer && (
                <span style={{ color: 'var(--text-dim)' }}> · Correct answer: <strong style={{ color: 'var(--green)' }}>{row.correct_answer}</strong></span>
              )}
            </div>
          )}
        </>
      )
    default:
      return null
  }
}

function formatDate(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  } catch {
    return iso
  }
}
