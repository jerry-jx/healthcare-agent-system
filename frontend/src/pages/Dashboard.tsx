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
import type { CSSProperties } from 'react'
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

// 生成 hero 区域浮动粒子
const particles = Array.from({ length: 14 }).map((_, i) => ({
  left: `${(i * 7 + 5) % 95}%`,
  size: 1 + (i % 3),
  duration: 7 + (i % 5),
  delay: `${(i % 6) * 1.2}s`,
  color: i % 2 === 0 ? 'rgba(34,211,238,0.8)' : 'rgba(167,139,250,0.8)',
}))

// 指标卡片的迷你趋势条（基于真实趋势数据生成 5 段）
function miniSpark(values: number[], color: string) {
  const max = Math.max(1, ...values)
  return values.map((v, i) => (
    <div
      key={i}
      className="flex-1 rounded-sm"
      style={{
        height: `${Math.max(15, (v / max) * 100)}%`,
        background: `linear-gradient(180deg, ${color}, ${color}33)`,
        opacity: 0.5 + (i / values.length) * 0.5,
      }}
    />
  ))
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
  const sparkValues = trend.map((item) => item.count)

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
      accent: '#22d3ee',
      iconClass: 'text-cyan-300 bg-cyan-400/10 border-cyan-400/20',
      bar: 'from-cyan-400 to-blue-500',
    },
    {
      to: '/assessments',
      label: '健康评估',
      hint: 'ASSESSMENTS',
      value: counts.assessments,
      icon: HeartPulse,
      accent: '#a78bfa',
      iconClass: 'text-violet-300 bg-violet-400/10 border-violet-400/20',
      bar: 'from-violet-400 to-fuchsia-500',
    },
    {
      to: '/alerts',
      label: '待复核事件',
      hint: 'PENDING ALERTS',
      value: counts.alerts,
      icon: ShieldAlert,
      accent: '#fb7185',
      iconClass: 'text-rose-300 bg-rose-400/10 border-rose-400/20',
      bar: 'from-rose-400 to-orange-500',
    },
    {
      to: '/diet-plans',
      label: '膳食方案',
      hint: 'NUTRITION PLANS',
      value: counts.diets,
      icon: UtensilsCrossed,
      accent: '#34d399',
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
      <section className="panel hud-border relative overflow-hidden p-6 md:p-8">
        <div className="pointer-events-none absolute inset-0 bg-circuit opacity-[0.25]" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-cyan-400/10 to-transparent" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-1/2 animate-scan bg-gradient-to-b from-transparent via-cyan-400/10 to-transparent" />
        {/* 浮动粒子 */}
        <div className="pointer-events-none absolute inset-0 overflow-hidden">
          {particles.map((p, i) => (
            <span
              key={i}
              className="particle"
              style={{
                left: p.left,
                bottom: '0',
                width: p.size,
                height: p.size,
                backgroundColor: p.color,
                boxShadow: `0 0 6px ${p.color}`,
                animationDuration: `${p.duration}s`,
                animationDelay: p.delay,
              }}
            />
          ))}
        </div>

        <div className="relative z-10 flex flex-col gap-8 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <div className="eyebrow flex items-center gap-2">
              <Sparkles size={12} className="animate-pulse" /> AI CARE COMMAND CENTER
            </div>
            <h1 className="mt-3 text-3xl font-bold leading-tight tracking-tight md:text-[44px]">
              <span className="text-white">智慧康养</span>
              <span className="ml-2 bg-gradient-to-r from-cyan-300 via-blue-300 to-violet-300 bg-clip-text text-transparent text-gradient-flow">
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

            {/* 数据跑马灯 */}
            <div className="mt-5 h-7 overflow-hidden rounded-full border border-cyan-400/15 bg-cyan-400/[0.04]">
              <div className="animate-marquee flex w-max items-center gap-8 whitespace-nowrap px-4 py-1 font-mono text-[11px] text-cyan-200/70">
                {[
                  `在院老人 ${counts.elders}`,
                  `健康评估 ${counts.assessments}`,
                  `待复核 ${counts.alerts}`,
                  `膳食方案 ${counts.diets}`,
                  `知识库 ${counts.docs}`,
                ]
                  .concat([
                    `在院老人 ${counts.elders}`,
                    `健康评估 ${counts.assessments}`,
                    `待复核 ${counts.alerts}`,
                    `膳食方案 ${counts.diets}`,
                    `知识库 ${counts.docs}`,
                  ])
                  .map((text, i) => (
                    <span key={i} className="flex items-center gap-2">
                      <span className="h-1 w-1 rounded-full bg-cyan-300" />
                      {text}
                    </span>
                  ))}
              </div>
            </div>
          </div>

          {/* AI 核心动效 */}
          <div className="relative hidden h-56 w-56 shrink-0 items-center justify-center md:flex">
            {/* 多层旋转轨道 */}
            <div className="absolute inset-0 animate-spin-slow rounded-full border border-cyan-400/20" />
            <div
              className="absolute inset-5 rounded-full border border-dashed border-violet-400/25"
              style={{ animation: 'orbit-spin 18s linear infinite reverse' }}
            >
              <span className="absolute -top-1 left-1/2 h-2 w-2 -translate-x-1/2 rounded-full bg-violet-300 shadow-[0_0_10px_2px_rgba(167,139,250,0.9)]" />
            </div>
            <div
              className="absolute inset-12 rounded-full border border-cyan-300/15"
              style={{ animation: 'orbit-spin 10s linear infinite' }}
            >
              <span className="absolute -top-1 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-cyan-300 shadow-[0_0_10px_2px_rgba(34,211,238,0.9)]" />
            </div>
            {/* 两个数据弧 */}
            <svg viewBox="0 0 120 120" className="absolute inset-6 h-auto w-auto -rotate-90">
              <circle cx="60" cy="60" r="48" fill="none" stroke="rgba(34,211,238,0.1)" strokeWidth="2" />
              <circle
                cx="60"
                cy="60"
                r="48"
                fill="none"
                stroke="#22d3ee"
                strokeWidth="2"
                strokeLinecap="round"
                strokeDasharray="120 300"
                style={{ filter: 'drop-shadow(0 0 4px rgba(34,211,238,0.7))' }}
              />
            </svg>
            <div className="absolute inset-16 rounded-full bg-cyan-400/10 blur-2xl" />
            <div className="relative flex h-24 w-24 flex-col items-center justify-center rounded-full border border-cyan-300/40 bg-gradient-to-br from-cyan-500/25 via-blue-500/15 to-violet-500/25 shadow-[0_0_60px_-6px_rgba(34,211,238,0.95)]">
              <div className="absolute inset-0 animate-ping rounded-full border border-cyan-300/30" />
              <BrainCircuit size={30} className="relative text-cyan-200" />
              <span className="relative mt-1 font-mono text-[8px] tracking-[0.2em] text-cyan-100/80">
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
            className="stat-card hud-border animate-rise group"
            style={{ animationDelay: `${index * 70}ms` }}
          >
            <div className="relative flex items-start justify-between">
              <div>
                <div className="font-mono text-[9px] tracking-[0.2em] text-slate-500">
                  {card.hint}
                </div>
                <div className="mt-2 text-sm text-slate-400">{card.label}</div>
                <div
                  className="mt-1 text-[34px] font-bold leading-none tracking-tight text-white"
                  style={{ textShadow: `0 0 18px ${card.accent}55` }}
                >
                  {loading ? (
                    <span className="text-slate-600">--</span>
                  ) : (
                    <AnimatedNumber value={card.value} />
                  )}
                </div>
              </div>
              <div className="relative">
                <div
                  className={`flex h-10 w-10 items-center justify-center rounded-xl border ${card.iconClass}`}
                >
                  <card.icon size={18} />
                </div>
                <div
                  className="absolute inset-0 animate-spin-slow rounded-xl border border-dashed opacity-40"
                  style={{ borderColor: `${card.accent}55` }}
                />
              </div>
            </div>
            <div className="relative mt-4 flex items-end gap-1">
              <div className="flex h-8 w-2/3 items-end gap-[3px]">
                {miniSpark(sparkValues, card.accent)}
              </div>
              <ArrowUpRight
                size={14}
                className="ml-auto text-slate-600 transition group-hover:text-cyan-300"
              />
            </div>
            <div className="relative mt-2 h-1 w-full overflow-hidden rounded-full bg-white/5">
              <div
                className={`shimmer-bar h-full w-3/4 rounded-full bg-gradient-to-r ${card.bar}`}
              />
            </div>
          </Link>
        ))}
      </section>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          {/* 评估趋势 */}
          <section className="panel hud-border p-5 md:p-6">
            <div className="mb-6 flex items-center justify-between">
              <div>
                <h2 className="panel-title">近 7 日评估趋势</h2>
                <p className="mt-1 text-xs text-slate-500">按本地日期聚合健康评估记录</p>
              </div>
              <span className="tag tag-info">近 7 天</span>
            </div>
            <div className="relative h-44">
              {/* 网格线 */}
              <div className="absolute inset-0 flex flex-col justify-between">
                {[0, 1, 2, 3].map((line) => (
                  <div key={line} className="h-px w-full bg-cyan-400/5" />
                ))}
              </div>
              <div className="relative flex h-full items-end gap-2 md:gap-4">
                {trend.map((item, i) => (
                  <div key={item.key} className="flex h-full flex-1 flex-col items-center justify-end gap-2">
                    <span className="font-mono text-[10px] text-cyan-200/80">{item.count}</span>
                    <div className="relative flex w-full flex-1 items-end justify-center">
                      <div
                        className="w-full max-w-[26px] rounded-t-md bg-gradient-to-t from-cyan-500/15 via-cyan-400/60 to-cyan-300 transition-all duration-700 shimmer-bar"
                        style={{
                          height: `${Math.max(4, (item.count / trendMax) * 100)}%`,
                          animationDelay: `${i * 60}ms`,
                          boxShadow: '0 0 12px rgba(34,211,238,0.35)',
                        }}
                      />
                      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-cyan-400/20" />
                    </div>
                    <span className="font-mono text-[10px] text-slate-500">{item.label}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="mt-5 flex items-center justify-between border-t border-white/5 pt-4 text-xs text-slate-500">
              <span className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_6px_rgba(34,211,238,0.9)]" />{' '}
                评估次数
              </span>
              <span>累计 {counts.assessments} 次评估</span>
            </div>
          </section>

          {/* 待复核事件 */}
          <section className="panel hud-border p-5 md:p-6">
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
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-rose-400/20 bg-rose-400/10 text-rose-300">
                        <ShieldAlert size={14} />
                        <span className="absolute inset-0 animate-ping rounded-lg border border-rose-400/30" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-slate-100">
                            {alert.elder_name || '未知老人'}
                          </span>
                          <span className="font-mono text-[10px] text-slate-500">{alert.alert_no}</span>
                        </div>
                        <p className="mt-1 truncate text-xs text-slate-500">{alert.risk_summary}</p>
                      </div>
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
          <section className="panel hud-border p-5 md:p-6">
            <h2 className="panel-title">老人风险分布</h2>
            <p className="mt-1 text-xs text-slate-500">基于档案最近风险等级</p>
            <div className="mt-5 flex items-center justify-center">
              <div className="relative h-44 w-44">
                <div
                  className="absolute inset-0 rounded-full border border-dashed border-cyan-400/15"
                  style={{ animation: 'orbit-spin 30s linear infinite' }}
                />
                <svg viewBox="0 0 140 140" className="absolute inset-0 h-full w-full -rotate-90">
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
                        className="ring-draw"
                        style={
                          {
                            filter: `drop-shadow(0 0 6px ${segment.color}88)`,
                            ['--circ' as string]: circumference,
                            animationDelay: `${segmentOffset / circumference * 0.6}s`,
                          } as CSSProperties
                        }
                      />
                    )
                    segmentOffset += dash
                    return element
                  })}
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-3xl font-bold text-white neon-text">
                    {elders.length}
                  </span>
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
                      style={{ backgroundColor: segment.color, boxShadow: `0 0 6px ${segment.color}` }}
                    />
                    {segment.label}
                  </span>
                  <span className="font-mono text-xs text-slate-200">{segment.value}</span>
                </div>
              ))}
            </div>
          </section>

          {/* 系统状态 */}
          <section className="panel hud-border p-5 md:p-6">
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
                        <span className="pulse-ring inline-block h-1.5 w-1.5 rounded-full bg-current" />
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
          <section className="panel hud-border p-5 md:p-6">
            <h2 className="panel-title">快捷操作</h2>
            <div className="mt-4 grid grid-cols-2 gap-2">
              {quickActions.map((action) => (
                <Link
                  key={action.to}
                  to={action.to}
                  className="group rounded-xl border border-white/5 bg-white/[0.02] p-3 transition hover:border-cyan-400/30 hover:bg-cyan-400/[0.06]"
                >
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-400/15 bg-cyan-400/5 text-slate-300 transition group-hover:border-cyan-400/40 group-hover:text-cyan-300 group-hover:shadow-[0_0_14px_-2px_rgba(34,211,238,0.7)]">
                    <action.icon size={15} />
                  </div>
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
