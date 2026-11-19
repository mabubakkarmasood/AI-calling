import {
  Mail,
  MessageCircle,
  MessagesSquare,
  Phone,
  Sparkles,
  Webhook,
} from 'lucide-react';
import { mcpInputs, mcpOutputs } from '../data/homeContent';

const inputIcons = {
  phone: Phone,
  message: MessageCircle,
  chat: MessagesSquare,
  mail: Mail,
  webhook: Webhook,
} as const;

const PILL_H = 24;
const PILL_GAP = 2;
const HUB_H = 78;
/** Space above the input/hub row (title + subtitle + gap). */
const HEAD_ROW_PX = 72;
const ROW_GAP_PX = 4;
/** Nudge input pills down to align with the hub block. */
const INPUT_PAD_PX = 8;
const AGENT_PAD_PX = 2;

function boardHeight(count: number): number {
  return count * PILL_H + (count - 1) * PILL_GAP;
}

function pillCenters(count: number, startPx: number): number[] {
  return Array.from({ length: count }, (_, i) => startPx + i * (PILL_H + PILL_GAP) + PILL_H / 2);
}

function toLayoutPercent(yPx: number, layoutH: number): number {
  return (yPx / layoutH) * 100;
}

/** SVG X anchors (% of layout width) — tuned for 8.25rem | 1fr | 11.875rem grid + 11.5rem hub. */
const PILL_LEFT = 17;
const HUB_LEFT = 35;
const HUB_RIGHT = 58;
const PILL_RIGHT = 75;

/** S-curve from channel pill → hub left edge (wide fan layout). */
function inPath(y: number, hubY: number): string {
  const endY = hubY + (y - hubY) * 0.08;
  return `M ${PILL_LEFT} ${y} C ${PILL_LEFT + 16} ${y}, ${HUB_LEFT - 10} ${endY}, ${HUB_LEFT} ${endY}`;
}

/** S-curve from hub right edge → agent pill (wide fan layout). */
function outPath(y: number, hubY: number): string {
  const startY = hubY + (y - hubY) * 0.08;
  return `M ${HUB_RIGHT} ${startY} C ${HUB_RIGHT + 10} ${startY}, ${PILL_RIGHT - 16} ${y}, ${PILL_RIGHT} ${y}`;
}

export default function McpRouterDiagram() {
  const boardTop = HEAD_ROW_PX + ROW_GAP_PX;
  const inputBlockH = boardHeight(mcpInputs.length);
  const outputBlockH = boardHeight(mcpOutputs.length);
  const inputBottom = boardTop + INPUT_PAD_PX + inputBlockH;
  const outputBottom = AGENT_PAD_PX + outputBlockH;
  /** Match real DOM height so top/bottom lines reach every pill. */
  const layoutH = Math.max(inputBottom, outputBottom, boardTop + HUB_H);

  const inputYs = pillCenters(mcpInputs.length, boardTop + INPUT_PAD_PX).map((y) =>
    toLayoutPercent(y, layoutH),
  );
  const outputYs = pillCenters(mcpOutputs.length, AGENT_PAD_PX).map((y) => toLayoutPercent(y, layoutH));
  const hubYLayout = toLayoutPercent(boardTop + HUB_H / 2, layoutH);

  return (
    <div className="ws-mcp-router">
      <div className="ws-mcp-router__layout">
        <svg viewBox="0 0 100 100" className="ws-mcp-router__svg" preserveAspectRatio="none" aria-hidden>
          <defs>
            <filter id="ws-mcp-line-glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="0.45" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {inputYs.map((y, i) => (
            <path
              key={`ws-mcp-in-${i}`}
              d={inPath(y, hubYLayout)}
              fill="none"
              stroke="#8ab4f8"
              strokeWidth="0.32"
              strokeLinecap="round"
              filter="url(#ws-mcp-line-glow)"
              className="ws-mcp-router__path ws-mcp-router__path--in"
            />
          ))}

          {outputYs.map((y, i) => (
            <path
              key={`ws-mcp-out-${i}`}
              d={outPath(y, hubYLayout)}
              fill="none"
              stroke="#8ab4f8"
              strokeWidth="0.32"
              strokeLinecap="round"
              filter="url(#ws-mcp-line-glow)"
              className="ws-mcp-router__path ws-mcp-router__path--out"
            />
          ))}
        </svg>

        <div className="ws-mcp-router__head">
          <h2 className="text-xl font-bold sm:text-2xl">MCP Server – The Intelligent Router</h2>
          <p className="ws-mcp-router__sub mt-1.5 text-sm sm:text-base">
            One API. Every channel. The right agent. Automatically.
          </p>
        </div>

        <div className="ws-mcp-router__col ws-mcp-router__col--out">
          {mcpOutputs.map((item) => (
            <div key={item.label} className="ws-mcp-router-pill ws-mcp-router-pill--out">
              <span
                className={`ws-mcp-router-pill__avatar${item.photo ? ' ws-mcp-router-pill__avatar--photo' : ''}`}
                style={item.photo ? undefined : { background: item.color }}
              >
                {item.photo ? <img src={item.photo} alt="" /> : item.avatar}
              </span>
              {item.label}
            </div>
          ))}
        </div>

        <div className="ws-mcp-router__board">
          <div className="ws-mcp-router__col ws-mcp-router__col--in">
            {mcpInputs.map((item) => {
              const Icon = inputIcons[item.icon];
              return (
                <div key={item.label} className="ws-mcp-router-pill">
                  <Icon className="h-3 w-3 shrink-0 text-[var(--ws-blue-600)]" strokeWidth={2} />
                  {item.label}
                </div>
              );
            })}
          </div>

          <div className="ws-mcp-router__hub-area">
            <div className="ws-mcp-core">
              <span className="ws-mcp-core__mark">
                <Sparkles className="h-4 w-4" strokeWidth={2} />
              </span>
              <strong>
                ADVANCALL
                <br />
                MCP SERVER
              </strong>
              <small>Route · Understand · Assign</small>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
