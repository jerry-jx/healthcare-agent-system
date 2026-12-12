import {
  Activity,
  ArrowUpRight,
  Bot,
  BrainCircuit,
  FileText,
  HeartPulse,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Users,
  UtensilsCrossed,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { AlertEvent, DocumentItem, Elder, HealthAssessment, PageData, ReadyChecks } from '../types'

const LEVEL_COLORS = {
  LOW: '#34d399',
  MEDIUM: '#fbbf24',
  HIGH: '#fb7185',
}

const dateKey = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(
    date.getDate()
  ).padStart(2, '0')}`

function AnimatedNumber({ value }: { value: number }) {
  const [display, setDisplay] = useState(0)
  useEffect(() => {
    let frame = 0
    const start = performance.now()
    const duration = 850
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - progress, 3)
      setDisplay(Math.round(value * eased))
      if (progress < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [value])
  return <>{display.toLocaleString()}</>
}

export default function Dashboard() {
  const [elders, setElders] = useState<Elder[]>([])
  const [assessments, setAssessments] = useState<HealthAssessment[]>([])
  const [alerts, setAlerts] = useState<AlertEvent[]>([])
  const [counts, setCounts] = useState({ elders: 0, assessments: 0, alerts: 0, diets: 0, docs: 0 })
  const [checks, setChecks] = useState<Record<string, string> | null>(null)
  const [updatedAt, setUpdatedAt] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [loading, setLoading] = useState(true)

  const load = async (initial = false) => {
    if (!initial) setRefreshing(true)
    const [eldersRes, assessRes, alertRes, dietRes, docRes, readyRes] = await Promise.all([
      api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } }).catch(() => null),
      api
        .get<PageData<HealthAssessment>>('/assessments', { params: { page_size: 100 } })
        .catch(() => null),
      api
        .get<PageData<AlertEvent>>('/alerts', { params: { page_size: 6, status: 'PENDING_REVIEW' } })
        .catch(() => null),
      api.get<PageData<unknown>>('/diet-plans', { params: { page_size: 1 } }).catch(() => null),
      api.get<PageData<DocumentItem>>('/documents', { params: { page_size: 1 } }).catch(() => null),
      api.get<ReadyChecks>('/health/ready').catch(() => null),
    ])

    setElders(eldersRes?.data.items ?? [])
    setAssessments(assessRes?.data.items ?? [])
    setAlerts(alertRes?.data.items ?? [])
    setCounts({
      elders: eldersRes?.data.meta.total ?? 0,
      assessments: assessRes?.data.meta.total ?? 0,
      alerts: alertRes?.data.meta.total ?? 0,
      diets: dietRes?.data.meta.total ?? 0,
      docs: docRes?.data.meta.total ?? 0,
    })
    setChecks(readyRes?.data.checks ?? null)
    setUpdatedAt(new Date().toLocaleTimeString('zh-CN', { hour12: false }))
    setLoading(false)
    setRefreshing(false)
  }

  useEffect(() => {
    load(true)
    const timer = window.setInterval(() => load(), 30000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const risk = useMemo(() => {
    const result = { LOW: 0, MEDIUM: 0, HIGH: 0, UNKNOWN: 0 }
    elders.forEach((elder) => {
      const level = (elder.latest_risk_level || '').toUpperCase()
      if (level === 'HIGH') result.HIGH += 1
      else if (level === 'MEDIUM') result.MEDIUM += 1
      else if (level === 'LOW') result.LOW += 1
      else result.UNKNOWN += 1
    })
    return result
  }, [elders])

  const riskTotal = Math.max(1, elders.length)
  const riskSegments = [
    { key: 'LOW', label: '低风险', value: risk.LOW, color: LEVEL_COLORS.LOW },
    { key: 'MEDIUM', label: '中风险', value: risk.MEDIUM, color: LEVEL_COLORS.MEDIUM },
    { key: 'HIGH', label: '高风险', value: risk.HIGH, color: LEVEL_COLORS.HIGH },
    { key: 'UNKNOWN', label: '未评估', value: risk.UNKNOWN, color: '#64748b' },
  ].filter((item) => item.value > 0)

  const trend = useMemo(() => {
    const days = Array.from({ length: 7 }, (_, index) => {
      const date = new Date()
      date.setHours(0, 0, 0, 0)
      date.setDate(date.getDate() - (6 - index))
      return {
        key: dateKey(date),
        label: `${date.getMonth() + 1}/${date.getDate()}`,
        count: 0,
      }
    })
    const map = new Map(days.map((day) => [day.key, day]))
    assessments.forEach((item) => {
      const day = map.get(dateKey(new Date(item.created_at)))
      if (day) day.count += 1
    })
    return days
  }, [assessments])

  const trendMax = Math.max(1, ...trend.map((item) => item.count))

  const radial = 52
  const circumference = 2 * Math.PI * radial
  let segmentOffset = 0

  const statCards = [
    {
      to: '/elders',
      label: '在院老人',
      hint: 'RESIDENTS',
      value: counts.elders,
      icon: Users,
      iconClass: 'text-cyan-300 bg-cyan-400/10 border-cyan-400/20',
      bar: 'from-cyan-400 to-blue-500',
    },
    {
      to: '/assessments',
      label: '健康评估',
      hint: 'ASSESSMENTS',
      value: counts.assessments,
      icon: HeartPulse,
      iconClass: 'text-violet-300 bg-violet-400/10 border-violet-400/20',
      bar: 'from-violet-400 to-fuchsia-500',
    },
    {
      to: '/alerts',
      label: '待复核事件',
      hint: 'PENDING ALERTS',
      value: counts.alerts,
      icon: ShieldAlert,
      iconClass: 'text-rose-300 bg-rose-400/10 border-rose-400/20',
      bar: 'from-rose-400 to-orange-500',
    },
    {
      to: '/diet-plans',
      label: '膳食方案',
      hint: 'NUTRITION PLANS',
      value: counts.diets,
      icon: UtensilsCrossed,
      iconClass: 'text-emerald-300 bg-emerald-400/10 border-emerald-400/20',
      bar: 'from-emerald-400 to-teal-500',
    },
  ]

  const quickActions = [
    { to: '/elders', icon: Users, label: '档案管理', desc: '维护老人基础档案' },
    { to: '/assessments', icon: Activity, label: '发起评估', desc: '规则引擎风险分析' },
    { to: '/alerts', icon: ShieldAlert, label: '事件复核', desc: '人工审批高风险事件' },
    { to: '/chat', icon: Bot, label: '智能助手', desc: 'RAG 知识增强问答' },
  ]

  const checkLabels: Record<string, string> = {
    database: '数据库',
    llm: '大模型服务',
    embedding: '向量检索',
    smtp: '邮件通道',
    task_broker: '任务队列',
  }

  return (
    <div className="space-y-6">
      {/* 指挥中心主视觉 */}
      <section className="panel relative overflow-hidden p-6 md:p-8">
        <div className="pointer-events-none absolute inset-0 bg-grid opacity-[0.18]" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-cyan-400/10 to-transparent" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-1/2 animate-scan bg-gradient-to-b from-transparent via-cyan-400/10 to-transparent" />

        <div className="relative z-10 flex flex-col gap-8 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <div className="eyebrow flex items-center gap-2">
              <Sparkles size={12} /> AI CARE COMMAND CENTER
            </div>
            <h1 className="mt-3 text-3xl font-bold leading-tight tracking-tight text-white md:text-[40px]">
              智慧康养
              <span className="bg-gradient-to-r from-cyan-300 via-blue-300 to-violet-300 bg-clip-text text-transparent">
                指挥中心
              </span>
            </h1>
            <p className="mt-3 text-sm leading-6 text-slate-400">
              LangGraph 编排 · 确定性规则引擎主导 · 高风险事件人工复核闭环 · 全链路在线 AI 能力
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-2">
              <span className="tag tag-low">
                <span className="glow-dot" /> 系统在线
              </span>
              <span className="tag tag-info">数据刷新 {updatedAt || '--:--:--'}</span>
              <span className="tag tag-violet">非诊断型辅助系统</span>
            </div>
          </div>

          <div className="relative hidden h-48 w-48 shrink-0 items-center justify-center md:flex">
            <div className="absolute inset-0 animate-spin-slow rounded-full border border-cyan-400/20" />
            <div className="absolute inset-4 animate-spin-slower rounded-full border border-dashed border-violet-400/25" />
            <div className="absolute inset-8 rounded-full bg-cyan-400/10 blur-2xl" />
            <div className="absolute left-1/2 top-0 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-cyan-300 shadow-[0_0_12px_3px_rgba(34,211,238,0.9)]" />
            <div className="absolute bottom-2 right-6 h-1 w-1 rounded-full bg-violet-300 shadow-[0_0_10px_2px_rgba(167,139,250,0.9)]" />
            <div className="relative flex h-24 w-24 flex-col items-center justify-center rounded-full border border-cyan-300/40 bg-gradient-to-br from-cyan-500/20 via-blue-500/10 to-violet-500/20 shadow-[0_0_60px_-10px_rgba(34,211,238,0.9)]">
              <BrainCircuit size={28} className="text-cyan-200" />
              <span className="mt-1 font-mono text-[8px] tracking-[0.2em] text-cyan-100/70">
                AI CORE
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* 核心指标 */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statCards.map((card, index) => (
          <Link
            key={card.to}
            to={card.to}
            className="stat-card animate-rise group"
            style={{ animationDelay: `${index * 70}ms` }}
          >
            <div className="relative flex items-start justify-between">
              <div>
                <div className="font-mono text-[9px] tracking-[0.2em] text-slate-500">
                  {card.hint}
                </div>
                <div className="mt-2 text-sm text-slate-400">{card.label}</div>
                <div className="mt-1 text-[34px] font-bold leading-none tracking-tight text-white">
                  {loading ? <span className="text-slate-600">--</span> : <AnimatedNumber value={card.value} />}
                </div>
              </div>
              <div
                className={`flex h-10 w-10 items-center justify-center rounded-xl border ${card.iconClass}`}
              >
                <card.icon size={18} />
              </div>
            </div>
            <div className="relative mt-4 flex items-center justify-between">
              <div className="h-1 w-2/3 overflow-hidden rounded-full bg-white/5">
                <div className={`h-full w-1/2 rounded-full bg-gradient-to-r ${card.bar}`} />
              </div>
              <ArrowUpRight
                size={14}
                className="text-slate-600 transition group-hover:text-cyan-300"
              />
            </div>
          </Link>
        ))}
      </section>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {/* 评估趋势 */}
          <section className="panel p-5 md:p-6">
            <div className="mb-6 flex items-center justify-between">
              <div>
                <h2 className="panel-title">近 7 日评估趋势</h2>
                <p className="mt-1 text-xs text-slate-500">按本地日期聚合健康评估记录</p>
              </div>
              <span className="tag tag-info">近 7 天</span>
            </div>
            <div className="flex h-44 items-end gap-2 md:gap-4">
              {trend.map((item) => (
                <div key={item.key} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
                  <span className="font-mono text-[10px] text-cyan-200/80">{item.count}</span>
                  <div className="relative flex w-full flex-1 items-end justify-center">
                    <div
                      className="w-full max-w-[26px] rounded-t-md bg-gradient-to-t from-cyan-500/15 via-cyan-400/60 to-cyan-300 transition-all duration-700"
                      style={{ height: `${Math.max(4, (item.count / trendMax) * 100)}%` }}
                    />
                    <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-cyan-400/20" />
                  </div>
                  <span className="font-mono text-[10px] text-slate-500">{item.label}</span>
                </div>
              ))}
            </div>
            <div className="mt-5 flex items-center justify-between border-t border-white/5 pt-4 text-xs text-slate-500">
              <span className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-cyan-400" /> 评估次数
              </span>
              <span>累计 {counts.assessments} 次评估</span>
            </div>
          </section>

          {/* 待复核事件 */}
          <section className="panel p-5 md:p-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="panel-title">待复核高风险事件</h2>
                <p className="mt-1 text-xs text-slate-500">需人工审批后才会触达家属</p>
              </div>
              <Link to="/alerts" className="text-xs text-cyan-300 hover:text-cyan-200">
                查看全部 →
              </Link>
            </div>
            {alerts.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-10 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-emerald-400/20 bg-emerald-400/10 text-emerald-300">
                  <ShieldAlert size={20} />
                </div>
                <div className="mt-3 text-sm text-slate-400">暂无待复核事件</div>
                <div className="mt-1 text-xs text-slate-600">系统运行平稳，无高风险待处理项</div>
              </div>
            ) : (
              <ul className="space-y-2">
                {alerts.map((alert) => (
                  <li
                    key={alert.id}
                    className="group flex items-center justify-between gap-4 rounded-xl border border-white/5 bg-white/[0.02] px-4 py-3 transition hover:border-rose-400/25 hover:bg-rose-500/[0.06]"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-100">
                          {alert.elder_name || '未知老人'}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">{alert.alert_no}</span>
                      </div>
                      <p className="mt-1 truncate text-xs text-slate-500">{alert.risk_summary}</p>
                    </div>
                    <span className="tag tag-medium shrink-0">待复核</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <div className="space-y-6">
          {/* 风险分布 */}
          <section className="panel p-5 md:p-6">
            <h2 className="panel-title">老人风险分布</h2>
            <p className="mt-1 text-xs text-slate-500">基于档案最近风险等级</p>
            <div className="mt-5 flex items-center justify-center">
              <div className="relative h-44 w-44">
                <svg viewBox="0 0 140 140" className="h-full w-full -rotate-90">
                  <circle
                    cx="70"
                    cy="70"
                    r={radial}
                    fill="none"
                    stroke="rgba(148,163,184,0.12)"
                    strokeWidth="12"
                  />
                  {riskSegments.map((segment) => {
                    const dash = (segment.value / riskTotal) * circumference
                    const element = (
                      <circle
                        key={segment.key}
                        cx="70"
                        cy="70"
                        r={radial}
                        fill="none"
                        stroke={segment.color}
                        strokeWidth="12"
                        strokeLinecap="round"
                        strokeDasharray={`${Math.max(dash - 2, 0)} ${circumference}`}
                        strokeDashoffset={-segmentOffset}
                        style={{ filter: `drop-shadow(0 0 6px ${segment.color}66)` }}
                      />
                    )
                    segmentOffset += dash
                    return element
                  })}
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-3xl font-bold text-white">{elders.length}</span>
                  <span className="mt-0.5 text-[10px] tracking-wider text-slate-500">TOTAL</span>
                </div>
              </div>
            </div>
            <div className="mt-5 grid grid-cols-2 gap-2">
              {riskSegments.length === 0 && (
                <div className="col-span-2 text-center text-xs text-slate-600">暂无档案数据</div>
              )}
              {riskSegments.map((segment) => (
                <div
                  key={segment.key}
                  className="flex items-center justify-between rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2"
                >
                  <span className="flex items-center gap-2 text-xs text-slate-400">
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: segment.color }}
                    />
                    {segment.label}
                  </span>
                  <span className="font-mono text-xs text-slate-200">{segment.value}</span>
                </div>
              ))}
            </div>
          </section>

          {/* 系统状态 */}
          <section className="panel p-5 md:p-6">
            <div className="flex items-center justify-between">
              <h2 className="panel-title">系统运行状态</h2>
              <button
                onClick={() => load()}
                className="flex items-center gap-1 text-[11px] text-cyan-300/80 hover:text-cyan-200"
                disabled={refreshing}
              >
                <RefreshCw size={12} className={refreshing ? 'animate-spin' : ''} /> 刷新
              </button>
            </div>
            <div className="mt-4 space-y-2">
              {checks ? (
                Object.entries(checks).map(([key, value]) => {
                  const healthy = ['ok', 'configured', 'outbox', 'celery', 'memory'].includes(value)
                  return (
                    <div
                      key={key}
                      className="flex items-center justify-between rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2"
                    >
                      <span className="text-xs text-slate-400">{checkLabels[key] ?? key}</span>
                      <span
                        className={`flex items-center gap-1.5 font-mono text-[10px] tracking-wide ${
                          healthy ? 'text-emerald-300' : 'text-amber-300'
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            healthy
                              ? 'bg-emerald-400 shadow-[0_0_8px_1px_rgba(52,211,153,0.8)]'
                              : 'bg-amber-400 shadow-[0_0_8px_1px_rgba(251,191,36,0.8)]'
                          }`}
                        />
                        {value.toUpperCase()}
                      </span>
                    </div>
                  )
                })
              ) : (
                <div className="py-6 text-center text-xs text-slate-600">状态检测不可用</div>
              )}
            </div>
          </section>

          {/* 快捷入口 */}
          <section className="panel p-5 md:p-6">
            <h2 className="panel-title">快捷操作</h2>
            <div className="mt-4 grid grid-cols-2 gap-2">
              {quickActions.map((action) => (
                <Link
                  key={action.to}
                  to={action.to}
                  className="group rounded-xl border border-white/5 bg-white/[0.02] p-3 transition hover:border-cyan-400/30 hover:bg-cyan-400/[0.06]"
                >
                  <action.icon
                    size={16}
                    className="text-slate-400 transition group-hover:text-cyan-300"
                  />
                  <div className="mt-2 text-xs font-medium text-slate-200">{action.label}</div>
                  <div className="mt-0.5 text-[10px] leading-4 text-slate-500">{action.desc}</div>
                </Link>
              ))}
            </div>
            <div className="mt-4 flex items-center justify-between rounded-xl border border-dashed border-cyan-400/15 px-3 py-2 text-[10px] text-slate-500">
              <span className="flex items-center gap-1.5">
                <FileText size={12} /> 知识库文档
              </span>
              <span className="font-mono text-cyan-300/80">{counts.docs} 份</span>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
