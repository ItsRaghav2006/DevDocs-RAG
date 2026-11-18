import Markdown from 'react-markdown'

interface HtmlNode {
  type: string
  tagName?: string
  value?: string
  properties?: Record<string, string | number>
  children?: HtmlNode[]
}

interface AnswerMarkdownProps {
  content: string
  sourceIds: readonly string[]
}

export default function AnswerMarkdown({ content, sourceIds }: AnswerMarkdownProps) {
  function linkCitations(node: HtmlNode): void {
    if (node.tagName === 'a' || node.tagName === 'code' || node.tagName === 'pre') return

    node.children = node.children?.flatMap((child) => {
      if (child.type !== 'text' || !child.value) {
        linkCitations(child)
        return [child]
      }

      const text = child.value
      const parts: HtmlNode[] = []
      let offset = 0
      for (const match of text.matchAll(/\[S(\d+)\]/g)) {
        const number = Number(match[1])
        const id = sourceIds[number - 1]
        if (!id) continue

        if (match.index > offset) {
          parts.push({ type: 'text', value: text.slice(offset, match.index) })
        }
        parts.push({
          type: 'element',
          tagName: 'a',
          properties: { href: '#' + id, dataCitation: number },
          children: [{ type: 'text', value: match[0] }],
        })
        offset = match.index + match[0].length
      }
      if (offset < text.length) parts.push({ type: 'text', value: text.slice(offset) })
      return parts
    })
  }

  return (
    <div className="min-w-0 space-y-3 break-words text-sm leading-6 text-slate-200
      [&_h1]:text-lg [&_h2]:text-base [&_:is(h1,h2,h3,h4,h5,h6)]:font-semibold
      [&_ul]:list-disc [&_ol]:list-decimal [&_:is(ul,ol)]:pl-6
      [&_blockquote]:border-l-2 [&_blockquote]:border-slate-600 [&_blockquote]:pl-3
      [&_code]:rounded [&_code]:bg-black/25 [&_code]:px-1 [&_code]:text-blue-200
      [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-black/25 [&_pre]:p-3
      [&_pre_code]:bg-transparent [&_pre_code]:p-0">
      <Markdown
        skipHtml
        disallowedElements={['img']}
        rehypePlugins={[() => linkCitations]}
        components={{
          a: ({ href, node, children }) => {
            const number = node?.properties.dataCitation
            const id = typeof number === 'number' ? sourceIds[number - 1] : undefined
            if (!href) return <span>{children}</span>
            return (
              <a
                href={href}
                aria-label={id ? `Go to source S${number}` : undefined}
                className="rounded-sm font-medium text-blue-300 underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-blue-400"
                onClick={id ? (event) => {
                  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
                  const card = document.getElementById(id)
                  if (!(card instanceof HTMLDetailsElement)) return
                  event.preventDefault()
                  card.open = true
                  const summary = card.querySelector('summary')
                  summary?.focus({ preventScroll: true })
                  card.scrollIntoView({ block: 'nearest' })
                } : undefined}
              >
                {children}
              </a>
            )
          },
        }}
      >
        {content}
      </Markdown>
    </div>
  )
}
