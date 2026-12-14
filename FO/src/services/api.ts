import axios from 'axios';
import toast from 'react-hot-toast';
import { handleLimitError, markLimitHandled } from '../utils/limitReached';
import { useAuthStore } from '../store/authStore';
import { isPublicMarketingPath } from '../utils/publicPaths';
import { clearPlanFeaturesCache } from '../hooks/usePlanFeatures';
import type { User } from '../types';
import type { TenantBillingOrderRow, TenantOrderDetailResponse } from '../types/billingOrders';

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000, // 30s - avoid indefinite hangs
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add auth token
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let _isRefreshing = false;
let _refreshQueue: Array<{ resolve: (token: string) => void; reject: (err: unknown) => void }> = [];

function _processRefreshQueue(error: unknown, token: string | null) {
  _refreshQueue.forEach(({ resolve, reject }) => {
    if (token) resolve(token);
    else reject(error);
  });
  _refreshQueue = [];
}

/** Clear session; only send users to /login when they were in the authenticated app. */
function _handleAuthLoss() {
  useAuthStore.getState().logout();
  const path = window.location.pathname;
  if (!isPublicMarketingPath(path)) {
    window.location.href = '/login';
  }
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const isAuthRoute = originalRequest?.url?.includes('/auth/login')
      || originalRequest?.url?.includes('/auth/register')
      || originalRequest?.url?.includes('/auth/complete-registration')
      || originalRequest?.url?.includes('/auth/send-verification-code')
      || originalRequest?.url?.includes('/auth/verify-code')
      || originalRequest?.url?.includes('/auth/forgot-password')
      || originalRequest?.url?.includes('/auth/reset-password')
      || originalRequest?.url?.includes('/auth/refresh');

    if (error.response?.status === 401 && !isAuthRoute && !originalRequest._retry) {
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        if (_isRefreshing) {
          return new Promise((resolve, reject) => {
            _refreshQueue.push({
              resolve: (token: string) => {
                originalRequest.headers.Authorization = `Bearer ${token}`;
                resolve(api(originalRequest));
              },
              reject,
            });
          });
        }

        originalRequest._retry = true;
        _isRefreshing = true;

        try {
          const { data } = await axios.post(`${API_BASE_URL}/auth/refresh`, { refresh_token: refreshToken });
          const newToken = data.access_token;
          localStorage.setItem('access_token', newToken);
          if (data.refresh_token) localStorage.setItem('refresh_token', data.refresh_token);
          _processRefreshQueue(null, newToken);
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
          return api(originalRequest);
        } catch (refreshError) {
          _processRefreshQueue(refreshError, null);
          _handleAuthLoss();
          return Promise.reject(refreshError);
        } finally {
          _isRefreshing = false;
        }
      }

      _handleAuthLoss();
      return Promise.reject(error);
    }

    if (error.response?.status === 403) {
      const detail = error.response?.data?.detail;
      const msg = typeof detail === 'string' ? detail : '';
      const isSubscriptionBlock =
        msg.includes('Choose a package') || msg.includes('subscription was cancelled');
      const path = window.location.pathname;
      const onPackagesFlow = path === '/onboarding' || path.startsWith('/checkout');
      if (
        isSubscriptionBlock
        && !isAuthRoute
        && !originalRequest._subscriptionRedirect
        && !onPackagesFlow
      ) {
        originalRequest._subscriptionRedirect = true;
        try {
          const token = localStorage.getItem('access_token');
          if (token) {
            const { data } = await axios.get<User>(`${API_BASE_URL}/auth/me`, {
              headers: { Authorization: `Bearer ${token}` },
            });
            if (data) {
              useAuthStore.getState().updateUser(data);
              clearPlanFeaturesCache();
            }
          }
        } catch {
          /* profile refresh optional */
        }
        window.location.href = '/onboarding';
        return Promise.reject(error);
      }
    }

    if (error.response?.status === 402) {
      if (handleLimitError(error)) {
        markLimitHandled(error);
      } else {
        const detail = error.response?.data?.detail;
        const msg =
          typeof detail === 'object' && detail !== null && 'error' in detail
            ? String((detail as { error?: string }).error)
            : String(detail || 'Plan limit reached');
        toast.error(`${msg} Visit Billing to upgrade.`, { duration: 6000 });
      }
    }

    if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
      toast.error('Request timed out. Please try again.');
    }

    if (error.response?.status === 429) {
      const config = error.config;
      const url = String(config?.url || '');
      // Do not backoff-retry auth endpoints: server sends Retry-After: 60 and three
      // retries would block the UI for minutes; show the error immediately instead.
      const skip429Retry =
        url.includes('/auth/login')
        || url.includes('/auth/register')
        || url.includes('/auth/refresh')
        || url.includes('/auth/send-verification')
        || url.includes('/auth/forgot-password')
        || url.includes('/auth/reset-password')
        || url.includes('/auth/complete-registration')
        || url.includes('/billing/plans');
      const retryCount = config.__retryCount || 0;
      const maxRetries = skip429Retry ? 0 : 3;

      if (retryCount < maxRetries) {
        config.__retryCount = retryCount + 1;
        const headerRa = error.response?.headers['retry-after'];
        const parsed = headerRa ? parseInt(String(headerRa), 10) : NaN;
        const retryAfter = Number.isFinite(parsed) && parsed > 0
          ? Math.min(parsed * 1000, 15_000)
          : Math.min(Math.pow(2, retryCount) * 1000, 15_000);

        await new Promise(resolve => setTimeout(resolve, retryAfter));
        return api(config);
      }

      if (skip429Retry) {
        const d = error.response?.data?.detail;
        toast.error(
          typeof d === 'string' ? d : 'Too many requests. Wait a moment and try again.',
          { duration: 6000 },
        );
      } else {
        console.warn('Rate limit exceeded. Please wait a moment and try again.');
      }
    }

    return Promise.reject(error);
  }
);

// Notifications
export const notificationsApi = {
  list: (limit?: number) => api.get('/notifications', { params: { limit } }),
};

// Auth
export const authApi = {
  register: (data: { email: string; password: string; full_name: string }) =>
    api.post('/auth/register', data),
  sendVerificationCode: (email: string) =>
    api.post('/auth/send-verification-code', { email }),
  forgotPasswordSendCode: (email: string) =>
    api.post('/auth/forgot-password/send-code', { email }),
  verifyCode: (email: string, code: string) =>
    api.post('/auth/verify-code', { email, code }),
  resetPassword: (email: string, newPassword: string) =>
    api.post('/auth/reset-password', { email, new_password: newPassword }),
  completeRegistration: (data: {
    email: string;
    password: string;
    full_name: string;
    company_name: string;
    company_description?: string;
    agent_name?: string;
    subscription_plan: string;
    contact_phone?: string;
    billing_address_line1?: string;
    billing_address_city?: string;
    billing_address_state?: string;
    billing_address_postal_code?: string;
    billing_address_country?: string;
  }) => api.post('/auth/complete-registration', data),
  login: (data: { email: string; password: string }) =>
    api.post('/auth/login', data, { timeout: 30000 }),
  refresh: (refreshToken: string) =>
    api.post('/auth/refresh', { refresh_token: refreshToken }),
  getMe: () => api.get('/auth/me'),
  deleteAccount: () => api.delete('/auth/me'),
};

// Tenants
export const tenantApi = {
  getCurrent: () => api.get('/tenants/current'),
  update: (data: Record<string, unknown>) => api.put('/tenants/current', data),
};

// Agent Voice Presets
export const agentVoicesApi = {
  getPresets: () => api.get<{ presets: import('../types').AgentVoicePreset[] }>('/agent-voices/presets'),
};

// Leads
export const leadApi = {
  list: (params?: { page?: number; page_size?: number; status?: string; industry?: string; search?: string; integration_source?: string }) =>
    api.get('/leads', { params }),
  getIndustries: () => api.get<string[]>('/leads/industries'),
  create: (data: Record<string, unknown>) => api.post('/leads', data),
  bulkImport: (leads: Record<string, unknown>[]) => api.post('/leads/bulk', { leads }),
  uploadFile: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/leads/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  syncFromCRM: (integration: string) => api.post('/leads/sync-from-crm', null, { params: { integration } }),
  get: (id: string) => api.get(`/leads/${id}`),
  update: (id: string, data: Record<string, unknown>) => api.put(`/leads/${id}`, data),
  delete: (id: string) => api.delete(`/leads/${id}`),
  bulkDelete: (leadIds: string[]) => api.post('/leads/bulk-delete', { lead_ids: leadIds }),
  assignCampaign: (leadIds: string[], campaignId: string) =>
    api.post('/leads/assign-campaign', { lead_ids: leadIds, campaign_id: campaignId }),
  getStats: () => api.get('/leads/stats/summary'),
};

// Lists
export const listApi = {
  list: (params?: { page?: number; page_size?: number; search?: string }) =>
    api.get('/lists', { params }),
  get: (id: string) => api.get(`/lists/${id}`),
  create: (data: { name: string; description?: string }) => api.post('/lists', data),
  update: (id: string, data: { name?: string; description?: string }) =>
    api.put(`/lists/${id}`, data),
  delete: (id: string) => api.delete(`/lists/${id}`),
  addLeads: (id: string, leadIds: string[]) =>
    api.post(`/lists/${id}/leads`, { lead_ids: leadIds }),
  removeLeads: (id: string, leadIds: string[]) =>
    api.post(`/lists/${id}/leads/remove`, { lead_ids: leadIds }),
  assignToCampaign: (id: string, campaignId: string) =>
    api.post(`/lists/${id}/assign-to-campaign`, null, { params: { campaign_id: campaignId } }),
};

// Campaigns
export const dashboardApi = {
  getAppointments: (params?: { limit?: number; days?: number }) =>
    api.get<{ appointments: import('../types').DashboardAppointmentItem[]; total: number }>(
      '/dashboard/appointments',
      { params },
    ),
  getChatActivity: (params?: { limit?: number; days?: number }) =>
    api.get<{ items: import('../types').DashboardChatActivityItem[]; total: number }>(
      '/dashboard/chat-activity',
      { params },
    ),
};

export const appointmentApi = {
  list: (params?: {
    source?: 'all' | 'campaign' | 'chat' | 'calling';
    campaign_id?: string;
    channel?: 'embed' | 'whatsapp';
    direction?: 'inbound' | 'outbound';
    search?: string;
  }) =>
    api.get<{
      appointments: import('../types').WorkspaceAppointment[];
      total: number;
      counts: { campaign: number; chat: number; calling: number };
    }>('/appointments', { params }),
};

export const campaignApi = {
  list: (params?: { status?: string }) => api.get('/campaigns', { params }),
  create: (data: Record<string, unknown>) => api.post('/campaigns', data),
  get: (id: string) => api.get(`/campaigns/${id}`),
  getActivity: (id: string) => api.get(`/campaigns/${id}/activity`),
  update: (id: string, data: Record<string, unknown>) => api.put(`/campaigns/${id}`, data),
  start: (id: string) => api.post(`/campaigns/${id}/start`),
  pause: (id: string) => api.post(`/campaigns/${id}/pause`),
  delete: (id: string) => api.delete(`/campaigns/${id}`),
};

// Calls
export const callApi = {
  list: (params?: { page?: number; page_size?: number; status?: string; direction?: string; campaign_id?: string; lead_id?: string }) =>
    api.get('/calls', { params }),
  getActive: () => api.get<{ id: string; status: string; lead_name: string; lead_phone: string; started_at: string | null; created_at: string }[]>('/calls/active'),
  end: (callId: string) => api.post(`/calls/${callId}/end`),
  initiate: (data: { lead_id: string; campaign_id?: string; call_type?: string }) => api.post('/calls/initiate', data),
  get: (id: string) => api.get(`/calls/${id}`),
  getStats: () => api.get('/calls/stats/summary'),
  getAINotes: (params?: { page?: number; page_size?: number; sentiment?: string; search?: string }) =>
    api.get('/calls/ai-notes', { params }),
};

// Documents
export const documentApi = {
  list: (knowledgeBaseType?: 'calling' | 'chat_support' | 'ecommerce', chatProjectId?: string, productProjectId?: string) =>
    api.get('/documents', {
      params: {
        ...(knowledgeBaseType ? { knowledge_base_type: knowledgeBaseType } : {}),
        ...(chatProjectId ? { chat_project_id: chatProjectId } : {}),
        ...(productProjectId ? { product_project_id: productProjectId } : {}),
      },
    }),
  upload: (file: File, knowledgeBaseType: 'calling' | 'chat_support' | 'ecommerce' = 'calling', chatProjectId?: string, productProjectId?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('knowledge_base_type', knowledgeBaseType);
    if (chatProjectId) formData.append('chat_project_id', chatProjectId);
    if (productProjectId) formData.append('product_project_id', productProjectId);
    return api.post('/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    });
  },
  delete: (id: string) => api.delete(`/documents/${id}`),
  query: (query: string, topK?: number, knowledgeBaseType: 'calling' | 'chat_support' | 'ecommerce' = 'calling', chatProjectId?: string, productProjectId?: string) =>
    api.post('/documents/query', {
      query,
      top_k: topK,
      knowledge_base_type: knowledgeBaseType,
      ...(chatProjectId ? { chat_project_id: chatProjectId } : {}),
      ...(productProjectId ? { product_project_id: productProjectId } : {}),
    }),
};

// Product catalog projects
export interface CatalogSyncLogEntry {
  id: string;
  mode: string;
  created_count: number;
  updated_count: number;
  deactivated_count?: number | null;
  failed_count: number;
  active_products: number;
  ok: boolean;
  errors: string[];
  client_ip: string | null;
  target_slot?: string | null;
  duration_ms?: number | null;
  created_at: string | null;
}

export const productProjectApi = {
  list: (params?: { page?: number; page_size?: number; search?: string; status?: string }) =>
    api.get<{ projects: import('../types').ProductProject[]; total: number }>('/product-projects', { params }),
  get: (id: string) => api.get<import('../types').ProductProject>(`/product-projects/${id}`),
  create: (data: { name: string; description?: string; store_domain: string }) =>
    api.post<import('../types').ProductProject>('/product-projects', data),
  update: (id: string, data: Record<string, unknown>) =>
    api.put<import('../types').ProductProject>(`/product-projects/${id}`, data),
  delete: (id: string) => api.delete(`/product-projects/${id}`),
  clone: (id: string, data: { name: string; store_domain: string }) =>
    api.post<import('../types').ProductProject>(`/product-projects/${id}/clone`, data),
  getCatalogSyncKey: (id: string) =>
    api.get<{ catalog_id: string; catalog_sync_api_key: string }>(
      `/product-projects/${id}/catalog-sync-key`,
    ),
  regenerateCatalogSyncKey: (id: string) =>
    api.post<{
      catalog_id: string;
      catalog_sync_api_key: string;
      ping_url: string;
      headers: Record<string, string>;
    }>(`/product-projects/${id}/catalog-sync-key`),
  getCatalogLiveStatus: (id: string) => api.get(`/product-projects/${id}/catalog-live-status`),
  updateCatalogLiveConfig: (id: string, data: Record<string, unknown>) =>
    api.put(`/product-projects/${id}/catalog-live-config`, data),
  getCatalogSyncHistory: (id: string, limit?: number) =>
    api.get<{ catalog_id: string; logs: CatalogSyncLogEntry[] }>(
      `/product-projects/${id}/catalog-sync-history`,
      { params: limit ? { limit } : {} },
    ),
  testCatalogSync: (id: string) => api.post(`/product-projects/${id}/catalog-sync-test`),
  getDictionary: (id: string) =>
    api.get<{
      catalog_id: string;
      configured: boolean;
      dictionary: {
        sell_keywords: string[];
        except_keywords: string[];
      };
    }>(`/product-projects/${id}/dictionary`),
  updateDictionary: (
    id: string,
    data: {
      sell_keywords?: string[];
      except_keywords?: string[];
    },
  ) => api.put(`/product-projects/${id}/dictionary`, data),
  rebuildCache: (id: string) =>
    api.post<{ catalog_id: string; queued: boolean; message: string }>(
      `/product-projects/${id}/rebuild-cache`,
    ),
};

// Chat projects
export const chatProjectApi = {
  list: (params?: { page?: number; page_size?: number; search?: string; status?: string }) =>
    api.get<{ projects: import('../types').ChatProject[]; total: number }>('/chat-projects', { params }),
  get: (id: string) => api.get<import('../types').ChatProject>(`/chat-projects/${id}`),
  create: (data: {
    company_name: string;
    company_description?: string;
    agent_name?: string;
    company_domain: string;
    agent_system_prompt: string;
  }) =>
    api.post<import('../types').ChatProject>('/chat-projects', data),
  update: (id: string, data: Record<string, unknown>) =>
    api.put<import('../types').ChatProject>(`/chat-projects/${id}`, data),
  delete: (id: string) => api.delete(`/chat-projects/${id}`),
  clone: (id: string, data: { company_name: string; company_domain: string; agent_name?: string }) =>
    api.post<import('../types').ChatProject>(`/chat-projects/${id}/clone`, data),
  stats: (id: string) => api.get<import('../types').ChatProjectStats>(`/chat-projects/${id}/stats`),
};

export const chatAppointmentApi = {
  getSettings: (projectId: string) =>
    api.get(`/chat-projects/${projectId}/appointments/settings`),
  updateSettings: (projectId: string, data: Record<string, unknown>) =>
    api.put(`/chat-projects/${projectId}/appointments/settings`, data),
  updateProviderConfig: (projectId: string, provider_config: Record<string, unknown>) =>
    api.put(`/chat-projects/${projectId}/appointments/provider-config`, { provider_config }),
  listBookings: (projectId: string, params?: { page?: number; page_size?: number; status?: string; search?: string; channel?: string }) =>
    api.get<{ appointments: unknown[]; total: number }>(`/chat-projects/${projectId}/appointments/bookings`, {
      params,
    }),
  cancelBooking: (projectId: string, appointmentId: string) =>
    api.post(`/chat-projects/${projectId}/appointments/bookings/${appointmentId}/cancel`),
  createManual: (
    projectId: string,
    data: {
      guest_name: string;
      guest_email: string;
      guest_phone: string;
      guest_company?: string;
      date: string;
      time: string;
      confirm_immediately?: boolean;
      send_confirmation_email?: boolean;
    },
  ) => api.post(`/chat-projects/${projectId}/appointments/bookings/manual`, data),
};

export const chatAnalysisApi = {
  dashboard: (
    projectId: string,
    params?: {
      range?: string;
      from?: string;
      to?: string;
      channel?: string;
      page?: number;
      page_size?: number;
    },
  ) => api.get(`/chat-projects/${projectId}/analysis/dashboard`, { params, timeout: 120000 }),
  mlPanel: (projectId: string) => api.get(`/chat-projects/${projectId}/analysis/ml`),
  trainNow: (projectId: string) => api.post(`/chat-projects/${projectId}/analysis/ml/train`),
  backfill: (projectId: string) => api.post(`/chat-projects/${projectId}/analysis/backfill`),
  updateTrainSchedule: (
    projectId: string,
    data: { schedule?: string; train_time?: string; timezone?: string },
  ) => api.patch(`/chat-projects/${projectId}/analysis/ml/schedule`, data),
  secondaryContext: (projectId: string, params: { phone?: string; session_id?: string }) =>
    api.get(`/chat-projects/${projectId}/analysis/context`, { params }),
  overview: (
    projectId: string,
    params?: { range?: string; from?: string; to?: string; channel?: string },
  ) => api.get(`/chat-projects/${projectId}/analysis/overview`, { params }),
  keywords: (
    projectId: string,
    params?: {
      range?: string;
      from?: string;
      to?: string;
      channel?: string;
      search?: string;
      page?: number;
      page_size?: number;
    },
  ) => api.get(`/chat-projects/${projectId}/analysis/keywords`, { params }),
  conversationTypes: (projectId: string, params?: { range?: string; from?: string; to?: string; channel?: string }) =>
    api.get(`/chat-projects/${projectId}/analysis/conversation-types`, { params }),
  map: (projectId: string, params?: { keyword?: string; layer?: string }) =>
    api.get(`/chat-projects/${projectId}/analysis/map`, { params }),
  zeroResult: (projectId: string) =>
    api.get(`/chat-projects/${projectId}/analysis/keywords/zero-result`),
  termProducts: (projectId: string, term: string) =>
    api.get(`/chat-projects/${projectId}/analysis/keywords/${encodeURIComponent(term)}/products`),
  keywordSearchers: (
    projectId: string,
    term: string,
    params?: { range?: string; from?: string; to?: string; channel?: string },
  ) => api.get(`/chat-projects/${projectId}/analysis/keywords/${encodeURIComponent(term)}/searchers`, { params }),
  recommendedActions: (projectId: string) =>
    api.get(`/chat-projects/${projectId}/analysis/recommended-actions`),
  predictions: (projectId: string) =>
    api.get(`/chat-projects/${projectId}/analysis/predictions`),
  settings: (projectId: string) =>
    api.get(`/chat-projects/${projectId}/analysis/settings`),
  updateSettings: (projectId: string, data: Record<string, unknown>) =>
    api.patch(`/chat-projects/${projectId}/analysis/settings`, data),
  exportCsv: (projectId: string, exportType: 'keywords' = 'keywords') =>
    api.get(`/chat-projects/${projectId}/analysis/export`, {
      params: { export_type: exportType },
      responseType: 'blob',
    }),
  clusters: (projectId: string) => api.get(`/chat-projects/${projectId}/analysis/clusters`),
  anomalies: (projectId: string) => api.get(`/chat-projects/${projectId}/analysis/anomalies`),
  zeroResultAudit: (
    projectId: string,
    params?: { range?: string; from?: string; to?: string; channel?: string; limit?: number; page?: number; page_size?: number },
  ) =>
    api.get(`/chat-projects/${projectId}/analysis/zero-result-audit`, { params, timeout: 120000 }),
  relevance: (
    projectId: string,
    params?: { range?: string; from?: string; to?: string; channel?: string },
  ) => api.get(`/chat-projects/${projectId}/analysis/relevance`, { params, timeout: 120000 }),
  relevanceBackfill: (
    projectId: string,
    params?: { range?: string; from?: string; to?: string; channel?: string; limit?: number },
  ) =>
    api.post(`/chat-projects/${projectId}/analysis/relevance/backfill`, null, {
      params,
      timeout: 120000,
    }),
};

export const chatTokenApi = {
  summary: () => api.get<import('../types').ChatTokenSummary>('/chat-tokens/summary'),
  allocate: (projectId: string, amount: number) =>
    api.post<import('../types').ChatTokenSummary>('/chat-tokens/allocate', {
      project_id: projectId,
      amount,
    }),
  deallocate: (projectId: string, amount: number) =>
    api.post<import('../types').ChatTokenSummary>('/chat-tokens/deallocate', {
      project_id: projectId,
      amount,
    }),
  reallocate: (fromProjectId: string, toProjectId: string, amount: number) =>
    api.post<import('../types').ChatTokenSummary>('/chat-tokens/reallocate', {
      from_project_id: fromProjectId,
      to_project_id: toProjectId,
      amount,
    }),
  usage: (params?: { project_id?: string; days?: number }) =>
    api.get<import('../types').ChatTokenUsageReport>('/chat-tokens/usage', { params }),
  reallocations: (limit?: number, projectId?: string) =>
    api.get<{ reallocations: import('../types').ChatTokenReallocation[] }>('/chat-tokens/reallocations', {
      params: { limit, project_id: projectId },
    }),
  projectLedger: (projectId: string, days?: number) =>
    api.get<import('../types').ChatProjectTokenLedger>(`/chat-tokens/projects/${projectId}/ledger`, {
      params: { days },
    }),
};

export const chatConversationApi = {
  list: (
    projectId: string,
    params?: {
      handoff_only?: boolean;
      status?: string;
      from?: string;
      to?: string;
      customer_phone?: string;
      phone_search?: string;
      session_id?: string;
      conversation_id?: string;
      limit?: number;
      offset?: number;
    },
  ) =>
    api.get<{
      conversations: import('../types').ChatConversation[];
      total: number;
      whatsapp_numbers_total: number;
      website_visitors_total: number;
    }>(
      `/chat-projects/${projectId}/conversations`,
      { params },
    ),
  listContacts: (
    projectId: string,
    params?: { from?: string; to?: string; limit?: number; offset?: number },
  ) =>
    api.get<{ contacts: import('../types').ChatProjectContact[]; total: number }>(
      `/chat-projects/${projectId}/contacts`,
      { params },
    ),
  listWebsiteVisitors: (
    projectId: string,
    params?: { from?: string; to?: string; limit?: number; offset?: number },
  ) =>
    api.get<{ visitors: import('../types').ChatWebsiteVisitor[]; total: number }>(
      `/chat-projects/${projectId}/website-visitors`,
      { params },
    ),
  get: (projectId: string, conversationId: string) =>
    api.get<import('../types').ChatConversationDetail>(
      `/chat-projects/${projectId}/conversations/${conversationId}`,
    ),
  sendMessage: (projectId: string, conversationId: string, body: string) =>
    api.post(`/chat-projects/${projectId}/conversations/${conversationId}/messages`, { body }),
  resolveHandoff: (projectId: string, conversationId: string) =>
    api.post(`/chat-projects/${projectId}/conversations/${conversationId}/resolve-handoff`),
  blockCustomer: (projectId: string, conversationId: string) =>
    api.post(`/chat-projects/${projectId}/conversations/${conversationId}/block`),
  unblockCustomer: (projectId: string, conversationId: string) =>
    api.post(`/chat-projects/${projectId}/conversations/${conversationId}/unblock`),
  markAllRead: (projectId: string) =>
    api.post<{ ok: boolean; marked_read: number }>(
      `/chat-projects/${projectId}/conversations/mark-all-read`,
    ),
  exportWhatsappCsv: (
    projectId: string,
    params?: { handoff_only?: boolean; from?: string; to?: string },
  ) =>
    api.get(`/chat-projects/${projectId}/conversations/export/whatsapp`, {
      params,
      responseType: 'blob',
    }),
  listBlockedNumbers: (projectId: string) =>
    api.get<Array<{ id: string; phone_e164: string; reason: string | null; created_at: string }>>(
      `/chat-projects/${projectId}/whatsapp/blocked-numbers`,
    ),
};

// Integrations - Google
export const integrationApi = {
  getGoogleAuthUrl: () => api.get('/integrations/google/auth-url'),
  getGoogleStatus: () => api.get('/integrations/google/status'),
  disconnectGoogle: () => api.post('/integrations/google/disconnect'),
  syncGoogleSheet: () => api.post('/integrations/google/sync-sheet'),
};

// CRM Integrations
export const crmApi = {
  // Unified status
  getAllStatus: () => api.get('/integrations/crm/status'),

  // Zoho
  zohoAuthUrl: () => api.get('/integrations/crm/zoho/auth-url'),
  zohoStatus: () => api.get('/integrations/crm/zoho/status'),
  zohoDisconnect: () => api.post('/integrations/crm/zoho/disconnect'),
  zohoGetLeads: (page?: number) => api.get('/integrations/crm/zoho/leads', { params: { page } }),
  zohoPushLead: (data: Record<string, string>) => api.post('/integrations/crm/zoho/push-lead', data),

  // Salesforce
  salesforceAuthUrl: () => api.get('/integrations/crm/salesforce/auth-url'),
  salesforceStatus: () => api.get('/integrations/crm/salesforce/status'),
  salesforceDisconnect: () => api.post('/integrations/crm/salesforce/disconnect'),
  salesforceGetLeads: (limit?: number, offset?: number) =>
    api.get('/integrations/crm/salesforce/leads', { params: { limit, offset } }),
  salesforcePushLead: (data: Record<string, string>) =>
    api.post('/integrations/crm/salesforce/push-lead', data),

  // HubSpot
  hubspotAuthUrl: () => api.get('/integrations/crm/hubspot/auth-url'),
  hubspotStatus: () => api.get('/integrations/crm/hubspot/status'),
  hubspotDisconnect: () => api.post('/integrations/crm/hubspot/disconnect'),
  hubspotGetContacts: (limit?: number, after?: string) =>
    api.get('/integrations/crm/hubspot/contacts', { params: { limit, after } }),
  hubspotPushContact: (data: Record<string, string>) =>
    api.post('/integrations/crm/hubspot/push-contact', data),

  // Brevo
  brevoConnect: (apiKey: string) => api.post('/integrations/crm/brevo/connect', { api_key: apiKey }),
  brevoStatus: () => api.get('/integrations/crm/brevo/status'),
  brevoDisconnect: () => api.post('/integrations/crm/brevo/disconnect'),
  brevoTest: () => api.post('/integrations/crm/brevo/test'),
  brevoGetContacts: (limit?: number, offset?: number) =>
    api.get('/integrations/crm/brevo/contacts', { params: { limit, offset } }),
  brevoPushContact: (data: Record<string, string>) =>
    api.post('/integrations/crm/brevo/push-contact', data),

  // Apollo.io
  apolloConnect: (apiKey: string) => api.post('/integrations/crm/apollo/connect', { api_key: apiKey }),
  apolloStatus: () => api.get('/integrations/crm/apollo/status'),
  apolloDisconnect: () => api.post('/integrations/crm/apollo/disconnect'),
  apolloTest: () => api.post('/integrations/crm/apollo/test'),
  apolloGetContacts: (page?: number, perPage?: number) =>
    api.get('/integrations/crm/apollo/contacts', { params: { page, per_page: perPage } }),
  apolloPushContact: (data: Record<string, string>) =>
    api.post('/integrations/crm/apollo/push-contact', data),
  apolloEnrich: (email: string) =>
    api.post('/integrations/crm/apollo/enrich', null, { params: { email } }),

  // Analytics
  analyticsSummary: (days?: number) =>
    api.get('/integrations/crm/analytics/summary', { params: { days } }),
  analyticsDaily: (days?: number) =>
    api.get('/integrations/crm/analytics/daily', { params: { days } }),
  analyticsByAction: (days?: number) =>
    api.get('/integrations/crm/analytics/by-action', { params: { days } }),
};

// Emails
export const emailApi = {
  send: (data: { lead_ids: string[]; subject: string; body: string }) =>
    api.post('/emails/send', data),
  bulkSend: (data: {
    list_ids?: string[];
    lead_ids?: string[];
    industry_filter?: string;
    subject: string;
    body: string;
    use_ai_personalization?: boolean;
  }) => api.post('/emails/bulk-send', data),
  getEmailLists: (params?: { industry?: string }) =>
    api.get('/emails/email-lists', { params }),
  generate: (data: { lead_ids: string[]; purpose?: string; tone?: string; context?: string }) =>
    api.post('/emails/generate', data),
  getFollowupLeads: (params?: { page?: number; page_size?: number; status_filter?: string; search?: string }) =>
    api.get('/emails/followup-leads', { params }),
  testSettings: (data?: { to_email?: string }) => api.post('/emails/test-settings', data ?? {}),
};

// Phone Numbers (Twilio direct + auto-provisioned)
export const phoneNumberApi = {
  getCurrent: () => api.get('/phone-numbers/current'),
  search: (areaCode: string, country: string = 'US') =>
    api.post('/phone-numbers/search', { area_code: areaCode, country }),
  buy: (phoneNumber: string) => api.post('/phone-numbers/buy', { phone_number: phoneNumber }),
  listOwned: () => api.get('/phone-numbers/owned'),
  set: (phoneNumberSid: string) => api.post('/phone-numbers/set', { phone_number_sid: phoneNumberSid }),
  change: (region: string = 'US', areaCode?: string) =>
    api.post('/phone-numbers/change', { region, area_code: areaCode }),
  detach: () => api.post<{ message: string; phone_number?: string; mode?: string }>('/phone-numbers/detach'),
  claim: (phoneNumber: string, phoneNumberSid?: string) =>
    api.post<{ message: string; phone_number: string; sid: string }>('/phone-numbers/claim', {
      phone_number: phoneNumber,
      ...(phoneNumberSid ? { phone_number_sid: phoneNumberSid } : {}),
    }),
};

// Billing
export const billingApi = {
  getPlans: () => api.get('/billing/plans'),
  getAddons: () => api.get('/billing/addons'),
  getUsage: () => api.get('/billing/usage'),
  getCurrentUsage: () => api.get('/billing/current-usage'),
  getOrders: () => api.get<{ rows: TenantBillingOrderRow[]; total: number }>('/billing/orders'),
  getOrderDetail: (orderId: string) => api.get<TenantOrderDetailResponse>(`/billing/orders/${orderId}`),
  getSummary: () => api.get('/billing/summary'),
  setAutoRenewal: (enabled: boolean) => api.post('/billing/auto-renewal', null, { params: { enabled } }),
  createCheckout: (
    plan: string,
    billingPeriodMonths?: number,
    promoCode?: string,
    packagePromotionId?: string,
  ) =>
    api.post<{
      checkout_url: string;
      stripe_session_id?: string;
      stripe_customer_id?: string;
    }>('/billing/create-checkout', null, {
      params: {
        plan,
        ...(billingPeriodMonths != null ? { billing_period_months: billingPeriodMonths } : {}),
        ...(promoCode?.trim() ? { promo_code: promoCode.trim() } : {}),
        ...(packagePromotionId?.trim() ? { package_promotion_id: packagePromotionId.trim() } : {}),
      },
    }),
  createAddonCheckout: (addonSlug: string, qty?: number) =>
    api.post('/billing/create-addon-checkout', null, { params: { addon_slug: addonSlug, qty } }),
  verifyAddonCheckout: (sessionId: string) =>
    api.post('/billing/verify-addon-checkout', null, { params: { session_id: sessionId } }),
  createPortal: () => api.post('/billing/portal'),
  getCancelAppeal: () => api.get<{ appeal: Record<string, unknown> | null }>('/billing/cancel-appeal'),
  submitCancelAppeal: (reason: string) => api.post('/billing/cancel-appeal', { reason }),
  getCancelAppealMessages: (appealId: string) => api.get(`/billing/cancel-appeal/${appealId}/messages`),
  postCancelAppealMessage: (appealId: string, body: string) =>
    api.post(`/billing/cancel-appeal/${appealId}/messages`, { body }),
  getStripeKey: () =>
    api.get('/billing/stripe-key', { params: { _t: Date.now() } }),
  getCheckoutBypassEligible: () => api.get<{ eligible: boolean }>('/billing/checkout-bypass-eligible'),
  subscribe: (data: {
    plan: string;
    billing_period_months: number;
    promo_code?: string;
    package_promotion_id?: string;
  }) => api.post('/billing/subscribe', data),
  validatePromo: (plan: string, promoCode: string, billingPeriodMonths?: number) => {
    const bpm = billingPeriodMonths ?? 1;
    return api.post('/billing/validate-promo', {
      plan,
      promo_code: promoCode,
      billing_period: bpm,
      billing_period_months: bpm,
    });
  },
  /** Plain-language checkout funnel steps for admin order Log/history (authenticated). */
  checkoutJourney: (data: Record<string, unknown>) => api.post('/billing/checkout-journey', data),
  /**
   * Authoritative success-page check. The frontend MUST call this on /checkout/success
   * with the Stripe ``session_id`` from the URL — never trust ``?plan=`` for upgrading
   * the user. The backend confirms with Stripe that the session is paid and belongs to
   * this tenant before letting them in.
   */
  verifyCheckoutSession: (sessionId: string) =>
    api.post<{
      ok: boolean;
      plan: string;
      billing_period_months: number | null;
      subscription_id: string | null;
      already_applied: boolean;
    }>('/billing/verify-checkout-session', null, { params: { session_id: sessionId } }),
};

// Admin API - uses admin_token, separate from tenant user auth
const adminApiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});
adminApiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('admin_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
adminApiClient.interceptors.response.use(
  (r) => r,
  (err) => {
    const isAdminLogin = err.config?.url?.includes('/admin/auth/login');
    if (err.response?.status === 401 && !isAdminLogin) {
      localStorage.removeItem('admin_token');
      localStorage.removeItem('admin');
      localStorage.removeItem('admin-storage');
      window.location.href = '/admin';
      return new Promise(() => {});
    }
    return Promise.reject(err);
  }
);

export const adminApi = {
  // Auth
  login: (data: { email: string; password: string }) =>
    adminApiClient.post('/admin/auth/login', data),
  getMe: () => adminApiClient.get('/admin/auth/me'),

  // Dashboard
  getDashboardStats: () => adminApiClient.get('/admin/dashboard/stats'),
  getCallsOverTime: () => adminApiClient.get('/admin/dashboard/calls-over-time'),
  getRevenueOverTime: () => adminApiClient.get('/admin/dashboard/revenue-over-time'),
  getIntegrationActivity: () => adminApiClient.get('/admin/dashboard/integration-activity'),
  getFailureAlerts: () => adminApiClient.get('/admin/dashboard/failure-alerts'),

  // Tenants
  listTenants: (params?: {
    q?: string;
    plan?: string;
    is_active?: boolean;
    page?: number;
    page_size?: number;
    sort_by?: 'first_name' | 'last_name' | 'plan_name' | 'created_at';
    sort_dir?: 'asc' | 'desc';
  }) => adminApiClient.get('/admin/tenants', { params }),
  getTenantDetail: (id: string) => adminApiClient.get(`/admin/tenants/${id}`),
  getTenantChatTokens: (id: string) => adminApiClient.get(`/admin/tenants/${id}/chat-tokens`),
  creditTenantChatAddon: (id: string, amount: number) =>
    adminApiClient.post(`/admin/tenants/${id}/chat-tokens/credit-addon`, null, { params: { amount } }),
  getChatPanelOverview: (from?: string, to?: string) =>
    adminApiClient.get('/admin/panel/chat/overview', { params: { from, to } }),
  getChatPanelClients: (from?: string, to?: string) =>
    adminApiClient.get('/admin/panel/chat/clients', { params: { from, to } }),
  getChatPanelClientDetail: (tenantId: string, from?: string, to?: string) =>
    adminApiClient.get(`/admin/panel/chat/clients/${tenantId}`, { params: { from, to } }),
  getChatPanelProjectDetail: (tenantId: string, projectId: string, from?: string, to?: string) =>
    adminApiClient.get(`/admin/panel/chat/clients/${tenantId}/projects/${projectId}`, { params: { from, to } }),
  getChatPanelProjectStats: (tenantId: string, projectId: string) =>
    adminApiClient.get(`/admin/panel/chat/clients/${tenantId}/projects/${projectId}/stats`),
  listChatPanelConversations: (
    tenantId: string,
    projectId: string,
    params?: {
      handoff_only?: boolean;
      from?: string;
      to?: string;
      customer_phone?: string;
      session_id?: string;
      conversation_id?: string;
      limit?: number;
      offset?: number;
    },
  ) =>
    adminApiClient.get<{
      conversations: import('../types').ChatConversation[];
      total: number;
      whatsapp_numbers_total: number;
      website_visitors_total: number;
    }>(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/conversations`,
      { params },
    ),
  listChatPanelContacts: (
    tenantId: string,
    projectId: string,
    params?: { from?: string; to?: string; limit?: number; offset?: number },
  ) =>
    adminApiClient.get<{ contacts: import('../types').ChatProjectContact[]; total: number }>(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/contacts`,
      { params },
    ),
  listChatPanelWebsiteVisitors: (
    tenantId: string,
    projectId: string,
    params?: { from?: string; to?: string; limit?: number; offset?: number },
  ) =>
    adminApiClient.get<{ visitors: import('../types').ChatWebsiteVisitor[]; total: number }>(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/website-visitors`,
      { params },
    ),
  getChatPanelConversation: (tenantId: string, projectId: string, conversationId: string) =>
    adminApiClient.get<import('../types').ChatConversationDetail>(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/conversations/${conversationId}`,
    ),
  blockChatPanelConversation: (tenantId: string, projectId: string, conversationId: string) =>
    adminApiClient.post(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/conversations/${conversationId}/block`,
    ),
  unblockChatPanelConversation: (tenantId: string, projectId: string, conversationId: string) =>
    adminApiClient.post(
      `/admin/panel/chat/clients/${tenantId}/projects/${projectId}/conversations/${conversationId}/unblock`,
    ),
  updateChatPanelProject: (
    tenantId: string,
    projectId: string,
    data: { status?: string; embed_enabled?: boolean },
  ) => adminApiClient.patch(`/admin/panel/chat/clients/${tenantId}/projects/${projectId}`, data),

  updateTenant: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/tenants/${id}`, data),
  deactivateTenant: (id: string) => adminApiClient.delete(`/admin/tenants/${id}`),

  // Users
  listUsers: (params?: { q?: string; tenant_id?: string; role?: string; is_active?: boolean; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/users', { params }),
  lookupUser: (q: string) => adminApiClient.get('/admin/users/lookup', { params: { q } }),
  toggleUserActive: (id: string) => adminApiClient.put(`/admin/users/${id}/disable`),
  resetUserPassword: (id: string) => adminApiClient.post(`/admin/users/${id}/reset-password`),
  getChatbots: () => adminApiClient.get('/admin/users/chatbots'),

  // Billing
  getBillingSubscriptions: () => adminApiClient.get('/admin/billing/subscriptions'),
  listUsageLog: (params?: { q?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/billing/usage-log', { params }),
  getUsageLogDetail: (tenantId: string) => adminApiClient.get(`/admin/billing/usage-log/${tenantId}`),
  getUsageLogOrderDetail: (orderId: string) => adminApiClient.get(`/admin/billing/usage-log/order/${orderId}`),
  /** One row per paid Stripe invoice (repeat purchases / renewals); falls back like subscriptions without Stripe. */
  getBillingOrders: () => adminApiClient.get('/admin/billing/orders', { timeout: 120000 }),
  getAddonOrderDetail: (orderId: string) => adminApiClient.get(`/admin/billing/addon-orders/${orderId}`),
  getBillingRevenue: () => adminApiClient.get('/admin/billing/revenue'),
  getBillingRevenuePackageTenants: (planSlug: string) =>
    adminApiClient.get(`/admin/billing/revenue/packages/${encodeURIComponent(planSlug)}/tenants`),
  getBillingRevenueCustomers: (params?: { limit?: number }) =>
    adminApiClient.get('/admin/billing/revenue/customers', { params }),
  getBillingRevenueCustomerDetail: (tenantId: string) =>
    adminApiClient.get(`/admin/billing/revenue/customers/${tenantId}`),
  getSubscriptionDetail: (
    tenantId: string,
    opts?: { orderId?: string; stripeInvoiceId?: string },
  ) =>
    adminApiClient.get(`/admin/billing/subscriptions/${tenantId}`, {
      timeout: 120000,
      params: {
        ...(opts?.orderId ? { order_id: opts.orderId } : {}),
        ...(opts?.stripeInvoiceId ? { invoice: opts.stripeInvoiceId } : {}),
      },
    }),
  addSubscriptionOrderStatusHistory: (tenantId: string, data: { payment_status: string; comment?: string }) =>
    adminApiClient.post(`/admin/billing/subscriptions/${tenantId}/order-status-history`, data),
  forcePlanChange: (data: { tenant_id: string; new_plan: string }) =>
    adminApiClient.post('/admin/billing/force-plan-change', data),
  listCancellationAppeals: (status?: string) =>
    adminApiClient.get('/admin/billing/cancellation-appeals', { params: status ? { status } : {} }),
  getCancellationAppealDetail: (id: string) => adminApiClient.get(`/admin/billing/cancellation-appeals/${id}`),
  postCancellationAppealMessage: (id: string, body: string) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/messages`, { body }),
  rejectCancellationAppeal: (id: string, admin_note?: string) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/reject`, { admin_note }),
  /** Start settlement: pending → settlement (no refund, no access change). */
  acceptCancellationAppealContinue: (id: string) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/accept-continue`, {}),
  getCancellationAppealSettlement: (id: string) =>
    adminApiClient.get(`/admin/billing/cancellation-appeals/${id}/settlement`),
  releaseCancellationAppealFunds: (id: string, refund_amount_cents?: number) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/release-funds`, {
      refund_amount_cents,
    }),
  completeCancellationAppealFundsNoRefund: (id: string) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/complete-funds-no-refund`, {}),
  revokeCancellationAppealAccess: (id: string) =>
    adminApiClient.post(`/admin/billing/cancellation-appeals/${id}/revoke-access`, { confirm: true }),

  // Plans
  getPlans: () => adminApiClient.get('/admin/plans'),
  getFeatureModuleProperties: (params?: { category?: string }) =>
    adminApiClient.get('/admin/feature-modules/properties', { params }),
  getBillingPeriods: () => adminApiClient.get('/admin/billing-periods'),
  createBillingPeriod: (data: { months: number; label?: string | null; sort_order?: number }) =>
    adminApiClient.post('/admin/billing-periods', data),
  deleteBillingPeriod: (id: string) => adminApiClient.delete(`/admin/billing-periods/${id}`),
  seedFeatureModules: () => adminApiClient.post('/admin/feature-modules/seed'),
  /** Adds new catalog modules (e.g. AI Agents) and refreshes labels on existing rows. */
  seedMissingFeatureModules: () => adminApiClient.post('/admin/feature-modules/seed-missing'),
  updateFeatureModuleProperty: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/feature-modules/properties/${id}`, data),
  getServiceProviders: () => adminApiClient.get('/admin/service-providers'),
  seedServiceProviders: () => adminApiClient.post('/admin/service-providers/seed-defaults'),
  /** Adds Zoho, Salesforce, HubSpot, etc. if missing (does not remove or overwrite existing rows). */
  seedMissingServiceProviders: () => adminApiClient.post('/admin/service-providers/seed-missing'),
  createServiceProvider: (data: Record<string, unknown>) =>
    adminApiClient.post('/admin/service-providers', data),
  updateServiceProvider: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/service-providers/${id}`, data),
  deleteServiceProvider: (id: string) => adminApiClient.delete(`/admin/service-providers/${id}`),
  createPlan: (data: Record<string, unknown>) =>
    adminApiClient.post('/admin/plans', data),
  updatePlan: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/plans/${id}`, data),
  deletePlan: (id: string) => adminApiClient.delete(`/admin/plans/${id}`),

  // Add-ons
  getAddons: () => adminApiClient.get('/admin/addons'),
  createAddon: (data: Record<string, unknown>) => adminApiClient.post('/admin/addons', data),
  updateAddon: (id: string, data: Record<string, unknown>) => adminApiClient.put(`/admin/addons/${id}`, data),
  deleteAddon: (id: string) => adminApiClient.delete(`/admin/addons/${id}`),

  // Coupon codes (checkout; Admin → Promotions → Coupon codes)
  getPromos: () => adminApiClient.get('/admin/promos'),
  createPromo: (data: {
    name?: string;
    code: string;
    discount_type: string;
    discount_value: number;
    usage_limit?: number;
    valid_from?: string;
    valid_until?: string;
    apply_all_packages?: boolean;
    plan_id?: string | null;
    apply_all_billing_periods?: boolean;
    allowed_billing_period_months?: number[] | null;
  }) => adminApiClient.post('/admin/promos', data),
  updatePromo: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/promos/${id}`, data),
  deletePromo: (id: string) => adminApiClient.delete(`/admin/promos/${id}`),

  // Package promotions (marketing windows per plan)
  getPackagePromotions: () => adminApiClient.get('/admin/package-promotions'),
  createPackagePromotion: (data: {
    name: string;
    description?: string;
    plan_id: string;
    starts_at: string;
    ends_at: string;
    is_active?: boolean;
    discount_mode?: 'percent' | 'amount' | string | null;
    discount_percent_monthly?: number | null;
    discount_percent_annually?: number | null;
    discount_amount_monthly?: number | null;
    discount_amount_annually?: number | null;
    max_redemptions?: number | null;
    promo_price_monthly?: number | null;
    promo_price_annually?: number | null;
    period_discounts?: Record<string, { mode: string; value: number }> | null;
  }) => adminApiClient.post('/admin/package-promotions', data),
  updatePackagePromotion: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/package-promotions/${id}`, data),
  deletePackagePromotion: (id: string) => adminApiClient.delete(`/admin/package-promotions/${id}`),

  // Calls Monitoring
  getCallsByTenant: () => adminApiClient.get('/admin/calls/by-tenant'),
  listCalls: (params?: { q?: string; tenant_id?: string; status?: string; direction?: string; campaign_id?: string; date_from?: string; date_to?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/calls', { params }),
  getCallDetail: (id: string) => adminApiClient.get(`/admin/calls/${id}`),

  // Campaigns Monitoring
  getCampaignsByTenant: () => adminApiClient.get('/admin/campaigns/by-tenant'),
  listCampaigns: (params?: { q?: string; tenant_id?: string; status?: string; campaign_type?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/campaigns', { params }),
  getCampaignDetail: (id: string) => adminApiClient.get(`/admin/campaigns/${id}`),

  // Integrations
  getIntegrationSummary: (days?: number) =>
    adminApiClient.get('/admin/integrations/analytics/summary', { params: { days } }),
  getIntegrationDaily: (days?: number) =>
    adminApiClient.get('/admin/integrations/analytics/daily', { params: { days } }),
  getIntegrationFailures: (params?: { days?: number; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/integrations/analytics/failures', { params }),
  getIntegrationStatus: () => adminApiClient.get('/admin/integrations/status'),
  getIntegrationHealth: () => adminApiClient.get('/admin/integrations/health'),
  getTenantIntegrations: (tenantId: string, days?: number) =>
    adminApiClient.get(`/admin/integrations/tenant/${tenantId}`, { params: { days } }),

  // Knowledge Base
  getKBByTenant: () => adminApiClient.get('/admin/knowledge-base/by-tenant'),
  getKBDocumentDetail: (docId: string) => adminApiClient.get(`/admin/knowledge-base/document/${docId}`),
  listKBDocuments: (params?: { q?: string; tenant_id?: string; status?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/knowledge-base/documents', { params }),
  getKBStats: () => adminApiClient.get('/admin/knowledge-base/stats'),

  // API Costs
  getAPICostSummary: (period?: string) => adminApiClient.get('/admin/api-costs/summary', { params: { period } }),
  getAPICostByTenant: (period?: string) => adminApiClient.get('/admin/api-costs/by-tenant', { params: { period } }),
  getAPICostDaily: (days?: number) => adminApiClient.get('/admin/api-costs/daily', { params: { days } }),

  // Website contact inbox
  listWebsiteContactSubmissions: (params?: {
    status?: string;
    topic?: string;
    q?: string;
    page?: number;
    page_size?: number;
  }) => adminApiClient.get('/admin/website/contact', { params }),
  getWebsiteContactSubmission: (id: string) => adminApiClient.get(`/admin/website/contact/${id}`),
  updateWebsiteContactSubmission: (id: string, status: string) =>
    adminApiClient.patch(`/admin/website/contact/${id}`, { status }),

  // Errors
  getErrors: (params?: { days?: number; category?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/logs/errors', { params }),

  // AI Control
  getAIUsage: () => adminApiClient.get('/admin/ai/usage'),
  getAIPrompts: () => adminApiClient.get('/admin/ai/prompts'),
  updateAIPrompt: (tenantId: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/ai/prompts/${tenantId}`, data),
  getAICallSummaries: () => adminApiClient.get('/admin/ai/call-summaries'),

  // System
  getSystemConfig: () => adminApiClient.get('/admin/system/config'),
  getProviderPricing: () => adminApiClient.get('/admin/system/provider-pricing'),
  getElevenLabsStatus: () => adminApiClient.get('/admin/system/elevenlabs/status'),
  testElevenLabsTts: (data: { text?: string; voice_id?: string; model_id?: string }) =>
    adminApiClient.post('/admin/system/elevenlabs/test', data),
  listElevenLabsVoices: () => adminApiClient.get('/admin/system/elevenlabs/voices'),
  updateSystemConfig: (key: string, data: { value: any }) =>
    adminApiClient.put(`/admin/system/config/${key}`, data),
  toggleKillSwitch: () => adminApiClient.post('/admin/system/kill-switch'),

  // Admin Management
  getAdmins: () => adminApiClient.get('/admin/admins'),
  createAdmin: (data: { email: string; password: string; full_name: string; role?: string; permissions?: string[] }) =>
    adminApiClient.post('/admin/admins', data),
  updateAdmin: (id: string, data: Record<string, unknown>) =>
    adminApiClient.put(`/admin/admins/${id}`, data),
  deleteAdmin: (id: string) => adminApiClient.delete(`/admin/admins/${id}`),

  // Logs
  getAuditLogs: (params?: { admin_id?: string; action?: string; target_type?: string; date_from?: string; date_to?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/logs/audit', { params }),
  getErrorSummary: (days?: number) =>
    adminApiClient.get('/admin/logs/errors', { params: { days } }),
  getPlatformActivity: (params?: { days?: number; page?: number; page_size?: number; kind?: string }) =>
    adminApiClient.get('/admin/logs/platform-activity', { params }),

  // Email Monitor
  getEmailStats: () => adminApiClient.get('/admin/email/stats'),

  // Payments — Sales → Payments → Payment logs (Payment + Refund tabs)
  listPayments: (params?: { status?: string; search?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/payments/payments', { params, timeout: 120000 }),
  listRefunds: (params?: { status?: string; refund_type?: string; search?: string; page?: number; page_size?: number }) =>
    adminApiClient.get('/admin/payments/refunds', { params, timeout: 120000 }),
};

// Products API (tenant-authenticated)
export const productsApi = {
  list: (
    productProjectId?: string,
    params?: { page?: number; page_size?: number; search?: string },
  ) =>
    api.get<{
      products: Record<string, unknown>[];
      total: number;
      page: number;
      page_size: number;
      total_pages: number;
    }>('/products', {
      params: {
        ...(productProjectId ? { product_project_id: productProjectId } : {}),
        ...params,
      },
    }),
  create: (data: { name: string; brand?: string | null; description?: string; image_url?: string; price?: number; currency?: string; category?: string; is_active?: boolean; sort_order?: number; product_project_id?: string; store_product_id?: string }) =>
    api.post('/products', data),
  update: (id: string, data: Record<string, unknown>) => api.put(`/products/${id}`, data),
  delete: (id: string) => api.delete(`/products/${id}`),
  bulkDelete: (productIds: string[]) => api.post('/products/bulk-delete', { product_ids: productIds }),
  deleteAll: (productProjectId: string) =>
    api.post('/products/delete-all', null, { params: { product_project_id: productProjectId } }),
  previewUpload: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/products/upload/preview', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    });
  },
  uploadFile: (file: File, columnMapping?: Record<string, string>, productProjectId?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    if (columnMapping && Object.keys(columnMapping).length > 0) {
      formData.append('column_mapping', JSON.stringify(columnMapping));
    }
    if (productProjectId) {
      formData.append('product_project_id', productProjectId);
    }
    return api.post('/products/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    });
  },
};

// WhatsApp API (tenant-authenticated)
export const whatsappApi = {
  getStatus: (chatProjectId?: string) =>
    api.get('/whatsapp/status', { params: chatProjectId ? { chat_project_id: chatProjectId } : {} }),
  updateConfig: (data: {
    whatsapp_phone_number_id?: string;
    whatsapp_access_token?: string;
    whatsapp_business_account_id?: string;
    whatsapp_enabled?: boolean;
    whatsapp_welcome_template_name?: string;
    whatsapp_welcome_template_language?: string;
    chat_project_id?: string;
  }) => api.put('/whatsapp/config', data),
  sendMessage: (data: { to: string; message: string; chat_project_id?: string }) => api.post('/whatsapp/send', data),
  testConnection: (chatProjectId?: string) =>
    api.post('/whatsapp/test', null, { params: chatProjectId ? { chat_project_id: chatProjectId } : {} }),
};

// Inbound Calling API (tenant-authenticated)
export const inboundApi = {
  getConfig: () => api.get('/inbound/config'),
  updateConfig: (data: {
    inbound_enabled?: boolean;
    inbound_mode?: string;
    inbound_greeting?: string;
    inbound_prompt?: string;
    inbound_ivr_options?: { digit: string; label: string; prompt_type: string; action?: string }[];
    inbound_after_hours_message?: string;
    inbound_live_transfer_enabled?: boolean;
    inbound_live_transfer_number?: string;
    inbound_live_transfer_label?: string;
  }) => api.put('/inbound/config', data),
};

export default api;
