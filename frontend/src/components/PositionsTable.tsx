import { changeClass, formatCurrency, formatPercent, formatPrice, formatQuantity, formatSignedCurrency } from "@/lib/format";
import type { Position } from "@/lib/types";

export interface PositionsTableProps {
  positions: Position[]; // live positions
  onSelect?: (ticker: string) => void;
}

export default function PositionsTable({ positions, onSelect }: PositionsTableProps) {
  return (
    <section className="panel h-full">
      <div className="panel-title">
        <span>Positions</span>
        <span className="font-mono normal-case tracking-normal">{positions.length}</span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table data-testid="positions-table" className="w-full font-mono tabular text-xs">
          <thead className="sticky top-0 bg-terminal-panel text-[10px] uppercase tracking-wider text-terminal-muted">
            <tr>
              <th className="px-3 py-1 text-left font-medium">Ticker</th>
              <th className="px-2 py-1 text-right font-medium">Qty</th>
              <th className="px-2 py-1 text-right font-medium">Avg Cost</th>
              <th className="px-2 py-1 text-right font-medium">Price</th>
              <th className="px-2 py-1 text-right font-medium">Value</th>
              <th className="px-2 py-1 text-right font-medium">Unrl P&amp;L</th>
              <th className="px-3 py-1 text-right font-medium">%</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-t border-terminal-border/50 hover:bg-terminal-raised"
              >
                <td className="px-3 py-1 font-semibold">{p.ticker}</td>
                <td className="px-2 py-1 text-right" data-testid={`position-qty-${p.ticker}`}>
                  {formatQuantity(p.quantity)}
                </td>
                <td className="px-2 py-1 text-right">{formatPrice(p.avg_cost)}</td>
                <td className="px-2 py-1 text-right">{formatPrice(p.current_price)}</td>
                <td className="px-2 py-1 text-right">{formatCurrency(p.market_value)}</td>
                <td className={`px-2 py-1 text-right ${changeClass(p.unrealized_pnl)}`}>
                  {formatSignedCurrency(p.unrealized_pnl)}
                </td>
                <td className={`px-3 py-1 text-right ${changeClass(p.pnl_percent)}`}>{formatPercent(p.pnl_percent)}</td>
              </tr>
            ))}
            {positions.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-4 text-center font-sans text-terminal-muted">
                  No open positions. Use the trade bar to buy.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
