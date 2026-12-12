import { ArrowLeft, CheckCircle2, HeartPulse, Save, ShieldAlert, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { Elder } from '../types'

const riskLabels: Record<string, { label: string; className: string }> = {
  HIGH: { label: '高风险', className: 'tag-high' },
  MEDIUM: { label: '中风险', className: 'tag-medium' },
  LOW: { label: '低风险', className: 'tag-low' },
}

const statusLabels: Record<string, string> = {
  active: '在院',
  discharged: '已出院',
  deceased: '已故',
}

export default function ElderDetail() {
  const { id } = useParams<{ id: string }>()
  const [elder, setElder] = useState<Elder | null>(null)
  const [form, setForm] = useState<Partial<Elder>>({})
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!id) return
    api.get<Elder>(`/elders/${id}`).then((res) => {
      setElder(res.data)
      setForm(res.data)
    })
  }, [id])

  const save = async () => {
    if (!id) return
    setSaving(true)
    setNotice('')
    try {
      const { data } = await api.put<Elder>(`/elders/${id}`, form)
      setElder(data)
      setForm(data)
      setNotice('档案已保存')
    } finally {
      setSaving(false)
    }
  }

  if (!elder) {
    return (
      <div className="panel flex h-64 items-center justify-center text-sm text-slate-400">
        加载中…
      </div>
    )
  }

  const risk = riskLabels[elder.latest_risk_level ?? ''] ?? {
    label: '未评估',
    className: 'tag-muted',
  }

  return (
    <div>
      <PageHeader
        icon={UserRound}
        title={`${elder.name} 档案`}
        description={`老人编号 ${elder.elder_no} · 房间 ${elder.room_no || '--'}`}
        actions={
          <>
            <Link to="/elders" className="btn btn-ghost">
              <ArrowLeft size={15} />
              返回列表
            </Link>
            <Link to={`/elders/${elder.id}/vitals`} className="btn btn-primary">
              <HeartPulse size={15} />
              体征管理
            </Link>
          </>
        }
      />

      <div className="panel mb-6 flex flex-col gap-5 p-5 md:flex-row md:items-center md:justify-between md:p-6">
        <div className="flex items-center gap-4">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan-400/25 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 text-2xl font-bold text-cyan-100 shadow-[0_0_40px_-12px_rgba(34,211,238,0.8)]">
            {elder.name.slice(0, 1)}
          </div>
          <div>
            <div className="text-xl font-bold text-white">{elder.name}</div>
            <div className="mt-1 font-mono text-[11px] text-slate-500">
              {elder.elder_no} · {elder.gender === 'male' ? '男' : elder.gender === 'female' ? '女' : '其他'}
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <span className={`tag ${risk.className}`}>{risk.label}</span>
              <span className="tag tag-info">{statusLabels[elder.status] ?? elder.status}</span>
              {elder.swallowing_risk !== 'none' && (
                <span className="tag tag-medium">
                  吞咽风险 {elder.swallowing_risk === 'high' ? '高' : '低'}
                </span>
              )}
            </div>
          </div>
        </div>
        {elder.chronic_conditions.length > 0 && (
          <div className="rounded-xl border border-white/5 bg-white/[0.02] p-3 md:min-w-[240px]">
            <div className="flex items-center gap-1.5 text-[10px] tracking-wider text-slate-500">
              <ShieldAlert size={12} /> 慢病关注
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {elder.chronic_conditions.map((item) => (
                <span key={item} className="tag tag-muted">
                  {item}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="panel p-5 md:p-6 xl:col-span-2">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="panel-title">基础档案信息</h2>
            <span className="font-mono text-[10px] text-slate-600">PROFILE EDIT</span>
          </div>

          {notice && (
            <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2.5 text-sm text-emerald-300">
              <CheckCircle2 size={15} />
              {notice}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="label">姓名</label>
              <input
                className="input"
                value={form.name || ''}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div>
              <label className="label">出生日期</label>
              <input
                type="date"
                className="input"
                value={form.birth_date || ''}
                onChange={(e) => setForm({ ...form, birth_date: e.target.value })}
              />
            </div>
            <div>
              <label className="label">性别</label>
              <select
                className="input"
                value={form.gender || 'male'}
                onChange={(e) => setForm({ ...form, gender: e.target.value })}
              >
                <option value="male">男</option>
                <option value="female">女</option>
                <option value="other">其他</option>
              </select>
            </div>
            <div>
              <label className="label">房间号</label>
              <input
                className="input"
                value={form.room_no || ''}
                onChange={(e) => setForm({ ...form, room_no: e.target.value })}
              />
            </div>
            <div className="md:col-span-2">
              <label className="label">慢病（逗号分隔）</label>
              <input
                className="input"
                value={(form.chronic_conditions || []).join('，')}
                onChange={(e) =>
                  setForm({
                    ...form,
                    chronic_conditions: e.target.value
                      .split(/[,，]/)
                      .map((item) => item.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
            <div>
              <label className="label">过敏源（逗号分隔）</label>
              <input
                className="input"
                value={(form.allergies || []).join('，')}
                onChange={(e) =>
                  setForm({
                    ...form,
                    allergies: e.target.value
                      .split(/[,，]/)
                      .map((item) => item.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
            <div>
              <label className="label">饮食禁忌（逗号分隔）</label>
              <input
                className="input"
                value={(form.dietary_restrictions || []).join('，')}
                onChange={(e) =>
                  setForm({
                    ...form,
                    dietary_restrictions: e.target.value
                      .split(/[,，]/)
                      .map((item) => item.trim())
                      .filter(Boolean),
                  })
                }
              />
            </div>
            <div>
              <label className="label">吞咽风险</label>
              <select
                className="input"
                value={form.swallowing_risk || 'none'}
                onChange={(e) => setForm({ ...form, swallowing_risk: e.target.value })}
              >
                <option value="none">无</option>
                <option value="low">低</option>
                <option value="high">高</option>
              </select>
            </div>
            <div>
              <label className="label">在院状态</label>
              <select
                className="input"
                value={form.status || 'active'}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                <option value="active">在院</option>
                <option value="discharged">已出院</option>
                <option value="deceased">已故</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="label">家属可见摘要</label>
              <textarea
                className="input resize-none"
                rows={3}
                value={form.public_summary || ''}
                onChange={(e) => setForm({ ...form, public_summary: e.target.value })}
              />
            </div>
          </div>

          <div className="mt-6 flex justify-end">
            <button className="btn btn-primary" onClick={save} disabled={saving}>
              <Save size={15} />
              {saving ? '保存中…' : '保存档案'}
            </button>
          </div>
        </section>

        <section className="panel h-fit p-5 md:p-6">
          <h2 className="panel-title">健康提示</h2>
          <p className="mt-1 text-xs text-slate-500">敏感信息仅机构内部可见</p>
          <div className="mt-4 space-y-3">
            <div className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
              <div className="text-[10px] tracking-wider text-slate-500">过敏源</div>
              <div className="mt-2 flex flex-wrap gap-1">
                {elder.allergies.length === 0 ? (
                  <span className="text-xs text-slate-600">无记录</span>
                ) : (
                  elder.allergies.map((item) => (
                    <span key={item} className="tag tag-medium">
                      {item}
                    </span>
                  ))
                )}
              </div>
            </div>
            <div className="rounded-xl border border-white/5 bg-white/[0.02] p-3">
              <div className="text-[10px] tracking-wider text-slate-500">饮食禁忌</div>
              <div className="mt-2 flex flex-wrap gap-1">
                {elder.dietary_restrictions.length === 0 ? (
                  <span className="text-xs text-slate-600">无记录</span>
                ) : (
                  elder.dietary_restrictions.map((item) => (
                    <span key={item} className="tag tag-violet">
                      {item}
                    </span>
                  ))
                )}
              </div>
            </div>
            <div className="rounded-xl border border-dashed border-cyan-400/15 p-3 text-[11px] leading-5 text-slate-500">
              本系统为非诊断型辅助工具，档案信息不能替代医嘱。高风险事件需人工复核后处理。
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
