import { useEffect, useState } from 'react';
import {
  Plus, Pencil, Trash2, Check, X, Search, Package, BookOpen,
  Phone, Megaphone, Users, FileText, Globe, Database, MessageCircle,
  ShoppingCart, Headphones, Zap, ChevronDown, ChevronRight, BarChart3, DollarSign, Tag,
} from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { labelForBillingUnitContext } from '../../utils/featureModuleUnits';
import { getEnabledPackageOptions, getLinePriceAndLimitForRow } from '../../utils/billingOptions';
import { clampDataLimitForPackage, getMaxDataLimitCap } from '../../utils/propertyLimits';

// ─── Features Catalog ──────────────────────────────────────────────────────

export interface CatalogFeature {
  key: string;
  label: string;
  description: string;
  category: string;
}

export const FEATURES_CATALOG: CatalogFeature[] = [
  // Calling
  { key: 'outbound_calling',      label: 'Outbound AI Calling',            category: 'Calling',           description: 'AI places automated outbound calls to leads using a real voice agent' },
  { key: 'inbound_calling',       label: 'Inbound AI Answering',           category: 'Calling',           description: 'AI answers incoming calls on the assigned phone number' },
  { key: 'ivr_mode',              label: 'IVR Menu (Press 1 / 2 / 3…)',    category: 'Calling',           description: 'Interactive voice response routing for inbound calls (e.g. "Press 1 for Sales")' },
  { key: 'call_recording',        label: 'Call Recording & Transcripts',   category: 'Calling',           description: 'Record every call and generate full text transcripts automatically' },
  { key: 'ai_notes',              label: 'AI Call Notes & Summaries',      category: 'Calling',           description: 'Auto-generated call summaries with interest level scoring per call' },
  // Campaigns
  { key: 'campaigns',             label: 'Campaign Engine',                category: 'Campaigns',         description: 'Run automated multi-lead calling campaigns with scheduling and rate control' },
  { key: 'follow_up_calls',       label: 'Follow-Up Call Campaigns',       category: 'Campaigns',         description: 'AI-powered follow-up campaigns for previously contacted leads' },
  { key: 'campaign_scheduling',   label: 'Campaign Scheduling',            category: 'Campaigns',         description: 'Schedule campaigns by allowed days, time windows, and timezone' },
  { key: 'custom_agent_prompt',   label: 'Custom Agent Prompt per Campaign', category: 'Campaigns',       description: 'Override the default AI system prompt on a per-campaign basis' },
  // Leads & Lists
  { key: 'lead_management',       label: 'Lead Management',                category: 'Leads & Lists',     description: 'Full contact management with status tracking, history, and filtering' },
  { key: 'lists',                 label: 'Lead Lists & Segmentation',      category: 'Leads & Lists',     description: 'Organize leads into named lists and segments' },
  { key: 'csv_import',            label: 'CSV / File Lead Import',         category: 'Leads & Lists',     description: 'Bulk import leads from CSV or Excel files' },
  { key: 'lead_followup_page',    label: 'Lead Follow-Up Dashboard',       category: 'Leads & Lists',     description: 'Dedicated follow-up management page for warm leads and email outreach' },
  // Knowledge Base
  { key: 'knowledge_base_calling',label: 'Knowledge Base (Calling)',       category: 'Knowledge Base',    description: 'Upload documents the AI references live during voice calls' },
  { key: 'knowledge_base_chat',   label: 'Knowledge Base (Chat Support)',  category: 'Knowledge Base',    description: 'Separate knowledge base documents for the embed chat widget' },
  // Google Integrations
  { key: 'google_sheets',         label: 'Google Sheets Sync',             category: 'Google Integrations', description: 'Import leads from and export call results to Google Sheets' },
  { key: 'google_calendar',       label: 'Google Calendar Booking',        category: 'Google Integrations', description: 'AI books meetings directly on the client\'s Google Calendar during calls' },
  { key: 'gmail',                 label: 'Gmail Send Integration',         category: 'Google Integrations', description: 'AI sends meeting confirmation emails automatically via Gmail' },
  // CRM Integrations
  { key: 'crm_zoho',              label: 'Zoho CRM',                       category: 'CRM Integrations',  description: 'Two-way sync of leads and contacts with Zoho CRM (OAuth2)' },
  { key: 'crm_salesforce',        label: 'Salesforce CRM',                 category: 'CRM Integrations',  description: 'Two-way sync of leads and contacts with Salesforce (OAuth2)' },
  { key: 'crm_hubspot',           label: 'HubSpot CRM',                    category: 'CRM Integrations',  description: 'Two-way sync of leads and contacts with HubSpot (OAuth2)' },
  { key: 'crm_brevo',             label: 'Brevo (Email Marketing)',        category: 'CRM Integrations',  description: 'Sync contacts with Brevo for email marketing campaigns' },
  { key: 'crm_apollo',            label: 'Apollo.io Lead Import',          category: 'CRM Integrations',  description: 'Import and enrich leads from Apollo.io\'s database' },
  // Messaging
  { key: 'whatsapp',              label: 'WhatsApp Business Messaging',    category: 'Messaging',         description: 'AI sends WhatsApp text and product catalog messages to leads' },
  { key: 'bulk_email',            label: 'Bulk Email Campaigns',           category: 'Messaging',         description: 'Send bulk personalised email campaigns to leads and lists' },
  // E-commerce
  { key: 'products_catalog',      label: 'Product Catalog',                category: 'E-commerce',        description: 'Define product inventory the AI presents and discusses on calls' },
  { key: 'ecommerce_orders',      label: 'AI Order Taking',                category: 'E-commerce',        description: 'AI takes product orders during calls and logs them to Google Sheets' },
  // Customer Support
  { key: 'embed_chat_widget',     label: 'Embeddable Chat Widget',         category: 'Customer Support',  description: 'AI chat bubble embeddable on the client\'s own website (no login required)' },
  { key: 'customer_support_mode', label: 'Customer Support AI Mode',       category: 'Customer Support',  description: 'AI preset and prompt tuned for inbound customer support interactions' },
  // Phone
  { key: 'dedicated_phone_number',label: 'Dedicated Phone Number',         category: 'Phone',             description: 'Auto-provisioned dedicated Twilio phone number assigned on subscription' },
  // Advanced
  { key: 'custom_voice_preset',   label: 'Custom AI Voice Preset',         category: 'Advanced',          description: 'Choose from multiple AI voice personalities, tones, and speaking styles' },
  { key: 'white_label',           label: 'White Label / Custom Branding',  category: 'Advanced',          description: 'Remove platform branding and use the client\'s own brand identity' },
];

const CATEGORY_ICONS: Record<string, typeof Phone> = {
  'Calling':              Phone,
  'Campaigns':            Megaphone,
  'Leads & Lists':        Users,
  'Knowledge Base':       Database,
  'Google Integrations':  Globe,
  'CRM Integrations':     Globe,
  'Messaging':            MessageCircle,
  'E-commerce':           ShoppingCart,
  'Customer Support':     Headphones,
  'Phone':                Phone,
  'Advanced':             Zap,
};

const CATEGORIES = Array.from(new Set(FEATURES_CATALOG.map((f) => f.category)));

// ─── Types ──────────────────────────────────────────────────────────────────

/** Which features support per-package quantity limits */
export const FEATURE_LIMIT_UNITS: Record<string, string> = {
  outbound_calling:       'calls',
  inbound_calling:        'calls',
  lead_management:        'leads',
  campaigns:              'campaigns',
  whatsapp:               'messages',
  bulk_email:             'emails',
  knowledge_base_calling: 'tokens',
  knowledge_base_chat:    'tokens',
  csv_import:             'imports',
  lists:                  'lists',
};

interface FeatureLimit { value: number; unit: string; }

interface BuilderLineItem {
  feature_key: string;
  /** Cost price from Modules pricing grid for the selected mode (read-only in UI). */
  line_price: number;
  /** Editable package line amount; sums to list price. Defaults to catalog when added. */
  sell_price?: number;
  label?: string;
  price_unit?: string;
  data_limit?: number | null;
}

function lineListAmount(li: BuilderLineItem): number {
  if (li.sell_price !== undefined && li.sell_price !== null) return Number(li.sell_price) || 0;
  return Number(li.line_price) || 0;
}

interface PackagePromotionRow {
  id: string;
  name: string;
  description?: string | null;
  starts_at: string | null;
  ends_at: string | null;
  status: 'inactive' | 'upcoming' | 'active' | 'expired';
}

interface Package {
  id: string;
  slug: string;
  name: string;
  price_monthly: number;
  price_annually?: number;
  billing_period_months?: number;
  billing_period_pricing?: Record<string, unknown>;
  max_calls_per_month: number;
  max_documents: number;
  features: string[];
  feature_limits: Record<string, FeatureLimit>;
  builder_line_items?: BuilderLineItem[];
  is_active: boolean;
  promotions?: PackagePromotionRow[];
}

function formatPromoDateRange(starts: string | null, ends: string | null) {
  if (!starts || !ends) return '';
  try {
    const a = new Date(starts);
    const b = new Date(ends);
    return `${a.toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })} → ${b.toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })}`;
  } catch {
    return '';
  }
}

interface ClientSubscription {
  id: string;
  name: string;
  subscription_plan: string;
  price: number;
  is_active: boolean;
  calls_used: number;
  calls_limit: number;
  docs_used: number;
  docs_limit: number;
  tokens_used: number;
}

interface AddonItem {
  id: string;
  slug: string;
  feature_key: string;
  name: string;
  description?: string;
  unit: string;
  quantity: number;
  price: number;
  individual_price?: number;
  is_active: boolean;
  sort_order: number;
}

type Tab = 'catalog' | 'packages' | 'addons' | 'clients';

type BillingPeriodKey = '1' | '3' | '9' | '12';
type BppEntry = {
  mode: 'base' | 'price' | 'discount';
  price_per_month?: number;
  discount_type?: 'fixed' | 'percent';
  value?: number;
};

const BPP_PERIOD_LABEL: Record<BillingPeriodKey, string> = {
  '1': '1 month',
  '3': '3 months',
  '9': '9 months',
  '12': '12 months',
};

function defaultBpp(): Record<BillingPeriodKey, BppEntry> {
  return { '1': { mode: 'base' }, '3': { mode: 'base' }, '9': { mode: 'base' }, '12': { mode: 'base' } };
}

function mergeBppFromApi(api: Record<string, unknown> | undefined | null): Record<BillingPeriodKey, BppEntry> {
  const d = defaultBpp();
  if (!api || typeof api !== 'object') return d;
  for (const m of ['1', '3', '9', '12'] as const) {
    const x = api[m] as Record<string, unknown> | undefined;
    if (x && typeof x === 'object') {
      const mode = x.mode === 'price' ? 'price' : x.mode === 'discount' ? 'discount' : 'base';
      d[m] = {
        mode,
        price_per_month: typeof x.price_per_month === 'number' ? x.price_per_month : Number(x.price_per_month) || undefined,
        discount_type: x.discount_type === 'percent' || x.discount_type === 'fixed' ? x.discount_type : undefined,
        value: typeof x.value === 'number' ? x.value : Number(x.value) || undefined,
      };
    }
  }
  return d;
}

function serializeBpp(raw: Record<BillingPeriodKey, BppEntry>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const m of ['1', '3', '9', '12'] as const) {
    const e = raw[m];
    if (!e || e.mode === 'base') continue;
    if (e.mode === 'price' && e.price_per_month != null && !Number.isNaN(Number(e.price_per_month))) {
      out[m] = { mode: 'price', price_per_month: Number(e.price_per_month) };
    } else if (e.mode === 'discount' && e.discount_type && e.value != null) {
      out[m] = { mode: 'discount', discount_type: e.discount_type, value: Number(e.value) };
    }
  }
  return out;
}

const emptyForm = {
  name: '',
  price_monthly: 0,
  billing_period_months: 1 as 1 | 3 | 9 | 12,
  billing_period_pricing: defaultBpp(),
  max_calls_per_month: 0,
  max_documents: 0,
  features: [] as string[],
  feature_limits: {} as Record<string, FeatureLimit>,
  builder_line_items: [] as BuilderLineItem[],
  is_active: true,
};

// ─── Features Catalog Tab ───────────────────────────────────────────────────

function CatalogTab() {
  const [openCategories, setOpenCategories] = useState<Set<string>>(new Set(CATEGORIES));

  const toggle = (cat: string) => {
    setOpenCategories((prev) => {
      const next = new Set(prev);
      next.has(cat) ? next.delete(cat) : next.add(cat);
      return next;
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Features Catalog</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            All platform features available to assign to packages. {FEATURES_CATALOG.length} features across {CATEGORIES.length} categories.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setOpenCategories(new Set(CATEGORIES))}
            className="text-xs px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800">
            Expand All
          </button>
          <button onClick={() => setOpenCategories(new Set())}
            className="text-xs px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800">
            Collapse All
          </button>
        </div>
      </div>

      {CATEGORIES.map((cat) => {
        const features = FEATURES_CATALOG.filter((f) => f.category === cat);
        const Icon = CATEGORY_ICONS[cat] || Zap;
        const isOpen = openCategories.has(cat);

        return (
          <div key={cat} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 overflow-hidden shadow-sm">
            <button
              onClick={() => toggle(cat)}
              className="w-full flex items-center justify-between px-5 py-4 hover:bg-gray-50/50 dark:hover:bg-white/5 transition-colors"
            >
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-500/20 to-orange-500/10 flex items-center justify-center">
                  <Icon className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                </div>
                <span className="font-semibold text-gray-900 dark:text-white">{cat}</span>
                <span className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400 px-2 py-0.5 rounded-full">
                  {features.length} feature{features.length !== 1 ? 's' : ''}
                </span>
              </div>
              {isOpen ? <ChevronDown className="w-4 h-4 text-gray-400" /> : <ChevronRight className="w-4 h-4 text-gray-400" />}
            </button>

            {isOpen && (
              <div className="border-t border-gray-100 dark:border-gray-700/50 divide-y divide-gray-100 dark:divide-gray-700/50">
                {features.map((f) => (
                  <div key={f.key} className="flex items-start gap-4 px-5 py-3">
                    <code className="mt-0.5 shrink-0 text-xs bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-400 px-2 py-0.5 rounded font-mono">
                      {f.key}
                    </code>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 dark:text-white">{f.label}</p>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{f.description}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

// ─── Package Form ────────────────────────────────────────────────────────────

function PackageForm({
  title,
  form,
  setForm,
  onSubmit,
  onCancel,
  submitLabel,
  isEdit,
}: {
  title: string;
  form: typeof emptyForm;
  setForm: (f: typeof emptyForm) => void;
  onSubmit: (e: React.FormEvent) => void;
  onCancel: () => void;
  submitLabel: string;
  isEdit?: boolean;
}) {
  type ModuleRow = {
    feature_key: string;
    category: string;
    label: string;
    description?: string | null;
    base_price_usd: number;
    /** From Modules — standalone / add-on price (read-only in package builder) */
    individual_price_usd?: number;
    price_unit: string;
    data_limit_default?: number | null;
    data_limit_unit?: string | null;
    is_active: boolean;
    /** Set in Modules spreadsheet: which billing units appear as radios in Package builder */
    extra_metadata?: Record<string, unknown> | null;
  };
  type ModuleByCategory = Record<string, ModuleRow[]>;

  const [openMods, setOpenMods] = useState<Set<string>>(new Set());
  const [moduleByCategory, setModuleByCategory] = useState<ModuleByCategory>({});
  const [moduleCategories, setModuleCategories] = useState<string[]>([]);
  const [moduleLoaded, setModuleLoaded] = useState(false);

  useEffect(() => {
    adminApi
      .getFeatureModuleProperties()
      .then(({ data }) => {
        const bycat: ModuleByCategory = {};
        const cats: string[] = data.categories || Object.keys(data.by_category || {});
        cats.forEach((cat: string) => {
          bycat[cat] = ((data.by_category || {})[cat] || []) as ModuleRow[];
        });
        setModuleByCategory(bycat);
        setModuleCategories(cats);
        setOpenMods(new Set(cats)); // all open by default
        setModuleLoaded(true);
      })
      .catch(() => setModuleLoaded(true));
  }, []);

  const toggleMod = (cat: string) =>
    setOpenMods((p) => { const n = new Set(p); n.has(cat) ? n.delete(cat) : n.add(cat); return n; });

  /**
   * Billing units per row — Calling: call/minute; Messaging: message/email units;
   * dashboards/integrations: flat/month only (no irrelevant "per call").
   */
  const getPackageUnitOptionsForRow = (row: ModuleRow): { value: string; label: string }[] => {
    const fromProperty = getEnabledPackageOptions(row, row.category || '');
    if (fromProperty.length > 0) {
      return fromProperty.map((o) => ({ value: o.value, label: o.label }));
    }

    const meta = row.extra_metadata as { allowed_price_units?: string[] } | null | undefined;
    const allowed = meta?.allowed_price_units;
    if (Array.isArray(allowed) && allowed.length > 0) {
      return allowed.map((value) => ({
        value,
        label: labelForBillingUnitContext(value, row.category, row.feature_key),
      }));
    }

    const k = row.feature_key;
    const c = row.category || '';

    if (k === 'whatsapp') {
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per message' },
        { value: 'flat', label: 'Flat' },
      ];
    }
    if (k === 'bulk_email') {
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per email' },
        { value: 'flat', label: 'Flat' },
      ];
    }
    if (k === 'dedicated_phone_number') {
      return [
        { value: 'flat', label: 'Flat' },
        { value: 'per_month', label: 'Per month' },
      ];
    }
    if (k === 'lead_followup_page' || k === 'lists' || k === 'csv_import') {
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per lead / import' },
        { value: 'flat', label: 'Flat' },
      ];
    }
    if (k === 'embed_chat_widget' || k === 'customer_support_mode') {
      return [
        { value: 'flat', label: 'Flat' },
        { value: 'per_month', label: 'Per month' },
      ];
    }
    if (k === 'knowledge_base_calling' || k === 'knowledge_base_chat') {
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per unit' },
        { value: 'flat', label: 'Flat' },
      ];
    }

    switch (c) {
      case 'Calling':
        return [
          { value: 'per_month', label: 'Per month' },
          { value: 'per_call', label: 'Per call' },
          { value: 'per_minute', label: 'Per min' },
        ];
      case 'Campaigns':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
          { value: 'per_unit', label: 'Per campaign' },
        ];
      case 'Leads & Lists':
        return [
          { value: 'per_month', label: 'Per month' },
          { value: 'per_unit', label: 'Per lead' },
          { value: 'flat', label: 'Flat' },
        ];
      case 'Knowledge Base':
        return [
          { value: 'per_month', label: 'Per month' },
          { value: 'per_unit', label: 'Per unit' },
          { value: 'flat', label: 'Flat' },
        ];
      case 'Google Integrations':
      case 'CRM Integrations':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
        ];
      case 'Messaging':
        return [
          { value: 'per_month', label: 'Per month' },
          { value: 'per_unit', label: 'Per unit' },
          { value: 'flat', label: 'Flat' },
        ];
      case 'E-commerce':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
          { value: 'per_unit', label: 'Per order' },
        ];
      case 'Customer Support':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
        ];
      case 'Phone':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
        ];
      case 'Advanced':
        return [
          { value: 'flat', label: 'Flat' },
          { value: 'per_month', label: 'Per month' },
        ];
      default:
        return [
          { value: 'per_month', label: 'Per month' },
          { value: 'flat', label: 'Flat' },
          { value: 'per_unit', label: 'Per unit' },
        ];
    }
  };

  const unitAllowedForRow = (row: ModuleRow, u: string | undefined) =>
    !!u && getPackageUnitOptionsForRow(row).some((o) => o.value === u);

  const displayUnitForRadios = (row: ModuleRow, line: BuilderLineItem | undefined): string | undefined => {
    const u = line?.price_unit ?? row.price_unit;
    return unitAllowedForRow(row, u) ? u : undefined;
  };

  // When a module property is toggled:
  // - add/remove from builder_line_items
  // - add/remove from features (for feature-gating)
  // - add/remove from feature_limits if it has a unit
  // optionalOverrideUnit: when picking Unit radios before / instead of checkbox
  const toggleProperty = (row: ModuleRow, optionalOverrideUnit?: string) => {
    const exists = form.builder_line_items.some((li) => li.feature_key === row.feature_key);
    let newLines: BuilderLineItem[];
    let newFeatures: string[];
    let newLimits = { ...form.feature_limits };

    if (exists) {
      newLines = form.builder_line_items.filter((li) => li.feature_key !== row.feature_key);
      newFeatures = form.features.filter((k) => k !== row.feature_key);
      delete newLimits[row.feature_key];
    } else {
      const unit = optionalOverrideUnit ?? row.price_unit;
      const { line_price, data_limit: rawDl, data_limit_unit: optLimitUnit } = getLinePriceAndLimitForRow(
        row,
        unit,
        row.category || '',
      );
      const data_limit = clampDataLimitForPackage(row, rawDl);
      newLines = [
        ...form.builder_line_items,
        {
          feature_key: row.feature_key,
          line_price,
          sell_price: line_price,
          label: row.label,
          price_unit: unit,
          data_limit,
        },
      ];
      newFeatures = form.features.includes(row.feature_key)
        ? form.features
        : [...form.features, row.feature_key];
      const limitUnit = FEATURE_LIMIT_UNITS[row.feature_key] || optLimitUnit || row.data_limit_unit || null;
      if (limitUnit && !newLimits[row.feature_key] && data_limit != null) {
        newLimits[row.feature_key] = {
          value: data_limit ?? 0,
          unit: limitUnit,
        };
      }
    }

    setForm({
      ...form,
      builder_line_items: newLines,
      features: newFeatures,
      feature_limits: newLimits,
    });
  };

  const patchLineSellPrice = (feature_key: string, price: number) => {
    const newLines = form.builder_line_items.map((li) =>
      li.feature_key === feature_key ? { ...li, sell_price: price } : li
    );
    setForm({ ...form, builder_line_items: newLines });
  };

  const patchLineDataLimit = (row: ModuleRow, feature_key: string, raw: number) => {
    const v = clampDataLimitForPackage(row, raw);
    const newLines = form.builder_line_items.map((li) =>
      li.feature_key === feature_key ? { ...li, data_limit: v } : li
    );
    const newLimits = { ...form.feature_limits };
    const line = form.builder_line_items.find((li) => li.feature_key === feature_key);
    const unit = line?.price_unit ?? row.price_unit;
    const limitUnit =
      FEATURE_LIMIT_UNITS[row.feature_key] ||
      getLinePriceAndLimitForRow(row, unit, row.category || '').data_limit_unit ||
      row.data_limit_unit ||
      null;
    if (limitUnit != null && v != null && v > 0) {
      newLimits[row.feature_key] = { value: v, unit: limitUnit };
    } else {
      delete newLimits[row.feature_key];
    }
    setForm({ ...form, builder_line_items: newLines, feature_limits: newLimits });
  };

  /** Click a unit radio: add line with that unit, or change unit on existing line. */
  const handlePackageUnitSelect = (row: ModuleRow, unit: string) => {
    const line = form.builder_line_items.find((li) => li.feature_key === row.feature_key);
    const { line_price, data_limit: rawDl, data_limit_unit: optLimitUnit } = getLinePriceAndLimitForRow(
      row,
      unit,
      row.category || '',
    );
    const data_limit = clampDataLimitForPackage(row, rawDl);
    if (line) {
      const newLines = form.builder_line_items.map((li) =>
        li.feature_key === row.feature_key
          ? { ...li, price_unit: unit, line_price, data_limit, sell_price: line_price }
          : li,
      );
      const newLimits = { ...form.feature_limits };
      const limUnit = FEATURE_LIMIT_UNITS[row.feature_key] || optLimitUnit || null;
      if (limUnit != null && data_limit != null && data_limit > 0) {
        newLimits[row.feature_key] = { value: data_limit, unit: limUnit };
      } else if (data_limit == null || data_limit <= 0) {
        delete newLimits[row.feature_key];
      }
      setForm({ ...form, builder_line_items: newLines, feature_limits: newLimits });
    } else {
      toggleProperty(row, unit);
    }
  };

  /** Sum of sell prices (list price). */
  const listPriceTotal = form.builder_line_items.reduce((s, li) => s + lineListAmount(li), 0);
  /** Sale price charged to customers (stored as price_monthly in API). */
  const salePrice = Number(form.price_monthly) || 0;

  const patchBpp = (m: BillingPeriodKey, partial: Partial<BppEntry>) => {
    setForm({
      ...form,
      billing_period_pricing: { ...form.billing_period_pricing, [m]: { ...form.billing_period_pricing[m], ...partial } },
    });
  };

  const previewMonthlyForPeriod = (m: BillingPeriodKey): number => {
    const e = form.billing_period_pricing[m];
    const base = salePrice;
    if (!e || e.mode === 'base') return base;
    if (e.mode === 'price' && e.price_per_month != null) return Math.max(0, Number(e.price_per_month));
    if (e.mode === 'discount' && e.discount_type && e.value != null) {
      const v = Number(e.value);
      if (e.discount_type === 'fixed') return Math.max(0, base - v);
      return base * (1 - Math.min(100, Math.max(0, v)) / 100);
    }
    return base;
  };

  return (
    <form onSubmit={onSubmit} className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
      {/* Header: total reflects sale price */}
      <div className="px-6 py-4 border-b border-gray-100 dark:border-gray-700 flex items-center justify-between flex-wrap gap-3">
        <h2 className="font-semibold text-gray-900 dark:text-white">{title}</h2>
        <div className="flex flex-col items-end gap-1">
          <div className="flex items-center gap-3">
            <span className="text-xs text-gray-500">{form.builder_line_items.length} properties selected</span>
            <div className="flex flex-col items-end gap-0.5 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-xl px-4 py-1.5">
              <div className="flex items-center gap-2">
                <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">Package total (sale)</span>
                <span className="text-lg font-bold text-amber-700 dark:text-amber-300">${salePrice.toFixed(2)}</span>
                <span className="text-xs text-amber-500">/mo</span>
              </div>
              <span className="text-[10px] text-gray-500 dark:text-gray-400">
                List: ${listPriceTotal.toFixed(2)}/mo
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 space-y-6">
        {/* Basic Info */}
        <div>
          <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Basic Info</h3>
          <div className="grid grid-cols-2 gap-4">
            <div className="col-span-2">
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Package Name <span className="text-red-500">*</span></label>
              <input
                type="text"
                placeholder="e.g. Starter, Professional"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="input-field w-full"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                List price (USD)
              </label>
              <div className="rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50 px-3 py-2.5 text-sm text-gray-800 dark:text-gray-200 font-semibold">
                ${listPriceTotal.toFixed(2)}
                <span className="text-xs font-normal text-gray-500 ml-1 block sm:inline">/mo — sum of sell prices in Package Builder</span>
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between gap-2 mb-1">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400">
                  Sale price (USD)
                  <span className="ml-1.5 text-[10px] font-normal text-amber-600 dark:text-amber-400">
                    — charged to customers (billing)
                  </span>
                </label>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, price_monthly: listPriceTotal })}
                  className="text-[10px] text-amber-600 dark:text-amber-400 hover:underline"
                >
                  Use list price
                </button>
              </div>
              <input
                type="number"
                min={0}
                step="0.01"
                value={form.price_monthly || ''}
                onChange={(e) => setForm({ ...form, price_monthly: +e.target.value })}
                className="input-field w-full"
              />
            </div>
          </div>

          <div className="mt-4 rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-800/40 p-4 space-y-3">
            <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Price by billing period</h4>
            <p className="text-[10px] text-gray-500 dark:text-gray-400">
              Optional: set a fixed monthly price or a fixed / percentage discount from the sale price for each renewal length (1, 3, 9, or 12 months).
            </p>
            <div className="space-y-2">
              {(['1', '3', '9', '12'] as const).map((pk) => {
                const months = Number(pk);
                const row = form.billing_period_pricing[pk];
                const pm = previewMonthlyForPeriod(pk);
                const total = pm * months;
                return (
                  <div
                    key={pk}
                    className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3 rounded-lg border border-gray-200/80 dark:border-gray-600/60 bg-white dark:bg-gray-900/30 px-3 py-2.5"
                  >
                    <div className="w-24 shrink-0 text-xs font-medium text-gray-700 dark:text-gray-200">{BPP_PERIOD_LABEL[pk]}</div>
                    <select
                      value={row.mode}
                      onChange={(e) => {
                        const mode = e.target.value as BppEntry['mode'];
                        patchBpp(pk, mode === 'base' ? { mode: 'base' } : { mode, price_per_month: mode === 'price' ? salePrice : undefined, discount_type: 'fixed', value: 0 });
                      }}
                      className="text-xs rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 px-2 py-1.5 shrink-0"
                    >
                      <option value="base">Same as sale price</option>
                      <option value="price">Fixed price / month</option>
                      <option value="discount">Discount from sale</option>
                    </select>
                    {row.mode === 'price' && (
                      <div className="flex items-center gap-1">
                        <span className="text-xs text-gray-500">$</span>
                        <input
                          type="number"
                          min={0}
                          step={0.01}
                          value={row.price_per_month ?? ''}
                          onChange={(e) => patchBpp(pk, { price_per_month: e.target.value === '' ? undefined : +e.target.value })}
                          className="w-24 text-xs rounded-lg border border-gray-200 dark:border-gray-600 px-2 py-1"
                        />
                        <span className="text-[10px] text-gray-400">/mo</span>
                      </div>
                    )}
                    {row.mode === 'discount' && (
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          value={row.discount_type || 'fixed'}
                          onChange={(e) => patchBpp(pk, { discount_type: e.target.value as 'fixed' | 'percent' })}
                          className="text-xs rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 px-2 py-1"
                        >
                          <option value="fixed">Fixed off</option>
                          <option value="percent">Percent off</option>
                        </select>
                        <input
                          type="number"
                          min={0}
                          step={0.01}
                          value={row.value ?? ''}
                          onChange={(e) => patchBpp(pk, { value: e.target.value === '' ? undefined : +e.target.value })}
                          className="w-20 text-xs rounded-lg border border-gray-200 dark:border-gray-600 px-2 py-1"
                        />
                      </div>
                    )}
                    <div className="sm:ml-auto text-[11px] text-gray-600 dark:text-gray-300 tabular-nums">
                      <span className="font-semibold text-amber-700 dark:text-amber-400">${pm.toFixed(2)}</span>
                      <span className="text-gray-400">/mo</span>
                      <span className="text-gray-400 mx-1">·</span>
                      <span>${total.toFixed(2)}</span>
                      <span className="text-gray-400"> total</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* ── Package Builder ─────────────────────────────── */}
        <div>
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Package Builder</h3>
              <p className="text-xs text-gray-500 mt-0.5">
                Cost price comes from Modules for the selected mode. Set <strong className="text-gray-600 dark:text-gray-300">Limit</strong>{' '}
                (per package, capped by each property&apos;s max in Modules), then <strong className="text-gray-600 dark:text-gray-300">Cost</strong> (from Modules), then{' '}
                <strong className="text-gray-600 dark:text-gray-300">Sell price</strong> — sell amounts sum to list price.
              </p>
            </div>
            <button
              type="button"
              onClick={() =>
                setForm({
                  ...form,
                  builder_line_items: [],
                  features: [],
                  feature_limits: {},
                  price_monthly: 0,
                  billing_period_pricing: defaultBpp(),
                })
              }
              className="text-xs px-2.5 py-1 rounded-lg border border-gray-200 dark:border-gray-700 text-gray-500 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
            >
              Clear all
            </button>
          </div>

          {!moduleLoaded ? (
            <div className="flex justify-center py-8">
              <div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
            </div>
          ) : moduleCategories.length === 0 ? (
            <div className="rounded-xl border border-dashed border-gray-300 dark:border-gray-600 p-8 text-center">
              <p className="text-sm text-gray-500 dark:text-gray-400">
                No module properties found.
              </p>
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
                Go to <strong>Clients → Modules</strong> and click <strong>Seed defaults</strong>, then return here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {moduleCategories.map((cat) => {
                const rows = (moduleByCategory[cat] || []).filter((r) => r.is_active !== false);
                if (rows.length === 0) return null;
                const Icon = CATEGORY_ICONS[cat] || Zap;
                const isOpen = openMods.has(cat);
                const checkedCount = rows.filter((r) => form.builder_line_items.some((li) => li.feature_key === r.feature_key)).length;
                const catTotal = rows.reduce((s, r) => {
                  const li = form.builder_line_items.find((l) => l.feature_key === r.feature_key);
                  return s + (li ? lineListAmount(li) : 0);
                }, 0);

                return (
                  <div key={cat} className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
                    {/* Module header */}
                    <button
                      type="button"
                      onClick={() => toggleMod(cat)}
                      className="w-full flex items-center gap-3 px-4 py-3 bg-gray-50/80 dark:bg-gray-800/60 hover:bg-gray-100/80 dark:hover:bg-gray-800 transition-colors text-left"
                    >
                      <Icon className="w-4 h-4 text-amber-500 shrink-0" />
                      <div className="flex-1 min-w-0">
                        <span className="text-sm font-semibold text-gray-800 dark:text-gray-200">{cat}</span>
                        <span className="ml-2 text-xs text-gray-400">
                          {checkedCount}/{rows.length} selected
                        </span>
                      </div>
                      {catTotal > 0 && (
                        <span className="text-xs font-bold text-amber-600 dark:text-amber-400">
                          +${catTotal.toFixed(2)}
                        </span>
                      )}
                      {isOpen
                        ? <ChevronDown className="w-4 h-4 text-gray-400 shrink-0" />
                        : <ChevronRight className="w-4 h-4 text-gray-400 shrink-0" />}
                    </button>

                    {isOpen && (
                      <div className="divide-y divide-gray-100 dark:divide-gray-700/50">
                        {/* Column headers */}
                        <div className="grid px-4 py-1.5 bg-gray-50/40 dark:bg-gray-800/30 text-[10px] font-semibold uppercase tracking-wider text-gray-400"
                          style={{ gridTemplateColumns: '1.5rem minmax(0,1fr) minmax(148px,1fr) 88px 72px 88px' }}>
                          <span />
                          <span>Property</span>
                          <span className="text-left pl-1">Mode</span>
                          <span className="text-center">Limit</span>
                          <span className="text-center">Cost</span>
                          <span className="text-center">Sell</span>
                        </div>

                        {rows.map((row) => {
                          const line = form.builder_line_items.find((li) => li.feature_key === row.feature_key);
                          const checked = !!line;
                          const selectedUnit = line?.price_unit || row.price_unit;
                          const billingForSelected = getLinePriceAndLimitForRow(row, selectedUnit, row.category || '');
                          const limitUnit =
                            billingForSelected.data_limit_unit ||
                            FEATURE_LIMIT_UNITS[row.feature_key] ||
                            row.data_limit_unit ||
                            null;
                          const radioUnit = displayUnitForRadios(row, line);
                          const limitCap = getMaxDataLimitCap(row);
                          const unitOptions = getPackageUnitOptionsForRow(row);

                          return (
                            <div
                              key={row.feature_key}
                              className={`grid items-center gap-2 px-4 py-3 transition-colors ${checked ? 'bg-gray-50/60 dark:bg-gray-800/25' : 'hover:bg-gray-50/50 dark:hover:bg-gray-800/30'}`}
                              style={{ gridTemplateColumns: '1.5rem minmax(0,1fr) minmax(148px,1fr) 88px 72px 88px' }}
                            >
                              {/* Checkbox */}
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => toggleProperty(row)}
                                className="w-4 h-4 rounded accent-amber-500 cursor-pointer"
                              />

                              {/* Name + key */}
                              <div className="min-w-0">
                                <div className={`text-sm font-medium truncate ${checked ? 'text-gray-900 dark:text-gray-100' : 'text-gray-700 dark:text-gray-300'}`}>
                                  {row.label}
                                </div>
                                {row.description && (
                                  <div className="text-[10px] text-gray-400 truncate mt-0.5">{row.description}</div>
                                )}
                              </div>

                              {/* Unit: options depend on feature (Calling vs Messaging vs integrations, etc.) */}
                              <div
                                className="flex flex-col gap-1 items-stretch justify-center min-w-0"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {unitOptions.map((opt) => (
                                  <label
                                    key={opt.value}
                                    className={`flex items-center gap-1.5 cursor-pointer rounded px-1 py-0.5 text-[10px] leading-tight ${
                                      radioUnit === opt.value
                                        ? 'text-gray-900 dark:text-gray-100 font-medium'
                                        : 'text-gray-500 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-gray-800/40'
                                    }`}
                                  >
                                    <input
                                      type="radio"
                                      name={`pkg-unit-${row.feature_key}`}
                                      className="w-3 h-3 accent-amber-500 shrink-0"
                                      checked={radioUnit === opt.value}
                                      onChange={() => handlePackageUnitSelect(row, opt.value)}
                                    />
                                    <span className="select-none">{opt.label}</span>
                                  </label>
                                ))}
                                {!radioUnit && (
                                  <p className="text-[9px] text-gray-400 mt-0.5 px-1">
                                    {checked ? 'Select a billing unit' : 'Pick a unit to add this line'}
                                  </p>
                                )}
                              </div>

                              {/* Limit — editable per package, capped by module max */}
                              <div className="text-center">
                                {checked && line ? (
                                  <div className="flex flex-col items-center gap-0.5">
                                    <input
                                      type="number"
                                      min={0}
                                      max={limitCap}
                                      step={1}
                                      value={line.data_limit != null && line.data_limit > 0 ? line.data_limit : ''}
                                      onChange={(e) =>
                                        patchLineDataLimit(
                                          row,
                                          row.feature_key,
                                          e.target.value === '' ? 0 : +e.target.value,
                                        )
                                      }
                                      className="w-[4.25rem] text-xs text-center px-1 py-1 rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 focus:ring-1 focus:ring-amber-500 outline-none"
                                      title={`Max ${limitCap} (set in Modules → Pricing for this property)`}
                                    />
                                    {limitUnit ? (
                                      <span className="text-[9px] text-gray-400">{limitUnit}</span>
                                    ) : null}
                                  </div>
                                ) : (
                                  <span className="text-xs text-gray-400">
                                    {row.data_limit_default ? `${row.data_limit_default} ${row.data_limit_unit || ''}` : '—'}
                                  </span>
                                )}
                              </div>

                              {/* Cost price from Modules (read-only) */}
                              <div className="text-center">
                                {checked && line ? (
                                  <span className="text-xs font-medium text-gray-700 dark:text-gray-200">
                                    ${Number(line.line_price).toFixed(2)}
                                  </span>
                                ) : (
                                  <span className="text-xs text-gray-400">
                                    {row.base_price_usd > 0 ? `$${row.base_price_usd.toFixed(2)}` : '—'}
                                  </span>
                                )}
                              </div>

                              {/* Sell price — editable; sums to list total */}
                              <div className="text-center">
                                {checked && line ? (
                                  <div className="flex items-center justify-center gap-0.5">
                                    <span className="text-xs text-gray-400">$</span>
                                    <input
                                      type="number"
                                      min={0}
                                      step={0.01}
                                      value={line.sell_price ?? line.line_price}
                                      onChange={(e) => patchLineSellPrice(row.feature_key, +e.target.value)}
                                      className="w-[4.5rem] text-xs text-center px-1.5 py-1 rounded-lg border border-amber-300 dark:border-amber-700 bg-white dark:bg-gray-800 focus:ring-1 focus:ring-amber-500 outline-none font-semibold text-amber-700 dark:text-amber-300"
                                    />
                                  </div>
                                ) : (
                                  <span className="text-xs text-gray-400">—</span>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Selected properties summary */}
          {form.builder_line_items.length > 0 && (
            <div className="mt-4 rounded-xl border border-amber-200 dark:border-amber-800 bg-amber-50/50 dark:bg-amber-900/10 p-4">
              <div className="text-xs font-semibold text-amber-700 dark:text-amber-300 mb-2">
                Selected Properties ({form.builder_line_items.length})
              </div>
              <div className="space-y-1">
                {form.builder_line_items.map((li) => {
                  const modRow = moduleCategories
                    .flatMap((c) => moduleByCategory[c] || [])
                    .find((r) => r.feature_key === li.feature_key);
                  const pu = li.price_unit || '';
                  const billing =
                    modRow && pu
                      ? getLinePriceAndLimitForRow(modRow, pu, modRow.category || '')
                      : { data_limit: null as number | null, data_limit_unit: null as string | null };
                  const limPart =
                    li.data_limit != null && li.data_limit > 0
                      ? ` · ${li.data_limit}${billing.data_limit_unit ? ` ${billing.data_limit_unit}` : ''}`
                      : '';
                  return (
                    <div key={li.feature_key} className="flex items-start justify-between gap-3 text-xs">
                      <span className="text-gray-700 dark:text-gray-300 min-w-0">
                        {li.label || li.feature_key}
                        <span className="block text-[10px] text-gray-500 mt-0.5">
                          {labelForBillingUnitContext(pu, modRow?.category, li.feature_key)}
                          {limPart}
                        </span>
                      </span>
                      <span className="font-semibold text-amber-700 dark:text-amber-400 shrink-0">
                        ${lineListAmount(li).toFixed(2)}
                        <span className="font-normal text-gray-400 ml-1">sell</span>
                      </span>
                    </div>
                  );
                })}
              </div>
              <div className="mt-2 pt-2 border-t border-amber-200 dark:border-amber-800 space-y-1.5">
                <div className="flex justify-between items-center text-xs text-gray-600 dark:text-gray-400">
                  <span>List total</span>
                  <span className="font-medium text-gray-800 dark:text-gray-200">${listPriceTotal.toFixed(2)}/mo</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-xs font-semibold text-amber-700 dark:text-amber-300">Sale price</span>
                  <span className="text-base font-bold text-amber-700 dark:text-amber-300">${salePrice.toFixed(2)}/mo</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="flex items-center gap-3 px-6 py-4 border-t border-gray-100 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-800/50">
        <button type="submit" className="btn-primary">{submitLabel}</button>
        <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>
        <span className="text-xs text-gray-400 ml-auto">
          {form.builder_line_items.length} properties · sale ${salePrice.toFixed(2)} · list ${listPriceTotal.toFixed(2)}/mo
        </span>
      </div>
    </form>
  );
}

// ─── Packages Tab ────────────────────────────────────────────────────────────

function PackagesTab() {
  const [packages, setPackages] = useState<Package[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Package | null>(null);
  const [form, setForm] = useState<typeof emptyForm>(emptyForm);

  const load = () => {
    adminApi.getPlans()
      .then(({ data }) => setPackages(data))
      .catch(() => toast.error('Failed to load packages'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const filtered = packages.filter((p) => {
    if (search && !p.name.toLowerCase().includes(search.toLowerCase()) && !p.slug.toLowerCase().includes(search.toLowerCase())) return false;
    if (statusFilter === 'active' && !p.is_active) return false;
    if (statusFilter === 'inactive' && p.is_active) return false;
    return true;
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createPlan({
        name: form.name,
        price_monthly: form.price_monthly,
        price_annually: null,
        billing_period_months: 1,
        billing_period_pricing: serializeBpp(form.billing_period_pricing),
        max_calls_per_month: form.max_calls_per_month,
        max_documents: form.max_documents,
        features: form.features,
        feature_limits: form.feature_limits,
        builder_line_items: form.builder_line_items,
      });
      toast.success('Package created');
      setShowForm(false);
      setForm(emptyForm);
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to create'); }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await adminApi.updatePlan(editing.id, {
        name: form.name,
        price_monthly: form.price_monthly,
        price_annually: null,
        billing_period_months: 1,
        billing_period_pricing: serializeBpp(form.billing_period_pricing),
        max_calls_per_month: form.max_calls_per_month,
        max_documents: form.max_documents,
        features: form.features,
        feature_limits: form.feature_limits,
        builder_line_items: form.builder_line_items,
      });
      toast.success('Package updated');
      setEditing(null);
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to update'); }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Delete package "${name}"? This cannot be undone.`)) return;
    try { await adminApi.deletePlan(id); toast.success('Package deleted'); load(); }
    catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to delete'); }
  };

  const handleToggleActive = async (p: Package) => {
    try {
      await adminApi.updatePlan(p.id, { is_active: !p.is_active });
      toast.success(p.is_active ? 'Package deactivated' : 'Package activated');
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const startEdit = (p: Package) => {
    setEditing(p);
    setShowForm(false);
    setForm({
      name: p.name,
      price_monthly: p.price_monthly,
      billing_period_months: 1,
      billing_period_pricing: mergeBppFromApi(p.billing_period_pricing),
      max_calls_per_month: p.max_calls_per_month,
      max_documents: p.max_documents,
      features: p.features || [],
      feature_limits: p.feature_limits || {},
      builder_line_items: Array.isArray(p.builder_line_items) ? p.builder_line_items : [],
      is_active: p.is_active,
    });
    setTimeout(() => document.getElementById('pkg-form')?.scrollIntoView({ behavior: 'smooth' }), 50);
  };

  const cancelForm = () => { setShowForm(false); setEditing(null); setForm(emptyForm); };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search packages..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </div>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {(['all', 'active', 'inactive'] as const).map((s) => (
            <button key={s} onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === s ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
        <span className="text-sm text-gray-400">{filtered.length} package{filtered.length !== 1 ? 's' : ''}</span>
        <button onClick={() => { setShowForm(true); setEditing(null); setForm(emptyForm); }}
          className="btn-primary flex items-center gap-2 ml-auto"><Plus className="w-4 h-4" /> New Package
        </button>
      </div>

      {/* Create Form */}
      {showForm && (
        <div id="pkg-form">
          <PackageForm
            title="Create New Package"
            form={form} setForm={setForm}
            onSubmit={handleCreate} onCancel={cancelForm}
            submitLabel="Create Package"
          />
        </div>
      )}

      {/* Edit Form */}
      {editing && (
        <div id="pkg-form">
          <PackageForm
            title={`Edit Package: ${editing.name}`}
            form={form} setForm={setForm}
            onSubmit={handleUpdate} onCancel={cancelForm}
            submitLabel="Save Changes"
            isEdit
          />
        </div>
      )}

      {/* Package Cards */}
      <div className="grid gap-4">
        {filtered.map((p) => {
          const catalogKeys = new Set(FEATURES_CATALOG.map((f) => f.key));
          const knownFeatures = (p.features || []).filter((k) => catalogKeys.has(k));
          const unknownFeatures = (p.features || []).filter((k) => !catalogKeys.has(k));
          const byCategory = CATEGORIES.map((cat) => ({
            cat,
            items: FEATURES_CATALOG.filter((f) => f.category === cat && knownFeatures.includes(f.key)),
          })).filter((g) => g.items.length > 0);

          return (
            <div key={p.id} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-hidden">
              {/* Header */}
              <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700/50">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center shadow">
                    <Package className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-gray-900 dark:text-white">{p.name}</span>
                      <code className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-500 px-1.5 py-0.5 rounded font-mono">{p.slug}</code>
                      {!p.is_active && (
                        <span className="text-xs bg-gray-200 dark:bg-gray-700 text-gray-500 px-2 py-0.5 rounded-full">Inactive</span>
                      )}
                      {(p.promotions || []).map((pr) => (
                        <span
                          key={pr.id}
                          title={formatPromoDateRange(pr.starts_at, pr.ends_at)}
                          className={`inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide px-2 py-0.5 rounded-full border ${
                            pr.status === 'active'
                              ? 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-300 border-rose-200/60 dark:border-rose-700/40'
                              : pr.status === 'upcoming'
                                ? 'bg-sky-50 dark:bg-sky-900/20 text-sky-700 dark:text-sky-300 border-sky-200/60 dark:border-sky-700/40'
                                : 'bg-gray-100 dark:bg-gray-700 text-gray-500 border-gray-200 dark:border-gray-600'
                          }`}
                        >
                          <Tag className="w-3 h-3" /> Promo: {pr.name}
                        </span>
                      ))}
                    </div>
                    {(p.promotions || []).some((x) => x.starts_at && x.ends_at) && (
                      <p className="text-[11px] text-gray-500 dark:text-gray-400 mt-1">
                        {(p.promotions || []).map((pr) => (
                          <span key={pr.id} className="mr-3">
                            <span className="font-medium text-gray-600 dark:text-gray-300">{pr.name}:</span>{' '}
                            {formatPromoDateRange(pr.starts_at, pr.ends_at)}
                            {pr.status !== 'active' && (
                              <span className="text-amber-600 dark:text-amber-400 ml-1">({pr.status})</span>
                            )}
                          </span>
                        ))}
                      </p>
                    )}
                    <p className="text-sm text-gray-500 mt-0.5 flex flex-wrap gap-x-2 gap-y-0.5">
                      <span className="font-semibold text-gray-700 dark:text-gray-300">
                        ${p.price_monthly}/mo
                      </span>
                      {(() => {
                        const listSum = (p.builder_line_items || []).reduce(
                          (s, li) => s + lineListAmount(li as BuilderLineItem),
                          0
                        );
                        return listSum > 0 ? (
                          <span className="text-gray-500 dark:text-gray-400">List ${listSum.toFixed(2)}/mo</span>
                        ) : null;
                      })()}
                      <span className="text-gray-300 dark:text-gray-600">·</span>
                      <span>{p.max_calls_per_month.toLocaleString()} calls/mo</span>
                      <span className="text-gray-300 dark:text-gray-600">·</span>
                      <span>{p.max_documents} docs</span>
                      <span className="text-gray-300 dark:text-gray-600">·</span>
                      <span className="text-amber-600 dark:text-amber-400 font-medium">{knownFeatures.length} features</span>
                      {Object.keys(p.feature_limits || {}).length > 0 && (
                        <span className="text-blue-500 dark:text-blue-400">
                          · {Object.keys(p.feature_limits).length} feature limits set
                        </span>
                      )}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button onClick={() => handleToggleActive(p)}
                    className={`p-2 rounded-lg transition-colors ${p.is_active ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-600' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}
                    title={p.is_active ? 'Deactivate' : 'Activate'}>
                    {p.is_active ? <Check className="w-4 h-4" /> : <X className="w-4 h-4" />}
                  </button>
                  <button onClick={() => startEdit(p)}
                    className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500">
                    <Pencil className="w-4 h-4" />
                  </button>
                  <button onClick={() => handleDelete(p.id, p.name)}
                    className="p-2 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-red-500">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {/* Feature chips by category */}
              {byCategory.length > 0 && (
                <div className="px-6 py-4 space-y-3">
                  {byCategory.map(({ cat, items }) => (
                    <div key={cat} className="flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider w-28 shrink-0">{cat}</span>
                      {items.map((f) => (
                        <span key={f.key}
                          className="inline-flex items-center gap-1 text-xs bg-amber-50 dark:bg-amber-900/20 text-amber-800 dark:text-amber-300 px-2 py-0.5 rounded-full border border-amber-200/50 dark:border-amber-700/30">
                          <Check className="w-2.5 h-2.5" /> {f.label}
                        </span>
                      ))}
                    </div>
                  ))}
                  {unknownFeatures.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {unknownFeatures.map((k) => (
                        <span key={k} className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-500 px-2 py-0.5 rounded-full font-mono">{k}</span>
                      ))}
                    </div>
                  )}
                </div>
              )}
              {/* Feature limits summary */}
              {Object.keys(p.feature_limits || {}).length > 0 && (
                <div className="px-6 pb-4">
                  <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider mb-2">Per-Feature Limits</p>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(p.feature_limits).map(([fk, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === fk)?.label || fk;
                      return (
                        <span key={fk} className="inline-flex items-center gap-1 text-xs bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300 px-2.5 py-0.5 rounded-full border border-blue-200/50 dark:border-blue-700/30">
                          {label}: {lim.value > 0 ? `${lim.value.toLocaleString()} ${lim.unit}/mo` : 'Unlimited'}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
              {byCategory.length === 0 && (p.features || []).length === 0 && (
                <div className="px-6 py-3 text-xs text-gray-400 italic">No features assigned to this package.</div>
              )}
            </div>
          );
        })}
        {filtered.length === 0 && (
          <div className="text-center py-12 text-gray-400">
            <Package className="w-10 h-10 mx-auto mb-2 opacity-30" />
            <p>No packages match your filters</p>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Add-ons Tab ─────────────────────────────────────────────────────────────

const ADDON_UNITS = ['calls', 'messages', 'leads', 'tokens', 'documents', 'emails', 'imports', 'campaigns', 'syncs', 'lists'];

const emptyAddon = {
  slug: '',
  feature_key: '',
  name: '',
  description: '',
  unit: 'calls',
  quantity: 100,
  price: 0,
  individual_price: 0,
  is_active: true,
  sort_order: 0,
};

// Extracted as top-level component to prevent remount on parent re-render (fixes focus loss bug)
function AddonForm({
  title,
  isNew,
  form,
  setForm,
  onSubmit,
  onCancel,
}: {
  title: string;
  isNew?: boolean;
  form: typeof emptyAddon;
  setForm: (f: typeof emptyAddon) => void;
  onSubmit: (e: React.FormEvent) => void;
  onCancel: () => void;
}) {
  return (
    <form onSubmit={onSubmit}
      className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100 dark:border-gray-700">
        <h2 className="font-semibold text-gray-900 dark:text-white">{title}</h2>
      </div>
      <div className="p-6 grid grid-cols-2 gap-4">
        {isNew && (
          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Slug <span className="text-red-500">*</span></label>
            <input type="text" placeholder="e.g. calls-500-topup" value={form.slug} required
              onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-') })}
              className="input-field w-full" />
          </div>
        )}
        <div className={isNew ? '' : 'col-span-2 sm:col-span-1'}>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Add-on Name <span className="text-red-500">*</span></label>
          <input type="text" placeholder="e.g. 500 Extra Calls" value={form.name} required
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className="input-field w-full" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Feature Key <span className="text-red-500">*</span></label>
          <select value={form.feature_key} required
            onChange={(e) => setForm({ ...form, feature_key: e.target.value })}
            className="input-field w-full">
            <option value="">— select feature —</option>
            {FEATURES_CATALOG.map((f) => (
              <option key={f.key} value={f.key}>{f.label} ({f.key})</option>
            ))}
          </select>
        </div>
        <div className="col-span-2">
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Description</label>
          <input type="text" placeholder="Optional short description" value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="input-field w-full" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Unit</label>
          <select value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })}
            className="input-field w-full">
            {ADDON_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Quantity <span className="text-gray-400 font-normal">(units per purchase)</span></label>
          <input type="number" min={1} value={form.quantity}
            onChange={(e) => setForm({ ...form, quantity: +e.target.value })}
            className="input-field w-full" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Add-on / Top-up Price (USD) <span className="text-gray-400 font-normal">— one-time buy</span></label>
          <input type="number" min={0} step="0.01" placeholder="9.99" value={form.price || ''}
            onChange={(e) => setForm({ ...form, price: +e.target.value })}
            className="input-field w-full" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Individual / Standalone Price (USD) <span className="text-gray-400 font-normal">— sold as a feature module</span></label>
          <input type="number" min={0} step="0.01" placeholder="29.99" value={form.individual_price || ''}
            onChange={(e) => setForm({ ...form, individual_price: +e.target.value })}
            className="input-field w-full" />
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Sort Order</label>
          <input type="number" min={0} value={form.sort_order}
            onChange={(e) => setForm({ ...form, sort_order: +e.target.value })}
            className="input-field w-full" />
        </div>
        <div className="flex items-center gap-2 mt-2">
          <input type="checkbox" id="addon-active" checked={form.is_active}
            onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            className="w-4 h-4 accent-amber-500" />
          <label htmlFor="addon-active" className="text-sm text-gray-700 dark:text-gray-300">Active (visible to users)</label>
        </div>
      </div>
      <div className="flex items-center gap-3 px-6 py-4 border-t border-gray-100 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-800/50">
        <button type="submit" className="btn-primary">{isNew ? 'Create Add-on' : 'Save Changes'}</button>
        <button type="button" onClick={onCancel} className="btn-secondary">Cancel</button>
      </div>
    </form>
  );
}

function AddonsTab() {
  const [addons, setAddons] = useState<AddonItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<AddonItem | null>(null);
  const [form, setForm] = useState<typeof emptyAddon>(emptyAddon);

  const load = () => {
    setLoading(true);
    adminApi.getAddons()
      .then(({ data }) => setAddons(data || []))
      .catch(() => toast.error('Failed to load add-ons'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createAddon({ ...form, individual_price: form.individual_price || null });
      toast.success('Add-on created');
      setShowForm(false);
      setForm(emptyAddon);
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to create'); }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await adminApi.updateAddon(editing.id, {
        name: form.name,
        description: form.description,
        unit: form.unit,
        quantity: form.quantity,
        price: form.price,
        individual_price: form.individual_price || null,
        is_active: form.is_active,
        sort_order: form.sort_order,
      });
      toast.success('Add-on updated');
      setEditing(null);
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to update'); }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Delete add-on "${name}"?`)) return;
    try { await adminApi.deleteAddon(id); toast.success('Add-on deleted'); load(); }
    catch (err: any) { toast.error(err.response?.data?.detail || 'Failed to delete'); }
  };

  const startEdit = (a: AddonItem) => {
    setEditing(a);
    setShowForm(false);
    setForm({
      slug: a.slug, feature_key: a.feature_key, name: a.name,
      description: a.description || '', unit: a.unit, quantity: a.quantity,
      price: a.price, individual_price: a.individual_price ?? 0,
      is_active: a.is_active, sort_order: a.sort_order,
    });
  };

  const cancelForm = () => { setShowForm(false); setEditing(null); setForm(emptyAddon); };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Add-ons Catalog</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Purchasable top-ups (like Upwork connects) and standalone feature modules. Set the price per quantity bundle here.
          </p>
        </div>
        <button onClick={() => { setShowForm(true); setEditing(null); setForm(emptyAddon); }}
          className="btn-primary flex items-center gap-2"><Plus className="w-4 h-4" /> New Add-on</button>
      </div>

      {showForm && (
        <AddonForm title="Create Add-on" isNew form={form} setForm={setForm}
          onSubmit={handleCreate} onCancel={cancelForm} />
      )}
      {editing && (
        <AddonForm title={`Edit: ${editing.name}`} form={form} setForm={setForm}
          onSubmit={handleUpdate} onCancel={cancelForm} />
      )}

      {addons.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <DollarSign className="w-10 h-10 mx-auto mb-3 opacity-30" />
          <p className="font-medium">No add-ons yet</p>
          <p className="text-sm mt-1">Create purchasable top-ups so users can buy more calls, messages, leads, etc.</p>
        </div>
      ) : (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <th className="text-left py-3 px-4 font-medium text-gray-500">Add-on</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Feature</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Bundle</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Add-on Price</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Individual Price</th>
                <th className="text-center py-3 px-4 font-medium text-gray-500">Status</th>
                <th className="w-20"></th>
              </tr>
            </thead>
            <tbody>
              {addons.map((a) => {
                const featureLabel = FEATURES_CATALOG.find((f) => f.key === a.feature_key)?.label || a.feature_key;
                return (
                  <tr key={a.id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="py-3 px-4">
                      <p className="font-medium text-gray-900 dark:text-white">{a.name}</p>
                      {a.description && <p className="text-xs text-gray-400 mt-0.5">{a.description}</p>}
                      <code className="text-[10px] text-gray-400 font-mono">{a.slug}</code>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-xs px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300">
                        {featureLabel}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-sm">
                      {a.quantity.toLocaleString()} <span className="text-gray-400 text-xs">{a.unit}</span>
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-semibold text-gray-900 dark:text-white">
                      ${a.price.toFixed(2)}
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-gray-500">
                      {a.individual_price ? `$${a.individual_price.toFixed(2)}/mo` : <span className="text-gray-300">—</span>}
                    </td>
                    <td className="py-3 px-4 text-center">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${a.is_active ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}>
                        {a.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-center">
                      <div className="flex items-center gap-1 justify-center">
                        <button onClick={() => startEdit(a)}
                          className="p-1.5 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"><Pencil className="w-3.5 h-3.5 text-gray-400" /></button>
                        <button onClick={() => handleDelete(a.id, a.name)}
                          className="p-1.5 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg"><Trash2 className="w-3.5 h-3.5 text-red-400" /></button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ─── Package Subscriptions Tab ───────────────────────────────────────────────

function ClientPackagesTab() {
  const [rows, setRows] = useState<ClientSubscription[]>([]);
  const [plans, setPlans] = useState<Package[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [packageFilter, setPackageFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');

  useEffect(() => {
    setLoading(true);
    Promise.all([adminApi.getBillingSubscriptions(), adminApi.getPlans()])
      .then(([subsRes, plansRes]) => {
        setRows(subsRes.data || []);
        setPlans(plansRes.data || []);
      })
      .catch(() => toast.error('Failed to load client package analytics'))
      .finally(() => setLoading(false));
  }, []);

  const planMap = new Map(plans.map((p) => [p.slug, p]));

  const filtered = rows.filter((r) => {
    const plan = planMap.get(r.subscription_plan);
    const packageName = plan?.name || r.subscription_plan;
    if (search && !r.name.toLowerCase().includes(search.toLowerCase()) && !packageName.toLowerCase().includes(search.toLowerCase())) return false;
    if (packageFilter && r.subscription_plan !== packageFilter) return false;
    if (statusFilter === 'active' && !r.is_active) return false;
    if (statusFilter === 'inactive' && r.is_active) return false;
    return true;
  });

  const totalMRR = filtered.reduce((sum, r) => sum + (r.price || 0), 0);
  const totalCalls = filtered.reduce((sum, r) => sum + (r.calls_used || 0), 0);
  const totalDocs = filtered.reduce((sum, r) => sum + (r.docs_used || 0), 0);
  const totalTokens = filtered.reduce((sum, r) => sum + (r.tokens_used || 0), 0);

  if (loading) {
    return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-gray-800/70 p-4">
          <p className="text-xs text-gray-500">Clients</p>
          <p className="text-xl font-bold text-gray-900 dark:text-white">{filtered.length}</p>
        </div>
        <div className="rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-gray-800/70 p-4">
          <p className="text-xs text-gray-500">Monthly Spend (MRR)</p>
          <p className="text-xl font-bold text-emerald-600"><DollarSign className="w-4 h-4 inline mr-1" />{totalMRR.toLocaleString()}</p>
        </div>
        <div className="rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-gray-800/70 p-4">
          <p className="text-xs text-gray-500">Calls Used (Month)</p>
          <p className="text-xl font-bold text-blue-600">{totalCalls.toLocaleString()}</p>
        </div>
        <div className="rounded-xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-gray-800/70 p-4">
          <p className="text-xs text-gray-500">Feature Usage Signals</p>
          <p className="text-xl font-bold text-amber-600">{totalDocs.toLocaleString()} docs · {(totalTokens / 1000).toFixed(1)}K tokens</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search client or package..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none"
          />
        </div>
        <select
          value={packageFilter}
          onChange={(e) => setPackageFilter(e.target.value)}
          className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none"
        >
          <option value="">All Packages</option>
          {plans.map((p) => <option key={p.slug} value={p.slug}>{p.name}</option>)}
        </select>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {(['all', 'active', 'inactive'] as const).map((s) => (
            <button key={s} onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === s ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200/60 dark:border-gray-700/60 bg-white dark:bg-gray-800/70 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200 dark:border-gray-700">
              <th className="text-left py-3 px-4 font-medium text-gray-500">Client</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Package</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Assigned Features</th>
              <th className="text-right py-3 px-4 font-medium text-gray-500">Spend</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Usage & Modules</th>
              <th className="text-center py-3 px-4 font-medium text-gray-500">Status</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((r) => {
              const plan = planMap.get(r.subscription_plan);
              const featureKeys = plan?.features || [];
              const featureLabels = featureKeys.map((k) => FEATURES_CATALOG.find((f) => f.key === k)?.label || k);
              return (
                <tr key={r.id} className="border-b border-gray-100 dark:border-gray-800 align-top">
                  <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{r.name}</td>
                  <td className="py-3 px-4">
                    <span className="px-2 py-0.5 rounded-full text-xs bg-gray-100 dark:bg-gray-700">
                      {plan?.name || r.subscription_plan}
                    </span>
                  </td>
                  <td className="py-3 px-4 max-w-md">
                    {featureLabels.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {featureLabels.slice(0, 6).map((f) => (
                          <span key={f} className="text-xs px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-900/20 text-amber-700 dark:text-amber-300">{f}</span>
                        ))}
                        {featureLabels.length > 6 && (
                          <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-500">+{featureLabels.length - 6} more</span>
                        )}
                      </div>
                    ) : (
                      <span className="text-xs text-gray-400">No features assigned</span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-right font-mono">${(r.price || 0).toLocaleString()}/mo</td>
                  <td className="py-3 px-4">
                    <div className="text-xs text-gray-600 dark:text-gray-300">
                      <div>Calls: {r.calls_used}/{r.calls_limit > 0 ? r.calls_limit : '∞'}</div>
                      <div>Docs: {r.docs_used}/{r.docs_limit > 0 ? r.docs_limit : '∞'}</div>
                      <div>Tokens: {r.tokens_used.toLocaleString()}</div>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {[
                          ['Outbound', featureKeys.includes('outbound_calling') || featureKeys.includes('lead_management')],
                          ['Inbound', featureKeys.includes('inbound_calling')],
                          ['WhatsApp', featureKeys.includes('whatsapp')],
                          ['CRM', featureKeys.some((k) => k.startsWith('crm_'))],
                          ['Google', featureKeys.some((k) => ['google_sheets', 'google_calendar', 'gmail'].includes(k))],
                          ['KB', featureKeys.some((k) => k.startsWith('knowledge_base_'))],
                        ].map(([label, enabled]) => (
                          <span
                            key={String(label)}
                            className={`px-1.5 py-0.5 rounded text-[10px] ${enabled ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}
                          >
                            {String(label)}
                          </span>
                        ))}
                      </div>
                    </div>
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${r.is_active ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300' : 'bg-gray-100 dark:bg-gray-700 text-gray-500'}`}>
                      {r.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                </tr>
              );
            })}
            {filtered.length === 0 && (
              <tr><td colSpan={6} className="py-10 text-center text-gray-400">No client package data found</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

export default function AdminPackages() {
  const [tab, setTab] = useState<Tab>('packages');

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Package className="w-6 h-6" /> Packages
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">Manage subscription packages and the master features catalog.</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1 w-fit">
        {([
          { key: 'packages', icon: Package, label: 'Packages' },
          { key: 'catalog',  icon: BookOpen, label: 'Features Catalog' },
          { key: 'addons',   icon: DollarSign, label: 'Add-ons' },
          { key: 'clients',  icon: BarChart3,  label: 'Package Subscriptions' },
        ] as const).map(({ key, icon: Icon, label }) => (
          <button key={key} onClick={() => setTab(key)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${tab === key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'}`}>
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === 'packages' && <PackagesTab />}
      {tab === 'catalog'  && <CatalogTab />}
      {tab === 'addons'   && <AddonsTab />}
      {tab === 'clients'  && <ClientPackagesTab />}
    </div>
  );
}
