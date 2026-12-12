import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: string
  icon?: LucideIcon
  actions?: ReactNode
}

export default function PageHeader({ title, description, icon: Icon, actions }: PageHeaderProps) {
  return (
    <div className="animate-rise mb-6 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div className="flex items-center gap-4">
        {Icon && (
          <div className="relative flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-cyan-400/20 bg-gradient-to-br from-cyan-500/20 via-blue-500/10 to-violet-500/20 text-cyan-200 shadow-[0_0_30px_-10px_rgba(34,211,238,0.8)]">
            <Icon size={22} />
          </div>
        )}
        <div>
          <div className="eyebrow">HEALTHCARE INTELLIGENCE</div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-white md:text-[28px]">
            {title}
          </h1>
          {description && <p className="mt-1 text-sm text-slate-400">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </div>
  )
}
