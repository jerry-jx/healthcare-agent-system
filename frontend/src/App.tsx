import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { useAuth } from './hooks/useAuth'
import Alerts from './pages/Alerts'
import Assessments from './pages/Assessments'
import Chat from './pages/Chat'
import Dashboard from './pages/Dashboard'
import DietPlans from './pages/DietPlans'
import Documents from './pages/Documents'
import ElderDetail from './pages/ElderDetail'
import Elders from './pages/Elders'
import Login from './pages/Login'
import Vitals from './pages/Vitals'

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, loading } = useAuth()
  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4">
        <div className="relative flex h-16 w-16 items-center justify-center">
          <div className="absolute inset-0 animate-spin rounded-full border border-cyan-400/20 border-t-cyan-300" />
          <span className="glow-dot" />
        </div>
        <div className="font-mono text-[10px] tracking-[0.24em] text-cyan-300/60">
          INITIALIZING CONSOLE…
        </div>
      </div>
    )
  }
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/*"
        element={
          <PrivateRoute>
            <Layout />
          </PrivateRoute>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="elders" element={<Elders />} />
        <Route path="elders/:id" element={<ElderDetail />} />
        <Route path="elders/:id/vitals" element={<Vitals />} />
        <Route path="assessments" element={<Assessments />} />
        <Route path="diet-plans" element={<DietPlans />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="documents" element={<Documents />} />
        <Route path="chat" element={<Chat />} />
      </Route>
    </Routes>
  )
}

export default App
