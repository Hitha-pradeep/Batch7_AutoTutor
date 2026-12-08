import { useState } from 'react'
import { api } from '../api'
import AgentMeta from '../components/AgentMeta'

const LANGS = ['C', 'Python', 'Java', 'C++']

export default function CodeUnderstanding() {
  const [language, setLanguage] = useState('Python')
  const [code, setCode] = useState('')
  const [explanation, setExplanation] = useState(null)
  const [questions, setQuestions] = useState(null)
  const [loading, setLoading] = useState(false)
  const [qLoading, setQLoading] = useState(false)
  const [error, setError] = useState('')

  async function explain() {
    if (!code.trim()) return
    setLoading(true)
    setError('')
    setExplanation(null)
    setQuestions(null)
    try {
      // Runs the Code Analyzer -> Complexity -> Simplifier agent pipeline,
      // grounded against retrieved CS concept notes.
      const data = await api.codeAgenticExplain({ language, code })
      setExplanation(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function askQuestions() {
    setQLoading(true)
    setError('')
    try {
      const data = await api.codeQuestions({ language, code, count: 3 })
      setQuestions(data.questions || [])
    } catch (e) {
      setError(e.message)
    } finally {
      setQLoading(false)
    }
  }

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Code Understanding</h1>
      <div className="card" style={{ marginBottom: 20 }}>
        <label className="label">Language</label>
        <select value={language} onChange={(e) => setLanguage(e.target.value)} style={{ maxWidth: 200, marginBottom: 14 }}>
          {LANGS.map((l) => <option key={l}>{l}</option>)}
        </select>
        <label className="label">Paste your code</label>
        <textarea className="code" rows={10} value={code} onChange={(e) => setCode(e.target.value)} placeholder="Paste code here..." />
        <button className="btn" style={{ marginTop: 14 }} onClick={explain} disabled={loading}>
          {loading ? 'Explaining...' : 'Explain Code'}
        </button>
      </div>

      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}

      {explanation && (
        <div className="card" style={{ marginBottom: 20 }}>
          <h3 style={{ marginTop: 0 }}>Summary</h3>
          <p style={{ color: 'var(--text-dim)' }}>{explanation.summary}</p>

          {(explanation.logical_steps || []).length > 0 && (
            <>
              <h3>Logical Steps</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 16 }}>
                {explanation.logical_steps.map((s, i) => (
                  <div key={i} style={{ borderBottom: '1px solid var(--border)', paddingBottom: 8 }}>
                    <strong>{s.step}</strong>{s.lines && <span style={{ color: 'var(--text-dim)', fontSize: 12 }}> (lines {s.lines})</span>}
                    <div style={{ color: 'var(--text-dim)', fontSize: 13 }}>{s.description}</div>
                  </div>
                ))}
              </div>
            </>
          )}

          {(explanation.lines || []).length > 0 && (
            <>
              <h3>Line by Line</h3>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 16 }}>
                {explanation.lines.map((l, i) => (
                  <div key={i} style={{ display: 'flex', gap: 12, borderBottom: '1px solid var(--border)', paddingBottom: 8 }}>
                    <code style={{ color: 'var(--amber)', minWidth: 30 }}>{l.line_number}</code>
                    <div>
                      <code style={{ display: 'block', marginBottom: 4 }}>{l.code}</code>
                      <span style={{ color: 'var(--text-dim)', fontSize: 13 }}>{l.explanation}</span>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}

          <h3>Complexity</h3>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, marginBottom: 8 }}>
            <div>
              <span className="pill" style={{ background: 'var(--panel-raised)' }}>Time: {explanation.time_complexity}</span>
              <p style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 6 }}>{explanation.time_reasoning}</p>
            </div>
            <div>
              <span className="pill" style={{ background: 'var(--panel-raised)' }}>Space: {explanation.space_complexity}</span>
              <p style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 6 }}>{explanation.space_reasoning}</p>
            </div>
          </div>

          <h3>In Plain English</h3>
          <p style={{ color: 'var(--text-dim)' }}>{explanation.simple_explanation}</p>
          {(explanation.beginner_glossary || []).length > 0 && (
            <ul style={{ color: 'var(--text-dim)', fontSize: 13 }}>
              {explanation.beginner_glossary.map((g, i) => (
                <li key={i}><strong>{g.term}:</strong> {g.meaning}</li>
              ))}
            </ul>
          )}
          <AgentMeta meta={explanation._meta} />

          {!questions && (
            <button className="btn" style={{ marginTop: 18 }} onClick={askQuestions} disabled={qLoading}>
              {qLoading ? 'Generating...' : 'Test my understanding — generate questions'}
            </button>
          )}
        </div>
      )}

      {questions && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Comprehension Questions</h3>
          {questions.map((q, i) => (
            <details key={i} style={{ marginBottom: 12 }}>
              <summary style={{ cursor: 'pointer', fontWeight: 600 }}>{i + 1}. {q.question}</summary>
              <p style={{ color: 'var(--text-dim)', marginTop: 8 }}>
                <strong>Answer:</strong> {q.answer}
                <br />
                {q.explanation}
              </p>
            </details>
          ))}
        </div>
      )}
    </div>
  )
}
