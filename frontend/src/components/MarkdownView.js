import ReactMarkdown from "react-markdown";

/** Dark-theme markdown renderer used across the Knowledge Base. */
export const MarkdownView = ({ children }) => (
  <ReactMarkdown
    components={{
      h1: (p) => <h1 className="mt-4 font-heading text-xl font-medium text-zinc-100" {...p} />,
      h2: (p) => <h2 className="mt-4 font-heading text-lg font-medium text-zinc-100" {...p} />,
      h3: (p) => <h3 className="mt-3 text-sm font-semibold text-zinc-200" {...p} />,
      p: (p) => <p className="mt-2 text-sm leading-relaxed text-zinc-300" {...p} />,
      ul: (p) => <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-300" {...p} />,
      ol: (p) => <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-zinc-300" {...p} />,
      li: (p) => <li className="leading-relaxed" {...p} />,
      strong: (p) => <strong className="font-semibold text-zinc-100" {...p} />,
      em: (p) => <em className="text-zinc-300" {...p} />,
      a: (p) => <a className="text-emerald-400 underline" target="_blank" rel="noreferrer" {...p} />,
      code: (p) => <code className="rounded bg-white/10 px-1 font-mono-data text-xs text-emerald-300" {...p} />,
      blockquote: (p) => <blockquote className="mt-2 border-l-2 border-emerald-400/40 pl-3 text-sm text-zinc-400" {...p} />,
      hr: () => <hr className="my-4 border-white/10" />,
    }}
  >
    {children || ""}
  </ReactMarkdown>
);
