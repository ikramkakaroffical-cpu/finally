import { changeClass, formatCurrency, formatSignedCurrency } from "@/lib/format";
import type { ConnectionStatus } from "@/lib/types";

const STATUS_STYLE: Record<ConnectionStatus, { color: string; label: string }> = {
  connected: { color: "bg-green-500", label: "Live" },
  connecting: { color: "bg-yellow-400", label: "Connecting" },
  reconnecting: { color: "bg-yellow-400", label: "Reconnecting" },
  disconnected: { color: "bg-red-500", label: "Disconnected" },
};

export interface HeaderProps {
  totalValue: number | null;
  cash: number | null;
  unrealizedPnl: number | null;
  status: ConnectionStatus;
}

export default function Header({ totalValue, cash, unrealizedPnl, status }: HeaderProps) {
  const s = STATUS_STYLE[status];
  return (
    <header className="flex items-center justify-between gap-6 border-b border-terminal-border bg-terminal-panel px-4 py-2">
      <div className="flex items-baseline gap-2">
        <span className="font-mono text-lg font-bold tracking-tight text-accent">FinAlly</span>
        <span className="hidden text-[11px] uppercase tracking-widest text-terminal-muted sm:inline">
          AI Trading Workstation
        </span>
      </div>

      <div className="flex items-center gap-6 font-mono tabular">
        <Stat label="Portfolio">
          <span data-testid="total-value" className="text-base font-semibold text-terminal-text">
            {formatCurrency(totalValue)}
          </span>
        </Stat>
        <Stat label="Unrealized P&L">
          <span data-testid="unrealized-pnl" className={changeClass(unrealizedPnl)}>
            {formatSignedCurrency(unrealizedPnl)}
          </span>
        </Stat>
        <Stat label="Cash">
          <span data-testid="cash-balance" className="text-terminal-text">
            {formatCurrency(cash)}
          </span>
        </Stat>
        <div
          data-testid="connection-status"
          data-status={status}
          title={`Price stream: ${s.label}`}
          className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-terminal-muted"
        >
          <span className={`inline-block h-2.5 w-2.5 rounded-full ${s.color}`} aria-hidden />
          <span>{s.label}</span>
        </div>
      </div>
    </header>
  );
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col items-end leading-tight">
      <span className="text-[10px] uppercase tracking-wider text-terminal-muted">{label}</span>
      {children}
    </div>
  );
}
