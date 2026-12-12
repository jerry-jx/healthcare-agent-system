import { Bot, Loader2, Send, Sparkles, Trash2, User } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import PageHeader from '../components/PageHeader'
import type { ChatMessage } from '../types'

const suggestions = [
  '评估张桂英的健康风险',
  '查询社区居家养老服务申请流程',
  '为李建国生成一天膳食建议',
  '高血压老人护理注意事项',
]

interface ChatResponse {
  data: {
    session_id: string
    answer: string
    intent?: string
    citations?: unknown[]
    requires_human?: boolean
  }
}

export default function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const send = async (text?: string) => {
    const content = (text ?? input).trim()
    if (!content || loading) return
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, userMsg])
    setInput('')
    setLoading(true)

    try {
      const { data } = await api.post<ChatResponse>('/chat', {
        message: content,
        ...(sessionId ? { session_id: sessionId } : {}),
      })
      const payload = data.data
      setSessionId(payload.session_id)
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: payload.answer || '抱歉，本次未生成有效回复。',
          created_at: new Date().toISOString(),
        },
      ])
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          content: '对话服务暂时不可用，请稍后重试或检查 LLM 服务配置。',
          created_at: new Date().toISOString(),
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  const clear = () => {
    setMessages([])
    setSessionId(null)
  }

  return (
    <div className="flex h-[calc(100vh-220px)] min-h-[560px] flex-col">
      <PageHeader
        icon={Bot}
        title="智能助手"
        description="LangGraph 意图识别 · RAG 知识增强 · 高风险事件人工审批"
        actions={
          <button className="btn btn-ghost" onClick={clear} disabled={messages.length === 0}>
            <Trash2 size={15} />
            清空会话
          </button>
        }
      />

      <div className="panel flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-3">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <span className="glow-dot" />
            AI COPILOT ONLINE
          </div>
          <span className="font-mono text-[10px] tracking-wider text-slate-600">
            {sessionId ? `SESSION ${sessionId.slice(0, 8).toUpperCase()}` : 'NEW SESSION'}
          </span>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 md:p-6">
          {messages.length === 0 && !loading && (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="relative flex h-28 w-28 items-center justify-center">
                <div className="absolute inset-0 animate-spin-slow rounded-full border border-cyan-400/20" />
                <div className="absolute inset-3 animate-spin-slower rounded-full border border-dashed border-violet-400/25" />
                <div className="relative flex h-16 w-16 items-center justify-center rounded-full border border-cyan-300/40 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 shadow-[0_0_50px_-10px_rgba(34,211,238,0.8)]">
                  <Bot size={26} className="text-cyan-200" />
                </div>
              </div>
              <div className="mt-5 text-sm font-medium text-slate-200">
                你好，我是康养智能助手
              </div>
              <p className="mt-1 max-w-md text-xs leading-5 text-slate-500">
                我可以协助完成健康风险评估、膳食建议与康养政策问答。涉及高风险事件时会转人工复核。
              </p>
              <div className="mt-5 flex max-w-lg flex-wrap justify-center gap-2">
                {suggestions.map((item) => (
                  <button
                    key={item}
                    onClick={() => send(item)}
                    className="rounded-full border border-cyan-400/15 bg-cyan-400/5 px-3 py-1.5 text-[11px] text-cyan-200/80 transition hover:border-cyan-400/40 hover:bg-cyan-400/10"
                  >
                    <Sparkles size={10} className="mr-1 inline" />
                    {item}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              {message.role === 'assistant' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-cyan-400/25 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 text-cyan-200">
                  <Bot size={15} />
                </div>
              )}
              <div
                className={`max-w-[78%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-6 ${
                  message.role === 'user'
                    ? 'rounded-br-md bg-gradient-to-br from-cyan-500/80 to-blue-600/80 text-white shadow-[0_10px_30px_-14px_rgba(34,211,238,0.8)]'
                    : 'rounded-bl-md border border-white/5 bg-white/[0.04] text-slate-200'
                }`}
              >
                {message.content}
              </div>
              {message.role === 'user' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-violet-400/25 bg-violet-400/10 text-violet-200">
                  <User size={15} />
                </div>
              )}
            </div>
          ))}

          {loading && (
            <div className="flex gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-cyan-400/25 bg-gradient-to-br from-cyan-500/20 to-violet-500/20 text-cyan-200">
                <Bot size={15} />
              </div>
              <div className="flex items-center gap-2 rounded-2xl rounded-bl-md border border-white/5 bg-white/[0.04] px-4 py-3 text-sm text-slate-400">
                <Loader2 size={14} className="animate-spin text-cyan-300" />
                正在分析意图、检索知识与生成回答…
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div className="border-t border-white/5 p-4">
          <div className="flex items-end gap-2">
            <input
              className="input flex-1"
              placeholder="输入需求，例如：评估张桂英的健康风险"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send()
                }
              }}
            />
            <button
              onClick={() => send()}
              disabled={loading || !input.trim()}
              className="btn btn-primary h-[42px] px-5"
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              发送
            </button>
          </div>
          <div className="mt-2 text-center text-[10px] text-slate-600">
            回复由 AI 生成，仅作为康养服务辅助参考，不构成医疗诊断或处方建议
          </div>
        </div>
      </div>
    </div>
  )
}
