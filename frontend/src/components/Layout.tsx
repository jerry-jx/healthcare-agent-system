import {
  Activity,
  BookOpen,
  Bot,
  ChevronRight,
  LayoutDashboard,
  LogOut,
  Menu,
  ShieldAlert,
  Users,
  UtensilsCrossed,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuthStore } from '../stores/auth'

const navItems = [
  { to: '/', label: '工作台', code: 'OVERVIEW', icon: LayoutDashboard },
  { to: '/elders', label: '老人档案', code: 'RESIDENTS', icon: Users },
  { to: '/assessments', label: '健康评估', code: 'ASSESSMENTS', icon: Activity },
  { to: '/diet-plans', label: '膳食建议', code: 'NUTRITION', icon: UtensilsCrossed },
  { to: '/alerts', label: '高风险事件', code: 'ALERTS', icon: ShieldAlert },
  { to: '/documents', label: '知识库', code: 'KNOWLEDGE', icon: BookOpen },
  { to: '/chat', label: '智能助手', code: 'AI COPILOT', icon: Bot },
]

const roleLabels: Record<string, string> = {
  ORG_ADMIN: '机构管理员',
  PLATFORM_ADMIN: '平台管理员',
  CAREGIVER: '护理人员',
  FAMILY: '家属用户',
  AUDITOR: '审计员',
  NURSE: '护理人员',
  DOCTOR: '医生',
}

export default function Layout() {
  const [open, setOpen] = useState(false)
  const [now, setNow] = useState(new Date())
  const { user, logout } = useAuthStore()
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    setOpen(false)
  }, [location.pathname])

  const current = useMemo(() => {
    const match = [...navItems]
      .sort((a, b) => b.to.length - a.to.length)
      .find((item) => (item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to)))
    return match ?? navItems[0]
  }, [location.pathname])

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const timeText = now.toLocaleTimeString('zh-CN', { hour12: false })
  const dateText = now.toLocaleDateString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    weekday: 'short',
  })

  return (
    <div className="min-h-screen">
      <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
        <div className="absolute -left-32 top-16 h-80 w-80 rounded-full bg-cyan-500/10 blur-[110px]" />
        <div className="absolute right-[-10%] top-[-10%] h-[26rem] w-[26rem] rounded-full bg-violet-500/10 blur-[130px]" />
        <div className="absolute bottom-[-20%] left-1/3 h-[22rem] w-[22rem] rounded-full bg-emerald-500/10 blur-[130px]" />
      </div>

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[264px] flex-col border-r border-cyan-400/10 bg-[#050b18]/90 backdrop-blur-2xl transition-transform duration-300 lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-[76px] items-center gap-3 border-b border-cyan-400/10 px-5">
          <div className="relative flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-400/30 bg-gradient-to-br from-cyan-400/25 via-blue-500/15 to-violet-500/25 shadow-[0_0_32px_-8px_rgba(34,211,238,0.9)]">
            <Activity size={22} className="text-cyan-200" />
            <span className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_10px_2px_rgba(52,211,153,0.9)]" />
          </div>
          <div>
            <div className="text-[15px] font-bold tracking-wide text-white">康养智能体</div>
            <div className="font-mono text-[9px] tracking-[0.22em] text-cyan-300/60">
              CARE AI OS
            </div>
          </div>
          <button
            className="ml-auto text-slate-400 hover:text-white lg:hidden"
            onClick={() => setOpen(false)}
            aria-label="关闭菜单"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
          <div className="mb-2 px-3 font-mono text-[9px] tracking-[0.24em] text-slate-600">
            CORE MODULES
          </div>
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `group relative flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm transition-all duration-200 ${
                  isActive
                    ? 'border-cyan-400/25 bg-gradient-to-r from-cyan-500/15 via-blue-500/10 to-transparent text-cyan-100 shadow-[0_0_30px_-12px_rgba(34,211,238,0.8)]'
                    : 'border-transparent text-slate-400 hover:border-cyan-400/15 hover:bg-white/[0.04] hover:text-slate-100'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute left-0 top-1/2 h-6 w-[3px] -translate-y-1/2 rounded-full bg-gradient-to-b from-cyan-300 to-violet-400 shadow-[0_0_12px_2px_rgba(34,211,238,0.7)]" />
                  )}
                  <item.icon size={17} className={isActive ? 'text-cyan-300' : ''} />
                  <span className="flex-1 font-medium">{item.label}</span>
                  <ChevronRight
                    size={14}
                    className={`opacity-0 transition-opacity group-hover:opacity-60 ${
                      isActive ? 'opacity-60' : ''
                    }`}
                  />
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-cyan-400/10 p-4">
          <div className="rounded-xl border border-white/5 bg-white/[0.03] p-3">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-full border border-cyan-400/25 bg-gradient-to-br from-cyan-500/25 to-violet-500/25 text-sm font-bold text-cyan-100">
                {(user?.display_name || user?.username || 'U').slice(0, 1)}
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium text-slate-100">
                  {user?.display_name || user?.username || '未登录'}
                </div>
                <div className="flex items-center gap-1.5 text-[10px] text-slate-500">
                  <span className="glow-dot" />
                  {roleLabels[user?.role ?? ''] ?? user?.role ?? '加载中'}
                </div>
              </div>
              <button
                onClick={handleLogout}
                className="rounded-lg p-1.5 text-slate-500 transition hover:bg-rose-500/10 hover:text-rose-300"
                title="退出登录"
              >
                <LogOut size={16} />
              </button>
            </div>
          </div>
        </div>
      </aside>

      {open && (
        <div
          className="fixed inset-0 z-40 bg-black/50 backdrop-blur-sm lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      <div className="flex min-h-screen flex-col lg:pl-[264px]">
        <header className="sticky top-0 z-30 border-b border-cyan-400/10 bg-[#040914]/70 backdrop-blur-xl">
          <div className="flex h-[68px] items-center gap-4 px-4 md:px-6 lg:px-8">
            <button
              onClick={() => setOpen(true)}
              className="rounded-lg border border-white/10 p-2 text-slate-300 lg:hidden"
              aria-label="打开菜单"
            >
              <Menu size={18} />
            </button>

            <div className="min-w-0">
              <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.2em] text-slate-500">
                <span className="text-cyan-400/70">CONSOLE</span>
                <span>/</span>
                <span className="truncate text-slate-400">{current.code}</span>
              </div>
              <div className="truncate text-sm font-semibold text-slate-100">{current.label}</div>
            </div>

            <div className="ml-auto flex items-center gap-3">
              <div className="hidden items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/5 px-3 py-1.5 sm:flex">
                <span className="glow-dot" />
                <span className="font-mono text-[10px] tracking-wider text-emerald-300/90">
                  SYSTEM ONLINE
                </span>
              </div>
              <div className="hidden flex-col items-end md:flex">
                <span className="font-mono text-sm tabular-nums text-cyan-200">{timeText}</span>
                <span className="text-[10px] text-slate-500">{dateText}</span>
              </div>
              <div className="flex h-9 w-9 items-center justify-center rounded-full border border-cyan-400/20 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 text-xs font-bold text-cyan-100 sm:hidden">
                {(user?.display_name || user?.username || 'U').slice(0, 1)}
              </div>
            </div>
          </div>
          <div className="glass-line" />
        </header>

        <main className="flex-1 p-4 md:p-6 lg:p-8">
          <div key={location.pathname} className="animate-rise mx-auto w-full max-w-[1500px]">
            <Outlet />
          </div>
        </main>

        <footer className="px-6 pb-5 pt-2 text-center font-mono text-[10px] tracking-[0.18em] text-slate-600">
          HEALTHCARE AGENT SYSTEM · 非诊断型辅助系统 · NOT FOR CLINICAL DIAGNOSIS
        </footer>
      </div>
    </div>
  )
}
