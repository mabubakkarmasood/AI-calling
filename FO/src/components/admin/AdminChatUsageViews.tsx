import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export type UsageSummaryRow = {
  label: string;
  tokens: number;
  cost_usd: number;
};

export type DailyUsageRow = {
  date: string;
  total_tokens: number;
  subscription_tokens: number;
  addon_tokens: number;
  cost_usd: number;
};

function fmt$(n: number) {
  return `$${n.toFixed(4)}`;
}

export function UsageSummaryTable({ rows }: { rows: UsageSummaryRow[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-700">
      <table className="min-w-full text-sm">
        <thead className="bg-gray-50 dark:bg-gray-900/40 text-left text-xs uppercase text-gray-500">
          <tr>
            <th className="px-4 py-3">Type</th>
            <th className="px-4 py-3">Tokens used</th>
            <th className="px-4 py-3">OpenAI cost</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
          {rows.map((row) => (
            <tr
              key={row.label}
              className={row.label === 'Total' ? 'bg-amber-50/50 dark:bg-amber-950/20 font-semibold' : ''}
            >
              <td className="px-4 py-3">{row.label}</td>
              <td className="px-4 py-3 tabular-nums">{row.tokens.toLocaleString()}</td>
              <td className="px-4 py-3 tabular-nums">{fmt$(row.cost_usd)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function UsageSummaryChart({ rows }: { rows: UsageSummaryRow[] }) {
  const chartRows = rows.filter((r) => r.label !== 'Total');
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartRows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
          <XAxis dataKey="label" tick={{ fontSize: 12 }} />
          <YAxis yAxisId="tokens" tick={{ fontSize: 11 }} />
          <YAxis yAxisId="cost" orientation="right" tick={{ fontSize: 11 }} tickFormatter={(v) => `$${v}`} />
          <Tooltip
            formatter={(value, name) => {
              const n = Number(value ?? 0);
              return String(name) === 'cost_usd' ? fmt$(n) : n.toLocaleString();
            }}
          />
          <Legend />
          <Bar yAxisId="tokens" dataKey="tokens" name="Tokens" fill="#6366f1" radius={[4, 4, 0, 0]} />
          <Bar yAxisId="cost" dataKey="cost_usd" name="Cost (USD)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DailyUsageChart({ daily }: { daily: DailyUsageRow[] }) {
  if (daily.length === 0) {
    return (
      <p className="text-sm text-gray-500 py-8 text-center">No usage in this date range.</p>
    );
  }
  const data = daily.map((d) => ({
    ...d,
    label: d.date.slice(5),
  }));
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
          <XAxis dataKey="label" tick={{ fontSize: 10 }} />
          <YAxis tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="subscription_tokens" name="Subscription" stackId="a" fill="#6366f1" />
          <Bar dataKey="addon_tokens" name="Addon" stackId="a" fill="#f59e0b" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
