import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { VitalSign } from '../types'

export default function Vitals() {
  const { id } = useParams<{ id: string }>()
  const [vitals, setVitals] = useState<VitalSign[]>([])
  const [form, setForm] = useState<Partial<VitalSign>>({})

  useEffect(() => {
    if (!id) return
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
    await api.post(`/elders/${id}/vitals`, form)
    setForm({})
    loadVitals()
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">体征录入</h1>
      <form onSubmit={submit} className="bg-white p-4 rounded-lg border shadow-sm mb-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[
            ['systolic', '收缩压'],
            ['diastolic', '舒张压'],
            ['heart_rate', '心率'],
            ['blood_sugar', '血糖'],
            ['spo2', '血氧'],
            ['temperature', '体温'],
            ['weight', '体重'],
          ].map(([key, label]) => (
            <div key={key}>
              <label className="block text-sm font-medium mb-1">{label}</label>
              <input
                type="number"
                step="0.1"
                className="w-full border rounded px-3 py-2"
                value={(form as Record<string, number | undefined>)[key] ?? ''}
                onChange={(e) => setForm({ ...form, [key]: e.target.value ? parseFloat(e.target.value) : undefined })}
              />
            </div>
          ))}
          <div className="flex items-end">
            <button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
              录入
            </button>
          </div>
        </div>
      </form>

      <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left">时间</th>
              <th className="px-4 py-3 text-left">血压</th>
              <th className="px-4 py-3 text-left">心率</th>
              <th className="px-4 py-3 text-left">血糖</th>
              <th className="px-4 py-3 text-left">血氧</th>
              <th className="px-4 py-3 text-left">体温</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {vitals.map((v) => (
              <tr key={v.id}>
                <td className="px-4 py-3">{new Date(v.measured_at).toLocaleString()}</td>
                <td className="px-4 py-3">{v.systolic && v.diastolic ? `${v.systolic}/${v.diastolic}` : '-'}</td>
                <td className="px-4 py-3">{v.heart_rate ?? '-'}</td>
                <td className="px-4 py-3">{v.blood_sugar ?? '-'}</td>
                <td className="px-4 py-3">{v.spo2 ?? '-'}</td>
                <td className="px-4 py-3">{v.temperature ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
