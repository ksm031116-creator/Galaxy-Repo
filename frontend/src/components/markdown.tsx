import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * 변환된 글을 Markdown 으로 보여 준다. 원문 속 HTML 은 그리지 않는다(skipHtml).
 * 위험한 주소(javascript: 등)는 react-markdown 기본 규칙이 걸러 낸다. 링크는 새 창에서 연다.
 */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="prose-doc">
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children: c }) => (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {c}
            </a>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
