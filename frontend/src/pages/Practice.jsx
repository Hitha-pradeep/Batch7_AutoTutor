import { useState, useRef, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import CodeEditor from '../components/CodeEditor'
import { starterCodeFor } from '../utils/starterCode'
import AgentMeta from '../components/AgentMeta'

const LANGS = ['C', 'Python', 'Java', 'C++']
const DIFFS = ['Easy', 'Medium', 'Hard']
const DRAFT_DEBOUNCE_MS = 1000

const PILL_CLASS = { Easy: 'pill-easy', Medium: 'pill-medium', Hard: 'pill-hard' }

export default function Practice() {
  const [searchParams, setSearchParams] = useSearchParams()
  const viewAttemptId = searchParams.get('view')

  const [language, setLanguage] = useState('Python')
  const [difficulty, setDifficulty] = useState('Easy')
  const [problem, setProblem] = useState(null)
  const [code, setCode] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [activeCase, setActiveCase] = useState(0)
  const [pasteWarning, setPasteWarning] = useState('')
  const [restoredNotice, setRestoredNotice] = useState(false)
  const [viewingPast, setViewingPast] = useState(false)
  const warningTimer = useRef(null)
  const draftTimer = useRef(null)

  // Multi-Agent + RAG "AI Study Assistant" panel state (Problem Explainer /
  // Hint / Solution agents) - additive, independent of the core flow above.
  const [aiExplain, setAiExplain] = useState(null)
  const [aiHint, setAiHint] = useState(null)
  const [aiSolution, setAiSolution] = useState(null)
  const [hintLevel, setHintLevel] = useState(1)
  const [aiLoading, setAiLoading] = useState(null) // 'explain' | 'hint' | 'solution' | null
  const [aiError, setAiError] = useState('')

  // Kept in sync so the unmount/close handlers below always see the latest
  // values without needing to be re-registered on every keystroke.
  const attemptIdRef = useRef(null)
  const codeRef = useRef('')
  useEffect(() => { attemptIdRef.current = problem?.attempt_id || null }, [problem])
  useEffect(() => { codeRef.current = code }, [code])
  const viewingPastRef = useRef(false)
  useEffect(() => { viewingPastRef.current = viewingPast }, [viewingPast])

  const canCopyPaste = difficulty === 'Hard'

  function flushDraftSave(keepalive) {
    if (viewingPastRef.current) return
    const attemptId = attemptIdRef.current
    if (!attemptId) return
    api.practiceSaveDraft({ attempt_id: attemptId, code: codeRef.current }, { keepalive }).catch(() => {})
  }

  // Case 1: restore any half-typed, unsubmitted code from a previous session
  // (or an earlier tab) as soon as the page loads - but not if we're here to
  // view a specific past submission from History (that takes priority).
  useEffect(() => {
    if (viewAttemptId) return
    let cancelled = false
    async function restore() {
      try {
        const data = await api.practiceDraft()
        if (cancelled || !data.attempt) return
        const a = data.attempt
        setLanguage(a.language)
        setDifficulty(a.difficulty)
        setProblem(a)
        setCode(a.draft_code)
        setRestoredNotice(true)
      } catch (_) {
        // nothing to restore - ignore
      }
    }
    restore()
    return () => {
      cancelled = true
    }
  }, [viewAttemptId])

  // Loaded via a History row click (?view=<attempt_id>) - drops the learner
  // back into that exact past submission, read-only.
  useEffect(() => {
    if (!viewAttemptId) {
      setViewingPast(false)
      return
    }
    let cancelled = false
    async function load() {
      setLoading(true)
      setError('')
      try {
        const data = await api.practiceGetAttempt(viewAttemptId)
        if (cancelled) return
        setLanguage(data.problem.language)
        setDifficulty(data.problem.difficulty)
        setProblem(data.problem)
        setCode(data.code)
        setResult(data.result)
        setViewingPast(true)
        setActiveCase(0)
      } catch (e) {
        if (!cancelled) setError(e.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [viewAttemptId])

  // Debounced autosave while typing - covers leaving it half-typed and idle.
  useEffect(() => {
    if (!problem?.attempt_id || viewingPast) return
    if (draftTimer.current) clearTimeout(draftTimer.current)
    draftTimer.current = setTimeout(() => {
      api.practiceSaveDraft({ attempt_id: problem.attempt_id, code }).catch(() => {})
    }, DRAFT_DEBOUNCE_MS)
    return () => {
      if (draftTimer.current) clearTimeout(draftTimer.current)
    }
  }, [code, problem?.attempt_id, viewingPast])

  // Case 2 (navigating to another page in the app) and Case 3 (closing the
  // tab/whole app): beforeunload covers the tab/app close, and the cleanup
  // function below covers navigating away within the app (component
  // unmounts on route change). keepalive:true lets the request complete
  // even as the page is unloading.
  useEffect(() => {
    function handleBeforeUnload() {
      flushDraftSave(true)
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload)
      flushDraftSave(true)
    }
  }, [])

  async function generate() {
    if (viewAttemptId) setSearchParams({}, { replace: true })
    setViewingPast(false)
    setLoading(true)
    setError('')
    setProblem(null)
    setResult(null)
    setCode('')
    setActiveCase(0)
    setPasteWarning('')
    setRestoredNotice(false)
    setAiExplain(null)
    setAiHint(null)
    setAiSolution(null)
    setAiError('')
    try {
      const data = await api.practiceGenerate({ language, difficulty })
      setProblem(data)
      setCode(starterCodeFor(language, data.starter_code))
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function submit() {
    if (!code.trim()) return
    setLoading(true)
    setError('')
    try {
      const data = await api.practiceSubmit({ attempt_id: problem.attempt_id, submitted_code: code })
      setResult(data)
      setActiveCase(0)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function aiExplainProblem() {
    if (!problem?.attempt_id) return
    setAiLoading('explain')
    setAiError('')
    try {
      const data = await api.practiceAgenticExplain({ attempt_id: problem.attempt_id })
      setAiExplain(data)
    } catch (e) {
      setAiError(e.message)
    } finally {
      setAiLoading(null)
    }
  }

  async function aiGetHint() {
    if (!problem?.attempt_id) return
    setAiLoading('hint')
    setAiError('')
    try {
      const data = await api.practiceAgenticHint({ attempt_id: problem.attempt_id, current_code: code, level: hintLevel })
      setAiHint(data)
    } catch (e) {
      setAiError(e.message)
    } finally {
      setAiLoading(null)
    }
  }

  async function aiShowSolution() {
    if (!problem?.attempt_id) return
    if (!result) {
      setAiError("You haven't submitted your answer yet. Submit your solution for evaluation first, then you can view the optimized solution.")
      return
    }
    setAiLoading('solution')
    setAiError('')
    try {
      const data = await api.practiceAgenticSolution({ attempt_id: problem.attempt_id })
      setAiSolution(data)
    } catch (e) {
      setAiError(e.message)
    } finally {
      setAiLoading(null)
    }
  }

  function blockClipboard() {
    if (canCopyPaste) return
    setPasteWarning(
      `You can't copy-paste at ${difficulty} difficulty. That unlocks once you're working at Hard - it keeps practice honest while you're still building the fundamentals.`
    )
    if (warningTimer.current) clearTimeout(warningTimer.current)
    warningTimer.current = setTimeout(() => setPasteWarning(''), 4000)
  }

  const testCases = problem?.test_cases || []
  const examples = testCases.slice(0, 2)
  const activeTC = testCases[activeCase]
  const activeResult = result?.test_results?.[activeCase]

  return (
    <div>
      <h1 style={{ marginTop: 0 }}>Practice & Evaluation</h1>

      {viewingPast && (
        <div className="card" style={{ borderColor: 'var(--teal)', marginBottom: 20, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 14 }}>
            📄 Viewing a past submission from History{result ? ' (read-only)' : ' (not yet submitted)'}.
          </span>
          <button className="btn-ghost" onClick={generate} disabled={loading}>
            Practice a new problem instead
          </button>
        </div>
      )}

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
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
        </div>
        <button className="btn" style={{ marginTop: 16 }} onClick={generate} disabled={loading}>
          {loading ? 'Generating...' : 'Generate Problem'}
        </button>
      </div>

      {error && <div className="card" style={{ borderColor: 'var(--red)', color: 'var(--red)', marginBottom: 16 }}>{error}</div>}

      {problem && (
        <div className="card" style={{ marginBottom: 20 }}>
          {restoredNotice && (
            <div
              className="card"
              style={{ borderColor: 'var(--amber)', color: 'var(--amber)', marginBottom: 14, fontSize: 13, padding: 10 }}
            >
              Restored your unfinished code from last time.
              <button
                className="btn-ghost"
                style={{ marginLeft: 10, padding: '2px 10px', fontSize: 12 }}
                onClick={() => setRestoredNotice(false)}
              >
                Dismiss
              </button>
            </div>
          )}

          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
            <h3 style={{ margin: 0 }}>{problem.title}</h3>
            <span className={`pill ${PILL_CLASS[difficulty] || ''}`}>{difficulty}</span>
          </div>

          <p style={{ whiteSpace: 'pre-wrap', color: 'var(--text-dim)' }}>{problem.description}</p>

          {problem.constraints && (
            <>
              <div className="label" style={{ marginTop: 10 }}>Constraints</div>
              <pre style={{ whiteSpace: 'pre-wrap', color: 'var(--text-dim)', margin: 0, fontFamily: 'var(--font-ui)', fontSize: 14 }}>
                {problem.constraints}
              </pre>
            </>
          )}

          {examples.map((ex, i) => (
            <div key={i} style={{ marginTop: 16 }}>
              <div style={{ fontWeight: 700, marginBottom: 6 }}>Example {i + 1}:</div>
              <div className="code" style={{ background: 'var(--panel-raised)', borderRadius: 6, padding: 12, fontSize: 13, lineHeight: 1.7 }}>
                <div><strong>Input:</strong> {ex.input || '(none)'}</div>
                <div><strong>Output:</strong> {ex.output || '(none)'}</div>
                {ex.explanation && (
                  <div style={{ marginTop: 4, color: 'var(--text-dim)', fontFamily: 'var(--font-ui)' }}>
                    <strong>Explanation:</strong> {ex.explanation}
                  </div>
                )}
              </div>
            </div>
          ))}

          <label className="label" style={{ marginTop: 20 }}>Your solution ({language})</label>
          {!canCopyPaste && (
            <div style={{ fontSize: 13, color: 'var(--text-dim)', marginBottom: 6 }}>
              🔒 Copy-paste is locked at {difficulty}. Switch to Hard difficulty to unlock it.
            </div>
          )}
          <CodeEditor
            language={language}
            value={code}
            onChange={setCode}
            locked={!canCopyPaste}
            onBlockedAction={blockClipboard}
          />
          {pasteWarning && (
            <div style={{ marginTop: 8, fontSize: 13, color: 'var(--red)' }}>{pasteWarning}</div>
          )}

          {testCases.length > 0 && (
            <div style={{ marginTop: 20 }}>
              <label className="label">Test Cases</label>
              <div style={{ display: 'flex', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
                {testCases.map((tc, i) => {
                  const tr = result?.test_results?.[i]
                  const bg = tr ? (tr.passed ? '#1c3a24' : '#3a1c1e') : 'var(--panel-raised)'
                  const fg = tr ? (tr.passed ? 'var(--green)' : 'var(--red)') : 'var(--text)'
                  return (
                    <button
                      key={i}
                      onClick={() => setActiveCase(i)}
                      className="btn-ghost"
                      style={{
                        padding: '6px 14px',
                        fontSize: 13,
                        background: bg,
                        color: fg,
                        borderColor: activeCase === i ? fg : 'var(--border)',
                      }}
                    >
                      {tr ? (tr.passed ? '✓ ' : '✗ ') : ''}Case {i + 1}
                    </button>
                  )
                })}
              </div>

              {activeTC && (
                <div style={{ background: 'var(--panel-raised)', border: '1px solid var(--border)', borderRadius: 8, padding: 14 }}>
                  <div className="label" style={{ fontSize: 12, marginBottom: 4 }}>Input</div>
                  <pre className="code" style={{ margin: '0 0 12px', whiteSpace: 'pre-wrap' }}>{activeTC.input || '(none)'}</pre>

                  <div className="label" style={{ fontSize: 12, marginBottom: 4 }}>Expected Output</div>
                  <pre className="code" style={{ margin: activeResult ? '0 0 12px' : 0, whiteSpace: 'pre-wrap' }}>{activeTC.output || '(none)'}</pre>

                  {activeResult && (
                    <>
                      <div className="label" style={{ fontSize: 12, marginBottom: 4 }}>Your Output</div>
                      <pre
                        className="code"
                        style={{ margin: 0, whiteSpace: 'pre-wrap', color: activeResult.passed ? 'var(--green)' : 'var(--red)' }}
                      >
                        {activeResult.actual || activeResult.error || '(no output)'}
                      </pre>
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          <button className="btn" style={{ marginTop: 16 }} onClick={submit} disabled={loading}>
            {loading ? 'Evaluating...' : 'Submit for Evaluation'}
          </button>

          <div className="card" style={{ marginTop: 20, borderColor: 'var(--teal)' }}>
            <h3 style={{ marginTop: 0 }}>🤖 AI Study Assistant <span style={{ fontSize: 12, color: 'var(--text-dim)', fontWeight: 400 }}>(Multi-Agent + RAG)</span></h3>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
              <button className="btn-ghost" onClick={aiExplainProblem} disabled={aiLoading !== null}>
                {aiLoading === 'explain' ? 'Explaining...' : 'Explain Problem'}
              </button>

              <select
                value={hintLevel}
                onChange={(e) => setHintLevel(Number(e.target.value))}
                style={{ width: 'auto' }}
              >
                <option value={1}>Hint level 1 - nudge</option>
                <option value={2}>Hint level 2 - approach</option>
                <option value={3}>Hint level 3 - near-solution</option>
              </select>
              <button className="btn-ghost" onClick={aiGetHint} disabled={aiLoading !== null}>
                {aiLoading === 'hint' ? 'Thinking...' : 'Get Hint'}
              </button>

              <button className="btn-ghost" onClick={aiShowSolution} disabled={aiLoading !== null} title={!result ? 'Submit your solution for evaluation first to unlock this' : undefined}>
                {aiLoading === 'solution' ? 'Generating solution code...' : `Show Optimized Solution${!result ? ' 🔒' : ''}`}
              </button>
            </div>

            {aiError && <div style={{ color: 'var(--red)', fontSize: 13, marginTop: 10 }}>{aiError}</div>}

            {aiExplain && (
              <div style={{ marginTop: 16, borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <div className="label">Plain Explanation <span style={{ fontWeight: 400 }}>(Problem Explainer Agent)</span></div>
                <p style={{ color: 'var(--text-dim)' }}>{aiExplain.plain_explanation}</p>
                {aiExplain.likely_pattern && (
                  <p><span className="pill" style={{ background: 'var(--panel-raised)' }}>Likely pattern: {aiExplain.likely_pattern}</span></p>
                )}
                {aiExplain.key_insight && (
                  <p style={{ color: 'var(--text-dim)' }}><strong>Key insight:</strong> {aiExplain.key_insight}</p>
                )}
                {(aiExplain.edge_cases_to_consider || []).length > 0 && (
                  <ul style={{ color: 'var(--text-dim)', fontSize: 13 }}>
                    {aiExplain.edge_cases_to_consider.map((c, i) => <li key={i}>{c}</li>)}
                  </ul>
                )}
                <AgentMeta meta={aiExplain._meta} />
              </div>
            )}

            {aiHint && (
              <div style={{ marginTop: 16, borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <div className="label">Hint (level {aiHint.level}/3) <span style={{ fontWeight: 400 }}>(Hint Agent)</span></div>
                <p style={{ color: 'var(--text-dim)' }}>{aiHint.hint}</p>
                {aiHint.next_step_question && (
                  <p style={{ fontStyle: 'italic', color: 'var(--amber)' }}>{aiHint.next_step_question}</p>
                )}
                <AgentMeta meta={aiHint._meta} />
              </div>
            )}

            {aiSolution && (
              <div style={{ marginTop: 16, borderTop: '1px solid var(--border)', paddingTop: 12 }}>
                <div className="label">Optimized Solution <span style={{ fontWeight: 400 }}>(Solution Agent)</span></div>
                <p style={{ color: 'var(--text-dim)' }}>{aiSolution.approach_summary}</p>
                <pre
                  className="code"
                  style={{ background: 'var(--panel-raised)', padding: 14, borderRadius: 8, overflowX: 'auto', border: '1px solid var(--border)', marginTop: 8 }}
                >
                  {aiSolution.solution_code}
                </pre>
                <div style={{ display: 'flex', gap: 14, marginTop: 8 }}>
                  <span className="pill" style={{ background: 'var(--panel-raised)' }}>Time: {aiSolution.time_complexity}</span>
                  <span className="pill" style={{ background: 'var(--panel-raised)' }}>Space: {aiSolution.space_complexity}</span>
                </div>
                <AgentMeta meta={aiSolution._meta} />
              </div>
            )}
          </div>
        </div>
      )}

      {result && (
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginBottom: 12, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 28, fontWeight: 800, color: 'var(--amber)' }}>{result.score}/5</span>
            <span style={{ color: 'var(--text-dim)' }}>Score</span>
            <span
              className="pill"
              style={{
                background: result.all_passed ? '#1c3a24' : '#3a1c1e',
                color: result.all_passed ? 'var(--green)' : 'var(--red)',
              }}
            >
              {result.passed_count}/{result.total_count} test cases passed
            </span>
          </div>
          <h4 style={{ marginBottom: 4 }}>Correctness</h4>
          <p style={{ whiteSpace: 'pre-wrap', color: 'var(--text-dim)' }}>{result.correctness}</p>
          <h4 style={{ marginBottom: 4 }}>Errors</h4>
          <p style={{ whiteSpace: 'pre-wrap', color: 'var(--text-dim)' }}>{result.errors}</p>
          <h4 style={{ marginBottom: 4 }}>Improvements</h4>
          <p style={{ whiteSpace: 'pre-wrap', color: 'var(--text-dim)' }}>{result.improvements}</p>
        </div>
      )}
    </div>
  )
}
