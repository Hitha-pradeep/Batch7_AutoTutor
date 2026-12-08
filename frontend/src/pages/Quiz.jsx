import { useState } from 'react'
import { api } from '../api'
import AgentMeta from '../components/AgentMeta'

const LANGS = ['C', 'Python', 'Java', 'C++']
const DIFFS = ['Easy', 'Medium', 'Hard']
const TYPES = ['MCQ', 'Fill in the Blanks', 'Code Completion', 'True/False', 'Short Answer']

export default function Quiz() {
  const [language, setLanguage] = useState('Python')
  const [difficulty, setDifficulty] = useState('Easy')
  const [qtype, setQtype] = useState('MCQ')
  const [question, setQuestion] = useState(null)
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function generate() {
    setLoading(true)
    setError('')
    setResult(null)
    setAnswer('')
    try {
      // Difficulty Adapter -> Question Generator agent pipeline, grounded
      // against retrieved concept notes.
      const data = await api.quizAgenticGenerate({ language, difficulty, question_type: qtype })
      setQuestion(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function submitAnswer() {
    if (!answer.trim()) return
    setLoading(true)
    setError('')
    try {
      const data = await api.quizAgenticAnswer({ attempt_id: question.attempt_id, user_answer: answer })
      setResult(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const diffPill = { Easy: 'pill-easy', Medium: 'pill-medium', Hard: 'pill-hard' }[difficulty]

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Quiz</h1>
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 14 }}>
          <div>
            <label className="label">Language</label>
            <select value={language} onChange={(e) => setLanguage(e.target.value)}>
              {LANGS.map((l) => <option key={l}>{l}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Difficulty</label>
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              {DIFFS.map((d) => <option key={d}>{d}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Question Type</label>
            <select value={qtype} onChange={(e) => setQtype(e.target.value)}>
              {TYPES.map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
        </div>
        <button className="btn" style={{ marginTop: 16 }} onClick={generate} disabled={loading}>
          {loading ? 'Generating...' : 'Generate Question'}
        </button>
      </div>

      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}

      {question && (
        <div className="card">
          <span className={`pill ${diffPill}`}>{difficulty}</span>
          <p style={{ whiteSpace: 'pre-wrap', fontSize: 15, marginTop: 12 }}>{question.question}</p>

          {question.options && question.options.length > 0 ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 12 }}>
              {question.options.map((opt) => (
                <label
                  key={opt}
                  className="card"
                  style={{
                    padding: 12,
                    cursor: 'pointer',
                    borderColor: answer === opt ? 'var(--amber)' : 'var(--border)',
                  }}
                >
                  <input
                    type="radio"
                    name="opt"
                    value={opt}
                    checked={answer === opt}
                    onChange={(e) => setAnswer(e.target.value)}
                    style={{ width: 'auto', marginRight: 10 }}
                  />
                  {opt}
                </label>
              ))}
            </div>
          ) : qtype === 'True/False' ? (
            <div style={{ display: 'flex', gap: 10, marginTop: 12 }}>
              {['True', 'False'].map((opt) => (
                <button
                  key={opt}
                  type="button"
                  className={answer === opt ? 'btn' : 'btn-ghost'}
                  style={{ flex: 1 }}
                  onClick={() => setAnswer(opt)}
                >
                  {opt}
                </button>
              ))}
            </div>
          ) : (
            <textarea
              className="code"
              rows={4}
              placeholder="Type your answer..."
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              style={{ marginTop: 12 }}
            />
          )}

          <button className="btn" style={{ marginTop: 16 }} onClick={submitAnswer} disabled={loading || result}>
            Submit Answer
          </button>

          {result && (
            <div
              className="card"
              style={{
                marginTop: 18,
                borderColor: result.is_correct ? 'var(--green)' : 'var(--red)',
              }}
            >
              <div style={{ fontWeight: 700, color: result.is_correct ? 'var(--green)' : 'var(--red)' }}>
                {result.is_correct ? '✓ Correct' : '✗ Incorrect'}
              </div>
              <p style={{ marginBottom: 6 }}>{result.feedback}</p>
              <p style={{ color: 'var(--text-dim)', fontSize: 13 }}>
                Correct answer: <strong>{result.correct_answer}</strong>
              </p>
              <p style={{ color: 'var(--text-dim)', fontSize: 13 }}>{result.explanation}</p>
              <AgentMeta meta={result._meta} />
            </div>
          )}

          <AgentMeta meta={question._meta} />
        </div>
      )}
    </div>
  )
}
