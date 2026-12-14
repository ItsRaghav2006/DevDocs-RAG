
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { lazy, Suspense } from 'react'

import AppLayout from './components/layout/AppLayout'

import Dashboard from './pages/Dashboard'
import KnowledgeBases from './pages/KnowledgeBases'
import Documents from './pages/Documents'
const Chat = lazy(() => import('./pages/Chat'))
import Search from './pages/Search'
import Settings from './pages/Settings'
const EvaluationLab = lazy(() => import('./pages/EvaluationLab'))

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/knowledge-bases" element={<KnowledgeBases />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/chat" element={<Suspense fallback={<p role="status">Loading Chat…</p>}>
            <Chat />
          </Suspense>} />
          <Route path="/search" element={<Search />} />
          <Route path="/evaluation" element={<Suspense fallback={<p role="status">Loading Evaluation Lab…</p>}>
            <EvaluationLab />
          </Suspense>} />
          <Route path="/settings" element={<Settings />} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
