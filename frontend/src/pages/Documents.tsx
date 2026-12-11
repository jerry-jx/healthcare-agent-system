import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { DocumentItem, PageData } from '../types'

export default function Documents() {
  const [docs, setDocs] = useState<DocumentItem[]>([])
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    loadDocs()
  }, [])

  const loadDocs = async () => {
    const { data } = await api.get<PageData<DocumentItem>>('/documents', { params: { page_size: 50 } })
    setDocs(data.items)
  }

  const upload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) return
    const formData = new FormData()
    formData.append('file', file)
    formData.append('title', title || file.name)
    await api.post('/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    setFile(null)
    setTitle('')
    if (inputRef.current) inputRef.current.value = ''
    loadDocs()
  }

  const reindex = async (id: string) => {
    await api.post(`/documents/${id}/reindex`)
    loadDocs()
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">知识库</h1>
      <form onSubmit={upload} className="bg-white p-4 rounded-lg border shadow-sm mb-6">
        <div className="flex gap-4 items-end">
          <div className="flex-1">
            <label className="block text-sm font-medium mb-1">标题</label>
            <input
              className="w-full border rounded px-3 py-2"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="flex-1">
            <label className="block text-sm font-medium mb-1">文件</label>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.docx,.txt,.md"
              className="w-full border rounded px-3 py-2"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </div>
          <button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
            上传
          </button>
        </div>
      </form>

      <div className="bg-white rounded-lg border shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-4 py-3 text-left">标题</th>
              <th className="px-4 py-3 text-left">状态</th>
              <th className="px-4 py-3 text-left">分块数</th>
              <th className="px-4 py-3 text-left">上传时间</th>
              <th className="px-4 py-3 text-left">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {docs.map((doc) => (
              <tr key={doc.id}>
                <td className="px-4 py-3">{doc.title}</td>
                <td className="px-4 py-3">{doc.status}</td>
                <td className="px-4 py-3">{doc.chunk_count}</td>
                <td className="px-4 py-3">{new Date(doc.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">
                  <button
                    onClick={() => reindex(doc.id)}
                    className="text-blue-600 hover:underline text-sm"
                  >
                    重建索引
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
