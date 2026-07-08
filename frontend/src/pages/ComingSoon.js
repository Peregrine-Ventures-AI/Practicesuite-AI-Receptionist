export default function ComingSoon({ title, note }) {
  return (
    <div className="flex h-[calc(100vh-64px)] flex-col items-center justify-center px-6">
      <div className="w-full max-w-md rounded-md border border-dashed border-white/15 px-10 py-16 text-center">
        <p className="font-mono-data text-xs uppercase tracking-[0.2em] text-zinc-600">// module unavailable</p>
        <h2 className="mt-4 font-heading text-2xl font-medium tracking-tight text-zinc-200" data-testid="coming-soon-title">
          {title}
        </h2>
        <p className="mt-2 text-sm text-zinc-500">
          {note || "This module is part of an upcoming phase."}
        </p>
      </div>
    </div>
  );
}
