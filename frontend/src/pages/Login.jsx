import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, saveSession } from '../api'

export default function Login({ onAuth }) {
  const [mode, setMode] = useState('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()

  async function submit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const fn = mode === 'login' ? api.login : api.register
      const data = await fn(username, password)
      saveSession(data.token, data.username)
      onAuth(data.username)
      navigate('/dashboard')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div className="card" style={{ width: 380 }}>
        <div style={{ marginBottom: 22 }}>
          <div style={{ color: 'var(--amber)', fontFamily: 'var(--font-mono)', fontSize: 13, marginBottom: 4 }}>
            &gt; offline_auto_tutor --init
          </div>
          <h1 style={{ margin: 0, fontSize: 24 }}>Auto-Tutor</h1>
          <p style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: 6 }}>
            Local agentic coding mentor. Runs fully offline.
          </p>
        </div>

        <div style={{ display: 'flex', gap: 8, marginBottom: 18 }}>
          <button
            className={mode === 'login' ? 'btn' : 'btn-ghost'}
            style={{ flex: 1 }}
            onClick={() => setMode('login')}
            type="button"
          >
            Log in
          </button>
          <button
            className={mode === 'register' ? 'btn' : 'btn-ghost'}
            style={{ flex: 1 }}
            onClick={() => setMode('register')}
            type="button"
          >
            Register
          </button>
        </div>

        <form onSubmit={submit}>
          <label className="label">Username</label>
          <input value={username} onChange={(e) => setUsername(e.target.value)} required style={{ marginBottom: 14 }} />
          <label className="label">Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            style={{ marginBottom: 14 }}
          />
          {error && <div style={{ color: 'var(--red)', fontSize: 13, marginBottom: 12 }}>{error}</div>}
          <button className="btn" type="submit" disabled={loading} style={{ width: '100%' }}>
            {loading ? 'Working...' : mode === 'login' ? 'Log in' : 'Create account'}
          </button>
        </form>
        <p style={{ color: 'var(--text-dim)', fontSize: 12, marginTop: 16 }}>
          All data (accounts, history, scores) is stored locally in SQLite. Nothing leaves your machine.
        </p>
      </div>
    </div>
  )
}
