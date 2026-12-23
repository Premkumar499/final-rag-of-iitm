import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

interface MarkdownAnswerProps {
  content: string
  selectedRanks: number[]
  onCitationClick?: (rank: number) => void
}

function preprocessCitations(text: string): string {
  // Convert inline [1], [2] markers into markdown links using a custom scheme
  // so react-markdown renders them as interactive citation pills.
  return text.replace(/\[(\d+)\](?!\()/g, '[$1](cite:$1)')
}

export function MarkdownAnswer({ content, selectedRanks, onCitationClick }: MarkdownAnswerProps) {
  const processed = preprocessCitations(content)

  return (
    <div className="md-answer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a({ href, children }) {
            if (href?.startsWith('cite:')) {
              const rank = Number(href.replace('cite:', ''))
              const isSelected = selectedRanks.includes(rank)
              return (
                <button
                  type="button"
                  className={`inline-cite ${isSelected ? 'selected' : ''}`}
                  onClick={() => onCitationClick?.(rank)}
                  title={`Jump to source citation [${rank}]`}
                >
                  {children}
                </button>
              )
            }
            return (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            )
          },
          table({ children }) {
            return (
              <div className="md-table-wrap">
                <table>{children}</table>
              </div>
            )
          },
        }}
      >
        {processed}
      </ReactMarkdown>
    </div>
  )
}
