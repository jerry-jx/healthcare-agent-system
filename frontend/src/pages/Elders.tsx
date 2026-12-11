import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { Elder, PageData } from '../types'

export default function Elders() {
  const [elders, setElders] = useState<Elder[]>([])
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState({ name: '', gender: 'male', room_no: '', birth_date: '' })

  useEffect(() => {
    loadElders()
  }, [])

  const loadElders = async () => {
    setLoading(true)
    const { data } = await api.get<PageData<Elder>>('/elders', { params: { page_size: 100 } })
    setElders(data.items)
    setLoading(false)
  }

  const createElder = async (e: React.FormEvent) => {
    e.preventDefault()
    await api.post('/elders', {
      ...form,
      chronic_conditions: [],
      allergies: [],
      dietary_restrictions: [],
      swallowing_risk: 'none',
    })
    setForm({ name: '', gender: 'male', room_no: '', birth_date: '' })
    loadElders()
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">老人档案</h1>
      <form onSubmit={createElder} className="bg-white p-4 rounded-lg border shadow-sm mb-6">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
          <input
            placeholder="姓名"
            className="border rounded px-3 py-2"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            required
          />
          <select
            className="border rounded px-3 py-2"
            value={form.gender}
            onChange={(e) => setForm({ ...form, gender: e.target.value })}
          >
            <option value="male">男</option>
            <option value="female">女</option>
          </select>
          <input
            placeholder="房间号"
            className="border rounded px-3 py-2"
            value={form.room_no}
            onChange={(e) => setForm({ ...form, room_no: e.target.value })}
          />
          <input
            type="date"
            placeholder="出生日期"
            className="border rounded px-3 py-2"
            value={form.birth_date}
            onChange={(e) => setForm({ ...form, birth_date: e.target.value })}
          />
          <button type="submit" className="bg-blue-600 text-white rounded px-4 py-2 hover:bg-blue-700">
            新增老人
          </button>
        </div>
      </form>

      {loading ? (
        <div>加载中...</div>
      ) : (
        <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-4 py-3 text-left">姓名</th>
                <th className="px-4 py-3 text-left">性别</th>
                <th className="px-4 py-3 text-left">房间</th>
                <th className="px-4 py-3 text-left">慢病</th>
                <th className="px-4 py-3 text-left">过敏</th>
                <th className="px-4 py-3 text-left">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {elders.map((elder) => (
                <tr key={elder.id}>
                  <td className="px-4 py-3">{elder.name}</td>
                  <td className="px-4 py-3">{elder.gender === 'male' ? '男' : '女'}</td>
                  <td className="px-4 py-3">{elder.room_no}</td>
                  <td className="px-4 py-3">{elder.chronic_conditions.join('、') || '-'}</td>
                  <td className="px-4 py-3">{elder.allergies.join('、') || '-'}</td>
                  <td className="px-4 py-3 space-x-2">
                    <Link to={`/elders/${elder.id}`} className="text-blue-600 hover:underline">详情</Link>
                    <Link to={`/elders/${elder.id}/vitals`} className="text-blue-600 hover:underline">体征</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
