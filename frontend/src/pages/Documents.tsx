import { AlertCircle, BookOpen, CheckCircle2, FileUp, Loader2, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { DocumentItem, PageData } from '../types'

const statusMeta: Record<string, { label: string; className: string }> = {
  uploaded: { label: '待索引', className: 'tag-medium' },
  indexing: { label: '索引中', className: 'tag-info' },
  indexed: { label: '已索引', className: 'tag-low' },
  failed: { label: '索引失败', className: 'tag-high' },
  disabled: { label: '已停用', className: 'tag-muted' },
}

export default function Documents() {
  const [docs, setDocs] = useState<DocumentItem[]>([])
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [reindexing, setReindexing] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    loadDocs()
  }, [])

  const loadDocs = async () => {
    setLoading(true)
    const { data } = await api.get<PageData<DocumentItem>>('/documents', { params: { page_size: 50 } })
    setDocs(data.items)
    setLoading(false)
  }

  const upload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) {
      setError('请选择需要上传的文件')
      return
    }
    setUploading(true)
    setNotice('')
    setError('')
    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('title', title || file.name)
      await api.post('/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setFile(null)
      setTitle('')
      if (inputRef.current) inputRef.current.value = ''
      await loadDocs()
      setNotice('文档已上传并进入索引队列')
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '上传失败，请检查文件类型与大小')
    } finally {
      setUploading(false)
    }
  }

  const reindex = async (id: string) => {
    setReindexing(id)
    setNotice('')
    setError('')
    try {
      await api.post(`/documents/${id}/reindex`)
      await loadDocs()
      setNotice('已提交重建索引任务')
    } catch (err) {
      const detail = (err as { response?: { data?: { error?: { message?: string } } } }).response
        ?.data?.error?.message
      setError(detail || '重建索引失败')
    } finally {
      setReindexing('')
    }
  }

  return (
    <div>
      <PageHeader
        icon={BookOpen}
        title="知识库"
        description="上传并索引康养服务文档，为智能问答与膳食建议提供检索依据"
        actions={<span className="tag tag-info">{docs.length} 份文档</span>}
      />

      <form onSubmit={upload} className="panel mb-6 p-5 md:p-6">
        <div className="mb-4 flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-violet-400/20 bg-violet-400/10 text-violet-300">
            <FileUp size={15} />
          </div>
          <div>
            <h2 className="panel-title">上传文档</h2>
            <p className="mt-0.5 text-xs text-slate-500">支持 PDF / DOCX / TXT / Markdown 格式</p>
          </div>
        </div>

        {notice && (
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2.5 text-sm text-emerald-300">
            <CheckCircle2 size={15} />
            {notice}
          </div>
        )}
        {error && (
          <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-400/25 bg-rose-500/10 px-3 py-2.5 text-sm text-rose-300">
            <AlertCircle size={15} />
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
          <div>
            <label className="label">文档标题</label>
            <input
              className="input"
              placeholder="留空则使用文件名"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div>
            <label className="label">选择文件</label>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.docx,.txt,.md"
              className="input file:mr-3 file:rounded-md file:border-0 file:bg-cyan-400/15 file:px-3 file:py-1 file:text-xs file:text-cyan-200"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </div>
          <button type="submit" className="btn btn-primary h-[42px]" disabled={uploading}>
            {uploading ? <Loader2 size={15} className="animate-spin" /> : <FileUp size={15} />}
            {uploading ? '上传中…' : '上传文档'}
          </button>
        </div>
      </form>

      <div className="panel overflow-hidden">
        <div className="border-b border-white/5 px-5 py-4">
          <h2 className="panel-title">文档列表</h2>
        </div>
        {loading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <div key={index} className="h-14 animate-pulse rounded-xl bg-white/[0.03]" />
            ))}
          </div>
        ) : docs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-violet-400/20 bg-violet-400/10 text-violet-300">
              <BookOpen size={24} />
            </div>
            <div className="mt-4 text-sm text-slate-300">知识库暂无文档</div>
            <div className="mt-1 text-xs text-slate-500">上传指南类文档后即可用于 RAG 检索</div>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>标题</th>
                  <th>状态</th>
                  <th>分块数</th>
                  <th className="hidden md:table-cell">上传时间</th>
                  <th className="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((doc) => {
                  const meta = statusMeta[doc.status] ?? { label: doc.status, className: 'tag-muted' }
                  return (
                    <tr key={doc.id}>
                      <td>
                        <div className="flex items-center gap-3">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-slate-400">
                            <BookOpen size={14} />
                          </div>
                          <div>
                            <div className="max-w-[360px] truncate font-medium text-slate-100">
                              {doc.title}
                            </div>
                            {doc.error && (
                              <div className="mt-0.5 truncate text-[10px] text-rose-400">
                                {doc.error}
                              </div>
                            )}
                          </div>
                        </div>
                      </td>
                      <td>
                        <span className={`tag ${meta.className}`}>{meta.label}</span>
                      </td>
                      <td className="font-mono text-slate-300">{doc.chunk_count}</td>
                      <td className="hidden whitespace-nowrap font-mono text-[11px] text-slate-500 md:table-cell">
                        {new Date(doc.created_at).toLocaleString('zh-CN', { hour12: false })}
                      </td>
                      <td>
                        <div className="text-right">
                          <button
                            onClick={() => reindex(doc.id)}
                            disabled={reindexing === doc.id}
                            className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/20 bg-cyan-400/5 px-3 py-1.5 text-xs text-cyan-200 transition hover:bg-cyan-400/15 disabled:opacity-50"
                          >
                            <RefreshCw
                              size={12}
                              className={reindexing === doc.id ? 'animate-spin' : ''}
                            />
                            重建索引
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
