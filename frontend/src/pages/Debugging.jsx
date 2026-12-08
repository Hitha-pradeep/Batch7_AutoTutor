import { useState } from 'react'
import { api } from '../api'
import AgentMeta from '../components/AgentMeta'

const LANGS = ['C', 'Python', 'Java', 'C++']

export default function Debugging() {
  const [language, setLanguage] = useState('Python')
  const [code, setCode] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function analyze() {
    if (!code.trim()) return
    setLoading(true)
    setError('')
    setResult(null)
    try {
      // Runs the Bug Detection -> Fix Suggestion -> Explanation agent
      // pipeline, grounded against a retrieved knowledge base of known bug
      // patterns.
      const data = await api.debugAgenticAnalyze({ language, buggy_code: code })
      setResult(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Debugging</h1>
      <div className="card" style={{ marginBottom: 20 }}>
        <label className="label">Language</label>
        <select value={language} onChange={(e) => setLanguage(e.target.value)} style={{ maxWidth: 200, marginBottom: 14 }}>
          {LANGS.map((l) => <option key={l}>{l}</option>)}
        </select>
        <label className="label">Paste your buggy code</label>
        <textarea className="code" rows={10} value={code} onChange={(e) => setCode(e.target.value)} placeholder="Paste buggy code here..." />
        <button className="btn" style={{ marginTop: 14 }} onClick={analyze} disabled={loading}>
          {loading ? 'Analyzing...' : 'Find & Fix Bugs'}
        </button>
      </div>

      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}

      {result && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Errors Found</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}>
            {(result.errors_found || []).map((e, i) => (
              <div key={i} className="card" style={{ borderColor: 'var(--red)' }}>
                {e.line_number > 0 && <code style={{ color: 'var(--red)' }}>Line {e.line_number}</code>}
                {e.bug_type && <span className="pill" style={{ marginLeft: 8, background: 'var(--panel-raised)', fontSize: 11 }}>{e.bug_type}</span>}
                <p style={{ margin: '6px 0 0' }}>{e.issue}</p>
                <p style={{ color: 'var(--text-dim)', fontSize: 13, margin: 0 }}>{e.why}</p>
              </div>
            ))}
          </div>
          <h3>Fixed Code</h3>
          <pre
            className="code"
            style={{ background: 'var(--panel-raised)', padding: 14, borderRadius: 8, overflowX: 'auto', border: '1px solid var(--border)' }}
          >
            {result.fixed_code}
          </pre>
          {(result.changes_made || []).length > 0 && (
            <ul style={{ color: 'var(--text-dim)', fontSize: 13 }}>
              {result.changes_made.map((c, i) => <li key={i}>{c}</li>)}
            </ul>
          )}
          <h3>Explanation</h3>
          <p style={{ color: 'var(--text-dim)' }}>{result.explanation}</p>
          <AgentMeta meta={result._meta} />
        </div>
      )}
    </div>
  )
}
