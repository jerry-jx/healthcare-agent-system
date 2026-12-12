import { Activity, AlertCircle, CheckCircle2, HeartPulse, Loader2, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { Elder, VitalSign } from '../types'

const fields: Array<[keyof VitalSign & string, string, string]> = [
  ['systolic', '收缩压', 'mmHg'],
  ['diastolic', '舒张压', 'mmHg'],
  ['heart_rate', '心率', 'bpm'],
  ['blood_glucose', '血糖', 'mmol/L'],
  ['spo2', '血氧', '%'],
  ['temperature', '体温', '°C'],
]

export default function Vitals() {
  const { id } = useParams<{ id: string }>()
  const [elder, setElder] = useState<Elder | null>(null)
  const [vitals, setVitals] = useState<VitalSign[]>([])
  const [form, setForm] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id) return
    api.get<Elder>(`/elders/${id}`).then((res) => setElder(res.data)).catch(() => null)
    loadVitals()
  }, [id])

  const loadVitals = async () => {
    if (!id) return
    const { data } = await api.get<VitalSign[]>(`/elders/${id}/vitals`)
    setVitals(data)
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!id) return
    setError('')
    setNotice('')
    const payload: Record<string, number> = {}
    fields.forEach(([key]) => {
      const raw = form[key]
      if (raw !== undefined && raw !== '') payload[key] = Number(raw)
    })
    if (Object.keys(payload).length === 0) {
      setError('请至少录入一项体征指标')
      return
    }
    setSubmitting(true)
    try {
      await api.post(`/elders/${id}/vitals`, payload)
      setForm({})
      await loadVitals()
      setNotice('体征数据已录入')
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '录入失败，请检查数值范围')
    } finally {
      setSubmitting(false)
    }
  }

  const latest = vitals[0]
  const highlights = [
    {
      label: '血压',
      value: latest?.systolic && latest?.diastolic ? `${latest.systolic}/${latest.diastolic}` : '--',
      unit: 'mmHg',
    },
    { label: '心率', value: latest?.heart_rate ?? '--', unit: 'bpm' },
    { label: '血糖', value: latest?.blood_glucose ?? '--', unit: 'mmol/L' },
    { label: '血氧', value: latest?.spo2 ?? '--', unit: '%' },
    { label: '体温', value: latest?.temperature ?? '--', unit: '°C' },
  ]

  return (
    <div>
      <PageHeader
        icon={HeartPulse}
        title={`${elder?.name ?? '老人'} · 体征录入`}
        description={elder ? `档案编号 ${elder.elder_no} · 房间 ${elder.room_no || '--'}` : '记录老人体征数据'}
        actions={
          <Link to="/elders" className="btn btn-ghost">
            返回档案
          </Link>
        }
      />

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
        {highlights.map((item) => (
          <div key={item.label} className="stat-card">
            <div className="text-[11px] tracking-wider text-slate-500">{item.label}</div>
            <div className="mt-2 text-2xl font-bold text-white">
              {item.value}
              <span className="ml-1 text-[10px] font-normal text-slate-500">{item.unit}</span>
            </div>
          </div>
        ))}
      </div>

      <form onSubmit={submit} className="panel mb-6 p-5 md:p-6">
        <div className="mb-4 flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-400/20 bg-cyan-400/10 text-cyan-300">
            <Plus size={15} />
          </div>
          <div>
            <h2 className="panel-title">录入新的体征数据</h2>
            <p className="mt-0.5 text-xs text-slate-500">至少填写一项指标，收缩压需大于舒张压</p>
          </div>
        </div>

        {notice && (
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2.5 text-sm text-emerald-300">
            <CheckCircle2 size={15} />
            {notice}
          </div>
        )}
        {error && (
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-300">
            <AlertCircle size={15} />
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {fields.map(([key, label, unit]) => (
            <div key={key}>
              <label className="label">
                {label}
                <span className="ml-1 text-[10px] text-slate-600">{unit}</span>
              </label>
              <input
                type="number"
                step="0.1"
                className="input"
                placeholder="--"
                value={form[key] ?? ''}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
              />
            </div>
          ))}
          <div className="flex items-end">
            <button type="submit" className="btn btn-primary w-full" disabled={submitting}>
              {submitting ? <Loader2 size={16} className="animate-spin" /> : <Activity size={16} />}
              {submitting ? '提交中…' : '录入体征'}
            </button>
          </div>
        </div>
      </form>

      <div className="panel overflow-hidden">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <h2 className="panel-title">体征历史</h2>
          <span className="tag tag-info">{vitals.length} 条记录</span>
        </div>
        {vitals.length === 0 ? (
          <div className="py-14 text-center text-sm text-slate-500">暂无视征数据</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>血压</th>
                  <th>心率</th>
                  <th>血糖</th>
                  <th>血氧</th>
                  <th>体温</th>
                </tr>
              </thead>
              <tbody>
                {vitals.map((vital) => (
                  <tr key={vital.id}>
                    <td className="whitespace-nowrap font-mono text-[11px] text-slate-400">
                      {new Date(vital.measured_at).toLocaleString('zh-CN', { hour12: false })}
                    </td>
                    <td>
                      {vital.systolic && vital.diastolic
                        ? `${vital.systolic}/${vital.diastolic}`
                        : '--'}
                    </td>
                    <td>{vital.heart_rate ?? '--'}</td>
                    <td>{vital.blood_glucose ?? '--'}</td>
                    <td>{vital.spo2 ?? '--'}</td>
                    <td>{vital.temperature ?? '--'}</td>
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
