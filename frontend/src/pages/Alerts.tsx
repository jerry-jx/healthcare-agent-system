import { AlertCircle, CheckCircle2, Loader2, ShieldAlert, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { AlertEvent, PageData } from '../types'

const statusMeta: Record<string, { label: string; className: string }> = {
  PENDING_REVIEW: { label: '待复核', className: 'tag-medium' },
  APPROVED: { label: '已批准', className: 'tag-info' },
  REJECTED: { label: '已驳回', className: 'tag-high' },
  NOTIFYING: { label: '通知中', className: 'tag-violet' },
  NOTIFIED: { label: '已通知', className: 'tag-low' },
  PARTIALLY_FAILED: { label: '部分失败', className: 'tag-medium' },
  FAILED: { label: '发送失败', className: 'tag-high' },
  CLOSED: { label: '已关闭', className: 'tag-muted' },
}

const filters = [
  { value: '', label: '全部' },
  { value: 'PENDING_REVIEW', label: '待复核' },
  { value: 'APPROVED', label: '已批准' },
  { value: 'NOTIFIED', label: '已通知' },
  { value: 'REJECTED', label: '已驳回' },
]

export default function Alerts() {
  const [alerts, setAlerts] = useState<AlertEvent[]>([])
  const [status, setStatus] = useState('')
  const [selected, setSelected] = useState<AlertEvent | null>(null)
  const [comment, setComment] = useState('')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    loadAlerts()
  }, [])

  const loadAlerts = async (statusFilter = '') => {
    setLoading(true)
    const { data } = await api.get<PageData<AlertEvent>>('/alerts', {
      params: { page_size: 50, ...(statusFilter ? { status: statusFilter } : {}) },
    })
    setAlerts(data.items)
    setLoading(false)
  }

  const changeStatus = (value: string) => {
    setStatus(value)
    loadAlerts(value)
  }

  const review = async (action: 'approve' | 'reject') => {
    if (!selected) return
    if (action === 'reject' && !comment.trim()) {
      setError('驳回必须填写原因')
      return
    }
    setSubmitting(true)
    setError('')
    try {
      await api.post(`/alerts/${selected.id}/review`, { action, comment })
      setSelected(null)
      setComment('')
      await loadAlerts(status)
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '复核操作失败，请重试')
    } finally {
      setSubmitting(false)
    }
  }

  const pendingCount = alerts.filter((alert) => alert.status === 'PENDING_REVIEW').length

  return (
    <div>
      <PageHeader
        icon={ShieldAlert}
        title="高风险事件"
        description="高风险事件必须经人工复核后才会向家属发起通知"
        actions={
          <span className="tag tag-medium">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-400" />
            当前列表待复核 {pendingCount}
          </span>
        }
      />

      <div className="panel mb-4 flex flex-wrap items-center gap-2 px-4 py-3">
        {filters.map((item) => (
          <button
            key={item.value}
            onClick={() => changeStatus(item.value)}
            className={`rounded-lg border px-3 py-1.5 text-xs transition ${
              status === item.value
                ? 'border-cyan-400/30 bg-cyan-400/10 text-cyan-200'
                : 'border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-200'
            }`}
          >
            {item.label}
          </button>
        ))}
        <span className="ml-auto font-mono text-[10px] tracking-wider text-slate-600">
          {loading ? 'LOADING…' : `${alerts.length} RECORDS`}
        </span>
      </div>

      <div className="panel overflow-hidden">
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, index) => (
              <div key={index} className="h-14 animate-pulse rounded-xl bg-white/[0.03]" />
            ))}
          </div>
        ) : alerts.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-emerald-400/20 bg-emerald-400/10 text-emerald-300">
              <CheckCircle2 size={24} />
            </div>
            <div className="mt-4 text-sm text-slate-300">该筛选条件下暂无事件</div>
            <div className="mt-1 text-xs text-slate-500">系统运行平稳</div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>事件编号</th>
                  <th>老人</th>
                  <th>摘要</th>
                  <th>状态</th>
                  <th className="hidden md:table-cell">时间</th>
                  <th className="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => {
                  const meta = statusMeta[alert.status] ?? {
                    label: alert.status,
                    className: 'tag-muted',
                  }
                  return (
                    <tr key={alert.id}>
                      <td className="whitespace-nowrap font-mono text-[11px] text-cyan-300/80">
                        {alert.alert_no}
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <div className="flex h-7 w-7 items-center justify-center rounded-full border border-rose-400/20 bg-rose-400/10 text-[10px] font-bold text-rose-200">
                            {(alert.elder_name || '老').slice(0, 1)}
                          </div>
                          <span className="font-medium text-slate-100">
                            {alert.elder_name || '未匹配老人'}
                          </span>
                        </div>
                      </td>
                      <td className="max-w-[420px] text-slate-400">{alert.risk_summary}</td>
                      <td>
                        <span className={`tag ${meta.className}`}>{meta.label}</span>
                      </td>
                      <td className="hidden whitespace-nowrap font-mono text-[11px] text-slate-500 md:table-cell">
                        {new Date(alert.created_at).toLocaleString('zh-CN', { hour12: false })}
                      </td>
                      <td>
                        <div className="text-right">
                          {alert.status === 'PENDING_REVIEW' ? (
                            <button
                              onClick={() => {
                                setSelected(alert)
                                setComment('')
                                setError('')
                              }}
                              className="rounded-lg border border-cyan-400/25 bg-cyan-400/10 px-3 py-1.5 text-xs text-cyan-200 transition hover:bg-cyan-400/20"
                            >
                              复核
                            </button>
                          ) : (
                            <span className="text-xs text-slate-600">--</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm">
          <div className="panel animate-rise w-full max-w-lg overflow-hidden">
            <div className="flex items-start justify-between border-b border-white/5 p-5">
              <div>
                <div className="eyebrow">ALERT REVIEW</div>
                <h2 className="mt-1 text-lg font-bold text-white">
                  复核 {selected.alert_no}
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  老人：{selected.elder_name || '未匹配'}
                </p>
              </div>
              <button
                onClick={() => setSelected(null)}
                className="rounded-lg p-1.5 text-slate-500 transition hover:bg-white/5 hover:text-white"
              >
                <X size={18} />
              </button>
            </div>
            <div className="p-5">
              <div className="rounded-xl border border-rose-400/20 bg-rose-500/[0.06] p-3 text-sm leading-6 text-rose-100/90">
                {selected.risk_summary}
              </div>
              {error && (
                <div className="mt-3 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
                  <AlertCircle size={14} />
                  {error}
                </div>
              )}
              <label className="label mt-4">复核意见</label>
              <textarea
                className="input resize-none"
                rows={3}
                placeholder="填写复核意见；驳回时必须说明原因"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
              <div className="mt-5 flex justify-end gap-2">
                <button className="btn btn-ghost" onClick={() => setSelected(null)}>
                  取消
                </button>
                <button
                  className="btn btn-danger"
                  onClick={() => review('reject')}
                  disabled={submitting}
                >
                  驳回
                </button>
                <button
                  className="btn btn-primary"
                  onClick={() => review('approve')}
                  disabled={submitting}
                >
                  {submitting && <Loader2 size={15} className="animate-spin" />}
                  批准并通知
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
