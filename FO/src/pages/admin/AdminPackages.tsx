import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Plus, Pencil, Trash2, Check, X, Search, Package, BookOpen, Coins,
  Phone, Megaphone, Users, FileText, Globe, Database, MessageCircle,
  Mail, Zap, ChevronDown, ChevronRight, Tag, Eye, Bot,
} from 'lucide-react';
import AdminAddonsTab from './AdminAddonsTab';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { labelForBillingUnitContext } from '../../utils/featureModuleUnits';
import { getLinePriceAndLimitForRow } from '../../utils/billingOptions';
import { computePackageLineSellPrice, isQuantityMultipliedBillingUnit } from '../../utils/packageLinePricing';
import { formatUnitPriceUsd } from '../../utils/providerPricing';
import { isVoiceBillingFeatureKey } from '../../utils/voiceBillingRules';
import { resolvePackageLimitUnit } from '../../utils/packageLimitUnits';
import { clampDataLimitForPackage, getMaxDataLimitCap } from '../../utils/propertyLimits';
import { termTotalFromMonthly } from '../../utils/planLimitDisplay';
import { getPackageUnitOptionsForRow } from '../../utils/packageUnitOptions';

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
  { key: 'follow_up_calls',       label: 'Follow-Up Call Campaigns',       category: 'Campaigns',         description: 'Outbound follow-up calls placed from the Lead Follow-Up board or follow-up campaigns' },
  { key: 'campaign_scheduling',   label: 'Campaign Scheduling',            category: 'Campaigns',         description: 'Schedule campaigns by allowed days, time windows, and timezone' },
  { key: 'custom_agent_prompt',   label: 'Custom Agent Prompt per Campaign', category: 'Campaigns',       description: 'Override the default AI system prompt on a per-campaign basis' },
  // Leads & Lists
  { key: 'lead_management',       label: 'Lead Management',                category: 'Leads & Lists',     description: 'Full contact management with status tracking, history, and filtering' },
  { key: 'lists',                 label: 'Lead Lists & Segmentation',      category: 'Leads & Lists',     description: 'Organize leads into named lists and segments' },
  { key: 'csv_import',            label: 'CSV / File Lead Import',         category: 'Leads & Lists',     description: 'Bulk import leads from CSV or Excel files' },
  { key: 'lead_followup_page',    label: 'Lead Follow-Up Dashboard',       category: 'Leads & Lists',     description: 'Dedicated follow-up management page for warm leads and email outreach' },
  // Knowledge Base
  { key: 'knowledge_base_calling',label: 'Knowledge Base (Calling)',       category: 'Knowledge Base',    description: 'Upload documents the AI references live during voice calls' },
  { key: 'knowledge_base_ecommerce', label: 'Knowledge Base (E-commerce)', category: 'Knowledge Base',    description: 'Store policies and product docs per product catalog (agency mode)' },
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
  // Email
  { key: 'bulk_email',            label: 'Bulk Email Campaigns',           category: 'Email',             description: 'Send bulk personalised email campaigns to leads and lists' },
  // Chat
  { key: 'chat_projects',         label: 'Chat Agent Projects',            category: 'Chat',              description: 'One-time per project (embed code is free). WhatsApp + handoff included. Price × limit (e.g. $2 × 5 = $10).' },
  { key: 'embed_chat_widget',     label: 'Chat Tokens (Subscription Pool)', category: 'Chat',             description: 'Monthly token pool for embed, WhatsApp AI, and order-taking. FAQ cache = 5 tokens. Addon top-ups never expire.' },
  { key: 'knowledge_base_chat',   label: 'Chat Knowledge Base',            category: 'Chat',              description: 'Documents per chat project — per document (price × doc limit).' },
  { key: 'product_projects',      label: 'Product Catalog Projects',       category: 'Chat',              description: 'Separate product stores per client. Price × catalog limit (e.g. $2 × 5 = $10).' },
  { key: 'products_catalog',      label: 'Product Catalog',                category: 'Chat',              description: 'Max products per catalog — per product only.' },
  // Phone
  { key: 'dedicated_phone_number',label: 'Dedicated Phone Number',         category: 'Phone',             description: 'Auto-provisioned dedicated Twilio phone number assigned on subscription' },
  // AI Agents (per-preset entitlement + token metering)
  { key: 'agent_marketing_pro',         label: 'Marketing Pro Agent',            category: 'AI Agents',         description: 'Fast, intelligent B2B marketing voice agent (OpenAI voice: shimmer)' },
  { key: 'agent_cold_caller',           label: 'Cold Caller Agent',              category: 'AI Agents',         description: 'Confident, direct cold-calling voice agent (OpenAI voice: echo)' },
  { key: 'agent_warm_outreach',         label: 'Warm Outreach Agent',            category: 'AI Agents',         description: 'Friendly follow-up and warm-lead voice agent (OpenAI voice: coral)' },
  { key: 'agent_consultant',            label: 'Consultant Agent',               category: 'AI Agents',         description: 'Authoritative consultant voice for complex sales (OpenAI voice: echo)' },
  { key: 'agent_sales_ace',             label: 'Sales Ace Agent',                category: 'AI Agents',         description: 'Energetic, persuasive top-performer voice agent (OpenAI voice: coral)' },
  { key: 'agent_executive',             label: 'Executive Brief Agent',          category: 'AI Agents',         description: 'Polished C-level briefing voice agent (OpenAI voice: sage)' },
  { key: 'agent_customer_support',      label: 'Customer Support Agent',         category: 'AI Agents',         description: 'Patient support voice agent for chat and inbound (OpenAI voice: coral)' },
  { key: 'agent_ecommerce_order_taker', label: 'Ecommerce Order Taker Agent',    category: 'AI Agents',         description: 'Product-focused order-taking voice agent (OpenAI voice: shimmer)' },
  // Advanced
  { key: 'custom_voice_preset',   label: 'All AI Agents (Legacy bundle)',  category: 'Advanced',          description: 'Legacy: grants all voice presets — prefer individual AI Agent modules' },
  { key: 'elevenlabs_tts',        label: 'ElevenLabs call voices',          category: 'Advanced',          description: 'Premium ElevenLabs TTS on outbound/inbound calls when enabled globally' },
  { key: 'white_label',           label: 'White Label / Custom Branding',  category: 'Advanced',          description: 'Remove platform branding and use the client\'s own brand identity' },
];

export const CATEGORY_ICONS: Record<string, typeof Phone> = {
  Calling: Phone,
  Campaigns: Megaphone,
  'Leads & Lists': Users,
  'Knowledge Base': Database,
  'Google Integrations': Globe,
  'CRM Integrations': Globe,
  Chat: MessageCircle,
  Email: Mail,
  Phone,
  'AI Agents': Bot,
  Advanced: Zap,
};

/** Catalog order for admin tabs (Modules, Package Builder, feature catalog). */
export const FEATURE_CATEGORY_ORDER = Array.from(new Set(FEATURES_CATALOG.map((f) => f.category)));

const CATEGORIES = FEATURE_CATEGORY_ORDER;

export function sortFeatureCategories(cats: string[]): string[] {
  return [...cats].sort((a, b) => {
    const ia = FEATURE_CATEGORY_ORDER.indexOf(a);
    const ib = FEATURE_CATEGORY_ORDER.indexOf(b);
    if (ia === -1 && ib === -1) return a.localeCompare(b);
    if (ia === -1) return 1;
    if (ib === -1) return -1;
    return ia - ib;
  });
}

// ─── Types ──────────────────────────────────────────────────────────────────

/** Which features support per-package quantity limits */
export const FEATURE_LIMIT_UNITS: Record<string, string> = {
  outbound_calling:       'calls',
  inbound_calling:        'calls',
  lead_management:        'leads',
  campaigns:              'campaigns',
  follow_up_calls:        'calls',
  bulk_email:             'emails',
  knowledge_base_calling: 'documents',
  knowledge_base_chat:    'documents',
  knowledge_base_ecommerce: 'documents',
  csv_import:             'imports',
  lists:                  'lists',
  products_catalog:       'products',
  chat_projects:          'projects',
  product_projects:       'catalogs',
  agent_marketing_pro:         'tokens',
  agent_cold_caller:           'tokens',
  agent_warm_outreach:         'tokens',
  agent_consultant:            'tokens',
  agent_sales_ace:             'tokens',
  agent_executive:             'tokens',
  agent_customer_support:      'tokens',
  agent_ecommerce_order_taker: 'tokens',
};

/** Package builder limit column — catalog/inventory caps only (not order volume). */
export const FEATURES_WITH_PACKAGE_LIMIT = new Set<string>([
  'outbound_calling',
  'inbound_calling',
  'lead_management',
  'campaigns',
  'follow_up_calls',
  'bulk_email',
  'knowledge_base_calling',
  'knowledge_base_chat',
  'knowledge_base_ecommerce',
  'csv_import',
  'lists',
  'products_catalog',
  'chat_projects',
  'product_projects',
  'agent_marketing_pro',
  'agent_cold_caller',
  'agent_warm_outreach',
  'agent_consultant',
  'agent_sales_ace',
  'agent_executive',
  'agent_customer_support',
  'agent_ecommerce_order_taker',
]);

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
  data_limit_unit?: string | null;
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
  /** Includes `_meta.offered` for billing lengths; legacy rows may have per-period price rules. */
  billing_period_pricing?: Record<string, unknown>;
  max_calls_per_month: number;
  max_documents: number;
  features: string[];
  feature_limits: Record<string, FeatureLimit>;
  builder_line_items?: BuilderLineItem[];
  is_active: boolean;
  show_on_website?: boolean;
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

type Tab = 'catalog' | 'packages';

/** Default renewal keys when API has not loaded yet (matches backend seed). */
export const FALLBACK_OFFERABLE_BILLING_KEYS = ['3', '9', '12'] as const;

const BPP_PERIOD_LABEL_DEFAULT: Record<string, string> = {
  '1': '1 month',
  '3': '3 months',
  '9': '9 months',
  '12': '12 months',
};

/** Which renewal lengths this package sells (stored in billing_period_pricing._meta). Excludes 1 — legacy `1` entries are dropped. */
export function parseOfferedPeriodsFromApi(
  api: Record<string, unknown> | undefined | null,
  offerableUi: readonly string[] = [...FALLBACK_OFFERABLE_BILLING_KEYS],
): string[] {
  const offerable = new Set<string>(offerableUi.map(String));
  const defaultRenewals = [...offerableUi].map(String).sort((a, b) => Number(a) - Number(b));
  if (!api || typeof api !== 'object') return [...defaultRenewals];
  const meta = api._meta as { offered?: string[] } | undefined;
  if (meta?.offered && Array.isArray(meta.offered) && meta.offered.length > 0) {
    const filtered = meta.offered.filter((k) => offerable.has(String(k)));
    return filtered.length ? filtered.sort((a, b) => Number(a) - Number(b)) : [...defaultRenewals];
  }
  return [...defaultRenewals];
}

function serializeOfferedPeriodsOnly(
  offered: string[],
  offerableUi: readonly string[] = [...FALLBACK_OFFERABLE_BILLING_KEYS],
): Record<string, unknown> {
  const offerable = new Set<string>(offerableUi.map(String));
  const keys = [...new Set(offered.map(String))].filter((k) => offerable.has(k));
  const final = keys.length ? keys : [...offerableUi].map(String);
  final.sort((a, b) => Number(a) - Number(b));
  return { _meta: { offered: final } };
}

type PackageFormState = {
  name: string;
  price_monthly: number;
  billing_period_months: number;
  billing_periods_offered: string[];
  max_calls_per_month: number;
  max_documents: number;
  features: string[];
  feature_limits: Record<string, FeatureLimit>;
  builder_line_items: BuilderLineItem[];
  is_active: boolean;
};

function buildEmptyPackageForm(offerableKeys: string[]): PackageFormState {
  const sorted = [...offerableKeys].map(String).sort((a, b) => Number(a) - Number(b));
  const renewals = sorted.length ? sorted : [...FALLBACK_OFFERABLE_BILLING_KEYS].map(String);
  return {
    name: '',
    price_monthly: 0,
    billing_period_months: 1,
    billing_periods_offered: renewals,
    max_calls_per_month: 0,
    max_documents: 0,
    features: [] as string[],
    feature_limits: {} as Record<string, FeatureLimit>,
    builder_line_items: [] as BuilderLineItem[],
    is_active: true,
  };
}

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
  offerableRenewalKeys,
  periodLabels,
}: {
  title: string;
  form: PackageFormState;
  setForm: React.Dispatch<React.SetStateAction<PackageFormState>>;
  onSubmit: (e: React.FormEvent) => void;
  onCancel: () => void;
  submitLabel: string;
  isEdit?: boolean;
  offerableRenewalKeys: string[];
  periodLabels: Record<string, string>;
}) {
  const labelForRenewalPeriod = (pk: string) =>
    periodLabels[pk] || BPP_PERIOD_LABEL_DEFAULT[pk] || `${pk} months`;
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

  const [builderTab, setBuilderTab] = useState<string>('');
  const [moduleByCategory, setModuleByCategory] = useState<ModuleByCategory>({});
  const [moduleCategories, setModuleCategories] = useState<string[]>([]);
  const [moduleLoaded, setModuleLoaded] = useState(false);

  const loadModuleProperties = useCallback(() => {
    return adminApi
      .getFeatureModuleProperties()
      .then(({ data }) => {
        const bycat: ModuleByCategory = {};
        const rawCats: string[] = data.categories || Object.keys(data.by_category || {});
        const cats = sortFeatureCategories(rawCats);
        cats.forEach((cat: string) => {
          bycat[cat] = ((data.by_category || {})[cat] || []) as ModuleRow[];
        });
        setModuleByCategory(bycat);
        setModuleCategories(cats);
        setBuilderTab((prev) => prev || cats[0] || '');
        setModuleLoaded(true);
      })
      .catch(() => setModuleLoaded(true));
  }, []);

  useEffect(() => {
    loadModuleProperties();
  }, [loadModuleProperties]);

  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') loadModuleProperties();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [loadModuleProperties]);

  /** Refresh package builder line costs when voice module rates change (Config → Modules). */
  useEffect(() => {
    if (!moduleLoaded) return;
    setForm((prev) => {
      if (!prev.builder_line_items.length) return prev;
      let changed = false;
      const newLines = prev.builder_line_items.map((line) => {
        if (!isVoiceBillingFeatureKey(line.feature_key)) return line;
        let row: ModuleRow | undefined;
        for (const rows of Object.values(moduleByCategory)) {
          row = rows.find((r) => r.feature_key === line.feature_key);
          if (row) break;
        }
        if (!row) return line;
        const unit = line.price_unit ?? row.price_unit;
        const { line_price } = getLinePriceAndLimitForRow(row, unit, row.category || '');
        if (Math.abs(Number(line.line_price) - line_price) < 1e-9) return line;
        changed = true;
        const updated = { ...line, line_price };
        return { ...updated, sell_price: computePackageLineSellPrice(updated) };
      });
      if (!changed) return prev;
      return { ...prev, builder_line_items: newLines };
    });
  }, [moduleByCategory, moduleLoaded]);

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
      const newLine = {
        feature_key: row.feature_key,
        line_price,
        label: row.label,
        price_unit: unit,
        data_limit,
        data_limit_unit: optLimitUnit || null,
      };
      newLines = [
        ...form.builder_line_items,
        {
          ...newLine,
          sell_price: computePackageLineSellPrice(newLine),
        },
      ];
      newFeatures = form.features.includes(row.feature_key)
        ? form.features
        : [...form.features, row.feature_key];
      const limitUnit =
        resolvePackageLimitUnit(row, unit, { data_limit_unit: optLimitUnit }) ||
        FEATURE_LIMIT_UNITS[row.feature_key] ||
        null;
      if (
        FEATURES_WITH_PACKAGE_LIMIT.has(row.feature_key) &&
        limitUnit &&
        !newLimits[row.feature_key] &&
        data_limit != null
      ) {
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
    if (!FEATURES_WITH_PACKAGE_LIMIT.has(feature_key)) return;
    const v = clampDataLimitForPackage(row, raw);
    const newLines = form.builder_line_items.map((li) => {
      if (li.feature_key !== feature_key) return li;
      const updated = { ...li, data_limit: v };
      return { ...updated, sell_price: computePackageLineSellPrice(updated) };
    });
    const newLimits = { ...form.feature_limits };
    const line = form.builder_line_items.find((li) => li.feature_key === feature_key);
    const unit = line?.price_unit ?? row.price_unit;
    const limitUnit =
      resolvePackageLimitUnit(row, unit, line) || FEATURE_LIMIT_UNITS[row.feature_key] || null;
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
      const newLines = form.builder_line_items.map((li) => {
        if (li.feature_key !== row.feature_key) return li;
        const updated = {
          ...li,
          price_unit: unit,
          line_price,
          data_limit,
          data_limit_unit: optLimitUnit || null,
        };
        return { ...updated, sell_price: computePackageLineSellPrice(updated) };
      });
      const newLimits = { ...form.feature_limits };
      const limUnit =
        resolvePackageLimitUnit(row, unit, { data_limit_unit: optLimitUnit }) ||
        FEATURE_LIMIT_UNITS[row.feature_key] ||
        null;
      if (
        FEATURES_WITH_PACKAGE_LIMIT.has(row.feature_key) &&
        limUnit != null &&
        data_limit != null &&
        data_limit > 0
      ) {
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

  const toggleOfferedPeriod = (key: string) => {
    const set = new Set(form.billing_periods_offered);
    if (set.has(key)) {
      if (set.size <= 1) return;
      set.delete(key);
    } else {
      set.add(key);
    }
    setForm({ ...form, billing_periods_offered: [...set].sort((a, b) => Number(a) - Number(b)) });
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
                placeholder="e.g. Growth Pack, Business"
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
            <h4 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Billing lengths offered</h4>
            <p className="text-[10px] text-gray-500 dark:text-gray-400">
              Optional renewal terms from Modules → Advanced → Billing periods. If you add <strong className="text-gray-600 dark:text-gray-300">1 month</strong> there, you can offer it as an explicit term here too.
            </p>
            <div className="flex flex-wrap gap-4">
              {offerableRenewalKeys.map((pk) => (
                <label key={pk} className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={form.billing_periods_offered.includes(pk)}
                    onChange={() => toggleOfferedPeriod(pk)}
                    className="rounded border-gray-300 text-amber-600 focus:ring-amber-500"
                  />
                  {labelForRenewalPeriod(pk)}
                </label>
              ))}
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
                {form.billing_period_months > 1 ? (
                  <>
                    <strong className="text-amber-700 dark:text-amber-300">per month</strong> (enforced each 30-day period; term total = limit ×{' '}
                    {form.billing_period_months} months)
                  </>
                ) : (
                  <>per package, capped by each property&apos;s max in Modules</>
                )}
                , then <strong className="text-gray-600 dark:text-gray-300">Cost</strong> (from Modules), then{' '}
                <strong className="text-gray-600 dark:text-gray-300">Sell price</strong> — for per min / per call / per unit,
                auto-fills as <strong className="text-gray-600 dark:text-gray-300">limit × unit cost</strong>; sums to list price.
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
                  billing_periods_offered: buildEmptyPackageForm(offerableRenewalKeys).billing_periods_offered,
                })
              }
              className="text-xs px-2.5 py-1 rounded-lg border border-gray-200 dark:border-gray-700 text-gray-500 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
            >
              Clear all
            </button>
          </div>

          {form.billing_period_months > 1 ? (
            <div className="mb-4 rounded-lg border border-amber-200/80 dark:border-amber-800/50 bg-amber-50/60 dark:bg-amber-950/25 px-4 py-3 text-xs text-amber-900 dark:text-amber-100">
              <p className="font-semibold">Multi-month package ({form.billing_period_months} months)</p>
              <p className="mt-1 text-amber-800/90 dark:text-amber-200/90">
                <strong>Limit / month</strong> is enforced each 30-day period. <strong>Term total</strong> = limit ×{' '}
                {form.billing_period_months} (display only). Unused allowance expires at each month boundary — not carried to the next month or a new package.
              </p>
            </div>
          ) : null}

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
            <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white/60 dark:bg-gray-900/30">
              <div className="flex flex-col md:flex-row md:min-h-[min(68vh,560px)]">
                <nav
                  className="flex flex-col gap-1 p-2 md:w-52 lg:w-56 shrink-0 border-b md:border-b-0 md:border-r border-gray-200 dark:border-gray-700 bg-gray-50/90 dark:bg-gray-800/50 max-h-[min(42vh,300px)] md:max-h-none md:overflow-y-auto overflow-y-auto overflow-x-hidden [scrollbar-width:thin]"
                  aria-label="Module categories"
                >
                  {moduleCategories.map((cat) => {
                    const rows = (moduleByCategory[cat] || []).filter((r) => r.is_active !== false);
                    if (rows.length === 0) return null;
                    const Icon = CATEGORY_ICONS[cat] || Zap;
                    const checkedCount = rows.filter((r) => form.builder_line_items.some((li) => li.feature_key === r.feature_key)).length;
                    const catTotal = rows.reduce((s, r) => {
                      const li = form.builder_line_items.find((l) => l.feature_key === r.feature_key);
                      return s + (li ? lineListAmount(li) : 0);
                    }, 0);
                    const sel = builderTab === cat;
                    return (
                      <button
                        key={cat}
                        type="button"
                        onClick={() => setBuilderTab(cat)}
                        className={`w-full flex items-start gap-2.5 rounded-lg px-2.5 py-2.5 text-left transition-colors ${
                          sel
                            ? 'bg-amber-500/20 text-amber-900 dark:text-amber-100 ring-1 ring-amber-500/40 shadow-sm'
                            : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${sel ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400'}`} />
                        <span className="min-w-0 flex-1">
                          <span className="text-[11px] sm:text-xs font-semibold leading-snug block">{cat}</span>
                          <span className="text-[10px] text-gray-500 dark:text-gray-400">{checkedCount}/{rows.length}</span>
                          {catTotal > 0 && (
                            <span className="text-[10px] font-bold text-amber-600 dark:text-amber-400 block">+${catTotal.toFixed(2)}</span>
                          )}
                        </span>
                      </button>
                    );
                  })}
                </nav>

                <div className="flex-1 min-w-0 flex flex-col min-h-0">
              {builderTab && (() => {
                const cat = builderTab;
                const rows = (moduleByCategory[cat] || []).filter((r) => r.is_active !== false);
                if (rows.length === 0) {
                  return (
                    <p className="text-sm text-gray-500 p-4 md:p-6 flex-1">No active properties in this category.</p>
                  );
                }
                const pkgBpm = Math.max(1, form.billing_period_months || 1);
                const pkgBuilderGrid =
                  pkgBpm > 1
                    ? '1.5rem minmax(0,1fr) minmax(148px,1fr) 88px 64px 72px 88px'
                    : '1.5rem minmax(0,1fr) minmax(148px,1fr) 88px 72px 88px';
                return (
                  <div className="flex flex-col min-h-0 flex-1 border-t md:border-t-0 md:border-l border-gray-200 dark:border-gray-700">
                    <div className="divide-y divide-gray-100 dark:divide-gray-700/50 overflow-x-auto">
                        {/* Column headers */}
                        <div className="grid px-4 py-1.5 bg-gray-50/40 dark:bg-gray-800/30 text-[10px] font-semibold uppercase tracking-wider text-gray-400"
                          style={{ gridTemplateColumns: pkgBuilderGrid }}>
                          <span />
                          <span>Property</span>
                          <span className="text-left pl-1">Mode</span>
                          <span className="text-center">
                            {pkgBpm > 1 ? 'Limit / mo' : 'Limit'}
                          </span>
                          {pkgBpm > 1 ? (
                            <span className="text-center">
                              Term ({pkgBpm} mo)
                            </span>
                          ) : null}
                          <span className="text-center">Cost</span>
                          <span className="text-center">Sell</span>
                        </div>

                        {rows.map((row) => {
                          const line = form.builder_line_items.find((li) => li.feature_key === row.feature_key);
                          const checked = !!line;
                          const selectedUnit = line?.price_unit || row.price_unit;
                          const billingForSelected = getLinePriceAndLimitForRow(row, selectedUnit, row.category || '');
                          const limitUnit =
                            resolvePackageLimitUnit(row, selectedUnit, line) ||
                            billingForSelected.data_limit_unit ||
                            FEATURE_LIMIT_UNITS[row.feature_key] ||
                            null;
                          const radioUnit = displayUnitForRadios(row, line);
                          const limitCap = getMaxDataLimitCap(row);
                          const unitOptions = getPackageUnitOptionsForRow(row);

                          return (
                            <div
                              key={row.feature_key}
                              className={`grid items-center gap-2 px-4 py-3 transition-colors ${checked ? 'bg-gray-50/60 dark:bg-gray-800/25' : 'hover:bg-gray-50/50 dark:hover:bg-gray-800/30'}`}
                              style={{ gridTemplateColumns: pkgBuilderGrid }}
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
                                {checked && line && FEATURES_WITH_PACKAGE_LIMIT.has(row.feature_key) ? (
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
                                ) : checked && line && row.feature_key === 'ecommerce_orders' ? (
                                  <span className="text-[10px] text-gray-500" title="Orders are not capped by plan">
                                    Unlimited
                                  </span>
                                ) : (
                                  <span className="text-xs text-gray-400">
                                    {row.data_limit_default ? `${row.data_limit_default} ${row.data_limit_unit || ''}` : '—'}
                                  </span>
                                )}
                              </div>

                              {pkgBpm > 1 ? (
                                <div className="text-center">
                                  {checked &&
                                  line &&
                                  FEATURES_WITH_PACKAGE_LIMIT.has(row.feature_key) &&
                                  line.data_limit != null &&
                                  line.data_limit > 0 ? (
                                    <span
                                      className="text-xs font-mono tabular-nums text-gray-600 dark:text-gray-300"
                                      title="Read-only: limit per month × billing period"
                                    >
                                      {termTotalFromMonthly(line.data_limit, pkgBpm).toLocaleString()}
                                    </span>
                                  ) : (
                                    <span className="text-xs text-gray-400">—</span>
                                  )}
                                </div>
                              ) : null}

                              {/* Cost price from Modules — per unit (read-only) */}
                              <div className="text-center">
                                {checked && line ? (
                                  <span
                                    className="text-xs font-medium text-gray-700 dark:text-gray-200 tabular-nums"
                                    title={
                                      line.price_unit
                                        ? `${formatUnitPriceUsd(Number(line.line_price))} per ${labelForBillingUnitContext(line.price_unit, row.category || '', row.feature_key).toLowerCase()}`
                                        : undefined
                                    }
                                  >
                                    {formatUnitPriceUsd(Number(line.line_price))}
                                  </span>
                                ) : (
                                  <span className="text-xs text-gray-400 tabular-nums">
                                    {row.base_price_usd > 0 ? formatUnitPriceUsd(row.base_price_usd) : '—'}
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
                                      step={
                                        line.price_unit && isQuantityMultipliedBillingUnit(line.price_unit)
                                          ? 0.0001
                                          : 0.01
                                      }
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
                    </div>
                );
              })()}
                </div>
              </div>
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
  const [bpOfferable, setBpOfferable] = useState<string[]>([...FALLBACK_OFFERABLE_BILLING_KEYS]);
  const [bpLabels, setBpLabels] = useState<Record<string, string>>({ ...BPP_PERIOD_LABEL_DEFAULT });
  const [form, setForm] = useState<PackageFormState>(() => buildEmptyPackageForm([...FALLBACK_OFFERABLE_BILLING_KEYS]));
  const [detailPkg, setDetailPkg] = useState<Package | null>(null);
  const [websiteToggleId, setWebsiteToggleId] = useState<string | null>(null);

  useEffect(() => {
    adminApi
      .getBillingPeriods()
      .then(({ data }) => {
        const rows = Array.isArray(data?.periods) ? data.periods : [];
        const active = rows.filter((r: { is_active?: boolean }) => r.is_active !== false);
        const keys = active
          .map((r: { months: number }) => String(r.months))
          .sort((a: string, b: string) => Number(a) - Number(b));
        if (keys.length) setBpOfferable(keys);
        const labels: Record<string, string> = { ...BPP_PERIOD_LABEL_DEFAULT };
        rows.forEach((r: { months: number; label?: string | null }) => {
          const k = String(r.months);
          const lb = (r.label || '').trim();
          labels[k] = lb || `${r.months} months`;
        });
        setBpLabels(labels);
      })
      .catch(() => {});
  }, []);

  const normalizePackages = (data: unknown): Package[] => {
    const rows = Array.isArray(data) ? data : [];
    return rows.map((row: Package) => ({
      ...row,
      show_on_website: Boolean(row.show_on_website),
    }));
  };

  const load = () => {
    adminApi.getPlans()
      .then(({ data }) => setPackages(normalizePackages(data)))
      .catch(() => toast.error('Failed to load packages'))
      .finally(() => setLoading(false));
  };

  const refreshPackages = () => {
    adminApi.getPlans()
      .then(({ data }) => setPackages(normalizePackages(data)))
      .catch(() => {});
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
    const listTotal = form.builder_line_items.reduce((s, li) => s + lineListAmount(li), 0);
    const salePrice = Number(form.price_monthly) > 0 ? Number(form.price_monthly) : listTotal;
    if (salePrice <= 0) {
      toast.error('Set a sale price greater than $0 (or add priced features in Package Builder).');
      return;
    }
    try {
      await adminApi.createPlan({
        name: form.name,
        price_monthly: salePrice,
        price_annually: null,
        billing_period_months: 1,
        billing_period_pricing: serializeOfferedPeriodsOnly(form.billing_periods_offered, bpOfferable),
        max_calls_per_month: form.max_calls_per_month,
        max_documents: form.max_documents,
        features: form.features,
        feature_limits: form.feature_limits,
        builder_line_items: form.builder_line_items,
        is_active: true,
      });
      toast.success('Package created');
      setShowForm(false);
      setForm(buildEmptyPackageForm(bpOfferable));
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
        billing_period_pricing: serializeOfferedPeriodsOnly(form.billing_periods_offered, bpOfferable),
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

  const handleToggleWebsite = async (p: Package) => {
    if (!p.is_active || websiteToggleId === p.id) return;
    const next = !Boolean(p.show_on_website);
    setWebsiteToggleId(p.id);
    setPackages((prev) => prev.map((row) => (row.id === p.id ? { ...row, show_on_website: next } : row)));
    try {
      const { data } = await adminApi.updatePlan(p.id, { show_on_website: next });
      if (data && typeof data.show_on_website === 'boolean') {
        setPackages((prev) =>
          prev.map((row) =>
            row.id === p.id ? { ...row, show_on_website: Boolean(data.show_on_website) } : row,
          ),
        );
      } else {
        refreshPackages();
      }
      toast.success(next ? 'Package will show on marketing website' : 'Hidden from website');
    } catch (err: any) {
      setPackages((prev) => prev.map((row) => (row.id === p.id ? { ...row, show_on_website: !next } : row)));
      toast.error(err.response?.data?.detail || 'Failed to update website visibility');
    } finally {
      setWebsiteToggleId(null);
    }
  };

  const startEdit = (p: Package) => {
    setEditing(p);
    setShowForm(false);
    setForm({
      name: p.name,
      price_monthly: p.price_monthly,
      billing_period_months: 1,
      billing_periods_offered: parseOfferedPeriodsFromApi(p.billing_period_pricing as Record<string, unknown>, bpOfferable),
      max_calls_per_month: p.max_calls_per_month,
      max_documents: p.max_documents,
      features: p.features || [],
      feature_limits: p.feature_limits || {},
      builder_line_items: Array.isArray(p.builder_line_items) ? p.builder_line_items : [],
      is_active: p.is_active,
    });
    setTimeout(() => document.getElementById('pkg-form')?.scrollIntoView({ behavior: 'smooth' }), 50);
  };

  const cancelForm = () => {
    setShowForm(false);
    setEditing(null);
    setForm(buildEmptyPackageForm(bpOfferable));
  };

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
        <button
          onClick={() => {
            setShowForm(true);
            setEditing(null);
            setForm(buildEmptyPackageForm(bpOfferable));
          }}
          className="btn-primary flex items-center gap-2 ml-auto"
        >
          <Plus className="w-4 h-4" /> New Package
        </button>
      </div>

      {/* Create Form */}
      {showForm && (
        <div id="pkg-form">
          <PackageForm
            title="Create New Package"
            form={form}
            setForm={setForm}
            onSubmit={handleCreate}
            onCancel={cancelForm}
            submitLabel="Create Package"
            offerableRenewalKeys={bpOfferable}
            periodLabels={bpLabels}
          />
        </div>
      )}

      {/* Edit Form */}
      {editing && (
        <div id="pkg-form">
          <PackageForm
            title={`Edit Package: ${editing.name}`}
            form={form}
            setForm={setForm}
            onSubmit={handleUpdate}
            onCancel={cancelForm}
            submitLabel="Save Changes"
            isEdit
            offerableRenewalKeys={bpOfferable}
            periodLabels={bpLabels}
          />
        </div>
      )}

      {/* Package list — compact rows; full detail in modal */}
      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-hidden divide-y divide-gray-100 dark:divide-gray-700/80">
        {filtered.map((p) => {
          const listSum = (p.builder_line_items || []).reduce((s, li) => s + lineListAmount(li as BuilderLineItem), 0);
          const hasPromo = (p.promotions || []).length > 0;
          return (
            <div
              key={p.id}
              className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
            >
              <div className="flex items-start gap-3 min-w-0">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center shadow shrink-0">
                  <Package className="w-5 h-5 text-white" />
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-gray-900 dark:text-white truncate">{p.name}</span>
                    <code className="text-xs bg-gray-100 dark:bg-gray-700 text-gray-500 px-1.5 py-0.5 rounded font-mono shrink-0">{p.slug}</code>
                    {!p.is_active && (
                      <span className="text-xs bg-gray-200 dark:bg-gray-700 text-gray-500 px-2 py-0.5 rounded-full">Inactive</span>
                    )}
                    {Boolean(p.show_on_website) && p.is_active && (
                      <span className="text-xs bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-200 px-2 py-0.5 rounded-full font-medium">
                        On website
                      </span>
                    )}
                    <span
                      className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full border ${
                        hasPromo
                          ? 'bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-300 border-rose-200/60'
                          : 'bg-gray-100 dark:bg-gray-700 text-gray-500 border-gray-200 dark:border-gray-600'
                      }`}
                    >
                      {hasPromo ? 'Promo' : 'No promo'}
                    </span>
                  </div>
                  <p className="text-sm text-gray-600 dark:text-gray-300 mt-1">
                    <span className="font-semibold tabular-nums">${Number(p.price_monthly).toFixed(2)}/mo</span>
                    {listSum > 0 && (
                      <span className="text-gray-500 dark:text-gray-400 ml-2">List ${listSum.toFixed(2)}/mo</span>
                    )}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0 flex-wrap justify-end">
                <button
                  type="button"
                  onClick={() => setDetailPkg(p)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-medium border border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-950/30"
                >
                  <Eye className="w-4 h-4" /> View
                </button>
                <div className="flex flex-col items-center gap-0.5">
                  <span className="text-[10px] font-medium uppercase tracking-wide text-gray-400 leading-none">
                    Website
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleToggleWebsite(p)}
                    disabled={!p.is_active || websiteToggleId === p.id}
                    className={`min-w-[3.25rem] px-3 py-1.5 rounded-lg text-xs font-bold uppercase border ${
                      Boolean(p.show_on_website) && p.is_active
                        ? 'bg-blue-600 border-blue-600 text-white hover:bg-blue-700 hover:border-blue-700'
                        : 'bg-gray-100 dark:bg-gray-700 border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                    } disabled:opacity-40 disabled:cursor-not-allowed`}
                    title={
                      !p.is_active
                        ? 'Activate package first'
                        : p.show_on_website
                          ? 'Click to hide from marketing website'
                          : 'Click to show on marketing website'
                    }
                    aria-pressed={Boolean(p.show_on_website) && p.is_active}
                  >
                    {websiteToggleId === p.id ? '…' : Boolean(p.show_on_website) && p.is_active ? 'On' : 'Off'}
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => handleToggleActive(p)}
                  className={`p-2 rounded-lg transition-colors ${p.is_active ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-600' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}
                  title={p.is_active ? 'Deactivate' : 'Activate'}
                >
                  {p.is_active ? <Check className="w-4 h-4" /> : <X className="w-4 h-4" />}
                </button>
                <button type="button" onClick={() => startEdit(p)} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500" title="Edit">
                  <Pencil className="w-4 h-4" />
                </button>
                <button type="button" onClick={() => handleDelete(p.id, p.name)} className="p-2 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-red-500" title="Delete">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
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

      {detailPkg && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50"
          role="dialog"
          aria-modal
          onClick={() => setDetailPkg(null)}
        >
          <div
            className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 shadow-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-5">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">{detailPkg.name}</h2>
              </div>
              <button type="button" onClick={() => setDetailPkg(null)} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="text-sm space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 bg-gray-50/50 dark:bg-gray-900/30 p-4 space-y-2">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Pricing</p>
                  <p>
                    Sale: <strong className="tabular-nums text-gray-900 dark:text-white">${Number(detailPkg.price_monthly).toFixed(2)}</strong>/mo
                  </p>
                  {(() => {
                    const lt = (detailPkg.builder_line_items || []).reduce((s, li) => s + lineListAmount(li as BuilderLineItem), 0);
                    return lt > 0 ? <p className="text-gray-600 dark:text-gray-400">List total: ${lt.toFixed(2)}/mo</p> : null;
                  })()}
                  <p className="text-gray-600 dark:text-gray-400 text-xs leading-relaxed">
                    <span className="font-medium text-gray-700 dark:text-gray-300">Billing lengths:</span>{' '}
                    {parseOfferedPeriodsFromApi(detailPkg.billing_period_pricing as Record<string, unknown>, bpOfferable)
                      .map((k) => bpLabels[k] || BPP_PERIOD_LABEL_DEFAULT[k] || `${k} mo`)
                      .join(', ')}
                  </p>
                </div>
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 bg-gray-50/50 dark:bg-gray-900/30 p-4">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-2">Promotions</p>
                  {(detailPkg.promotions || []).length === 0 ? (
                    <p className="text-gray-400 text-sm">No package promotions on this plan.</p>
                  ) : (
                    <ul className="space-y-2">
                      {(detailPkg.promotions || []).map((pr) => (
                        <li key={pr.id} className="text-gray-800 dark:text-gray-200 text-sm">
                          <Tag className="w-3.5 h-3.5 inline text-rose-500 mr-1 shrink-0" />
                          {pr.name}
                          {pr.starts_at && pr.ends_at && (
                            <span className="text-xs text-gray-500 ml-2 block sm:inline">{formatPromoDateRange(pr.starts_at, pr.ends_at)}</span>
                          )}
                          <span className="text-xs text-gray-400 ml-1">({pr.status})</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 p-4">
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-3">Features</p>
                {(() => {
                  const catalogKeys = new Set(FEATURES_CATALOG.map((f) => f.key));
                  const knownFeatures = (detailPkg.features || []).filter((k) => catalogKeys.has(k));
                  const unknownFeatures = (detailPkg.features || []).filter((k) => !catalogKeys.has(k));
                  const byCategory = CATEGORIES.map((cat) => ({
                    cat,
                    items: FEATURES_CATALOG.filter((f) => f.category === cat && knownFeatures.includes(f.key)),
                  })).filter((g) => g.items.length > 0);
                  return (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {byCategory.map(({ cat, items }) => (
                        <div key={cat} className="rounded-lg border border-amber-200/40 dark:border-amber-800/30 bg-amber-50/20 dark:bg-amber-950/10 p-3">
                          <p className="text-[10px] font-semibold text-amber-800 dark:text-amber-300 uppercase tracking-wide">{cat}</p>
                          <div className="flex flex-wrap gap-1 mt-2">
                            {items.map((f) => (
                              <span key={f.key} className="text-xs bg-white/80 dark:bg-gray-800/80 text-amber-900 dark:text-amber-200 px-2 py-0.5 rounded-md border border-amber-100 dark:border-amber-900/40">
                                {f.label}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                      {unknownFeatures.length > 0 && (
                        <div className="rounded-lg border border-gray-200 dark:border-gray-600 p-3 sm:col-span-2 lg:col-span-3">
                          <p className="text-[10px] font-semibold text-gray-500 uppercase mb-2">Other keys</p>
                          <div className="flex flex-wrap gap-1">
                            {unknownFeatures.map((k) => (
                              <span key={k} className="text-xs font-mono bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded">{k}</span>
                            ))}
                          </div>
                        </div>
                      )}
                      {knownFeatures.length === 0 && unknownFeatures.length === 0 && (
                        <p className="text-gray-400 italic sm:col-span-2 lg:col-span-3">No features</p>
                      )}
                    </div>
                  );
                })()}
              </div>

              {Object.keys(detailPkg.feature_limits || {}).length > 0 && (
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 p-4">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-3">Per-feature limits</p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {Object.entries(detailPkg.feature_limits || {}).map(([fk, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === fk)?.label || fk;
                      return (
                        <div
                          key={fk}
                          className="flex items-baseline justify-between gap-2 rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50/40 dark:bg-gray-900/20 px-3 py-2 text-xs text-gray-700 dark:text-gray-300"
                        >
                          <span className="font-medium text-gray-800 dark:text-gray-200 min-w-0">{label}</span>
                          <span className="tabular-nums text-gray-600 dark:text-gray-400 shrink-0">
                            {lim.value > 0 ? `${lim.value.toLocaleString()} ${lim.unit}/mo` : 'Unlimited'}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

type PackagesPageTab = Tab | 'addons';

export default function AdminPackages() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get('tab');
  const initialTab: PackagesPageTab =
    tabParam === 'addons' ? 'addons' : tabParam === 'catalog' ? 'catalog' : 'packages';
  const [tab, setTab] = useState<PackagesPageTab>(initialTab);

  useEffect(() => {
    if (tabParam === 'addons' || tabParam === 'catalog' || tabParam === 'packages') {
      setTab(tabParam);
    }
  }, [tabParam]);

  const selectTab = (key: PackagesPageTab) => {
    setTab(key);
    if (key === 'packages') {
      searchParams.delete('tab');
    } else {
      searchParams.set('tab', key);
    }
    setSearchParams(searchParams, { replace: true });
  };

  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Package className="w-6 h-6" /> Packages
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Manage subscription packages, one-time token add-ons, and the features catalog.
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1 w-fit">
        {([
          { key: 'packages', icon: Package, label: 'Packages' },
          { key: 'addons', icon: Coins, label: 'Add-ons' },
          { key: 'catalog', icon: BookOpen, label: 'Features Catalog' },
        ] as const).map(({ key, icon: Icon, label }) => (
          <button key={key} onClick={() => selectTab(key)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${tab === key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'}`}>
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {tab === 'packages' && <PackagesTab />}
      {tab === 'addons' && <AdminAddonsTab />}
      {tab === 'catalog' && <CatalogTab />}
    </div>
  );
}
