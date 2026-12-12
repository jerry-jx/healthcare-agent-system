import { Activity, AlertCircle, ArrowRight, BrainCircuit, Lock, ShieldCheck, Sparkles, User } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuthStore } from '../stores/auth'
import type { TokenResponse } from '../types'

export default function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { setTokens } = useAuthStore()
  const navigate = useNavigate()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const { data } = await api.post<TokenResponse>('/auth/login', { username, password })
      setTokens(data.access_token, data.refresh_token)
      navigate('/')
    } catch {
      setError('用户名或密码错误，请重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      <div className="pointer-events-none absolute inset-0">
        <div className="absolute left-[-10%] top-[-15%] h-[30rem] w-[30rem] rounded-full bg-cyan-500/15 blur-[130px]" />
        <div className="absolute bottom-[-20%] right-[-10%] h-[32rem] w-[32rem] rounded-full bg-violet-500/15 blur-[140px]" />
        <div className="absolute left-1/2 top-1/2 h-[36rem] w-[36rem] -translate-x-1/2 -translate-y-1/2 rounded-full border border-cyan-400/5" />
        <div className="bg-grid mask-fade-b absolute inset-0 opacity-40" />
      </div>

      <div className="relative z-10 grid w-full max-w-6xl items-center gap-10 lg:grid-cols-[1.1fr_0.9fr] lg:gap-20">
        <div className="hidden lg:block">
          <div className="mb-8 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-cyan-400/30 bg-gradient-to-br from-cyan-400/25 to-violet-500/25 shadow-[0_0_40px_-8px_rgba(34,211,238,0.9)]">
              <Activity size={24} className="text-cyan-200" />
            </div>
            <div>
              <div className="text-lg font-bold tracking-wide text-white">康养智能体</div>
              <div className="font-mono text-[10px] tracking-[0.24em] text-cyan-300/60">
                CARE AI OPERATING SYSTEM
              </div>
            </div>
          </div>

          <div className="eyebrow flex items-center gap-2">
            <Sparkles size={12} /> NEXT-GEN ELDERCARE INTELLIGENCE
          </div>
          <h1 className="mt-4 text-[42px] font-bold leading-[1.15] tracking-tight text-white">
            智慧康养
            <br />
            <span className="bg-gradient-to-r from-cyan-300 via-blue-300 to-violet-300 bg-clip-text text-transparent">
              指挥中心
            </span>
          </h1>
          <p className="mt-5 max-w-md text-sm leading-7 text-slate-400">
            基于 LangGraph 编排的康养服务工作辅助系统。规则引擎主导风险评估，RAG
            知识增强问答，高风险事件人工复核闭环，所有 AI 能力在线调用。
          </p>

          <div className="mt-9 grid max-w-md grid-cols-3 gap-3">
            {[
              { icon: ShieldCheck, label: '人工复核闭环', hint: 'HUMAN-IN-THE-LOOP' },
              { icon: BrainCircuit, label: '规则引擎主导', hint: 'RULE ENGINE' },
              { icon: Lock, label: '机构数据隔离', hint: 'TENANT ISOLATED' },
            ].map((item) => (
              <div
                key={item.label}
                className="rounded-xl border border-white/5 bg-white/[0.03] p-3 backdrop-blur"
              >
                <item.icon size={16} className="text-cyan-300/80" />
                <div className="mt-2 text-xs font-medium text-slate-200">{item.label}</div>
                <div className="mt-0.5 font-mono text-[8px] tracking-[0.14em] text-slate-600">
                  {item.hint}
                </div>
              </div>
            ))}
          </div>
        </div>

        <form
          onSubmit={submit}
          className="panel relative w-full max-w-md justify-self-center overflow-hidden p-7 md:p-9"
        >
          <div className="pointer-events-none absolute left-1/2 top-0 h-24 w-2/3 -translate-x-1/2 bg-cyan-400/10 blur-3xl" />
          <div className="relative">
            <div className="mb-1 font-mono text-[10px] tracking-[0.24em] text-cyan-300/60">
              SECURE ACCESS
            </div>
            <h2 className="text-2xl font-bold text-white">登录控制台</h2>
            <p className="mt-1.5 text-sm text-slate-500">使用机构账号进入智慧康养工作台</p>

            {error && (
              <div className="mt-5 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-300">
                <AlertCircle size={15} />
                {error}
              </div>
            )}

            <div className="mt-6 space-y-4">
              <div>
                <label className="label">用户名</label>
                <div className="relative">
                  <User
                    size={15}
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                  />
                  <input
                    className="input pl-10"
                    placeholder="请输入用户名"
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div>
                <label className="label">密码</label>
                <div className="relative">
                  <Lock
                    size={15}
                    className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                  />
                  <input
                    type="password"
                    className="input pl-10"
                    placeholder="请输入密码"
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </div>
              </div>
            </div>

            <button type="submit" disabled={loading} className="btn btn-primary mt-7 w-full py-3">
              {loading ? (
                <>
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                  正在验证身份…
                </>
              ) : (
                <>
                  进入指挥中心
                  <ArrowRight size={16} />
                </>
              )}
            </button>

            <div className="mt-6 flex items-center justify-center gap-2 text-[10px] text-slate-600">
              <ShieldCheck size={12} />
              非诊断型辅助系统 · 数据仅用于机构内部康养服务
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
