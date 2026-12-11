import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { AlertEvent, PageData } from '../types'

export default function Alerts() {
  const [alerts, setAlerts] = useState<AlertEvent[]>([])
  const [comment, setComment] = useState('')
  const [selected, setSelected] = useState<AlertEvent | null>(null)

  useEffect(() => {
    loadAlerts()
  }, [])

  const loadAlerts = async () => {
    const { data } = await api.get<PageData<AlertEvent>>('/alerts', { params: { page_size: 50 } })
    setAlerts(data.items)
  }

  const review = async (action: 'approve' | 'reject') => {
    if (!selected) return
    await api.post(`/alerts/${selected.id}/review`, { action, comment })
    setSelected(null)
    setComment('')
    loadAlerts()
  }

  const statusClass = (status: string) => {
    if (status === 'PENDING_REVIEW') return 'bg-yellow-100 text-yellow-700'
    if (status === 'APPROVED') return 'bg-blue-100 text-blue-700'
    if (status === 'NOTIFIED') return 'bg-green-100 text-green-700'
    return 'bg-gray-100 text-gray-700'
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">高风险事件</h1>
      <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left">事件编号</th>
              <th className="px-4 py-3 text-left">老人</th>
              <th className="px-4 py-3 text-left">摘要</th>
              <th className="px-4 py-3 text-left">状态</th>
              <th className="px-4 py-3 text-left">时间</th>
              <th className="px-4 py-3 text-left">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {alerts.map((alert) => (
              <tr key={alert.id}>
                <td className="px-4 py-3">{alert.alert_no}</td>
                <td className="px-4 py-3">{alert.elder_name || alert.elder_id}</td>
                <td className="px-4 py-3">{alert.risk_summary}</td>
                <td className="px-4 py-3">
                  <span className={`px-2 py-1 rounded text-xs font-medium ${statusClass(alert.status)}`}>
                    {alert.status}
                  </span>
                </td>
                <td className="px-4 py-3">{new Date(alert.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">
                  {alert.status === 'PENDING_REVIEW' ? (
                    <button
                      onClick={() => setSelected(alert)}
                      className="text-blue-600 hover:underline text-sm"
                    >
                      复核
                    </button>
                  ) : (
                    '-'
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg p-6 w-full max-w-md">
            <h2 className="text-lg font-bold mb-2">复核 {selected.alert_no}</h2>
            <p className="text-sm text-gray-600 mb-4">{selected.risk_summary}</p>
            <textarea
              className="w-full border rounded px-3 py-2 mb-4"
              rows={3}
              placeholder="复核意见"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setSelected(null)} className="px-4 py-2 border rounded hover:bg-gray-50">
                取消
              </button>
              <button onClick={() => review('reject')} className="px-4 py-2 border rounded text-red-600 hover:bg-red-50">
                驳回
              </button>
              <button onClick={() => review('approve')} className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700">
                批准
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
