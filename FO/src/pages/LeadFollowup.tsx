import { useState, useEffect, useCallback } from 'react';
import { emailApi, callApi } from '../services/api';
import toast from 'react-hot-toast';
import {
  Mail,
  Send,
  Sparkles,
  Search,
  XCircle,
  Clock,
  Phone,
  PhoneCall,
  Building2,
  User,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Filter,
} from 'lucide-react';
import type { FollowupLead } from '../types';

const STATUS_OPTIONS = [
  { value: '', label: 'All Called Leads' },
  { value: 'contacted', label: 'Contacted' },
  { value: 'interested', label: 'Interested' },
  { value: 'meeting_scheduled', label: 'Meeting Scheduled' },
  { value: 'not_interested', label: 'Not Interested' },
];

const STATUS_COLORS: Record<string, string> = {
  contacted: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  interested: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400',
  meeting_scheduled: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  not_interested: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
};

const INTEREST_COLORS: Record<string, string> = {
  hot: 'text-red-600 dark:text-red-400',
  warm: 'text-orange-500 dark:text-orange-400',
  cold: 'text-blue-500 dark:text-blue-400',
  not_interested: 'text-gray-400',
};

export default function LeadFollowup() {
  const [leads, setLeads] = useState<FollowupLead[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedLeads, setSelectedLeads] = useState<Set<string>>(new Set());

  // Email compose state
  const [showCompose, setShowCompose] = useState(false);
  const [emailSubject, setEmailSubject] = useState('');
  const [emailBody, setEmailBody] = useState('');
  const [sending, setSending] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [emailPurpose, setEmailPurpose] = useState('follow_up');
  const [emailTone, setEmailTone] = useState('professional');
  const [emailContext, setEmailContext] = useState('');

  const PAGE_SIZE = 50;

  const fetchLeads = useCallback(async () => {
    setLoading(true);
    try {
      const res = await emailApi.getFollowupLeads({
        page,
        page_size: PAGE_SIZE,
        status_filter: statusFilter || undefined,
        search: search || undefined,
      });
      setLeads(res.data.leads || []);
      setTotal(res.data.total || 0);
    } catch {
      toast.error('Failed to load follow-up leads');
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, search]);

  useEffect(() => {
    fetchLeads();
  }, [fetchLeads]);

  const toggleSelect = (id: string) => {
    setSelectedLeads((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selectedLeads.size === leads.length) {
      setSelectedLeads(new Set());
    } else {
      setSelectedLeads(new Set(leads.map((l) => l.id)));
    }
  };

  const selectedWithEmail = leads.filter(
    (l) => selectedLeads.has(l.id) && l.email
  );

  const openCompose = () => {
    if (selectedWithEmail.length === 0) {
      toast.error('Select at least one lead with an email address');
      return;
    }
    setShowCompose(true);
  };

  const handleGenerate = async () => {
    if (selectedWithEmail.length === 0) return;
    setGenerating(true);
    try {
      const res = await emailApi.generate({
        lead_ids: selectedWithEmail.map((l) => l.id),
        purpose: emailPurpose,
        tone: emailTone,
        context: emailContext || undefined,
      });
      setEmailSubject(res.data.subject);
      setEmailBody(res.data.body);
      toast.success('Email generated!');
    } catch {
      toast.error('Failed to generate email');
    } finally {
      setGenerating(false);
    }
  };

  const handleSend = async () => {
    if (!emailSubject.trim() || !emailBody.trim()) {
      toast.error('Subject and body are required');
      return;
    }
    if (selectedWithEmail.length === 0) {
      toast.error('No leads with email selected');
      return;
    }
    setSending(true);
    try {
      const res = await emailApi.send({
        lead_ids: selectedWithEmail.map((l) => l.id),
        subject: emailSubject,
        body: emailBody,
      });
      const { sent, failed, errors } = res.data;
      if (sent > 0) toast.success(`Sent ${sent} email${sent > 1 ? 's' : ''} successfully`);
      if (failed > 0) toast.error(`${failed} failed: ${errors.slice(0, 2).join(', ')}`);
      if (sent > 0 && failed === 0) {
        setShowCompose(false);
        setEmailSubject('');
        setEmailBody('');
        setSelectedLeads(new Set());
      }
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Failed to send emails');
    } finally {
      setSending(false);
    }
  };

  const handleCallLead = async (leadId: string, leadName: string) => {
    try {
      await callApi.initiate({ lead_id: leadId, call_type: 'follow_up' });
      toast.success(`Follow-up calling ${leadName}... Go to Dashboard to monitor.`);
      fetchLeads();
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (typeof detail === 'object' && detail?.error) {
        toast.error(detail.error);
      } else {
        toast.error(typeof detail === 'string' ? detail : 'Failed to initiate call');
      }
    }
  };

  const totalPages = Math.ceil(total / PAGE_SIZE);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Lead Follow-up</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Call or email leads you've already contacted for follow-up
          </p>
        </div>
        <div className="flex items-center gap-3">
          {selectedLeads.size > 0 && (
            <span className="text-sm text-gray-600 dark:text-gray-400">
              {selectedLeads.size} selected
            </span>
          )}
          <button
            onClick={async () => {
              if (selectedLeads.size === 0) {
                toast.error('Select at least one lead to call');
                return;
              }
              const selected = leads.filter((l) => selectedLeads.has(l.id));
              for (const lead of selected) {
                await handleCallLead(lead.id, lead.name);
              }
            }}
            disabled={selectedLeads.size === 0}
            className="flex items-center gap-2 px-4 py-2.5 bg-gradient-to-r from-green-600 to-emerald-600 text-white rounded-xl hover:from-green-700 hover:to-emerald-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-sm hover:shadow-md hover:shadow-green-500/25"
          >
            <PhoneCall className="w-4 h-4" />
            Call Selected
          </button>
          <button
            onClick={openCompose}
            disabled={selectedWithEmail.length === 0}
            className="flex items-center gap-2 px-4 py-2.5 bg-gradient-to-r from-primary-600 to-primary-500 text-white rounded-xl hover:from-primary-700 hover:to-primary-600 disabled:opacity-50 disabled:cursor-not-allowed transition-all shadow-sm hover:shadow-md hover:shadow-primary-500/25"
          >
            <Mail className="w-4 h-4" />
            Compose Email
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-4 flex-wrap">
        <div className="relative flex-1 min-w-[200px] max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            type="text"
            placeholder="Search by name, email, or company..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent"
          />
        </div>
        <div className="flex items-center gap-2">
          <Filter className="w-4 h-4 text-gray-400" />
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 bg-white dark:bg-gray-800 text-gray-900 dark:text-white text-sm"
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>
        <button
          onClick={fetchLeads}
          className="p-2 text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200"
          title="Refresh"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Leads Table */}
      <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/50">
                <th className="px-4 py-3 text-left">
                  <input
                    type="checkbox"
                    checked={leads.length > 0 && selectedLeads.size === leads.length}
                    onChange={toggleSelectAll}
                    className="rounded border-gray-300 dark:border-gray-600"
                  />
                </th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Name</th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Contact</th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Status</th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Interest</th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Last Called</th>
                <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Call Summary</th>
                <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-gray-400">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2" />
                    Loading...
                  </td>
                </tr>
              ) : leads.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-gray-400">
                    <Phone className="w-8 h-8 mx-auto mb-2 opacity-40" />
                    <p className="font-medium">No follow-up leads found</p>
                    <p className="text-sm mt-1">Leads will appear here after they've been called</p>
                  </td>
                </tr>
              ) : (
                leads.map((lead) => (
                  <tr
                    key={lead.id}
                    className={`hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors ${
                      selectedLeads.has(lead.id) ? 'bg-primary-50/50 dark:bg-primary-900/10' : ''
                    }`}
                  >
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={selectedLeads.has(lead.id)}
                        onChange={() => toggleSelect(lead.id)}
                        className="rounded border-gray-300 dark:border-gray-600"
                      />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-full bg-primary-100 dark:bg-primary-900/30 flex items-center justify-center">
                          <User className="w-4 h-4 text-primary-600 dark:text-primary-400" />
                        </div>
                        <div>
                          <p className="text-sm font-medium text-gray-900 dark:text-white">{lead.name}</p>
                          {lead.company && (
                            <p className="text-xs text-gray-500 dark:text-gray-400 flex items-center gap-1">
                              <Building2 className="w-3 h-3" />
                              {lead.company}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="space-y-1">
                        {lead.email ? (
                          <div className="flex items-center gap-1.5 text-sm text-gray-700 dark:text-gray-300">
                            <Mail className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                            <span className="truncate max-w-[180px]">{lead.email}</span>
                          </div>
                        ) : (
                          <div className="flex items-center gap-1.5 text-xs text-orange-500">
                            <XCircle className="w-3.5 h-3.5 flex-shrink-0" />
                            No email
                          </div>
                        )}
                        <div className="flex items-center gap-1.5 text-sm text-gray-700 dark:text-gray-300">
                          <Phone className="w-3.5 h-3.5 text-gray-400 flex-shrink-0" />
                          <span>{lead.phone}</span>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${
                        STATUS_COLORS[lead.status] || 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300'
                      }`}>
                        {lead.status.replace(/_/g, ' ')}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {lead.interest_level ? (
                        <span className={`text-sm font-medium capitalize ${INTEREST_COLORS[lead.interest_level] || 'text-gray-500'}`}>
                          {lead.interest_level === 'not_interested' ? 'Not Interested' : lead.interest_level}
                        </span>
                      ) : (
                        <span className="text-xs text-gray-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {lead.last_called_at ? (
                        <div className="flex items-center gap-1 text-xs text-gray-500 dark:text-gray-400">
                          <Clock className="w-3 h-3" />
                          {new Date(lead.last_called_at).toLocaleDateString()}
                        </div>
                      ) : (
                        <span className="text-xs text-gray-400">—</span>
                      )}
                      {lead.call_attempts > 0 && (
                        <p className="text-xs text-gray-400 mt-0.5">{lead.call_attempts} call{lead.call_attempts > 1 ? 's' : ''}</p>
                      )}
                    </td>
                    <td className="px-4 py-3 max-w-[250px]">
                      <p className="text-xs text-gray-600 dark:text-gray-400 line-clamp-2">
                        {lead.last_call_summary || lead.last_call_notes || '—'}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => handleCallLead(lead.id, lead.name)}
                          className="p-1.5 text-green-600 hover:bg-green-50 dark:hover:bg-green-900/30 rounded-lg transition-colors"
                          title="Call lead"
                        >
                          <PhoneCall className="w-4 h-4" />
                        </button>
                        {lead.email && (
                          <button
                            onClick={() => {
                              setSelectedLeads(new Set([lead.id]));
                              setShowCompose(true);
                            }}
                            className="p-1.5 text-primary-600 hover:bg-primary-50 dark:hover:bg-primary-900/30 rounded-lg transition-colors"
                            title="Send email"
                          >
                            <Mail className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-700">
            <p className="text-sm text-gray-500 dark:text-gray-400">
              Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total}
            </p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                className="p-1 rounded text-gray-500 hover:text-gray-700 dark:text-gray-400 disabled:opacity-30"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>
              <span className="text-sm text-gray-600 dark:text-gray-400">
                Page {page} of {totalPages}
              </span>
              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="p-1 rounded text-gray-500 hover:text-gray-700 dark:text-gray-400 disabled:opacity-30"
              >
                <ChevronRight className="w-5 h-5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Email Compose Modal */}
      {showCompose && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] overflow-y-auto">
            <div className="px-6 py-4 border-b border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-white">Compose Follow-up Email</h2>
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    Sending to {selectedWithEmail.length} lead{selectedWithEmail.length > 1 ? 's' : ''}
                  </p>
                </div>
                <button
                  onClick={() => setShowCompose(false)}
                  className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
                >
                  <XCircle className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="px-6 py-4 space-y-4">
              {/* AI Generate Section */}
              <div className="bg-gradient-to-r from-primary-50 to-purple-50 dark:from-primary-900/20 dark:to-purple-900/20 rounded-xl p-4 border border-primary-200 dark:border-primary-800">
                <div className="flex items-center gap-2 mb-3">
                  <Sparkles className="w-4 h-4 text-primary-600 dark:text-primary-400" />
                  <h3 className="text-sm font-semibold text-primary-700 dark:text-primary-300">AI Email Generator</h3>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Purpose</label>
                    <select
                      value={emailPurpose}
                      onChange={(e) => setEmailPurpose(e.target.value)}
                      className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-1.5 text-sm bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                    >
                      <option value="follow_up">Follow-up after call</option>
                      <option value="meeting_reminder">Meeting reminder</option>
                      <option value="re_engage">Re-engage cold lead</option>
                      <option value="thank_you">Thank you note</option>
                      <option value="proposal">Send proposal</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Tone</label>
                    <select
                      value={emailTone}
                      onChange={(e) => setEmailTone(e.target.value)}
                      className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-1.5 text-sm bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                    >
                      <option value="professional">Professional</option>
                      <option value="friendly">Friendly</option>
                      <option value="casual">Casual</option>
                      <option value="formal">Formal</option>
                    </select>
                  </div>
                </div>
                <div className="mt-3">
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Additional Context (optional)</label>
                  <input
                    type="text"
                    value={emailContext}
                    onChange={(e) => setEmailContext(e.target.value)}
                    placeholder="e.g., Mention our new pricing, focus on enterprise features..."
                    className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-1.5 text-sm bg-white dark:bg-gray-800 text-gray-900 dark:text-white"
                  />
                </div>
                <button
                  onClick={handleGenerate}
                  disabled={generating}
                  className="mt-3 flex items-center gap-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium transition-colors"
                >
                  <Sparkles className={`w-4 h-4 ${generating ? 'animate-spin' : ''}`} />
                  {generating ? 'Generating...' : 'Generate with AI'}
                </button>
              </div>

              {/* Recipients */}
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">To</label>
                <div className="flex flex-wrap gap-1 p-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-gray-50 dark:bg-gray-900 max-h-20 overflow-y-auto">
                  {selectedWithEmail.map((lead) => (
                    <span
                      key={lead.id}
                      className="inline-flex items-center gap-1 px-2 py-0.5 bg-primary-100 dark:bg-primary-900/30 text-primary-700 dark:text-primary-300 rounded text-xs"
                    >
                      {lead.name} &lt;{lead.email}&gt;
                    </span>
                  ))}
                </div>
              </div>

              <p className="text-xs text-gray-500 dark:text-gray-400">
                Use <code className="bg-gray-100 dark:bg-gray-700 px-1 rounded">{'{{name}}'}</code>,{' '}
                <code className="bg-gray-100 dark:bg-gray-700 px-1 rounded">{'{{company}}'}</code>,{' '}
                <code className="bg-gray-100 dark:bg-gray-700 px-1 rounded">{'{{title}}'}</code> for personalization
              </p>

              {/* Subject */}
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Subject</label>
                <input
                  type="text"
                  value={emailSubject}
                  onChange={(e) => setEmailSubject(e.target.value)}
                  placeholder="Email subject line..."
                  className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 text-sm bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-primary-500"
                />
              </div>

              {/* Body */}
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Body</label>
                <textarea
                  value={emailBody}
                  onChange={(e) => setEmailBody(e.target.value)}
                  placeholder="Write your email body here..."
                  rows={10}
                  className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 text-sm bg-white dark:bg-gray-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-primary-500 resize-y"
                />
              </div>
            </div>

            {/* Footer */}
            <div className="px-6 py-4 border-t border-gray-200 dark:border-gray-700 flex items-center justify-between">
              <button
                onClick={() => setShowCompose(false)}
                className="px-4 py-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200"
              >
                Cancel
              </button>
              <button
                onClick={handleSend}
                disabled={sending || !emailSubject.trim() || !emailBody.trim()}
                className="flex items-center gap-2 px-5 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium transition-colors"
              >
                {sending ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <Send className="w-4 h-4" />
                )}
                {sending ? 'Sending...' : `Send to ${selectedWithEmail.length} lead${selectedWithEmail.length > 1 ? 's' : ''}`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
