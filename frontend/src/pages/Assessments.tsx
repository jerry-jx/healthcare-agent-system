import { Activity, AlertCircle, CheckCircle2, Loader2, Play, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { Elder, HealthAssessment, PageData } from '../types'

function LevelTag({ level }: { level: string }) {
  if (level === 'HIGH') {
    return (
      <span className="tag tag-high">
        <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />
        高风险
      </span>
    )
  }
  if (level === 'MEDIUM') {
    return (
      <span className="tag tag-medium">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
        中风险
      </span>
    )
  }
  return (
    <span className="tag tag-low">
      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
      低风险
    </span>
  )
}

export default function Assessments() {
  const [elders, setElders] = useState<Elder[]>([])
  const [elderId, setElderId] = useState('')
  const [filterElder, setFilterElder] = useState('')
  const [assessments, setAssessments] = useState<HealthAssessment[]>([])
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } }).then((res) => {
      setElders(res.data.items)
      if (res.data.items[0]) setElderId(res.data.items[0].id)
    })
    loadAssessments()
  }, [])

  const loadAssessments = async (elderFilter = '') => {
    setLoading(true)
    const { data } = await api.get<PageData<HealthAssessment>>('/assessments', {
      params: { page_size: 50, ...(elderFilter ? { elder_id: elderFilter } : {}) },
    })
    setAssessments(data.items)
    setLoading(false)
  }

  const runAssessment = async () => {
    if (!elderId) return
    setRunning(true)
    setNotice('')
    setError('')
    try {
      await api.post('/assessments', { elder_id: elderId })
      const selected = elders.find((elder) => elder.id === elderId)
      setFilterElder(elderId)
      await loadAssessments(elderId)
      setNotice(`已为 ${selected?.name ?? '所选老人'} 生成最新评估，列表已按该老人筛选`)
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '评估执行失败，请确认该老人已有体征数据且 LLM 服务可用')
    } finally {
      setRunning(false)
    }
  }

  const changeFilter = (value: string) => {
    setFilterElder(value)
    setNotice('')
    loadAssessments(value)
  }

  return (
    <div>
      <PageHeader
        icon={Activity}
        title="健康评估"
        description="确定性规则引擎主导风险评估，AI 仅生成解释性叙述"
        actions={<span className="tag tag-violet">RULE ENGINE DRIVEN</span>}
      />

      <div className="panel mb-6 overflow-hidden p-5 md:p-6">
        <div className="pointer-events-none absolute -right-16 -top-16 h-40 w-40 rounded-full bg-cyan-400/10 blur-3xl" />
        <div className="relative flex flex-col gap-4 lg:flex-row lg:items-end">
          <div className="flex-1">
            <div className="eyebrow mb-3 flex items-center gap-2">
              <Play size={12} /> NEW ASSESSMENT
            </div>
            <label className="label">选择老人</label>
            <select className="input lg:max-w-md" value={elderId} onChange={(e) => setElderId(e.target.value)}>
              {elders.length === 0 && <option value="">暂无老人档案</option>}
              {elders.map((elder) => (
                <option key={elder.id} value={elder.id}>
                  {elder.name}
                  {elder.room_no ? ` · ${elder.room_no} 房间` : ''}（{elder.elder_no}）
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={runAssessment}
            className="btn btn-primary h-[42px] px-6"
            disabled={running || !elderId}
          >
            {running ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}
            {running ? '评估中…' : '执行评估'}
          </button>
        </div>

        {notice && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2.5 text-sm text-emerald-300">
            <CheckCircle2 size={15} />
            {notice}
          </div>
        )}
        {error && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-300">
            <AlertCircle size={15} />
            {error}
          </div>
        )}
      </div>

      <div className="panel overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-white/5 px-5 py-4 md:flex-row md:items-center md:justify-between">
          <div>
            <h2 className="panel-title">评估记录</h2>
            <p className="mt-1 text-xs text-slate-500">
              当前显示 {assessments.length} 条记录，老人列展示档案姓名
            </p>
          </div>
          <div className="flex items-center gap-2">
            <UserRound size={14} className="text-slate-500" />
            <select
              className="input w-52 py-2 text-xs"
              value={filterElder}
              onChange={(e) => changeFilter(e.target.value)}
            >
              <option value="">全部老人</option>
              {elders.map((elder) => (
                <option key={elder.id} value={elder.id}>
                  {elder.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="h-14 animate-pulse rounded-xl bg-white/[0.03]" />
            ))}
          </div>
        ) : assessments.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-300">
              <Activity size={24} />
            </div>
            <div className="mt-4 text-sm text-slate-300">暂无评估记录</div>
            <div className="mt-1 text-xs text-slate-500">选择老人后点击「执行评估」生成记录</div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>老人</th>
                  <th>风险等级</th>
                  <th>摘要</th>
                  <th className="hidden md:table-cell">置信度</th>
                  <th>需复核</th>
                </tr>
              </thead>
              <tbody>
                {assessments.map((item) => (
                  <tr key={item.id}>
                    <td className="whitespace-nowrap font-mono text-[11px] text-slate-400">
                      {new Date(item.created_at).toLocaleString('zh-CN', { hour12: false })}
                    </td>
                    <td className="whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <div className="flex h-7 w-7 items-center justify-center rounded-full border border-cyan-400/20 bg-cyan-400/10 text-[10px] font-bold text-cyan-200">
                          {(item.elder_name || '老').slice(0, 1)}
                        </div>
                        <span className="font-medium text-slate-100">
                          {item.elder_name || '未匹配老人'}
                        </span>
                      </div>
                    </td>
                    <td>
                      <LevelTag level={item.risk_level} />
                    </td>
                    <td className="max-w-[420px] text-slate-400">{item.risk_summary}</td>
                    <td className="hidden md:table-cell">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-white/5">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-violet-400"
                            style={{ width: `${Math.round((item.confidence || 0) * 100)}%` }}
                          />
                        </div>
                        <span className="font-mono text-[10px] text-slate-500">
                          {Math.round((item.confidence || 0) * 100)}%
                        </span>
                      </div>
                    </td>
                    <td>
                      {item.need_review ? (
                        <span className="tag tag-medium">是</span>
                      ) : (
                        <span className="tag tag-muted">否</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
