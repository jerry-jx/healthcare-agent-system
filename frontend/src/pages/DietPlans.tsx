import { AlertCircle, CheckCircle2, ChefHat, Loader2, Sparkles, UtensilsCrossed } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { DietPlan, Elder, PageData } from '../types'

const mealLabels: Record<string, string> = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '加餐',
}

const reviewMeta: Record<string, { label: string; className: string }> = {
  pending: { label: '待审核', className: 'tag-medium' },
  approved: { label: '已通过', className: 'tag-low' },
  rejected: { label: '已驳回', className: 'tag-high' },
}

export default function DietPlans() {
  const [elders, setElders] = useState<Elder[]>([])
  const [elderId, setElderId] = useState('')
  const [days, setDays] = useState(1)
  const [filterElder, setFilterElder] = useState('')
  const [plans, setPlans] = useState<DietPlan[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } }).then((res) => {
      setElders(res.data.items)
      if (res.data.items[0]) setElderId(res.data.items[0].id)
    })
    loadPlans()
  }, [])

  const loadPlans = async (elderFilter = '') => {
    setLoading(true)
    const { data } = await api.get<PageData<DietPlan>>('/diet-plans', {
      params: { page_size: 20, ...(elderFilter ? { elder_id: elderFilter } : {}) },
    })
    setPlans(data.items)
    setLoading(false)
  }

  const createPlan = async () => {
    if (!elderId) return
    setCreating(true)
    setNotice('')
    setError('')
    try {
      await api.post('/diet-plans', { elder_id: elderId, days })
      const selected = elders.find((elder) => elder.id === elderId)
      setFilterElder(elderId)
      await loadPlans(elderId)
      setNotice(`已为 ${selected?.name ?? '所选老人'} 生成 ${days} 天膳食建议`)
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '生成失败，请确认 LLM 服务配置与知识库状态')
    } finally {
      setCreating(false)
    }
  }

  const changeFilter = (value: string) => {
    setFilterElder(value)
    setNotice('')
    loadPlans(value)
  }

  return (
    <div>
      <PageHeader
        icon={UtensilsCrossed}
        title="膳食建议"
        description="按老人过敏源、饮食禁忌与吞咽风险生成餐单，并做生成后禁忌复核"
        actions={<span className="tag tag-low">双重禁忌校验</span>}
      />

      <div className="panel mb-6 overflow-hidden p-5 md:p-6">
        <div className="pointer-events-none absolute -right-20 -top-20 h-44 w-44 rounded-full bg-emerald-400/10 blur-3xl" />
        <div className="relative flex flex-col gap-4 lg:flex-row lg:items-end">
          <div className="flex-1">
            <div className="eyebrow mb-3 flex items-center gap-2">
              <Sparkles size={12} /> GENERATE PLAN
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
          <div>
            <label className="label">天数</label>
            <input
              type="number"
              min={1}
              max={7}
              className="input w-28"
              value={days}
              onChange={(e) => setDays(Math.min(7, Math.max(1, parseInt(e.target.value) || 1)))}
            />
          </div>
          <button
            onClick={createPlan}
            className="btn btn-primary h-[42px] px-6"
            disabled={creating || !elderId}
          >
            {creating ? <Loader2 size={16} className="animate-spin" /> : <ChefHat size={16} />}
            {creating ? '生成中…' : '生成建议'}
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

      <div className="panel mb-6 flex flex-col gap-3 px-5 py-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="panel-title">膳食方案记录</h2>
          <p className="mt-1 text-xs text-slate-500">当前显示 {plans.length} 条方案</p>
        </div>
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

      <div className="space-y-4">
        {loading ? (
          Array.from({ length: 2 }).map((_, index) => (
            <div key={index} className="h-32 animate-pulse rounded-2xl bg-white/[0.03]" />
          ))
        ) : plans.length === 0 ? (
          <div className="panel flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-emerald-400/20 bg-emerald-400/10 text-emerald-300">
              <UtensilsCrossed size={24} />
            </div>
            <div className="mt-4 text-sm text-slate-300">暂无膳食方案</div>
            <div className="mt-1 text-xs text-slate-500">选择老人后点击「生成建议」创建方案</div>
          </div>
        ) : (
          plans.map((plan) => {
            const review = reviewMeta[plan.review_status] ?? {
              label: plan.review_status,
              className: 'tag-muted',
            }
            return (
              <article key={plan.id} className="panel animate-rise p-5 md:p-6">
                <div className="flex flex-col gap-3 border-b border-white/5 pb-4 md:flex-row md:items-center md:justify-between">
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-400/20 bg-emerald-400/10 text-emerald-300">
                      <UtensilsCrossed size={18} />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-slate-100">
                        {plan.elder_name || '未匹配老人'}
                        <span className="ml-2 font-mono text-[10px] text-slate-500">
                          {plan.plan_days} DAYS
                        </span>
                      </div>
                      <div className="mt-0.5 font-mono text-[10px] text-slate-500">
                        {new Date(plan.created_at).toLocaleString('zh-CN', { hour12: false })}
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {plan.needs_nutritionist && <span className="tag tag-medium">需营养师确认</span>}
                    <span className={`tag ${review.className}`}>{review.label}</span>
                    <span className="tag tag-muted">
                      参考 {Array.isArray(plan.reference_docs) ? plan.reference_docs.length : 0} 篇
                    </span>
                  </div>
                </div>

                <div className="mt-4 space-y-5">
                  {(plan.plan ?? []).map((day) => (
                    <div key={day.day}>
                      <div className="mb-2 flex items-center gap-2">
                        <span className="font-mono text-[10px] tracking-[0.2em] text-cyan-300/80">
                          DAY {day.day}
                        </span>
                        <div className="glass-line flex-1" />
                      </div>
                      <div className="grid gap-2 md:grid-cols-2">
                        {(day.meals ?? []).map((meal, index) => (
                          <div
                            key={`${day.day}-${index}`}
                            className="rounded-xl border border-white/5 bg-white/[0.02] p-3 transition hover:border-cyan-400/20 hover:bg-cyan-400/[0.04]"
                          >
                            <div className="flex items-center justify-between">
                              <span className="text-[11px] font-medium text-cyan-300/80">
                                {mealLabels[meal.meal_type] ?? meal.meal_type}
                              </span>
                              {meal.portion && (
                                <span className="text-[10px] text-slate-500">{meal.portion}</span>
                              )}
                            </div>
                            <div className="mt-1 text-sm font-medium text-slate-100">{meal.name}</div>
                            {meal.ingredients && meal.ingredients.length > 0 && (
                              <div className="mt-2 flex flex-wrap gap-1">
                                {meal.ingredients.map((ingredient) => (
                                  <span
                                    key={ingredient}
                                    className="rounded-md border border-white/5 bg-white/[0.04] px-1.5 py-0.5 text-[10px] text-slate-400"
                                  >
                                    {ingredient}
                                  </span>
                                ))}
                              </div>
                            )}
                            {meal.nutrition_note && (
                              <p className="mt-2 text-[11px] leading-5 text-slate-500">
                                {meal.nutrition_note}
                              </p>
                            )}
                            {meal.warnings && meal.warnings.length > 0 && (
                              <div className="mt-2 flex flex-wrap gap-1">
                                {meal.warnings.map((warning) => (
                                  <span key={warning} className="tag tag-medium">
                                    {warning}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </article>
            )
          })
        )}
      </div>
    </div>
  )
}
