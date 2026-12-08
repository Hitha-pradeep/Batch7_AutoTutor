import { useState } from 'react'
import { api } from '../api'

const SUBJECTS = ['DBMS', 'OS', 'CN']
const DIFFS = ['Easy', 'Medium', 'Hard']
const TYPES = ['MCQ', 'Fill in the Blanks', 'True/False', 'Short Answer']

export default function CoreSubjects() {
  const [subject, setSubject] = useState('DBMS')
  const [difficulty, setDifficulty] = useState('Easy')
  const [qtype, setQtype] = useState('MCQ')
  const [question, setQuestion] = useState(null)
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [doubtSubject, setDoubtSubject] = useState('DBMS')
  const [doubtText, setDoubtText] = useState('')
  const [doubtAnswer, setDoubtAnswer] = useState(null)
  const [doubtLoading, setDoubtLoading] = useState(false)
  const [doubtError, setDoubtError] = useState('')

  const diffPill = { Easy: 'pill-easy', Medium: 'pill-medium', Hard: 'pill-hard' }[difficulty]

  async function generate() {
    setLoading(true)
    setError('')
    setResult(null)
    setAnswer('')
    try {
      const data = await api.coreGenerate({ subject, difficulty, question_type: qtype })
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
      const data = await api.coreAnswer({ attempt_id: question.attempt_id, user_answer: answer })
      setResult(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function askDoubt() {
    if (!doubtText.trim()) return
    setDoubtLoading(true)
    setDoubtError('')
    setDoubtAnswer(null)
    try {
      const data = await api.coreAsk({ subject: doubtSubject, question: doubtText })
      setDoubtAnswer(data)
    } catch (e) {
      setDoubtError(e.message)
    } finally {
      setDoubtLoading(false)
    }
  }

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Core Subjects</h1>

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 14 }}>
          <div>
            <label className="label">Subject</label>
            <select value={subject} onChange={(e) => setSubject(e.target.value)}>
              {SUBJECTS.map((s) => <option key={s}>{s}</option>)}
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
        <div className="card" style={{ marginBottom: 20 }}>
          <span className={`pill ${diffPill}`}>{difficulty}</span>{' '}
          <span className="pill">{subject}</span>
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
                    name="core-opt"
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
            </div>
          )}
        </div>
      )}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Ask a Doubt</h3>
        <p style={{ color: 'var(--text-dim)', fontSize: 13, marginTop: -8 }}>
          Type any DBMS, OS, or CN question — answered directly, separate from the quiz.
        </p>
        <div style={{ display: 'grid', gridTemplateColumns: '160px 1fr', gap: 10, marginTop: 10 }}>
          <select value={doubtSubject} onChange={(e) => setDoubtSubject(e.target.value)}>
            {SUBJECTS.map((s) => <option key={s}>{s}</option>)}
          </select>
          <input
            type="text"
            placeholder="e.g. What is the difference between paging and segmentation?"
            value={doubtText}
            onChange={(e) => setDoubtText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && askDoubt()}
          />
        </div>
        <button className="btn" style={{ marginTop: 14 }} onClick={askDoubt} disabled={doubtLoading}>
          {doubtLoading ? 'Thinking...' : 'Ask'}
        </button>

        {doubtError && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginTop: 14 }}>{doubtError}</div>}

        {doubtAnswer && (
          <div className="card" style={{ marginTop: 14, background: 'var(--panel-raised)' }}>
            <div style={{ color: 'var(--text-dim)', fontSize: 13, marginBottom: 6 }}>
              [{doubtAnswer.subject}] {doubtAnswer.question}
            </div>
            <p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{doubtAnswer.answer}</p>
          </div>
        )}
      </div>
    </div>
  )
}
