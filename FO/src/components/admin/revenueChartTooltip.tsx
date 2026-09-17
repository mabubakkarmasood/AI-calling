type DistributionUnit = 'tenants' | 'purchases' | 'currency';

type RevenueTooltipPayloadEntry = {
  name?: unknown;
  value?: unknown;
  payload?: { name?: unknown };
};

/** Minimal props Recharts passes to Tooltip content — kept wide for chart generic compatibility. */
type RevenueTooltipRenderProps = {
  active?: boolean;
  payload?: readonly RevenueTooltipPayloadEntry[];
};

type RevenueDistributionTooltipProps = RevenueTooltipRenderProps & {
  unit?: DistributionUnit;
};

export function RevenueDistributionTooltip({
  active,
  payload,
  unit = 'tenants',
}: RevenueDistributionTooltipProps) {
  if (!active || !payload?.length) return null;

  const item = payload[0];
  const name = String(item?.name ?? item?.payload?.name ?? '');
  const value = Number(item?.value ?? 0);

  let valueText: string;
  if (unit === 'currency') {
    valueText = `$${value.toLocaleString()}`;
  } else {
    valueText = `${value.toLocaleString()} ${unit}`;
  }

  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 shadow-md text-sm pointer-events-none">
      <p className="font-semibold text-gray-900 dark:text-white leading-snug">{name}</p>
      <p className="text-gray-600 dark:text-gray-300 tabular-nums mt-0.5">{valueText}</p>
    </div>
  );
}

export function revenueDistributionTooltipContent(unit: DistributionUnit = 'tenants') {
  return (props: RevenueTooltipRenderProps) => (
    <RevenueDistributionTooltip {...props} unit={unit} />
  );
}
