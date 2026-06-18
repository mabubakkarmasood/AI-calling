import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, Phone, Save, ExternalLink } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import {
  DEFAULT_SENDGRID_PRICING,
  DEFAULT_TWILIO_PRICING,
  PROVIDER_PRICING_KEY,
  estimateSendGridEmailsMargin,
  formatProviderUsd,
  formatProviderUsdExact,
  formatUnitPriceUsd,
  parseProviderPricing,
  parseSendGridPricing,
  parseTwilioPricing,
  type SendGridPricingConfig,
  type TwilioPricingConfig,
} from '../../utils/providerPricing';

function marginOneMinute(twilioPerMin: number, customerPerMin: number) {
  const margin = customerPerMin - twilioPerMin;
  const pct = customerPerMin > 0 ? (margin / customerPerMin) * 100 : 0;
  return { margin, pct };
}

function DirectionPricingCard({
  direction,
  twilioPerMin,
  customerPerMin,
  onCustomerChange,
}: {
  direction: 'Outbound' | 'Inbound';
  twilioPerMin: number;
  customerPerMin: number;
  onCustomerChange: (v: number) => void;
}) {
  const { margin, pct } = marginOneMinute(twilioPerMin, customerPerMin);

  return (
    <div className="rounded-xl border border-emerald-200/60 dark:border-emerald-900/50 bg-white/70 dark:bg-gray-900/40 p-4 space-y-3">
      <p className="text-sm font-semibold text-gray-900 dark:text-white">{direction}</p>

      <label className="block">
        <span className="text-xs font-medium text-gray-600 dark:text-gray-400">
          Customer charge ($/min) — editable
        </span>
        <input
          type="number"
          min={0}
          step={0.001}
          className="input-field w-full mt-1 max-w-xs"
          value={customerPerMin}
          onChange={(e) => onCustomerChange(+e.target.value)}
        />
      </label>

      <div className="rounded-lg bg-slate-50 dark:bg-gray-950/40 border border-slate-200/60 dark:border-slate-700/60 px-3 py-2.5 space-y-2 text-xs font-mono text-gray-700 dark:text-gray-300">
        <p className="text-[10px] font-sans font-semibold uppercase tracking-wide text-gray-500 not-italic">
          Formulas (per 1 billable minute)
        </p>
        <p>
          <span className="text-gray-500">Twilio cost (1 min)</span>
          <span className="mx-2">=</span>
          <span className="font-semibold">{formatProviderUsdExact(twilioPerMin)}</span>
        </p>
        <p>
          <span className="text-gray-500">Customer charged (1 min)</span>
          <span className="mx-2">=</span>
          <span className="font-semibold text-emerald-700 dark:text-emerald-400">
            {formatProviderUsdExact(customerPerMin)}
          </span>
        </p>
        <p>
          <span className="text-gray-500">Your margin (1 min)</span>
          <span className="mx-2">=</span>
          customer − Twilio = {formatProviderUsdExact(customerPerMin)} −{' '}
          {formatProviderUsdExact(twilioPerMin)} ={' '}
          <span className="font-semibold">{formatProviderUsdExact(margin)}</span>
          {customerPerMin > 0 ? ` (${pct.toFixed(1)}%)` : ''}
        </p>
        <p className="font-sans text-[11px] text-gray-500 pt-1 border-t border-slate-200/60 dark:border-slate-700/60">
          N minutes: customer pays N × {formatProviderUsdExact(customerPerMin)} · Twilio costs N ×{' '}
          {formatProviderUsdExact(twilioPerMin)}
        </p>
      </div>
    </div>
  );
}

function SendGridPricingSection({
  sendgrid,
  onChange,
}: {
  sendgrid: SendGridPricingConfig;
  onChange: (patch: Partial<SendGridPricingConfig>) => void;
}) {
  const [calcEmails, setCalcEmails] = useState(1000);
  const marginOne = marginOneMinute(sendgrid.usd_per_email, sendgrid.customer_usd_per_email);
  const batchEstimate = useMemo(
    () =>
      estimateSendGridEmailsMargin(
        calcEmails,
        sendgrid.usd_per_email,
        sendgrid.customer_usd_per_email,
        sendgrid.monthly_plan_usd,
      ),
    [calcEmails, sendgrid],
  );

  return (
    <div className="rounded-2xl border border-violet-200/70 dark:border-violet-900/50 bg-violet-50/20 dark:bg-violet-950/10 p-5 space-y-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-violet-700 dark:text-violet-400 flex items-center gap-1.5">
          <Mail className="w-3.5 h-3.5" /> SendGrid email (Twilio)
        </p>
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
          Bulk email uses SendGrid (Twilio). Flows to{' '}
          <strong className="text-gray-600 dark:text-gray-300">Bulk Email Campaigns</strong> in Modules and
          packages (per email).
        </p>
        <a
          href="https://sendgrid.com/en-us/pricing"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-violet-600 dark:text-violet-400 mt-2 hover:underline"
        >
          SendGrid pricing <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      <div className="grid sm:grid-cols-2 gap-4">
        <label className="block">
          <span className="text-sm font-medium text-gray-700 dark:text-gray-300">SendGrid cost ($/email)</span>
          <input
            type="number"
            min={0}
            step={0.0001}
            className="input-field w-full mt-1"
            value={sendgrid.usd_per_email}
            onChange={(e) => onChange({ usd_per_email: +e.target.value })}
          />
          <span className="text-[11px] text-gray-400 mt-0.5 block">
            = {formatUnitPriceUsd(sendgrid.usd_per_email)} per email
          </span>
        </label>
        <label className="block">
          <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
            Customer charge ($/email) — editable
          </span>
          <input
            type="number"
            min={0}
            step={0.0001}
            className="input-field w-full mt-1"
            value={sendgrid.customer_usd_per_email}
            onChange={(e) => onChange({ customer_usd_per_email: +e.target.value })}
          />
          <span className="text-[11px] text-gray-400 mt-0.5 block">
            = {formatUnitPriceUsd(sendgrid.customer_usd_per_email)} per email
          </span>
        </label>
        <label className="block sm:col-span-2">
          <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
            Monthly SendGrid plan ($/mo) — optional
          </span>
          <input
            type="number"
            min={0}
            step={0.01}
            className="input-field w-full mt-1 max-w-xs"
            value={sendgrid.monthly_plan_usd}
            onChange={(e) => onChange({ monthly_plan_usd: +e.target.value })}
          />
          <span className="text-[11px] text-gray-400 mt-0.5 block">
            Fixed plan fee (e.g. Essentials). Added to batch calculator below; leave 0 if you only track per-email
            cost.
          </span>
        </label>
      </div>

      <div className="rounded-lg bg-slate-50 dark:bg-gray-950/40 border border-slate-200/60 dark:border-slate-700/60 px-3 py-2.5 space-y-2 text-xs font-mono text-gray-700 dark:text-gray-300">
        <p className="text-[10px] font-sans font-semibold uppercase tracking-wide text-gray-500 not-italic">
          Per 1 email
        </p>
        <p>
          SendGrid cost = {formatUnitPriceUsd(sendgrid.usd_per_email)} · Customer pays ={' '}
          <span className="text-emerald-700 dark:text-emerald-400 font-semibold">
            {formatUnitPriceUsd(sendgrid.customer_usd_per_email)}
          </span>
        </p>
        <p>
          Margin = {formatUnitPriceUsd(sendgrid.customer_usd_per_email)} −{' '}
          {formatUnitPriceUsd(sendgrid.usd_per_email)} ={' '}
          <span className="font-semibold">{formatUnitPriceUsd(marginOne.margin)}</span>
          {sendgrid.customer_usd_per_email > 0 ? ` (${marginOne.pct.toFixed(1)}%)` : ''}
        </p>
      </div>

      <div className="rounded-xl border border-violet-200/50 dark:border-violet-900/40 bg-white/60 dark:bg-gray-900/30 p-4 space-y-3">
        <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-500">
          Email batch calculator
        </p>
        <label className="block max-w-xs">
          <span className="text-xs text-gray-600 dark:text-gray-400">Emails</span>
          <input
            type="number"
            min={0}
            step={1}
            className="input-field w-full mt-1"
            value={calcEmails}
            onChange={(e) => setCalcEmails(Math.max(0, +e.target.value || 0))}
          />
        </label>
        <div className="text-xs font-mono space-y-1 text-gray-700 dark:text-gray-300">
          <p>
            SendGrid ({calcEmails} × {formatUnitPriceUsd(sendgrid.usd_per_email)}
            {sendgrid.monthly_plan_usd > 0 ? ` + plan ${formatProviderUsd(sendgrid.monthly_plan_usd)}/mo` : ''}) ={' '}
            {formatProviderUsd(batchEstimate.sendgrid_cost_usd)}
          </p>
          <p>
            Customer pays ({calcEmails} × {formatUnitPriceUsd(sendgrid.customer_usd_per_email)}) ={' '}
            {formatProviderUsd(batchEstimate.sell_revenue_usd)}
          </p>
          <p>
            Margin = {formatProviderUsd(batchEstimate.margin_usd)} (
            {batchEstimate.margin_percent.toFixed(1)}%)
          </p>
        </div>
      </div>
    </div>
  );
}

export default function AdminConfigTwilio() {
  const [twilio, setTwilio] = useState<TwilioPricingConfig>(DEFAULT_TWILIO_PRICING);
  const [sendgrid, setSendgrid] = useState<SendGridPricingConfig>(DEFAULT_SENDGRID_PRICING);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    adminApi
      .getProviderPricing()
      .then(({ data }) => {
        setTwilio(parseTwilioPricing(data?.twilio));
        setSendgrid(parseSendGridPricing(data?.sendgrid));
      })
      .catch(() => toast.error('Failed to load Twilio config'))
      .finally(() => setLoading(false));
  }, []);

  const save = () => {
    setSaving(true);
    adminApi
      .getProviderPricing()
      .then(({ data }) => {
        const current = parseProviderPricing(data);
        return adminApi.updateSystemConfig(PROVIDER_PRICING_KEY, {
          value: {
            ...current,
            twilio: parseTwilioPricing(twilio),
            sendgrid: parseSendGridPricing(sendgrid),
          },
        });
      })
      .then(() => toast.success('Twilio & SendGrid saved — modules updated'))
      .catch(() => toast.error('Save failed'))
      .finally(() => setSaving(false));
  };

  const billingNote = useMemo(
    () =>
      'All calls bill in full minutes (round up). Example: 1 min 2 sec = 2 min. No-answer counts as 1 min.',
    [],
  );

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Phone className="w-6 h-6 text-sky-500" /> Twilio & SendGrid config
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Voice (Twilio) and email (SendGrid). Flows to{' '}
          <Link to="/admin/modules" className="text-amber-600 dark:text-amber-400 hover:underline">
            Modules
          </Link>{' '}
          and packages.
        </p>
        <a
          href="https://www.twilio.com/en-us/voice/pricing/us"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-sky-600 dark:text-sky-400 mt-2 hover:underline"
        >
          Twilio Voice pricing <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      {/* Section 1 — Twilio wholesale prices */}
      <div className="rounded-2xl border border-sky-200/70 dark:border-sky-900/50 bg-sky-50/30 dark:bg-sky-950/20 p-5 space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-sky-700 dark:text-sky-400">
            1. Twilio Voice prices (what we pay)
          </p>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
            Update when Twilio changes rates. Shown at full precision (not rounded).
          </p>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Outbound $/min</span>
            <input
              type="number"
              min={0}
              step={0.0001}
              className="input-field w-full mt-1"
              value={twilio.outbound_usd_per_minute}
              onChange={(e) =>
                setTwilio((t) => ({ ...t, outbound_usd_per_minute: +e.target.value }))
              }
            />
            <span className="text-[11px] text-gray-400 mt-0.5 block">
              = {formatProviderUsdExact(twilio.outbound_usd_per_minute)} per 1 min
            </span>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Inbound $/min</span>
            <input
              type="number"
              min={0}
              step={0.0001}
              className="input-field w-full mt-1"
              value={twilio.inbound_usd_per_minute}
              onChange={(e) =>
                setTwilio((t) => ({ ...t, inbound_usd_per_minute: +e.target.value }))
              }
            />
            <span className="text-[11px] text-gray-400 mt-0.5 block">
              = {formatProviderUsdExact(twilio.inbound_usd_per_minute)} per 1 min
            </span>
          </label>
          <label className="block sm:col-span-2">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Phone number $/month</span>
            <input
              type="number"
              min={0}
              step={0.01}
              className="input-field w-full mt-1 max-w-xs"
              value={twilio.phone_number_usd_per_month}
              onChange={(e) =>
                setTwilio((t) => ({ ...t, phone_number_usd_per_month: +e.target.value }))
              }
            />
          </label>
        </div>
      </div>

      {/* Section 2 — Customer sell prices + formulas */}
      <div className="rounded-2xl border border-emerald-200/70 dark:border-emerald-900/50 bg-emerald-50/20 dark:bg-emerald-950/10 p-5 space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
            2. Voice customer charge ($/min)
          </p>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{billingNote}</p>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <DirectionPricingCard
            direction="Outbound"
            twilioPerMin={twilio.outbound_usd_per_minute}
            customerPerMin={twilio.customer_outbound_usd_per_minute}
            onCustomerChange={(v) =>
              setTwilio((t) => ({ ...t, customer_outbound_usd_per_minute: v }))
            }
          />
          <DirectionPricingCard
            direction="Inbound"
            twilioPerMin={twilio.inbound_usd_per_minute}
            customerPerMin={twilio.customer_inbound_usd_per_minute}
            onCustomerChange={(v) =>
              setTwilio((t) => ({ ...t, customer_inbound_usd_per_minute: v }))
            }
          />
        </div>
      </div>

      {/* Section 3 — SendGrid email */}
      <SendGridPricingSection
        sendgrid={sendgrid}
        onChange={(patch) => setSendgrid((s) => ({ ...s, ...patch }))}
      />

      <button
        type="button"
        onClick={save}
        disabled={saving}
        className="btn-primary inline-flex items-center gap-2"
      >
        <Save className="w-4 h-4" />
        {saving ? 'Saving…' : 'Save Twilio & SendGrid config'}
      </button>
    </div>
  );
}
