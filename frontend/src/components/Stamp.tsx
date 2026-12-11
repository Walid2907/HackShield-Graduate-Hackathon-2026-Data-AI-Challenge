import type { Tone } from "@/lib/labels";

export function Stamp({
  text,
  tone,
  arrive = false,
  className = "",
}: {
  text: string;
  tone: Tone;
  arrive?: boolean;
  className?: string;
}) {
  return (
    <span data-tone={tone} className={`stamp ${arrive ? "stamp-arrive" : ""} ${className}`}>
      {text}
    </span>
  );
}
