import { useMemo } from "react";
import { Marked } from "marked";
import hljs from "highlight.js";
import katex from "katex";
import DOMPurify from "dompurify";
import "highlight.js/styles/atom-one-dark.css";
import "katex/dist/katex.min.css";

interface MarkdownRendererProps {
  content: string;
  className?: string;
}

// Configure Marked with Highlight.js code highlighting
const marked = new Marked({
  gfm: true,
  breaks: true,
});

marked.use({
  renderer: {
    code({ text, lang }: { text: string; lang?: string }) {
      const language = lang && hljs.getLanguage(lang) ? lang : undefined;
      let highlighted = "";
      try {
        highlighted = language
          ? hljs.highlight(text, { language, ignoreIllegals: true }).value
          : hljs.highlightAuto(text).value;
      } catch {
        highlighted = text;
      }
      const displayLang = language || "code";
      return `<div class="code-block-wrapper">
        <div class="code-block-header">
          <span class="code-block-lang">${displayLang}</span>
        </div>
        <pre><code class="hljs language-${displayLang}">${highlighted}</code></pre>
      </div>`;
    },
  },
});

/**
 * Pre-processes LaTeX math expressions using KaTeX,
 * protecting backticked code blocks from accidental math replacement.
 */
function renderMath(content: string): string {
  if (!content) return "";

  // 1. Stash code blocks and inline code
  const codeBlocks: string[] = [];
  const withCodePlaceholders = content.replace(/(```[\s\S]*?```|`[^`\n]+?`)/g, (match) => {
    codeBlocks.push(match);
    return `@@@SIP_CODE_${codeBlocks.length - 1}@@@`;
  });

  // 2. Block/Display math ($$ ... $$ and \[ ... \])
  let processed = withCodePlaceholders.replace(/\$\$([\s\S]+?)\$\$/g, (_, math) => {
    try {
      return `<div class="katex-display-wrapper">${katex.renderToString(math.trim(), {
        displayMode: true,
        throwOnError: false,
      })}</div>`;
    } catch {
      return `$$${math}$$`;
    }
  });

  processed = processed.replace(/\\\[([\s\S]+?)\\\]/g, (_, math) => {
    try {
      return `<div class="katex-display-wrapper">${katex.renderToString(math.trim(), {
        displayMode: true,
        throwOnError: false,
      })}</div>`;
    } catch {
      return `\\[${math}\\]`;
    }
  });

  // 3. Inline math ($ ... $ and \( ... \])
  // Negative lookbehind/lookahead ensures we don't accidentally match $$
  processed = processed.replace(/(?<!\$)\$(?!\$)([^\$\n]+?)(?<!\$)\$(?!\$)/g, (_, math) => {
    try {
      return `<span class="katex-inline-wrapper">${katex.renderToString(math.trim(), {
        displayMode: false,
        throwOnError: false,
      })}</span>`;
    } catch {
      return `$${math}$`;
    }
  });

  processed = processed.replace(/\\\(([\s\S]+?)\\\)/g, (_, math) => {
    try {
      return `<span class="katex-inline-wrapper">${katex.renderToString(math.trim(), {
        displayMode: false,
        throwOnError: false,
      })}</span>`;
    } catch {
      return `\\(${math}\\)`;
    }
  });

  // 4. Restore code blocks
  processed = processed.replace(/@@@SIP_CODE_(\d+)@@@/g, (_, index) => {
    return codeBlocks[parseInt(index, 10)] || "";
  });

  return processed;
}

export function MarkdownRenderer({ content, className = "" }: MarkdownRendererProps) {
  const sanitizedHtml = useMemo(() => {
    if (!content) return "";

    // 1. Process KaTeX math
    const withMath = renderMath(content);

    // 2. Parse Markdown with Marked.js + Highlight.js
    const rawHtml = marked.parse(withMath, { async: false }) as string;

    // 3. Sanitize with DOMPurify (allowing KaTeX SVG & MathML tags)
    return DOMPurify.sanitize(rawHtml, {
      ADD_TAGS: [
        "math",
        "semantics",
        "mrow",
        "mi",
        "mo",
        "mn",
        "msup",
        "msub",
        "mfrac",
        "msqrt",
        "mroot",
        "mtable",
        "mtr",
        "mtd",
        "mtext",
        "annotation",
        "svg",
        "path",
        "g",
      ],
      ADD_ATTR: ["display", "xmlns", "viewBox", "d", "fill", "stroke", "stroke-width"],
    });
  }, [content]);

  return (
    <div
      className={`markdown-content ${className}`}
      dangerouslySetInnerHTML={{ __html: sanitizedHtml }}
    />
  );
}
