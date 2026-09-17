/** Renders assistant chat text with line breaks, bullets, and *bold* emphasis. */
export function ChatMessageContent({ content }: { content: string }) {
  const lines = content.split('\n');

  return (
    <div className="space-y-1.5 leading-relaxed">
      {lines.map((line, index) => {
        const trimmed = line.trim();
        if (!trimmed) {
          return <div key={index} className="h-1" aria-hidden />;
        }

        const bulletMatch = trimmed.match(/^[•\-\*]\s+(.*)$/);
        if (bulletMatch) {
          return (
            <div key={index} className="flex gap-2 pl-0.5">
              <span className="text-primary-600 dark:text-primary-400 shrink-0">•</span>
              <span>{renderInline(bulletMatch[1])}</span>
            </div>
          );
        }

        return (
          <p key={index} className="m-0">
            {renderInline(trimmed)}
          </p>
        );
      })}
    </div>
  );
}

function renderInline(text: string) {
  const parts = text.split(/(\*\*.+?\*\*|\*.+?\*)/g);
  return parts.map((part, index) => {
    if (
      (part.startsWith('**') && part.endsWith('**') && part.length > 4) ||
      (part.startsWith('*') && part.endsWith('*') && part.length > 2 && !part.startsWith('**'))
    ) {
      const inner = part.startsWith('**') ? part.slice(2, -2) : part.slice(1, -1);
      return (
        <strong key={index} className="font-semibold">
          {inner}
        </strong>
      );
    }
    return <span key={index}>{part}</span>;
  });
}
