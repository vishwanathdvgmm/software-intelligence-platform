import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { MarkdownRenderer } from "../components/MarkdownRenderer";

describe("MarkdownRenderer", () => {
  it("renders Markdown headings, bold text, and lists correctly", () => {
    const markdown = "# Title\n\n**Bold Statement**\n\n* Item 1\n* Item 2";
    render(<MarkdownRenderer content={markdown} />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Title");
    expect(screen.getByText("Bold Statement")).toBeInTheDocument();
    expect(screen.getByText("Item 1")).toBeInTheDocument();
    expect(screen.getByText("Item 2")).toBeInTheDocument();
  });

  it("highlights code using highlight.js", () => {
    const codeMarkdown = "```python\ndef hello_world():\n    return 'hello'\n```";
    const { container } = render(<MarkdownRenderer content={codeMarkdown} />);

    expect(container.querySelector(".code-block-wrapper")).toBeInTheDocument();
    expect(container.querySelector(".code-block-lang")).toHaveTextContent("python");
    expect(container.querySelector(".hljs")).toBeInTheDocument();
  });

  it("renders LaTeX math using KaTeX", () => {
    const mathMarkdown = "Inline formula: $E = mc^2$\n\nDisplay formula:\n$$\\int_0^1 x^2 dx$$";
    const { container } = render(<MarkdownRenderer content={mathMarkdown} />);

    expect(container.querySelector(".katex")).toBeInTheDocument();
    expect(container.querySelector(".katex-inline-wrapper")).toBeInTheDocument();
    expect(container.querySelector(".katex-display-wrapper")).toBeInTheDocument();
  });

  it("sanitizes dangerous HTML/XSS using DOMPurify", () => {
    const dangerousMarkdown = "Safe text <script>alert('xss')</script> <img src=x onerror=alert(1) />";
    const { container } = render(<MarkdownRenderer content={dangerousMarkdown} />);

    expect(container.querySelector("script")).toBeNull();
    const img = container.querySelector("img");
    if (img) {
      expect(img.getAttribute("onerror")).toBeNull();
    }
    expect(screen.getByText(/Safe text/i)).toBeInTheDocument();
  });
});
