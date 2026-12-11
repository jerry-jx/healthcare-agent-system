import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { DietPlan, Elder, PageData } from '../types'

export default function DietPlans() {
  const [elders, setElders] = useState<Elder[]>([])
  const [elderId, setElderId] = useState('')
  const [days, setDays] = useState(1)
  const [plans, setPlans] = useState<DietPlan[]>([])

  useEffect(() => {
    api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } }).then((res) => {
      setElders(res.data.items)
      if (res.data.items[0]) setElderId(res.data.items[0].id)
    })
    loadPlans()
  }, [])

  const loadPlans = async () => {
    const { data } = await api.get<PageData<DietPlan>>('/diet-plans', { params: { page_size: 20 } })
    setPlans(data.items)
  }

  const createPlan = async () => {
    if (!elderId) return
    await api.post('/diet-plans', { elder_id: elderId, days })
    loadPlans()
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">膳食建议</h1>
      <div className="bg-white p-4 rounded-lg border shadow-sm mb-6 flex gap-4 items-end">
        <div>
          <label className="block text-sm font-medium mb-1">选择老人</label>
          <select
            className="border rounded px-3 py-2 w-64"
            value={elderId}
            onChange={(e) => setElderId(e.target.value)}
          >
            {elders.map((e) => (
              <option key={e.id} value={e.id}>{e.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">天数</label>
          <input
            type="number"
            min={1}
            max={7}
            className="border rounded px-3 py-2 w-24"
            value={days}
            onChange={(e) => setDays(parseInt(e.target.value))}
          />
        </div>
        <button onClick={createPlan} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
          生成建议
        </button>
      </div>

      <div className="space-y-4">
        {plans.map((plan) => (
          <div key={plan.id} className="bg-white rounded-lg border shadow-sm p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="font-medium">老人 {plan.elder_id}</div>
              <div className="text-sm text-gray-500">{plan.plan_days} 天</div>
            </div>
            {plan.needs_nutritionist && (
              <div className="text-xs text-orange-600 bg-orange-50 px-2 py-1 rounded inline-block mb-2">
                需营养师确认
              </div>
            )}
            <pre className="text-xs bg-gray-50 p-3 rounded overflow-auto max-h-64">
              {JSON.stringify(plan.plan, null, 2)}
            </pre>
          </div>
        ))}
      </div>
    </div>
  )
}
