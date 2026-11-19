import { Fragment, useEffect, useState } from 'react';
import { Check, Loader2, X } from 'lucide-react';
import {
  fetchPricingCompare,
  type PricingComparePayload,
} from '../lib/pricingCompareApi';

type PricingCompareModalProps = {
  open: boolean;
  onClose: () => void;
  highlightPlanSlug?: string;
};

function PlanCell({ included }: { included: boolean }) {
  if (included) {
    return (
      <span className="ws-pricing-compare__cell ws-pricing-compare__cell--yes" aria-label="Included">
        <Check className="h-5 w-5" strokeWidth={2.5} />
      </span>
    );
  }
  return (
    <span className="ws-pricing-compare__cell ws-pricing-compare__cell--no" aria-label="Not included">
      <X className="h-5 w-5" strokeWidth={2.5} />
    </span>
  );
}

export default function PricingCompareModal({
  open,
  onClose,
  highlightPlanSlug,
}: PricingCompareModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<PricingComparePayload | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = '';
      window.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchPricingCompare()
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch(() => {
        if (!cancelled) {
          setError('Unable to load comparison. Configure packages and modules in Admin.');
          setData(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  if (!open) return null;

  const plans = data?.plans ?? [];
  const rows = data?.rows ?? [];

  return (
    <div className="ws-pricing-compare-backdrop" role="presentation" onClick={onClose}>
      <div
        className="ws-pricing-compare-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="pricing-compare-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="ws-pricing-compare-modal__head">
          <div>
            <h2 id="pricing-compare-title" className="ws-pricing-compare-modal__title">
              Compare plans
            </h2>
            <p className="ws-pricing-compare-modal__lead">
              From Admin packages &amp; feature modules — included{' '}
              <span className="ws-pricing-compare__legend ws-pricing-compare__legend--yes">
                <Check className="h-3.5 w-3.5" aria-hidden />
              </span>{' '}
              or not{' '}
              <span className="ws-pricing-compare__legend ws-pricing-compare__legend--no">
                <X className="h-3.5 w-3.5" aria-hidden />
              </span>
            </p>
          </div>
          <button type="button" className="ws-pricing-compare-modal__close" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="ws-pricing-compare-modal__scroll">
          {loading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
            </div>
          ) : error ? (
            <p className="py-12 text-center text-sm text-slate-600">{error}</p>
          ) : plans.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-600">
              No active packages in Admin yet. Add packages under Catalog → Packages.
            </p>
          ) : rows.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-600">
              No feature modules configured. Seed or add modules under Admin → Modules.
            </p>
          ) : (
            <table className="ws-pricing-compare">
              <thead>
                <tr>
                  <th scope="col" className="ws-pricing-compare__feature-col">
                    Feature
                  </th>
                  {plans.map((col) => (
                    <th
                      key={col.slug}
                      scope="col"
                      className={
                        highlightPlanSlug === col.slug
                          ? 'ws-pricing-compare__plan-col--highlight'
                          : undefined
                      }
                    >
                      {col.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, idx) => {
                  const prevCat = idx > 0 ? rows[idx - 1].category : null;
                  const showCat = row.category !== prevCat;
                  return (
                    <Fragment key={row.feature_key}>
                      {showCat ? (
                        <tr className="ws-pricing-compare__category-row">
                          <th
                            scope="row"
                            colSpan={1 + plans.length}
                            className="ws-pricing-compare__category-label"
                          >
                            {row.category}
                          </th>
                        </tr>
                      ) : null}
                      <tr>
                        <th scope="row" className="ws-pricing-compare__feature-col">
                          {row.label}
                        </th>
                        {plans.map((col) => (
                          <td
                            key={col.slug}
                            className={
                              highlightPlanSlug === col.slug
                                ? 'ws-pricing-compare__plan-col--highlight'
                                : undefined
                            }
                          >
                            <PlanCell included={Boolean(row.plans[col.slug])} />
                          </td>
                        ))}
                      </tr>
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
