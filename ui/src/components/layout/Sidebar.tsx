import { NavLink } from 'react-router-dom'
import {
  Code2,
  Database,
  Files,
  FlaskConical,
  LayoutDashboard,
  MessageSquare,
  Search,
  Settings,
  X,
} from 'lucide-react'

const navigation = [
  {
    title: 'WORKSPACE',
    items: [
      { name: 'Dashboard', path: '/', icon: LayoutDashboard },
      { name: 'Knowledge Bases', path: '/knowledge-bases', icon: Database },
      { name: 'Documents', path: '/documents', icon: Files },
    ],
  },
  {
    title: 'INTELLIGENCE',
    items: [
      { name: 'AI Chat', path: '/chat', icon: MessageSquare },
      { name: 'Search', path: '/search', icon: Search },
      { name: 'Evaluation Lab', path: '/evaluation', icon: FlaskConical },
    ],
  },
]

interface SidebarProps {
  mobileOpen: boolean
  onMobileClose: () => void
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <>
      <div className="flex h-16 shrink-0 items-center justify-between border-b border-[var(--border)] px-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500/15 text-blue-400">
            <Code2 size={21} />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-wide text-white">
              DevDocs-RAG
            </h1>
            <p className="text-xs text-slate-500">Developer Workspace</p>
          </div>
        </div>
        {onNavigate && (
          <button
            type="button"
            onClick={onNavigate}
            aria-label="Close navigation"
            className="rounded-lg p-2 text-slate-400 transition hover:bg-white/5 hover:text-white"
          >
            <X size={19} />
          </button>
        )}
      </div>

      <nav className="min-h-0 flex-1 space-y-7 overflow-y-auto px-3 py-6">
        {navigation.map((group) => (
          <div key={group.title}>
            <p className="mb-3 px-3 text-[10px] font-semibold tracking-[0.15em] text-slate-500">
              {group.title}
            </p>
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    onClick={onNavigate}
                    end={item.path === '/'}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all ${
                        isActive
                          ? 'bg-blue-500/10 font-medium text-blue-400'
                          : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'
                      }`
                    }
                  >
                    <Icon size={18} strokeWidth={1.8} />
                    {item.name}
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="shrink-0 border-t border-[var(--border)] p-3">
        <NavLink
          to="/settings"
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${
              isActive
                ? 'bg-blue-500/10 text-blue-400'
                : 'text-slate-400 hover:bg-white/5 hover:text-white'
            }`
          }
        >
          <Settings size={18} />
          Settings
        </NavLink>
      </div>
    </>
  )
}

export default function Sidebar({ mobileOpen, onMobileClose }: SidebarProps) {
  return (
    <>
      <aside className="hidden h-full w-64 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] md:flex">
        <SidebarContent />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            onClick={onMobileClose}
            className="absolute inset-0 bg-black/60"
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="relative flex h-full w-64 max-w-[85vw] flex-col border-r border-[var(--border)] bg-[var(--sidebar)] shadow-2xl"
          >
            <SidebarContent onNavigate={onMobileClose} />
          </aside>
        </div>
      )}
    </>
  )
}
