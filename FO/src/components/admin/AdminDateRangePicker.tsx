import { Calendar } from 'lucide-react';

type Props = {
  from: string;
  to: string;
  onFromChange: (v: string) => void;
  onToChange: (v: string) => void;
  onLoad: () => void;
  loading?: boolean;
};

export function defaultDateRange(): { from: string; to: string } {
  const to = new Date();
  const from = new Date();
  from.setDate(from.getDate() - 30);
  return {
    from: from.toISOString().slice(0, 10),
    to: to.toISOString().slice(0, 10),
  };
}

export default function AdminDateRangePicker({
  from,
  to,
  onFromChange,
  onToChange,
  onLoad,
  loading,
}: Props) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs text-gray-500">
        <span className="font-medium uppercase tracking-wide">From</span>
        <div className="relative">
          <Calendar className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
          <input
            type="date"
            value={from}
            onChange={(e) => onFromChange(e.target.value)}
            className="input-field pl-9 text-sm w-40"
          />
        </div>
      </label>
      <label className="flex flex-col gap-1 text-xs text-gray-500">
        <span className="font-medium uppercase tracking-wide">To</span>
        <div className="relative">
          <Calendar className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
          <input
            type="date"
            value={to}
            onChange={(e) => onToChange(e.target.value)}
            className="input-field pl-9 text-sm w-40"
          />
        </div>
      </label>
      <button
        type="button"
        onClick={onLoad}
        disabled={loading || !from || !to}
        className="btn-primary text-sm px-4 py-2 h-[42px]"
      >
        Load
      </button>
    </div>
  );
}
