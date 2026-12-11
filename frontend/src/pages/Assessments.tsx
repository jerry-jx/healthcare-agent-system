import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Elder, HealthAssessment, PageData } from '../types'

export default function Assessments() {
  const [elders, setElders] = useState<Elder[]>([])
  const [elderId, setElderId] = useState('')
  const [assessments, setAssessments] = useState<HealthAssessment[]>([])

  useEffect(() => {
    api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } }).then((res) => {
      setElders(res.data.items)
      if (res.data.items[0]) setElderId(res.data.items[0].id)
    })
    loadAssessments()
  }, [])

  const loadAssessments = async () => {
    const { data } = await api.get<PageData<HealthAssessment>>('/assessments', { params: { page_size: 20 } })
    setAssessments(data.items)
  }

  const runAssessment = async () => {
    if (!elderId) return
    await api.post('/assessments', { elder_id: elderId })
    loadAssessments()
  }

  const levelClass = (level: string) => {
    if (level === 'HIGH') return 'bg-red-100 text-red-700'
    if (level === 'MEDIUM') return 'bg-yellow-100 text-yellow-700'
    return 'bg-green-100 text-green-700'
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">健康评估</h1>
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
        <button onClick={runAssessment} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
          执行评估
        </button>
      </div>

      <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left">时间</th>
              <th className="px-4 py-3 text-left">老人</th>
              <th className="px-4 py-3 text-left">风险等级</th>
              <th className="px-4 py-3 text-left">摘要</th>
              <th className="px-4 py-3 text-left">需复核</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {assessments.map((a) => (
              <tr key={a.id}>
                <td className="px-4 py-3">{new Date(a.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">{a.elder_id}</td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-1 rounded text-xs font-medium ${levelClass(a.risk_level)}`}>
                    {a.risk_level}
                  </span>
                </td>
                <td className="px-4 py-3">{a.risk_summary}</td>
                <td className="px-4 py-3">{a.need_review ? '是' : '否'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
