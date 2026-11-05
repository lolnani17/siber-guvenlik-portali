/** Horizontal share bar; the value is always printed next to it, so color is never the only cue. */
export function Bar({ ratio, emphasis = false }: { ratio: number; emphasis?: boolean }) {
  return (
    <span className="block h-2 w-full rounded bg-[#eef0f3]" aria-hidden>
      <span
        className={`block h-2 rounded ${emphasis ? "bg-accent" : "bg-[#9aa1ad]"}`}
        style={{ width: `${Math.round(Math.min(Math.max(ratio, 0), 1) * 100)}%` }}
      />
    </span>
  );
}
