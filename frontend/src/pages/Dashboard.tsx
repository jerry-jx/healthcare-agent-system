import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { AlertEvent } from '../types'

export default function Dashboard() {
  const [stats, setStats] = useState({ elders: 0, assessments: 0, pendingAlerts: 0 })
  const [recentAlerts, setRecentAlerts] = useState<AlertEvent[]>([])

  useEffect(() => {
    async function load() {
      const [eldersRes, assessRes, alertRes] = await Promise.all([
        api.get('/elders', { params: { page_size: 1 } }),
        api.get('/assessments', { params: { page_size: 1 } }),
        api.get('/alerts', { params: { page_size: 5, status: 'PENDING_REVIEW' } }),
      ])
      setStats({
        elders: eldersRes.data.meta?.total || 0,
        assessments: assessRes.data.meta?.total || 0,
        pendingAlerts: alertRes.data.meta?.total || 0,
      })
      setRecentAlerts(alertRes.data.items || [])
    }
    load()
  }, [])

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">工作台</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
        <Link to="/elders" className="bg-white p-6 rounded-lg shadow-sm border hover:shadow">
          <div className="text-sm text-gray-500">在院老人</div>
          <div className="text-3xl font-bold mt-2">{stats.elders}</div>
        </Link>
        <Link to="/assessments" className="bg-white p-6 rounded-lg shadow-sm border hover:shadow">
          <div className="text-sm text-gray-500">健康评估</div>
          <div className="text-3xl font-bold mt-2">{stats.assessments}</div>
        </Link>
        <Link to="/alerts" className="bg-white p-6 rounded-lg shadow-sm border hover:shadow">
          <div className="text-sm text-gray-500">待复核高风险事件</div>
          <div className="text-3xl font-bold mt-2 text-red-600">{stats.pendingAlerts}</div>
        </Link>
      </div>

      <div className="bg-white rounded-lg shadow-sm border p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-bold text-lg">待复核事件</h2>
          <Link to="/alerts" className="text-sm text-blue-600 hover:underline">查看全部</Link>
        </div>
        {recentAlerts.length === 0 ? (
          <div className="text-gray-500">暂无待复核事件</div>
        ) : (
          <ul className="divide-y">
            {recentAlerts.map((alert) => (
              <li key={alert.id} className="py-3 flex justify-between items-center">
                <div>
                  <div className="font-medium">{alert.alert_no}</div>
                  <div className="text-sm text-gray-500">{alert.risk_summary}</div>
                </div>
                <span className="px-2 py-1 text-xs rounded bg-yellow-100 text-yellow-800">
                  {alert.status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
