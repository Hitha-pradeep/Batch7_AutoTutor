import { useState } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import DashboardHome from './pages/DashboardHome.jsx'
import Quiz from './pages/Quiz.jsx'
import CodeUnderstanding from './pages/CodeUnderstanding.jsx'
import Practice from './pages/Practice.jsx'
import Debugging from './pages/Debugging.jsx'
import Performance from './pages/Performance.jsx'
import CoreSubjects from './pages/CoreSubjects.jsx'
import History from './pages/History.jsx'
import { getSession } from './api'

function RequireAuth({ children }) {
  const { token } = getSession()
  if (!token) return <Navigate to="/" replace />
  return children
}

export default function App() {
  const [, forceRender] = useState(0)

  return (
    <Routes>
      <Route path="/" element={<Login onAuth={() => forceRender((n) => n + 1)} />} />
      <Route
        path="/dashboard"
        element={
          <RequireAuth>
            <Dashboard />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardHome />} />
        <Route path="quiz" element={<Quiz />} />
        <Route path="code" element={<CodeUnderstanding />} />
        <Route path="practice" element={<Practice />} />
        <Route path="debug" element={<Debugging />} />
        <Route path="performance" element={<Performance />} />
        <Route path="core" element={<CoreSubjects />} />
        <Route path="history" element={<History />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
