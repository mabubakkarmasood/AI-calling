import { useEffect, useState, useRef } from 'react';
import {
  Plus,
  Upload,
  Search,
  Phone,
  Trash2,
  X,
  FileSpreadsheet,
  Loader2,
  Megaphone,
  CheckSquare,
  Tag,
  Building2,
  Mail,
  MapPin,
  Pencil,
  List as ListIcon,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { leadApi, callApi, campaignApi, crmApi, listApi, integrationApi } from '../services/api';
import { cn, formatDate, getStatusColor } from '../lib/utils';
import type { Lead, Campaign, List } from '../types';
import { usePlanFeatures } from '../hooks/usePlanFeatures';
import { handleApiError } from '../utils/limitReached';

// ── Industry color map (auto-rotates through palette) ───────────────
const INDUSTRY_COLORS = [
  'bg-blue-100 text-blue-700 dark:bg-blue-900/60 dark:text-blue-200',
  'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/60 dark:text-emerald-200',
  'bg-purple-100 text-purple-700 dark:bg-purple-900/60 dark:text-purple-200',
  'bg-amber-100 text-amber-700 dark:bg-amber-900/60 dark:text-amber-200',
  'bg-pink-100 text-pink-700 dark:bg-pink-900/60 dark:text-pink-200',
  'bg-cyan-100 text-cyan-700 dark:bg-cyan-900/60 dark:text-cyan-200',
  'bg-rose-100 text-rose-700 dark:bg-rose-900/60 dark:text-rose-200',
  'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/60 dark:text-indigo-200',
  'bg-lime-100 text-lime-700 dark:bg-lime-900/60 dark:text-lime-200',
  'bg-orange-100 text-orange-700 dark:bg-orange-900/60 dark:text-orange-200',
];

function getIndustryColor(industry: string, allIndustries: string[]): string {
  const idx = allIndustries.indexOf(industry);
  return INDUSTRY_COLORS[(idx >= 0 ? idx : 0) % INDUSTRY_COLORS.length];
}

export default function Leads() {
  const { hasFeature } = usePlanFeatures();
  const canImportCsv = hasFeature(['csv_import', 'csv_export']);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [industryFilter, setIndustryFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [activeTab, setActiveTab] = useState<string>('all'); // 'all', 'zoho', 'hubspot', 'salesforce', 'brevo', 'apollo', 'manual', 'google_sheets'
  const [loading, setLoading] = useState(true);
  const [crmStatus, setCrmStatus] = useState<Record<string, boolean>>({});
  const [syncing, setSyncing] = useState<Record<string, boolean>>({});
  const [googleStatus, setGoogleStatus] = useState<{ connected: boolean } | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [showBulkModal, setShowBulkModal] = useState(false);

  // Add lead form
  const [addForm, setAddForm] = useState({
    name: '', phone: '', company_phone: '', email: '', company: '', title: '',
    industry: '', address: '',
  });
  const [customIndustry, setCustomIndustry] = useState('');

  // Edit lead
  const [editingLead, setEditingLead] = useState<Lead | null>(null);
  const [editForm, setEditForm] = useState({
    name: '', phone: '', company_phone: '', email: '', company: '', title: '',
    industry: '', address: '', status: '', notes: '', campaign_id: '' as string,
  });
  const [editCustomIndustry, setEditCustomIndustry] = useState('');

  // Industries list (fetched from backend)
  const [industries, setIndustries] = useState<string[]>([]);

  // Select & bulk actions
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [lists, setLists] = useState<List[]>([]);
  const [showAssignDropdown, setShowAssignDropdown] = useState(false);
  const [showAddToListDropdown, setShowAddToListDropdown] = useState(false);
  const [deleting, setDeleting] = useState(false);

  // File upload
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    loadLeads();
    loadCampaigns();
    loadLists();
    loadIndustries();
    loadCrmStatus();
  }, [page, statusFilter, industryFilter, sourceFilter, activeTab]);

  // Close dropdowns when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as HTMLElement;
      if (!target.closest('.dropdown-container')) {
        setShowAddToListDropdown(false);
        setShowAssignDropdown(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const loadLeads = async () => {
    try {
      // Determine integration_source filter based on active tab
      let integrationSource = sourceFilter || undefined;
      if (activeTab !== 'all' && !sourceFilter) {
        integrationSource = activeTab === 'manual' ? 'manual' : activeTab;
      }
      
      const { data } = await leadApi.list({
        page,
        page_size: 50,
        status: statusFilter || undefined,
        industry: industryFilter || undefined,
        integration_source: integrationSource,
        search: search || undefined,
      });
      setLeads(data.leads);
      setTotal(data.total);
      setSelectedIds(new Set());
    } catch (err) {
      toast.error('Failed to load leads');
    } finally {
      setLoading(false);
    }
  };

  const loadCrmStatus = async () => {
    try {
      const [crmRes, googleRes] = await Promise.all([
        crmApi.getAllStatus(),
        integrationApi.getGoogleStatus().catch(() => ({ data: { connected: false } })),
      ]);
      setCrmStatus(crmRes.data || {});
      setGoogleStatus(googleRes.data || { connected: false });
    } catch (err) {
      // Silent fail
    }
  };

  const handleSyncFromCRM = async (integration: string) => {
    // Handle Google Sheets sync separately
    if (integration === 'google_sheets') {
      setSyncing({ ...syncing, google_sheets: true });
      try {
        const { data } = await integrationApi.syncGoogleSheet();
        toast.success(data.message || `Imported ${data.imported} leads from Google Sheets`);
        loadLeads();
      } catch (err: unknown) {
        handleApiError(err, 'Failed to sync from Google Sheets');
      } finally {
        setSyncing({ ...syncing, google_sheets: false });
      }
      return;
    }

    // Handle CRM integrations
    setSyncing({ ...syncing, [integration]: true });
    try {
      const { data } = await leadApi.syncFromCRM(integration);
      const reasons =
        data.skip_reasons && Object.keys(data.skip_reasons).length > 0
          ? ` — ${Object.entries(data.skip_reasons as Record<string, number>)
              .map(([k, v]) => `${k}: ${v}`)
              .join(', ')}`
          : '';
      toast.success(
        `Synced ${data.imported} leads from ${integration}${data.skipped > 0 ? ` (${data.skipped} skipped${reasons})` : ''}`,
        { duration: 7000 },
      );
      loadLeads();
      loadIndustries();
    } catch (err: unknown) {
      handleApiError(err, `Failed to sync from ${integration}`);
    } finally {
      setSyncing({ ...syncing, [integration]: false });
    }
  };

  const loadCampaigns = async () => {
    try {
      const { data } = await campaignApi.list();
      setCampaigns(data.campaigns || []);
    } catch (err) {
      // silent
    }
  };

  const loadLists = async () => {
    try {
      const { data } = await listApi.list({ page_size: 100 });
      setLists(data.lists || []);
    } catch (err) {
      // silent
    }
  };

  const loadIndustries = async () => {
    try {
      const { data } = await leadApi.getIndustries();
      setIndustries(data);
    } catch (err) {
      // silent
    }
  };

  const handleSearch = () => {
    setPage(1);
    loadLeads();
  };

  const handleTabChange = (tab: string) => {
    setActiveTab(tab);
    setSourceFilter(''); // Clear source filter when switching tabs
    setPage(1);
  };

  // ── Add Lead ──

  const handleAddLead = async (e: React.FormEvent) => {
    e.preventDefault();
    // Determine industry: custom entry takes precedence
    const finalIndustry = customIndustry.trim() || addForm.industry;
    try {
      await leadApi.create({ ...addForm, industry: finalIndustry || undefined });
      toast.success('Lead added');
      setShowAddModal(false);
      setAddForm({ name: '', phone: '', company_phone: '', email: '', company: '', title: '', industry: '', address: '' });
      setCustomIndustry('');
      loadLeads();
      loadIndustries(); // Refresh industry list in case a new one was added
    } catch (err: unknown) {
      handleApiError(err, 'Failed to add lead');
    }
  };

  // ── Edit Lead ──

  const openEditModal = (lead: Lead) => {
    setEditingLead(lead);
    setEditForm({
      name: lead.name,
      phone: lead.phone,
      company_phone: lead.company_phone || '',
      email: lead.email || '',
      company: lead.company || '',
      title: lead.title || '',
      industry: lead.industry || '',
      address: lead.address || '',
      status: lead.status,
      notes: lead.notes || '',
      campaign_id: lead.campaign_id || '',
    });
    setEditCustomIndustry('');
  };

  const handleEditLead = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingLead) return;
    const finalIndustry = editCustomIndustry.trim() || editForm.industry;
    try {
      await leadApi.update(editingLead.id, {
        ...editForm,
        industry: finalIndustry === '__custom__' ? editCustomIndustry.trim() : finalIndustry || undefined,
        campaign_id: editForm.campaign_id || null,
      });
      toast.success('Lead updated');
      setEditingLead(null);
      loadLeads();
      loadIndustries();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to update lead');
    }
  };

  const handleDeleteLead = async (id: string) => {
    if (!confirm('Delete this lead?')) return;
    try {
      await leadApi.delete(id);
      toast.success('Lead deleted');
      loadLeads();
    } catch (err) {
      toast.error('Failed to delete lead');
    }
  };

  const handleCallLead = async (lead: Lead) => {
    try {
      await callApi.initiate({ lead_id: lead.id });
      toast.success(`Calling ${lead.name}... Go to Dashboard to monitor and end the call.`);
      loadLeads();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to initiate call');
    }
  };

  // ── Bulk text import ──
  const handleBulkImport = async (e: React.FormEvent) => {
    e.preventDefault();
    const textarea = document.getElementById('bulkData') as HTMLTextAreaElement;
    const text = textarea?.value || '';

    try {
      const lines = text.trim().split('\n');
      const parsed = lines.map((line) => {
        const [name, phone, email, company] = line.split(',').map((s) => s.trim());
        return { name, phone, email: email || '', company: company || '' };
      }).filter((l) => l.name && l.phone);

      if (parsed.length === 0) {
        toast.error('No valid leads found. Format: name, phone, email, company');
        return;
      }

      await leadApi.bulkImport(parsed);
      toast.success(`Imported ${parsed.length} leads`);
      setShowBulkModal(false);
      loadLeads();
      loadIndustries();
    } catch (err: unknown) {
      handleApiError(err, 'Bulk import failed');
    }
  };

  // ── File upload (CSV / XLSX) ──
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!['csv', 'xlsx', 'xls'].includes(ext)) {
      toast.error('Only CSV and XLSX files are supported');
      return;
    }
    setUploading(true);
    try {
      const { data } = await leadApi.uploadFile(file);
      const msg = data.mapping_summary
        ? `Imported ${data.count} leads. Columns mapped: ${data.mapping_summary}`
        : data.message || `Imported ${data.count} leads`;
      toast.success(msg, { duration: 6000 });
      setShowBulkModal(false);
      loadLeads();
      loadIndustries();
    } catch (err: unknown) {
      handleApiError(err, 'File import failed', { duration: 8000 });
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  // ── Select all / toggle ──
  const allSelected = leads.length > 0 && leads.every((l) => selectedIds.has(l.id));

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(leads.map((l) => l.id)));
    }
  };

  const toggleSelect = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedIds(next);
  };

  // ── Bulk delete ──
  const handleBulkDelete = async () => {
    if (selectedIds.size === 0) return;
    if (!confirm(`Delete ${selectedIds.size} selected lead(s)?`)) return;
    setDeleting(true);
    try {
      const { data } = await leadApi.bulkDelete(Array.from(selectedIds));
      toast.success(data.message || `Deleted ${data.count} leads`);
      loadLeads();
    } catch (err: unknown) {
      handleApiError(err, 'Bulk delete failed');
    } finally {
      setDeleting(false);
    }
  };

  // ── Assign to campaign ──
  const handleAssignCampaign = async (campaignId: string) => {
    if (selectedIds.size === 0) return;
    try {
      const { data } = await leadApi.assignCampaign(Array.from(selectedIds), campaignId);
      toast.success(data.message || 'Leads assigned');
      setShowAssignDropdown(false);
      setSelectedIds(new Set());
      loadLeads();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to assign');
    }
  };

  // ── Add to list ──
  const handleAddToList = async (listId: string) => {
    if (selectedIds.size === 0) return;
    try {
      const { data } = await listApi.addLeads(listId, Array.from(selectedIds));
      toast.success(data.message || `Added ${data.added} lead(s) to list`);
      setShowAddToListDropdown(false);
      setSelectedIds(new Set());
      loadLists();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to add to list');
    }
  };

  const statuses = ['', 'new', 'queued', 'contacted', 'interested', 'meeting_scheduled', 'not_interested', 'no_answer'];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Leads</h1>
          <p className="text-sm text-gray-500 mt-1">
            {activeTab === 'all' 
              ? `${total} total leads` 
              : `${total} ${activeTab === 'manual' ? 'manual' : activeTab} leads`}
          </p>
        </div>
        <div className="flex gap-2">
          {canImportCsv && (
            <button onClick={() => setShowBulkModal(true)} className="btn-secondary flex items-center gap-2">
              <Upload className="w-4 h-4" /> Import
            </button>
          )}
          <button onClick={() => setShowAddModal(true)} className="btn-primary flex items-center gap-2">
            <Plus className="w-4 h-4" /> Add Lead
          </button>
        </div>
      </div>

      {/* CRM Source Tabs */}
      <div className="card !p-0 overflow-x-auto">
        <div className="flex border-b border-gray-200">
          <button
            onClick={() => handleTabChange('all')}
            className={cn(
              'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
              activeTab === 'all'
                ? 'border-primary-600 text-primary-600 bg-primary-50'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            All Leads
          </button>
          {crmStatus.hubspot && (
            <button
              onClick={() => handleTabChange('hubspot')}
              className={cn(
                'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
                activeTab === 'hubspot'
                  ? 'border-orange-600 text-orange-600 bg-orange-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              )}
            >
              HubSpot
            </button>
          )}
          {crmStatus.zoho && (
            <button
              onClick={() => handleTabChange('zoho')}
              className={cn(
                'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
                activeTab === 'zoho'
                  ? 'border-blue-600 text-blue-600 bg-blue-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              )}
            >
              Zoho
            </button>
          )}
          {crmStatus.salesforce && (
            <button
              onClick={() => handleTabChange('salesforce')}
              className={cn(
                'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
                activeTab === 'salesforce'
                  ? 'border-purple-600 text-purple-600 bg-purple-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              )}
            >
              Salesforce
            </button>
          )}
          {crmStatus.brevo && (
            <button
              onClick={() => handleTabChange('brevo')}
              className={cn(
                'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
                activeTab === 'brevo'
                  ? 'border-green-600 text-green-600 bg-green-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              )}
            >
              Brevo
            </button>
          )}
          {crmStatus.apollo && (
            <button
              onClick={() => handleTabChange('apollo')}
              className={cn(
                'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
                activeTab === 'apollo'
                  ? 'border-indigo-600 text-indigo-600 bg-indigo-50'
                  : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
              )}
            >
              Apollo.io
            </button>
          )}
          <button
            onClick={() => handleTabChange('google_sheets')}
            className={cn(
              'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
              activeTab === 'google_sheets'
                ? 'border-red-600 text-red-600 bg-red-50'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            Google Sheets
          </button>
          <button
            onClick={() => handleTabChange('manual')}
            className={cn(
              'px-6 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap',
              activeTab === 'manual'
                ? 'border-gray-600 text-gray-600 bg-gray-50'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
            )}
          >
            Manual
          </button>
        </div>
      </div>

      {/* CRM Sync Buttons */}
      {(crmStatus.zoho || crmStatus.hubspot || crmStatus.salesforce || crmStatus.brevo || crmStatus.apollo || googleStatus?.connected) && (
        <div className="card !p-3 bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-gray-800 dark:to-gray-700 dark:border-gray-600 border-blue-200">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-200 mr-2">Sync from CRM:</span>
            {googleStatus?.connected && (
              <button
                onClick={() => handleSyncFromCRM('google_sheets')}
                disabled={syncing.google_sheets}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.google_sheets ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileSpreadsheet className="w-3.5 h-3.5" />}
                Google Sheets
              </button>
            )}
            {crmStatus.zoho && (
              <button
                onClick={() => handleSyncFromCRM('zoho')}
                disabled={syncing.zoho}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.zoho ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                Zoho
              </button>
            )}
            {crmStatus.hubspot && (
              <button
                onClick={() => handleSyncFromCRM('hubspot')}
                disabled={syncing.hubspot}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.hubspot ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                HubSpot
              </button>
            )}
            {crmStatus.salesforce && (
              <button
                onClick={() => handleSyncFromCRM('salesforce')}
                disabled={syncing.salesforce}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.salesforce ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                Salesforce
              </button>
            )}
            {crmStatus.brevo && (
              <button
                onClick={() => handleSyncFromCRM('brevo')}
                disabled={syncing.brevo}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.brevo ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                Brevo
              </button>
            )}
            {crmStatus.apollo && (
              <button
                onClick={() => handleSyncFromCRM('apollo')}
                disabled={syncing.apollo}
                className="btn-secondary text-sm !py-1.5 px-3 flex items-center gap-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                {syncing.apollo ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                Apollo.io
              </button>
            )}
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="card">
        <div className="flex flex-wrap gap-4">
          <div className="flex-1 min-w-[200px]">
            <div className="relative">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                placeholder="Search leads..."
                className="input-field pl-10"
              />
            </div>
          </div>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="input-field w-auto"
          >
            <option value="">All Statuses</option>
            {statuses.filter(Boolean).map((s) => (
              <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
            ))}
          </select>
          <select
            value={industryFilter}
            onChange={(e) => { setIndustryFilter(e.target.value); setPage(1); }}
            className="input-field w-auto"
          >
            <option value="">All Industries</option>
            {industries.map((ind) => (
              <option key={ind} value={ind}>{ind}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Bulk Action Bar */}
      {selectedIds.size > 0 && (
        <div className="card !p-3 flex items-center justify-between bg-primary-50 border-primary-200">
          <span className="text-sm font-medium text-primary-800">
            <CheckSquare className="w-4 h-4 inline mr-1" />
            {selectedIds.size} lead{selectedIds.size > 1 ? 's' : ''} selected
          </span>
          <div className="flex items-center gap-2">
            {/* Add to List */}
            <div className="relative">
              <button
                onClick={() => setShowAddToListDropdown(!showAddToListDropdown)}
                className="btn-secondary text-sm flex items-center gap-1.5 !py-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                <Tag className="w-3.5 h-3.5" /> Add to List
              </button>
              {showAddToListDropdown && (
                <div className="absolute right-0 top-full mt-1 w-64 bg-white dark:bg-gray-800 rounded-lg shadow-xl border border-gray-200 dark:border-gray-600 z-50 py-1 max-h-64 overflow-y-auto">
                  {lists.length === 0 ? (
                    <p className="px-4 py-3 text-sm text-gray-400">No lists yet. Create one first.</p>
                  ) : (
                    lists.map((list) => (
                      <button
                        key={list.id}
                        onClick={() => handleAddToList(list.id)}
                        className="w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center justify-between"
                      >
                        <span className="font-medium text-gray-800">{list.name}</span>
                        <span className="text-xs text-gray-400">{list.lead_count} leads</span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
            {/* Assign to Campaign */}
            <div className="relative dropdown-container">
              <button
                onClick={() => {
                  setShowAssignDropdown(!showAssignDropdown);
                  setShowAddToListDropdown(false);
                }}
                className="btn-secondary text-sm flex items-center gap-1.5 !py-1.5 dark:!bg-gray-700 dark:!text-white dark:!border-gray-600 dark:hover:!bg-gray-600"
              >
                <Megaphone className="w-3.5 h-3.5" /> Assign to Campaign
              </button>
              {showAssignDropdown && (
                <div className="absolute right-0 top-full mt-1 w-64 bg-white dark:bg-gray-800 rounded-lg shadow-xl border border-gray-200 dark:border-gray-600 z-50 py-1">
                  {campaigns.length === 0 ? (
                    <p className="px-4 py-3 text-sm text-gray-400">No campaigns yet. Create one first.</p>
                  ) : (
                    campaigns.map((c) => (
                      <button
                        key={c.id}
                        onClick={() => handleAssignCampaign(c.id)}
                        className="w-full text-left px-4 py-2.5 text-sm hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center justify-between"
                      >
                        <span className="font-medium text-gray-800">{c.name}</span>
                        <span className={cn('badge text-[10px]', getStatusColor(c.status))}>{c.status}</span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>

            {/* Bulk Delete */}
            <button
              onClick={handleBulkDelete}
              disabled={deleting}
              className="btn-danger text-sm flex items-center gap-1.5 !py-1.5"
            >
              {deleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
              Delete Selected
            </button>

            {/* Clear selection */}
            <button
              onClick={() => setSelectedIds(new Set())}
              className="p-1.5 text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"
              title="Clear selection"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="card overflow-x-auto p-0">
        {loading ? (
          <div className="flex flex-col items-center justify-center h-48 gap-3">
            <div className="relative">
              <div className="w-8 h-8 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
              <div className="absolute inset-0 w-8 h-8 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
            </div>
          </div>
        ) : leads.length === 0 ? (
          <div className="text-center py-12 text-gray-400">
            <p>No leads found. Add your first lead or import from a file.</p>
          </div>
        ) : (
          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700">
                <th className="px-4 py-3 w-10">
                  <input
                    type="checkbox"
                    checked={allSelected}
                    onChange={toggleSelectAll}
                    className="w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                  />
                </th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Name</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Contact</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Company</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Industry</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Status</th>
                <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Calls</th>
                <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Last Called</th>
                <th className="text-right text-xs font-medium text-gray-500 uppercase tracking-wider px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {leads.map((lead) => (
                <tr
                  key={lead.id}
                  className={cn(
                    'hover:bg-gray-50 transition-colors',
                    selectedIds.has(lead.id) && 'bg-primary-50/50'
                  )}
                >
                  <td className="px-4 py-3">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(lead.id)}
                      onChange={() => toggleSelect(lead.id)}
                      className="w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                    />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div className="text-sm font-medium text-gray-900">{lead.name}</div>
                      {lead.integration_source && (
                        <span className={cn(
                          'text-[10px] px-1.5 py-0.5 rounded font-medium uppercase',
                          lead.integration_source === 'zoho' && 'bg-blue-100 text-blue-700 dark:bg-blue-900/60 dark:text-blue-200',
                          lead.integration_source === 'hubspot' && 'bg-orange-100 text-orange-700 dark:bg-orange-900/60 dark:text-orange-200',
                          lead.integration_source === 'salesforce' && 'bg-purple-100 text-purple-700 dark:bg-purple-900/60 dark:text-purple-200',
                          lead.integration_source === 'brevo' && 'bg-green-100 text-green-700 dark:bg-green-900/60 dark:text-green-200',
                          lead.integration_source === 'apollo' && 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/60 dark:text-indigo-200',
                          lead.integration_source === 'google_sheets' && 'bg-red-100 text-red-700 dark:bg-red-900/60 dark:text-red-200',
                          !['zoho', 'hubspot', 'salesforce', 'brevo', 'apollo', 'google_sheets'].includes(lead.integration_source) && 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200'
                        )}>
                          {lead.integration_source === 'google_sheets' ? 'Sheets' : lead.integration_source}
                        </span>
                      )}
                    </div>
                    {lead.title && <div className="text-xs text-gray-500">{lead.title}</div>}
                    {lead.address && (
                      <div className="text-xs text-gray-400 flex items-center gap-1 mt-0.5">
                        <MapPin className="w-3 h-3" /> {lead.address.length > 30 ? lead.address.slice(0, 30) + '...' : lead.address}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="space-y-1">
                      {lead.email && (
                        <div className="flex items-center gap-1.5 text-sm text-gray-700 dark:text-gray-300">
                          <Mail className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                          <span className="truncate max-w-[180px]">{lead.email}</span>
                        </div>
                      )}
                      <div className="flex items-center gap-1.5 text-sm text-gray-700 dark:text-gray-300">
                        <Phone className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                        <span>{lead.phone}</span>
                      </div>
                      {lead.company_phone && (
                        <div className="flex items-center gap-1.5 text-sm text-gray-500 dark:text-gray-400">
                          <Building2 className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                          <span>{lead.company_phone}</span>
                        </div>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-sm text-gray-600">{lead.company || '-'}</td>
                  <td className="px-4 py-3">
                    {lead.industry ? (
                      <span className={cn('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium', getIndustryColor(lead.industry, industries))}>
                        <Tag className="w-3 h-3" />
                        {lead.industry}
                      </span>
                    ) : (
                      <span className="text-sm text-gray-300">-</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span className={cn('badge', getStatusColor(lead.status))}>
                      {lead.status.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm text-gray-600 text-center">{lead.call_attempts}</td>
                  <td className="px-4 py-3 text-sm text-gray-600">{formatDate(lead.last_called_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-1">
                      <button
                        onClick={() => handleCallLead(lead)}
                        className="p-1.5 text-green-600 hover:bg-green-50 dark:hover:bg-green-900/50 rounded-lg"
                        title="Call lead"
                      >
                        <Phone className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => openEditModal(lead)}
                        className="p-1.5 text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-900/50 rounded-lg"
                        title="Edit lead"
                      >
                        <Pencil className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDeleteLead(lead.id)}
                        className="p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/50 rounded-lg"
                        title="Delete lead"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination */}
      {total > 50 && (
        <div className="flex justify-center gap-2">
          <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1} className="btn-secondary">
            Previous
          </button>
          <span className="flex items-center text-sm text-gray-500">
            Page {page} of {Math.ceil(total / 50)}
          </span>
          <button onClick={() => setPage((p) => p + 1)} disabled={page >= Math.ceil(total / 50)} className="btn-secondary">
            Next
          </button>
        </div>
      )}

      {/* ═══ Add Lead Modal ═══ */}
      {showAddModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold">Add Lead</h3>
              <button onClick={() => setShowAddModal(false)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleAddLead} className="space-y-4">
              {/* Industry Selection (first, as required by workflow) */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  <Tag className="w-3.5 h-3.5 inline mr-1" />
                  Industry
                </label>
                <select
                  value={addForm.industry}
                  onChange={(e) => {
                    setAddForm({ ...addForm, industry: e.target.value });
                    if (e.target.value !== '__custom__') setCustomIndustry('');
                  }}
                  className="input-field"
                >
                  <option value="">Select industry...</option>
                  {industries.map((ind) => (
                    <option key={ind} value={ind}>{ind}</option>
                  ))}
                  <option value="__custom__">+ Add new industry</option>
                </select>
                {addForm.industry === '__custom__' && (
                  <input
                    type="text"
                    value={customIndustry}
                    onChange={(e) => setCustomIndustry(e.target.value)}
                    placeholder="Type new industry name..."
                    className="input-field mt-2"
                    autoFocus
                  />
                )}
              </div>

              <hr className="border-gray-100" />

              {/* Name & Title */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">Name *</label>
                  <input type="text" placeholder="Full name" value={addForm.name} onChange={(e) => setAddForm({ ...addForm, name: e.target.value })} className="input-field" required />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">Job Title</label>
                  <input type="text" placeholder="e.g. CEO, Manager" value={addForm.title} onChange={(e) => setAddForm({ ...addForm, title: e.target.value })} className="input-field" />
                </div>
              </div>

              {/* Phone numbers */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">
                    <Phone className="w-3 h-3 inline mr-0.5" /> Mobile Number *
                  </label>
                  <input type="text" placeholder="+1 234 567 890" value={addForm.phone} onChange={(e) => setAddForm({ ...addForm, phone: e.target.value })} className="input-field" required />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">
                    <Building2 className="w-3 h-3 inline mr-0.5" /> Company Phone
                  </label>
                  <input type="text" placeholder="+1 234 567 000" value={addForm.company_phone} onChange={(e) => setAddForm({ ...addForm, company_phone: e.target.value })} className="input-field" />
                </div>
              </div>

              {/* Email */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <Mail className="w-3 h-3 inline mr-0.5" /> Email
                </label>
                <input type="email" placeholder="email@company.com" value={addForm.email} onChange={(e) => setAddForm({ ...addForm, email: e.target.value })} className="input-field" />
              </div>

              {/* Company */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <Building2 className="w-3 h-3 inline mr-0.5" /> Company
                </label>
                <input type="text" placeholder="Company name" value={addForm.company} onChange={(e) => setAddForm({ ...addForm, company: e.target.value })} className="input-field" />
              </div>

              {/* Address */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <MapPin className="w-3 h-3 inline mr-0.5" /> Address
                </label>
                <input type="text" placeholder="Full address" value={addForm.address} onChange={(e) => setAddForm({ ...addForm, address: e.target.value })} className="input-field" />
              </div>

              <div className="flex gap-2 pt-2">
                <button type="button" onClick={() => setShowAddModal(false)} className="btn-secondary flex-1">Cancel</button>
                <button type="submit" className="btn-primary flex-1">Add Lead</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ═══ Edit Lead Modal ═══ */}
      {editingLead && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold">Edit Lead</h3>
              <button onClick={() => setEditingLead(null)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleEditLead} className="space-y-4">
              {/* Industry */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  <Tag className="w-3.5 h-3.5 inline mr-1" />
                  Industry
                </label>
                <select
                  value={editForm.industry}
                  onChange={(e) => {
                    setEditForm({ ...editForm, industry: e.target.value });
                    if (e.target.value !== '__custom__') setEditCustomIndustry('');
                  }}
                  className="input-field"
                >
                  <option value="">Select industry...</option>
                  {industries.map((ind) => (
                    <option key={ind} value={ind}>{ind}</option>
                  ))}
                  <option value="__custom__">+ Add new industry</option>
                </select>
                {editForm.industry === '__custom__' && (
                  <input
                    type="text"
                    value={editCustomIndustry}
                    onChange={(e) => setEditCustomIndustry(e.target.value)}
                    placeholder="Type new industry name..."
                    className="input-field mt-2"
                    autoFocus
                  />
                )}
              </div>

              <hr className="border-gray-100" />

              {/* Name & Title */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">Name *</label>
                  <input type="text" value={editForm.name} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} className="input-field" required />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">Job Title</label>
                  <input type="text" value={editForm.title} onChange={(e) => setEditForm({ ...editForm, title: e.target.value })} className="input-field" />
                </div>
              </div>

              {/* Phone numbers */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">
                    <Phone className="w-3 h-3 inline mr-0.5" /> Mobile *
                  </label>
                  <input type="text" value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} className="input-field" required />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-500 mb-1">
                    <Building2 className="w-3 h-3 inline mr-0.5" /> Company Phone
                  </label>
                  <input type="text" value={editForm.company_phone} onChange={(e) => setEditForm({ ...editForm, company_phone: e.target.value })} className="input-field" />
                </div>
              </div>

              {/* Email */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <Mail className="w-3 h-3 inline mr-0.5" /> Email
                </label>
                <input type="email" value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} className="input-field" />
              </div>

              {/* Company */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <Building2 className="w-3 h-3 inline mr-0.5" /> Company
                </label>
                <input type="text" value={editForm.company} onChange={(e) => setEditForm({ ...editForm, company: e.target.value })} className="input-field" />
              </div>

              {/* Address */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">
                  <MapPin className="w-3 h-3 inline mr-0.5" /> Address
                </label>
                <input type="text" value={editForm.address} onChange={(e) => setEditForm({ ...editForm, address: e.target.value })} className="input-field" />
              </div>

              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Campaign</label>
                <select
                  value={editForm.campaign_id}
                  onChange={(e) => setEditForm({ ...editForm, campaign_id: e.target.value })}
                  className="input-field"
                >
                  <option value="">No campaign</option>
                  {campaigns.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.campaign_type === 'followup' ? ' (follow-up)' : ''}
                    </option>
                  ))}
                </select>
                <p className="text-xs text-gray-400 mt-1">
                  Eligible statuses may be queued automatically for dialing.
                </p>
              </div>

              {/* Status */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Status</label>
                <select
                  value={editForm.status}
                  onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                  className="input-field"
                >
                  {['new', 'queued', 'calling', 'contacted', 'interested', 'meeting_scheduled', 'not_interested', 'no_answer', 'failed'].map((s) => (
                    <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
                  ))}
                </select>
              </div>

              {/* Notes */}
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Notes</label>
                <textarea
                  value={editForm.notes}
                  onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
                  rows={3}
                  className="input-field"
                  placeholder="Any additional notes..."
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button type="button" onClick={() => setEditingLead(null)} className="btn-secondary flex-1">Cancel</button>
                <button type="submit" className="btn-primary flex-1">Save Changes</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ═══ Bulk Import Modal ═══ */}
      {showBulkModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold">Import Leads</h3>
              <button onClick={() => setShowBulkModal(false)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="mb-4 text-sm text-amber-900 bg-amber-50 border border-amber-200 dark:bg-amber-950/40 dark:text-amber-100 dark:border-amber-800 rounded-lg px-3 py-2">
              Each row must have a <span className="font-medium">unique phone number</span>. Duplicate phones in the file (or numbers you already have) may be skipped or merged on import.
            </p>

            {/* File Upload */}
            <div className="mb-5">
              <p className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Upload a file (CSV or XLSX)</p>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileUpload}
                accept=".csv,.xlsx,.xls"
                className="hidden"
              />
              <button
                onClick={() => fileInputRef.current?.click()}
                disabled={uploading}
                className="w-full border-2 border-dashed border-gray-300 hover:border-primary-400 rounded-lg p-6 text-center transition-colors"
              >
                {uploading ? (
                  <Loader2 className="w-8 h-8 text-primary-500 mx-auto animate-spin" />
                ) : (
                  <FileSpreadsheet className="w-8 h-8 text-gray-400 mx-auto" />
                )}
                <p className="text-sm text-gray-600 mt-2">
                  {uploading ? 'AI is analyzing columns & importing...' : 'Click to upload CSV or XLSX file'}
                </p>
                <p className="text-xs text-gray-400 mt-1">
                  AI auto-detects columns -- any header names work
                </p>
              </button>
            </div>

            <div className="relative mb-5">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-gray-200" />
              </div>
              <div className="relative flex justify-center text-xs">
                <span className="bg-white px-3 text-gray-400 uppercase">or paste text</span>
              </div>
            </div>

            {/* Text Paste */}
            <form onSubmit={handleBulkImport} className="space-y-3">
              <p className="text-sm text-gray-500">
                One lead per line: <code className="bg-gray-100 px-1 rounded text-xs">name, phone, email, company</code>
              </p>
              <textarea
                id="bulkData"
                rows={6}
                className="input-field font-mono text-sm"
                placeholder="John Doe, +1234567890, john@acme.com, Acme Corp&#10;Jane Smith, +0987654321, jane@tech.io, Tech Inc"
              />
              <div className="flex gap-2">
                <button type="button" onClick={() => setShowBulkModal(false)} className="btn-secondary flex-1">Cancel</button>
                <button type="submit" className="btn-primary flex-1">Import Text</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Close assign dropdown on outside click */}
      {showAssignDropdown && (
        <div className="fixed inset-0 z-40" onClick={() => setShowAssignDropdown(false)} />
      )}
    </div>
  );
}
