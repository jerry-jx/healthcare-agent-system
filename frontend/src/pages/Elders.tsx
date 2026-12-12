import { AlertCircle, Plus, Search, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { Elder, PageData } from '../types'

const emptyForm = {
  elder_no: '',
  name: '',
  gender: 'male',
  room_no: '',
  birth_date: '',
}

function ageOf(birth?: string) {
  if (!birth) return '--'
  const date = new Date(birth)
  if (Number.isNaN(date.getTime())) return '--'
  const now = new Date()
  let age = now.getFullYear() - date.getFullYear()
  if (now.getMonth() < date.getMonth() || (now.getMonth() === date.getMonth() && now.getDate() < date.getDate())) {
    age -= 1
  }
  return age > 0 ? `${age} 岁` : '--'
}

function RiskTag({ level }: { level: string | null }) {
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
  if (level === 'LOW') {
    return (
      <span className="tag tag-low">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
        低风险
      </span>
    )
  }
  return <span className="tag tag-muted">未评估</span>
}

export default function Elders() {
  const [elders, setElders] = useState<Elder[]>([])
  const [loading, setLoading] = useState(true)
  const [keyword, setKeyword] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(emptyForm)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    loadElders()
  }, [])

  const loadElders = async (search = '') => {
    setLoading(true)
    const { data } = await api.get<PageData<Elder>>('/elders', {
      params: { page_size: 100, ...(search ? { keyword: search } : {}) },
    })
    setElders(data.items)
    setLoading(false)
  }

  const search = (e: React.FormEvent) => {
    e.preventDefault()
    loadElders(keyword.trim())
  }

  const createElder = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await api.post('/elders', {
        ...form,
        chronic_conditions: [],
        allergies: [],
        dietary_restrictions: [],
        swallowing_risk: 'none',
      })
      setForm(emptyForm)
      setShowForm(false)
      await loadElders(keyword.trim())
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '创建失败，请检查老人编号与出生日期')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div>
      <PageHeader
        icon={UserRound}
        title="老人档案"
        description="维护在院老人基础档案、慢病与饮食禁忌信息"
        actions={
          <>
            <form onSubmit={search} className="relative">
              <Search
                size={15}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
              <input
                className="input w-52 pl-9 md:w-64"
                placeholder="搜索姓名 / 老人编号"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
              />
            </form>
            <button className="btn btn-primary" onClick={() => setShowForm((value) => !value)}>
              <Plus size={16} />
              新增档案
            </button>
          </>
        }
      />

      {showForm && (
        <form onSubmit={createElder} className="panel animate-rise mb-6 p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="panel-title">新建老人档案</h2>
              <p className="mt-1 text-xs text-slate-500">老人编号在机构内唯一，出生日期用于计算年龄</p>
            </div>
            <span className="tag tag-info">NEW RECORD</span>
          </div>
          {error && (
            <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-300">
              <AlertCircle size={15} />
              {error}
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-5">
            <div>
              <label className="label">姓名</label>
              <input
                className="input"
                placeholder="请输入姓名"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">老人编号</label>
              <input
                className="input"
                placeholder="如 DEMO-004"
                value={form.elder_no}
                onChange={(e) => setForm({ ...form, elder_no: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">性别</label>
              <select
                className="input"
                value={form.gender}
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
                placeholder="如 201"
                value={form.room_no}
                onChange={(e) => setForm({ ...form, room_no: e.target.value })}
              />
            </div>
            <div>
              <label className="label">出生日期</label>
              <input
                type="date"
                className="input"
                value={form.birth_date}
                onChange={(e) => setForm({ ...form, birth_date: e.target.value })}
                required
              />
            </div>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            <button type="button" className="btn btn-ghost" onClick={() => setShowForm(false)}>
              取消
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? '提交中…' : '创建档案'}
            </button>
          </div>
        </form>
      )}

      <div className="panel overflow-hidden">
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="h-14 animate-pulse rounded-xl bg-white/[0.03]" />
            ))}
          </div>
        ) : elders.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-300">
              <UserRound size={24} />
            </div>
            <div className="mt-4 text-sm text-slate-300">暂无老人档案</div>
            <div className="mt-1 text-xs text-slate-500">点击右上角「新增档案」开始录入</div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>老人</th>
                  <th>性别 / 年龄</th>
                  <th>房间</th>
                  <th>风险等级</th>
                  <th className="hidden md:table-cell">慢病</th>
                  <th className="hidden lg:table-cell">过敏</th>
                  <th className="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {elders.map((elder) => (
                  <tr key={elder.id}>
                    <td>
                      <div className="flex items-center gap-3">
                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-cyan-400/20 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 text-xs font-bold text-cyan-100">
                          {elder.name.slice(0, 1)}
                        </div>
                        <div className="min-w-0">
                          <div className="font-semibold text-slate-100">{elder.name}</div>
                          <div className="font-mono text-[10px] text-slate-500">{elder.elder_no}</div>
                        </div>
                      </div>
                    </td>
                    <td>
                      {elder.gender === 'male' ? '男' : elder.gender === 'female' ? '女' : '其他'}
                      <span className="mx-1.5 text-slate-600">·</span>
                      <span className="text-slate-400">{ageOf(elder.birth_date)}</span>
                    </td>
                    <td className="font-mono text-slate-300">{elder.room_no || '--'}</td>
                    <td>
                      <RiskTag level={elder.latest_risk_level} />
                    </td>
                    <td className="hidden max-w-[220px] md:table-cell">
                      <div className="flex flex-wrap gap-1">
                        {elder.chronic_conditions.length === 0 ? (
                          <span className="text-slate-600">--</span>
                        ) : (
                          elder.chronic_conditions.map((item) => (
                            <span key={item} className="tag tag-muted">
                              {item}
                            </span>
                          ))
                        )}
                      </div>
                    </td>
                    <td className="hidden lg:table-cell">
                      {elder.allergies.length === 0 ? (
                        <span className="text-slate-600">--</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {elder.allergies.map((item) => (
                            <span key={item} className="tag tag-medium">
                              {item}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td>
                      <div className="flex items-center justify-end gap-3 text-xs">
                        <Link
                          to={`/elders/${elder.id}`}
                          className="text-cyan-300 transition hover:text-cyan-200"
                        >
                          详情
                        </Link>
                        <Link
                          to={`/elders/${elder.id}/vitals`}
                          className="text-violet-300 transition hover:text-violet-200"
                        >
                          体征
                        </Link>
                      </div>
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
