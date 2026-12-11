import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Elder } from '../types'

export default function ElderDetail() {
  const { id } = useParams<{ id: string }>()
  const [elder, setElder] = useState<Elder | null>(null)
  const [form, setForm] = useState<Partial<Elder>>({})

  useEffect(() => {
    if (!id) return
    api.get<Elder>(`/elders/${id}`).then((res) => {
      setElder(res.data)
      setForm(res.data)
    })
  }, [id])

  const save = async () => {
    if (!id) return
    await api.put(`/elders/${id}`, form)
    const { data } = await api.get<Elder>(`/elders/${id}`)
    setElder(data)
    alert('保存成功')
  }

  if (!elder) return <div>加载中...</div>

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">{elder.name} 档案</h1>
      <div className="bg-white rounded-lg border shadow-sm p-6 space-y-4 max-w-2xl">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium mb-1">姓名</label>
            <input
              className="w-full border rounded px-3 py-2"
              value={form.name || ''}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">房间号</label>
            <input
              className="w-full border rounded px-3 py-2"
              value={form.room_no || ''}
              onChange={(e) => setForm({ ...form, room_no: e.target.value })}
            />
          </div>
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">慢病（逗号分隔）</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={(form.chronic_conditions || []).join('，')}
            onChange={(e) => setForm({ ...form, chronic_conditions: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">过敏源（逗号分隔）</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={(form.allergies || []).join('，')}
            onChange={(e) => setForm({ ...form, allergies: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">饮食禁忌（逗号分隔）</label>
          <input
            className="w-full border rounded px-3 py-2"
            value={(form.dietary_restrictions || []).join('，')}
            onChange={(e) => setForm({ ...form, dietary_restrictions: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })}
          />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">吞咽风险</label>
          <select
            className="w-full border rounded px-3 py-2"
            value={form.swallowing_risk || 'none'}
            onChange={(e) => setForm({ ...form, swallowing_risk: e.target.value })}
          >
            <option value="none">无</option>
            <option value="low">低</option>
            <option value="high">高</option>
          </select>
        </div>
        <button onClick={save} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
          保存
        </button>
      </div>
    </div>
  )
}
