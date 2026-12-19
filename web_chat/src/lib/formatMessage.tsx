import { Fragment, type ReactNode } from 'react'

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g

function renderInline(line: string, keyPrefix: string): ReactNode[] {
  const parts = line.split(INLINE_TOKEN_RE)
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-foreground">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={key} className="italic text-amber-200/90">
          {part.slice(1, -1)}
        </em>
      )
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={key}
          className="rounded bg-secondary/80 px-1 py-0.5 font-mono text-[0.85em]"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    return <Fragment key={key}>{part}</Fragment>
  })
}

export function formatMessageText(text: string): ReactNode {
  const lines = text.split('\n')
  return lines.map((line, index) => (
    <Fragment key={index}>
      {renderInline(line, String(index))}
      {index < lines.length - 1 ? <br /> : null}
    </Fragment>
  ))
}
