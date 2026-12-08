const BASE_URL = 'http://localhost:8000'

function getToken() {
  return localStorage.getItem('autotutor_token')
}

async function request(path, { method = 'GET', body, auth = true, keepalive = false } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (auth) {
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`
  }
  let res
  try {
    res = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      keepalive,
    })
  } catch (networkErr) {
    // fetch() itself throws (rather than resolving with a response) when the
    // connection is refused/reset/dropped entirely - e.g. the backend isn't
    // running, or Ollama crashed/reloaded mid-request and the backend
    // connection died with it. The browser's own message for this is just
    // "Failed to fetch", which isn't useful on its own.
    throw new Error(
      'Could not reach the backend. Make sure the FastAPI server and Ollama are both running - ' +
      'this can also happen if a previous request made Ollama run out of memory or restart.'
    )
  }
  if (!res.ok) {
    let detail = 'Request failed'
    try {
      const err = await res.json()
      detail = err.detail || detail
    } catch (_) {}
    throw new Error(detail)
  }
  return res.json()
}

export const api = {
  register: (username, password) =>
    request('/api/auth/register', { method: 'POST', body: { username, password }, auth: false }),
  login: (username, password) =>
    request('/api/auth/login', { method: 'POST', body: { username, password }, auth: false }),

  quizOptions: () => request('/api/quiz/options'),
  quizGenerate: (payload) => request('/api/quiz/generate', { method: 'POST', body: payload }),
  quizAnswer: (payload) => request('/api/quiz/answer', { method: 'POST', body: payload }),
  quizHistory: () => request('/api/quiz/history'),

  codeExplain: (payload) => request('/api/code/explain', { method: 'POST', body: payload }),
  codeQuestions: (payload) => request('/api/code/questions', { method: 'POST', body: payload }),
  codeHistory: () => request('/api/code/history'),

  practiceGenerate: (payload) => request('/api/practice/generate', { method: 'POST', body: payload }),
  practiceSubmit: (payload) => request('/api/practice/submit', { method: 'POST', body: payload }),
  practiceHistory: () => request('/api/practice/history'),
  practiceGetAttempt: (attemptId) => request(`/api/practice/attempt/${attemptId}`),
  practiceDraft: () => request('/api/practice/draft'),
  practiceSaveDraft: (payload, opts = {}) =>
    request('/api/practice/draft', { method: 'POST', body: payload, keepalive: !!opts.keepalive }),

  debugAnalyze: (payload) => request('/api/debug/analyze', { method: 'POST', body: payload }),
  debugAgenticAnalyze: (payload) => request('/api/debug/agentic-analyze', { method: 'POST', body: payload }),
  debugHistory: () => request('/api/debug/history'),

  myPerformance: () => request('/api/performance/me'),
  leaderboard: () => request('/api/performance/leaderboard'),

  coreOptions: () => request('/api/core/options'),
  coreGenerate: (payload) => request('/api/core/generate', { method: 'POST', body: payload }),
  coreAnswer: (payload) => request('/api/core/answer', { method: 'POST', body: payload }),
  coreHistory: () => request('/api/core/history'),
  coreAsk: (payload) => request('/api/core/ask', { method: 'POST', body: payload }),
  coreDoubts: () => request('/api/core/doubts'),

  // --- Multi-Agent + RAG additions ---
  practiceAgenticExplain: (payload) => request('/api/practice/agentic/explain', { method: 'POST', body: payload }),
  practiceAgenticHint: (payload) => request('/api/practice/agentic/hint', { method: 'POST', body: payload }),
  practiceAgenticSolution: (payload) => request('/api/practice/agentic/solution', { method: 'POST', body: payload }),
  codeAgenticExplain: (payload) => request('/api/code/agentic-explain', { method: 'POST', body: payload }),
  quizAgenticGenerate: (payload) => request('/api/quiz/agentic-generate', { method: 'POST', body: payload }),
  quizAgenticAnswer: (payload) => request('/api/quiz/agentic-answer', { method: 'POST', body: payload }),
}

export function saveSession(token, username) {
  localStorage.setItem('autotutor_token', token)
  localStorage.setItem('autotutor_username', username)
}

export function clearSession() {
  localStorage.removeItem('autotutor_token')
  localStorage.removeItem('autotutor_username')
}

export function getSession() {
  return {
    token: localStorage.getItem('autotutor_token'),
    username: localStorage.getItem('autotutor_username'),
  }
}
