import { useEffect, useState } from 'react';
import {
  Plus,
  Trash2,
  X,
  Edit,
  Users,
  ArrowRight,
  Search,
  MoreVertical,
  CheckCircle2,
  UserPlus,
  UserMinus,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { listApi, campaignApi, leadApi } from '../services/api';
import { handleApiError } from '../utils/limitReached';
import { cn, formatDate } from '../lib/utils';
import type { List, ListDetail, Campaign, Lead } from '../types';

export default function Lists() {
  const [lists, setLists] = useState<List[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [showDetailModal, setShowDetailModal] = useState(false);
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [showAddLeadsModal, setShowAddLeadsModal] = useState(false);
  const [selectedList, setSelectedList] = useState<ListDetail | null>(null);
  const [assignListId, setAssignListId] = useState<string | null>(null);
  const [availableLeads, setAvailableLeads] = useState<Lead[]>([]);
  const [selectedLeadIds, setSelectedLeadIds] = useState<Set<string>>(new Set());
  const [loadingLeads, setLoadingLeads] = useState(false);
  const [integrationFilter, setIntegrationFilter] = useState<string>(''); // Filter by integration source
  const [form, setForm] = useState({
    name: '',
    description: '',
  });

  useEffect(() => {
    loadLists();
    loadCampaigns();
  }, [searchQuery]);

  // Reload campaigns when assign modal opens
  useEffect(() => {
    if (showAssignModal) {
      loadCampaigns();
    }
  }, [showAssignModal]);

  const loadLists = async () => {
    try {
      const params: any = { page_size: 100 };
      if (searchQuery) params.search = searchQuery;
      const { data } = await listApi.list(params);
      setLists(data.lists);
    } catch (err) {
      toast.error('Failed to load lists');
    } finally {
      setLoading(false);
    }
  };

  const loadCampaigns = async () => {
    try {
      const { data } = await campaignApi.list();
      setCampaigns(data.campaigns || []);
    } catch (err: any) {
      console.error('Failed to load campaigns:', err);
      handleApiError(err, 'Failed to load campaigns');
      setCampaigns([]);
    }
  };

  const loadListDetail = async (id: string) => {
    try {
      const { data } = await listApi.get(id);
      setSelectedList(data);
      setShowDetailModal(true);
    } catch (err: any) {
      handleApiError(err, 'Failed to load list details');
    }
  };

  const loadAvailableLeads = async () => {
    setLoadingLeads(true);
    try {
      const params: any = { page_size: 200 };
      if (integrationFilter) {
        params.integration_source = integrationFilter;
      }
      const { data } = await leadApi.list(params);
      setAvailableLeads(data.leads || []);
    } catch (err: any) {
      handleApiError(err, 'Failed to load leads');
    } finally {
      setLoadingLeads(false);
    }
  };

  // Reload leads when filter changes
  useEffect(() => {
    if (showAddLeadsModal) {
      loadAvailableLeads();
    }
  }, [integrationFilter, showAddLeadsModal]);

  const handleOpenAddLeads = () => {
    setShowAddLeadsModal(true);
    setSelectedLeadIds(new Set());
    setIntegrationFilter(''); // Reset filter when opening modal
    loadAvailableLeads();
  };

  const handleAddLeadsToList = async () => {
    if (!selectedList || selectedLeadIds.size === 0) return;
    try {
      const { data } = await listApi.addLeads(selectedList.id, Array.from(selectedLeadIds));
      toast.success(data.message || `Added ${data.added} lead(s) to list`);
      setShowAddLeadsModal(false);
      setSelectedLeadIds(new Set());
      loadListDetail(selectedList.id); // Reload list details
      loadLists(); // Refresh list count
    } catch (err: any) {
      handleApiError(err, 'Failed to add leads to list');
    }
  };

  const handleRemoveLeadFromList = async (leadId: string) => {
    if (!selectedList) return;
    if (!confirm('Remove this lead from the list?')) return;
    try {
      const { data } = await listApi.removeLeads(selectedList.id, [leadId]);
      toast.success(data.message || 'Lead removed from list');
      loadListDetail(selectedList.id); // Reload list details
      loadLists(); // Refresh list count
    } catch (err: any) {
      handleApiError(err, 'Failed to remove lead from list');
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await listApi.create(form);
      toast.success('List created');
      setShowCreateModal(false);
      setForm({ name: '', description: '' });
      loadLists();
    } catch (err: any) {
      handleApiError(err, 'Failed to create list');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this list? Leads will not be deleted, only the list association.')) return;
    try {
      await listApi.delete(id);
      toast.success('List deleted');
      loadLists();
    } catch (err: any) {
      handleApiError(err, 'Failed to delete list');
    }
  };

  const handleAssignToCampaign = async () => {
    if (!assignListId) return;
    const campaignId = (document.getElementById('campaign-select') as HTMLSelectElement)?.value;
    if (!campaignId) {
      toast.error('Please select a campaign');
      return;
    }
    try {
      const { data } = await listApi.assignToCampaign(assignListId, campaignId);
      const skippedDetail =
        Array.isArray(data.skipped_by_status) && data.skipped_by_status.length > 0
          ? ` (${data.skipped_by_status
              .map((s: { status: string; count: number }) => `${s.status.replace(/_/g, ' ')}: ${s.count}`)
              .join(', ')})`
          : '';
      toast.success(
        data.message ||
          `Assigned ${data.leads_linked ?? 0}: ${data.leads_callable ?? 0} eligible to call, ${
            data.leads_skipped ?? 0
          } not dialed${skippedDetail}`,
        { duration: 8000 },
      );
      setShowAssignModal(false);
      setAssignListId(null);
      loadLists();
      loadCampaigns();
    } catch (err: any) {
      handleApiError(err, 'Failed to assign list to campaign');
    }
  };

  const filteredLists = lists.filter((list) =>
    list.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <div className="relative">
          <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
          <div className="absolute inset-0 w-10 h-10 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
        </div>
        <p className="text-sm text-gray-400 animate-pulse" style={{ animationDuration: '2s' }}>Loading...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Lists</h1>
          <p className="text-sm text-gray-500 mt-1">Create and manage lead lists for campaigns</p>
        </div>
        <button
          onClick={() => setShowCreateModal(true)}
          className="btn-primary flex items-center gap-2"
        >
          <Plus className="w-4 h-4" />
          Create List
        </button>
      </div>

      {/* Search */}
      <div className="card">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            type="text"
            placeholder="Search lists..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
          />
        </div>
      </div>

      {/* Lists Grid */}
      {filteredLists.length === 0 ? (
        <div className="card text-center py-12">
          <Users className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-gray-900 mb-2">No lists found</h3>
          <p className="text-gray-500 mb-4">
            {searchQuery ? 'Try a different search term' : 'Create your first list to get started'}
          </p>
          {!searchQuery && (
            <button onClick={() => setShowCreateModal(true)} className="btn-primary">
              Create List
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredLists.map((list) => (
            <div key={list.id} className="card hover:shadow-lg transition-shadow">
              <div className="flex items-start justify-between mb-3">
                <div className="flex-1">
                  <h3 className="text-lg font-semibold text-gray-900 mb-1">{list.name}</h3>
                  {list.description && (
                    <p className="text-sm text-gray-500 line-clamp-2">{list.description}</p>
                  )}
                </div>
                <div className="relative group">
                  <button className="p-1 hover:bg-gray-100 rounded">
                    <MoreVertical className="w-4 h-4 text-gray-400" />
                  </button>
                  <div className="absolute right-0 top-8 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-600 rounded-lg shadow-lg py-1 z-10 opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all min-w-[120px]">
                    <button
                      onClick={() => loadListDetail(list.id)}
                      className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center gap-2"
                    >
                      <Edit className="w-4 h-4" />
                      View Details
                    </button>
                    <button
                      onClick={() => {
                        setAssignListId(list.id);
                        setShowAssignModal(true);
                      }}
                      className="w-full text-left px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700 flex items-center gap-2"
                    >
                      <ArrowRight className="w-4 h-4" />
                      Assign to Campaign
                    </button>
                    <button
                      onClick={() => handleDelete(list.id)}
                      className="w-full text-left px-4 py-2 text-sm text-red-600 hover:bg-red-50 dark:hover:bg-red-900/50 flex items-center gap-2"
                    >
                      <Trash2 className="w-4 h-4" />
                      Delete
                    </button>
                  </div>
                </div>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-gray-200">
                <div className="flex items-center gap-2 text-sm text-gray-600">
                  <Users className="w-4 h-4" />
                  <span className="font-medium">{list.lead_count}</span>
                  <span>lead{list.lead_count !== 1 ? 's' : ''}</span>
                </div>
                <span className="text-xs text-gray-400">{formatDate(list.created_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full mx-4">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <h2 className="text-xl font-semibold text-gray-900">Create New List</h2>
              <button
                onClick={() => {
                  setShowCreateModal(false);
                  setForm({ name: '', description: '' });
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  List Name <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  placeholder="e.g., Q1 Prospects"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  rows={3}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  placeholder="Optional description..."
                />
              </div>
              <div className="flex gap-3 pt-4">
                <button
                  type="button"
                  onClick={() => {
                    setShowCreateModal(false);
                    setForm({ name: '', description: '' });
                  }}
                  className="flex-1 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  Cancel
                </button>
                <button type="submit" className="flex-1 btn-primary">
                  Create List
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {showDetailModal && selectedList && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">{selectedList.name}</h2>
                {selectedList.description && (
                  <p className="text-sm text-gray-500 mt-1">{selectedList.description}</p>
                )}
              </div>
              <button
                onClick={() => {
                  setShowDetailModal(false);
                  setSelectedList(null);
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6">
              <div className="mb-4 flex items-center justify-between flex-wrap gap-3">
                <div className="flex items-center gap-2">
                  <Users className="w-5 h-5 text-gray-400" />
                  <span className="font-medium text-gray-900">
                    {selectedList.lead_count} Lead{selectedList.lead_count !== 1 ? 's' : ''}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={handleOpenAddLeads}
                    className="btn-secondary flex items-center gap-2"
                  >
                    <UserPlus className="w-4 h-4" />
                    Add Leads
                  </button>
                  <button
                    onClick={() => {
                      setAssignListId(selectedList.id);
                      setShowAssignModal(true);
                    }}
                    className="btn-primary flex items-center gap-2"
                  >
                    <ArrowRight className="w-4 h-4" />
                    Assign to Campaign
                  </button>
                </div>
              </div>
              {selectedList.leads.length === 0 ? (
                <div className="text-center py-12 text-gray-500">
                  <Users className="w-12 h-12 text-gray-300 mx-auto mb-4" />
                  <p className="text-lg font-medium text-gray-700 mb-2">No leads in this list yet</p>
                  <p className="text-sm text-gray-500 mb-4">Add leads to get started</p>
                  <button
                    onClick={handleOpenAddLeads}
                    className="btn-primary flex items-center gap-2 mx-auto"
                  >
                    <UserPlus className="w-4 h-4" />
                    Add Leads Now
                  </button>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Name
                        </th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Phone
                        </th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Email
                        </th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Company
                        </th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Status
                        </th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-200">
                      {selectedList.leads.map((lead) => (
                        <tr key={lead.id} className="hover:bg-gray-50 dark:hover:bg-gray-700">
                          <td className="px-4 py-3 text-sm font-medium text-gray-900">
                            {lead.name}
                          </td>
                          <td className="px-4 py-3 text-sm text-gray-600">{lead.phone}</td>
                          <td className="px-4 py-3 text-sm text-gray-600">
                            {lead.email || '-'}
                          </td>
                          <td className="px-4 py-3 text-sm text-gray-600">
                            {lead.company || '-'}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={cn(
                                'inline-flex px-2 py-1 text-xs font-medium rounded-full',
                                lead.status === 'interested' || lead.status === 'meeting_scheduled'
                                  ? 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200'
                                  : lead.status === 'not_interested'
                                    ? 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200'
                                    : 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200'
                              )}
                            >
                              {lead.status.replace('_', ' ')}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <button
                              onClick={() => handleRemoveLeadFromList(lead.id)}
                              className="text-red-600 hover:text-red-800 p-1"
                              title="Remove from list"
                            >
                              <UserMinus className="w-4 h-4" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Assign to Campaign Modal */}
      {showAssignModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full mx-4">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <h2 className="text-xl font-semibold text-gray-900">Assign List to Campaign</h2>
              <button
                onClick={() => {
                  setShowAssignModal(false);
                  setAssignListId(null);
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Select Campaign <span className="text-red-500">*</span>
                </label>
                <select
                  id="campaign-select"
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                >
                  <option value="">Choose a campaign...</option>
                  {campaigns.map((campaign) => (
                    <option key={campaign.id} value={campaign.id}>
                      {campaign.name} ({campaign.status})
                    </option>
                  ))}
                </select>
                {campaigns.length === 0 && (
                  <p className="text-sm text-gray-500 mt-2">
                    No campaigns available. Create a campaign first.
                  </p>
                )}
              </div>
              <div className="flex gap-3 pt-4">
                <button
                  type="button"
                  onClick={() => {
                    setShowAssignModal(false);
                    setAssignListId(null);
                  }}
                  className="flex-1 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  Cancel
                </button>
                <button
                  onClick={handleAssignToCampaign}
                  disabled={campaigns.length === 0}
                  className="flex-1 btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Assign List
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Add Leads Modal */}
      {showAddLeadsModal && selectedList && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">Add Leads to {selectedList.name}</h2>
                <p className="text-sm text-gray-500 mt-1">Select leads to add to this list</p>
              </div>
              <button
                onClick={() => {
                  setShowAddLeadsModal(false);
                  setSelectedLeadIds(new Set());
                  setIntegrationFilter(''); // Reset filter when closing
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6">
              {/* Integration Filter */}
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Filter by Integration Source
                </label>
                <select
                  value={integrationFilter}
                  onChange={(e) => {
                    setIntegrationFilter(e.target.value);
                    setSelectedLeadIds(new Set()); // Clear selection when filter changes
                  }}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                >
                  <option value="">All Integrations</option>
                  <option value="zoho">Zoho CRM</option>
                  <option value="hubspot">HubSpot</option>
                  <option value="salesforce">Salesforce</option>
                  <option value="brevo">Brevo</option>
                  <option value="apollo">Apollo.io</option>
                  <option value="google_sheets">Google Sheets</option>
                  <option value="manual">Manual Entry</option>
                </select>
              </div>

              {loadingLeads ? (
                <div className="flex flex-col items-center justify-center h-64 gap-3">
                  <div className="relative">
                    <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
                    <div className="absolute inset-0 w-10 h-10 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
                  </div>
                  <p className="text-sm text-gray-400 animate-pulse" style={{ animationDuration: '2s' }}>Loading...</p>
                </div>
              ) : availableLeads.length === 0 ? (
                <div className="text-center py-12 text-gray-500">
                  <p>No leads available{integrationFilter ? ` from ${integrationFilter}` : ''}.</p>
                </div>
              ) : (
                <>
                  <div className="mb-4 flex items-center justify-between">
                    <span className="text-sm text-gray-600">
                      {selectedLeadIds.size} lead{selectedLeadIds.size !== 1 ? 's' : ''} selected
                      {integrationFilter && (
                        <span className="ml-2 text-xs text-gray-400">
                          (filtered: {integrationFilter})
                        </span>
                      )}
                    </span>
                    <div className="flex gap-2">
                      <button
                        onClick={() => {
                          const allIds = new Set(availableLeads.map(l => l.id));
                          setSelectedLeadIds(allIds);
                        }}
                        className="text-sm text-primary-600 hover:text-primary-700"
                      >
                        Select All
                      </button>
                      <button
                        onClick={() => setSelectedLeadIds(new Set())}
                        className="text-sm text-gray-600 hover:text-gray-700"
                      >
                        Clear
                      </button>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead className="bg-gray-50">
                        <tr>
                          <th className="px-4 py-3 text-left">
                            <input
                              type="checkbox"
                              checked={availableLeads.length > 0 && availableLeads.every(l => selectedLeadIds.has(l.id))}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setSelectedLeadIds(new Set(availableLeads.map(l => l.id)));
                                } else {
                                  setSelectedLeadIds(new Set());
                                }
                              }}
                              className="rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                            />
                          </th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                            Name
                          </th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                            Phone
                          </th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                            Email
                          </th>
                          <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                            Company
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-200">
                        {availableLeads.map((lead) => {
                          const isInList = selectedList.leads.some(l => l.id === lead.id);
                          return (
                            <tr
                              key={lead.id}
                              className={cn(
                                'hover:bg-gray-50 dark:hover:bg-gray-700',
                                isInList && 'opacity-50 bg-gray-50 dark:bg-gray-700'
                              )}
                            >
                              <td className="px-4 py-3">
                                <input
                                  type="checkbox"
                                  checked={selectedLeadIds.has(lead.id)}
                                  onChange={(e) => {
                                    const next = new Set(selectedLeadIds);
                                    if (e.target.checked) {
                                      next.add(lead.id);
                                    } else {
                                      next.delete(lead.id);
                                    }
                                    setSelectedLeadIds(next);
                                  }}
                                  disabled={isInList}
                                  className="rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                                />
                              </td>
                              <td className="px-4 py-3 text-sm font-medium text-gray-900">
                                {lead.name}
                                {isInList && (
                                  <span className="ml-2 text-xs text-gray-400">(already in list)</span>
                                )}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-600">{lead.phone}</td>
                              <td className="px-4 py-3 text-sm text-gray-600">
                                {lead.email || '-'}
                              </td>
                              <td className="px-4 py-3 text-sm text-gray-600">
                                {lead.company || '-'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
            <div className="flex gap-3 p-6 border-t border-gray-200">
              <button
                type="button"
                onClick={() => {
                  setShowAddLeadsModal(false);
                  setSelectedLeadIds(new Set());
                }}
                className="flex-1 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleAddLeadsToList}
                disabled={selectedLeadIds.size === 0}
                className="flex-1 btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Add {selectedLeadIds.size > 0 ? `${selectedLeadIds.size} ` : ''}Lead{selectedLeadIds.size !== 1 ? 's' : ''}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
