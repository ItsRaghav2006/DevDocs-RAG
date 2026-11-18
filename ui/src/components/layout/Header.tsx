
import { useCallback, useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { CircleHelp, Menu, Search } from 'lucide-react'
import api from '../../services/api'

interface HeaderProps {
  onMenuClick: () => void
}

export default function Header({ onMenuClick }: HeaderProps) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const openSearch = useCallback(() => {
    void navigate('/search', { replace: pathname === '/search', state: { focusQuery: true } })
  }, [navigate, pathname])

  useEffect(() => {
    function handleShortcut(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing || event.repeat || event.altKey
        || !(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return
      event.preventDefault()
      openSearch()
    }
    window.addEventListener('keydown', handleShortcut)
    return () => window.removeEventListener('keydown', handleShortcut)
  }, [openSearch])

  return (
    <header className="z-10 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--background)] px-4 sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation"
          aria-haspopup="dialog"
          className="rounded-lg p-2 text-slate-400 transition hover:bg-white/5 hover:text-white md:hidden"
        >
          <Menu size={20} />
        </button>
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-100">
            Developer Workspace
          </p>
          <p className="text-xs text-slate-500">
            Hybrid Search and Cited Q&A
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-4">
        <button
          type="button"
          onClick={openSearch}
          aria-keyshortcuts="Control+K Meta+K"
          className="hidden items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-slate-400 transition hover:text-white sm:flex"
        >
          <Search size={15} className="text-slate-500" />
          <span className="text-xs text-slate-500">
            Search workspace
          </span>
          <kbd className="rounded border border-[var(--border)] px-1.5 py-0.5 text-[10px] text-slate-500">
            Ctrl K
          </kbd>
        </button>

        <a
          href={api.getUri({ url: '/docs' })}
          target="_blank"
          rel="noreferrer"
          aria-label="Help: API documentation (opens in a new tab)"
          title="API documentation"
          className="text-slate-400 transition hover:text-white"
        >
          <CircleHelp size={19} />
        </a>
      </div>
    </header>
  )
}
