import { lazy, Suspense } from 'react';
import { Routes, Route, Navigate, useParams, useLocation } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { useAuthStore } from './store/authStore';
import { useAdminStore } from './store/adminStore';
import { useThemeStore } from './store/themeStore';
import { ErrorBoundary } from './components/ErrorBoundary';
import PageSkeleton from './components/ui/PageSkeleton';
import Layout from './components/layout/Layout';
import { usePlanFeatures } from './hooks/usePlanFeatures';
import { hasMainAppAccess, requiresPackageSelection } from './utils/subscriptionAccess';
import LimitReachedModal from './components/billing/LimitReachedModal';
import { ChatProjectIndexRedirect } from './pages/chat/ChatProjectLayout';
import WebsiteHome from './website/pages/Home';

function ChatAnalysisLegacyRedirect() {
  const { projectId } = useParams<{ projectId: string }>();
  return <Navigate to={`/app/analytics/chat?project=${projectId || ''}`} replace />;
}

function LegacyV5FeatureRedirect() {
  const { slug } = useParams<{ slug: string }>();
  return <Navigate to={`/features/${slug || ''}`} replace />;
}

/** Keeps old /leads, /chat, etc. links working after marketing site moved to `/`. */
function LegacyAppRedirect() {
  const { pathname, search, hash } = useLocation();
  return <Navigate to={`/app${pathname}${search}${hash}`} replace />;
}

const LEGACY_APP_PREFIXES = [
  'leads',
  'lists',
  'campaigns',
  'calls',
  'bulk-email',
  'analytics',
  'chat',
  'billing',
  'usage',
  'integrations',
  'documents',
  'ai-notes',
  'settings',
  'inbound',
  'customer-support',
  'products',
  'whatsapp',
] as const;

// -- Lazy-loaded pages (route-based code splitting) --
const WebsiteDemo = lazy(() => import('./website/pages/Demo'));
const FeatureDetailPage = lazy(() => import('./website/pages/FeatureDetailPage'));
const WebsiteAbout = lazy(() => import('./website/pages/About'));
const WebsiteContact = lazy(() => import('./website/pages/Contact'));
const WebsiteIntegrations = lazy(() => import('./website/pages/Integrations'));
const WebsitePrivacy = lazy(() => import('./website/pages/Privacy'));
const WebsiteTerms = lazy(() => import('./website/pages/Terms'));
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'));
const EmbedChat = lazy(() => import('./pages/EmbedChat'));
const LazyEmbedLiveAgentContact = lazy(() => import('./pages/EmbedLiveAgentContact'));
const AppointmentConfirmPublic = lazy(() => import('./pages/AppointmentConfirmPublic'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Leads = lazy(() => import('./pages/Leads'));
const Lists = lazy(() => import('./pages/Lists'));
const Campaigns = lazy(() => import('./pages/Campaigns'));
const CampaignView = lazy(() => import('./pages/CampaignView'));
const CallHistory = lazy(() => import('./pages/CallHistory'));
const AINotetaker = lazy(() => import('./pages/AINotetaker'));
const Documents = lazy(() => import('./pages/Documents'));
const Integrations = lazy(() => import('./pages/Integrations'));
const Appointments = lazy(() => import('./pages/Appointments'));
const Billing = lazy(() => import('./pages/Billing'));
const Usage = lazy(() => import('./pages/Usage'));
const CheckoutPage = lazy(() => import('./pages/Checkout'));
const CheckoutSuccess = lazy(() => import('./pages/CheckoutSuccess'));
const Settings = lazy(() => import('./pages/Settings'));
const LeadFollowup = lazy(() => import('./pages/LeadFollowup'));
const BulkEmail = lazy(() => import('./pages/BulkEmail'));
const CustomerSupport = lazy(() => import('./pages/CustomerSupport'));
const ChatProjects = lazy(() => import('./pages/chat/ChatProjects'));
const ChatProjectLayout = lazy(() => import('./pages/chat/ChatProjectLayout'));
const ChatProjectKnowledgeBase = lazy(() => import('./pages/chat/ChatProjectKnowledgeBase'));
const ChatProjectAppointments = lazy(() => import('./pages/chat/ChatProjectAppointments'));
const ChatRecords = lazy(() => import('./pages/chat/ChatRecords'));
const ChatAnalyticsDashboard = lazy(() => import('./pages/analytics/ChatAnalyticsDashboard'));
const ProductCatalogs = lazy(() => import('./pages/chat/ProductCatalogs'));
const ProductCatalogLayout = lazy(() => import('./pages/chat/ProductCatalogLayout'));
const CatalogKnowledgeBase = lazy(() => import('./pages/chat/CatalogKnowledgeBase'));
const CatalogDictionary = lazy(() => import('./pages/chat/CatalogDictionary'));
const CatalogOrderSettings = lazy(() => import('./pages/chat/CatalogOrderSettings'));
const CatalogSync = lazy(() => import('./pages/chat/CatalogSync'));
const WhatsAppSettings = lazy(() => import('./pages/WhatsAppSettings'));
const Products = lazy(() => import('./pages/Products'));
const InboundSettings = lazy(() => import('./pages/InboundSettings'));
const Onboarding = lazy(() => import('./pages/Onboarding'));

const AdminLogin = lazy(() => import('./pages/admin/AdminLogin'));
const AdminLayout = lazy(() => import('./pages/admin/AdminLayout'));
const AdminDashboard = lazy(() => import('./pages/admin/AdminDashboard'));
const AdminTenants = lazy(() => import('./pages/admin/AdminTenants'));
const AdminTenantDetail = lazy(() => import('./pages/admin/AdminTenantDetail'));
const AdminModules = lazy(() => import('./pages/admin/AdminModules'));
const AdminProviders = lazy(() => import('./pages/admin/AdminProviders'));
const AdminPackages = lazy(() => import('./pages/admin/AdminPackages'));
const AdminPromos = lazy(() => import('./pages/admin/AdminPromos'));
const AdminCouponCodes = lazy(() => import('./pages/admin/AdminCouponCodes'));
const AdminChatbots = lazy(() => import('./pages/admin/AdminChatbots'));
const AdminAdmins = lazy(() => import('./pages/admin/AdminAdmins'));
const AdminBillingSubscriptions = lazy(() => import('./pages/admin/AdminBillingSubscriptions'));
const AdminUsageLog = lazy(() => import('./pages/admin/AdminUsageLog'));
const AdminUsageLogDetail = lazy(() => import('./pages/admin/AdminUsageLogDetail'));
const AdminUsageLogOrderDetail = lazy(() => import('./pages/admin/AdminUsageLogOrderDetail'));
const AdminBillingRevenue = lazy(() => import('./pages/admin/AdminBillingRevenue'));
const AdminCalls = lazy(() => import('./pages/admin/AdminCalls'));
const AdminCampaigns = lazy(() => import('./pages/admin/AdminCampaigns'));
const AdminIntegrations = lazy(() => import('./pages/admin/AdminIntegrations'));
const AdminKnowledgeBase = lazy(() => import('./pages/admin/AdminKnowledgeBase'));
const AdminAIControl = lazy(() => import('./pages/admin/AdminAIControl'));
const AdminConfigTwilio = lazy(() => import('./pages/admin/AdminConfigTwilio'));
const AdminConfigOpenAI = lazy(() => import('./pages/admin/AdminConfigOpenAI'));
const AdminConfigElevenLabs = lazy(() => import('./pages/admin/AdminConfigElevenLabs'));
const AdminSystemSettings = lazy(() => import('./pages/admin/AdminSystemSettings'));
const AdminLogs = lazy(() => import('./pages/admin/AdminLogs'));
const AdminEmailMonitor = lazy(() => import('./pages/admin/AdminEmailMonitor'));
const AdminSubscriptionDetail = lazy(() => import('./pages/admin/AdminSubscriptionDetail'));
const AdminIntegrationDetail = lazy(() => import('./pages/admin/AdminIntegrationDetail'));
const AdminAPICosts = lazy(() => import('./pages/admin/AdminAPICosts'));
const AdminErrors = lazy(() => import('./pages/admin/AdminErrors'));
const AdminWebsiteContact = lazy(() => import('./pages/admin/AdminWebsiteContact'));
const AdminPaymentLogs = lazy(() => import('./pages/admin/AdminPaymentLogs'));
const AdminCancellationAppeals = lazy(() => import('./pages/admin/AdminCancellationAppeals'));
const AdminCancellationAppealSettlement = lazy(() => import('./pages/admin/AdminCancellationAppealSettlement'));
const AdminChatPanel = lazy(() => import('./pages/admin/AdminChatPanel'));
const AdminChatPanelClientDetail = lazy(() => import('./pages/admin/AdminChatPanelClientDetail'));
const AdminChatPanelProjectDetail = lazy(() => import('./pages/admin/AdminChatPanelProjectDetail'));
function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function AuthRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const user = useAuthStore((s) => s.user);
  if (isAuthenticated) {
    if (requiresPackageSelection(user)) return <Navigate to="/onboarding" replace />;
    return <Navigate to="/app" replace />;
  }
  return <>{children}</>;
}

function SubscribedRoute({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  if (requiresPackageSelection(user) || !hasMainAppAccess(user)) {
    return <Navigate to="/onboarding" replace />;
  }
  return <>{children}</>;
}

function PackagesOnlyRoute({ children }: { children: React.ReactNode }) {
  const user = useAuthStore((s) => s.user);
  if (hasMainAppAccess(user)) {
    return <Navigate to="/app" replace />;
  }
  return <>{children}</>;
}

function AdminProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAdmin = useAdminStore((s) => s.isAuthenticated);
  if (!isAdmin) return <Navigate to="/admin" replace />;
  return <>{children}</>;
}

function AdminAuthRoute({ children }: { children: React.ReactNode }) {
  const isAdmin = useAdminStore((s) => s.isAuthenticated);
  if (isAdmin) return <Navigate to="/admin/dashboard" replace />;
  return <>{children}</>;
}

const ROUTE_PERMISSIONS: Record<string, string | null> = {
  'dashboard': null,
  'tenants': 'tenants',
  'modules': 'tenants',
  'providers': 'tenants',
  'users': 'users',
  'chatbots': 'users',
  'subscriptions': 'billing',
  'orders': 'billing',
  'payments': 'billing',
  'revenue': 'billing',
  'cancellations': 'billing',
  'usage-log': 'billing',
  'plans': 'plans',
  'promos': 'promos',
  'calls': 'calls',
  'campaigns': 'calls',
  'integrations': 'integrations',
  'knowledge-base': 'system',
  'ai-control': 'system',
  'config/twilio': 'system',
  'config/openai': 'system',
  'config/elevenlabs': 'system',
  'settings': 'system',
  'logs': 'system',
  'emails': 'system',
  'admins': 'super_admin',
  'api-costs': 'system',
  'errors': 'system',
  'panel/chat': 'tenants',
  'website/contact': 'system',
};

function AdminPermissionRoute({ children, path }: { children: React.ReactNode; path: string }) {
  const admin = useAdminStore((s) => s.admin);
  const perm = ROUTE_PERMISSIONS[path];
  if (!perm) return <>{children}</>;
  if (perm === 'super_admin') {
    if (admin?.role !== 'super_admin') return <Navigate to="/admin/dashboard" replace />;
    return <>{children}</>;
  }
  const perms = admin?.permissions || [];
  const hasAccess = admin?.role === 'super_admin'
    || perms.includes(perm)
    || (perm === 'plans' && perms.includes('billing'))
    || (perm === 'billing' && perms.includes('plans'))
    || (perm === 'tenants' && perms.includes('system'))
    || (perm === 'calls' && perms.includes('monitoring'))
    || (perm === 'integrations' && perms.includes('system'));
  if (!hasAccess) return <Navigate to="/admin/dashboard" replace />;
  return <>{children}</>;
}

function FeatureRoute({ children, feature }: { children: React.ReactNode; feature?: string | readonly string[] }) {
  const { loading, hasFeature } = usePlanFeatures();
  if (!feature) return <>{children}</>;
  if (loading) {
    return <PageSkeleton />;
  }
  if (!hasFeature(feature)) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

export default function App() {
  const theme = useThemeStore((s) => s.theme);
  const isDark = theme === 'dark';
  return (
    <ErrorBoundary>
      <Toaster
        position="top-right"
        toastOptions={{
          style: isDark
            ? { background: '#1f2937', color: '#fff', border: '1px solid #4b5563' }
            : undefined,
          success: isDark ? { iconTheme: { primary: '#34d399', secondary: '#fff' } } : undefined,
          error: isDark ? { iconTheme: { primary: '#f87171', secondary: '#fff' } } : undefined,
        }}
      />
      <LimitReachedModal />
      <Suspense fallback={<PageSkeleton />}>
        <Routes>
          <Route path="/" element={<WebsiteHome />} />
          <Route path="/about" element={<WebsiteAbout />} />
          <Route path="/contact" element={<WebsiteContact />} />
          <Route path="/privacy" element={<WebsitePrivacy />} />
          <Route path="/terms" element={<WebsiteTerms />} />
          <Route path="/demo" element={<WebsiteDemo />} />
          <Route path="/demo/:agentSlug" element={<WebsiteDemo />} />
          <Route path="/connect/integrations" element={<WebsiteIntegrations />} />
          <Route path="/integrations" element={<Navigate to="/app/integrations" replace />} />
          <Route path="/features/:slug" element={<FeatureDetailPage />} />
          <Route path="/v1" element={<Navigate to="/" replace />} />
          <Route path="/v2" element={<Navigate to="/" replace />} />
          <Route path="/v3" element={<Navigate to="/" replace />} />
          <Route path="/v4" element={<Navigate to="/" replace />} />
          <Route path="/v5" element={<Navigate to="/" replace />} />
          <Route path="/v5/about" element={<Navigate to="/about" replace />} />
          <Route path="/v5/contact" element={<Navigate to="/contact" replace />} />
          <Route path="/v5/integrations" element={<Navigate to="/connect/integrations" replace />} />
          <Route path="/v5/demo" element={<Navigate to="/demo" replace />} />
          <Route path="/v5/features/:slug" element={<LegacyV5FeatureRedirect />} />
          <Route path="/website" element={<Navigate to="/" replace />} />
          {LEGACY_APP_PREFIXES.map((prefix) => (
            <Route key={prefix} path={`/${prefix}/*`} element={<LegacyAppRedirect />} />
          ))}
          <Route path="/login" element={<AuthRoute><Login /></AuthRoute>} />
          <Route path="/register" element={<AuthRoute><Register /></AuthRoute>} />
          <Route path="/forgot-password" element={<AuthRoute><ForgotPassword /></AuthRoute>} />
          <Route path="/embed/chat/:tenantId" element={<EmbedChat />} />
          <Route path="/embed/live-agent-contact" element={<LazyEmbedLiveAgentContact />} />
          <Route path="/public/appointments/confirm" element={<AppointmentConfirmPublic />} />
          <Route path="/appointments/confirm" element={<AppointmentConfirmPublic />} />
          <Route path="/onboarding" element={<ProtectedRoute><PackagesOnlyRoute><Onboarding /></PackagesOnlyRoute></ProtectedRoute>} />
          <Route path="/app" element={<ProtectedRoute><SubscribedRoute><Layout /></SubscribedRoute></ProtectedRoute>}>
            <Route index element={<Dashboard />} />
            <Route path="leads" element={<FeatureRoute feature={['lead_management', 'outbound_calling']}><Leads /></FeatureRoute>} />
            <Route path="leads/followup" element={<FeatureRoute feature="lead_followup_page"><LeadFollowup /></FeatureRoute>} />
            <Route path="bulk-email" element={<FeatureRoute feature="bulk_email"><BulkEmail /></FeatureRoute>} />
            <Route path="lists" element={<FeatureRoute feature={['lists', 'bulk_email']}><Lists /></FeatureRoute>} />
            <Route path="campaigns" element={<FeatureRoute feature="campaigns"><Campaigns /></FeatureRoute>} />
            <Route path="campaigns/:campaignId/view" element={<FeatureRoute feature="campaigns"><CampaignView /></FeatureRoute>} />
            <Route path="calls" element={<FeatureRoute feature={['outbound_calling', 'inbound_calling']}><CallHistory /></FeatureRoute>} />
            <Route path="ai-notes" element={<FeatureRoute feature="ai_notes"><AINotetaker /></FeatureRoute>} />
            <Route path="customer-support" element={<Navigate to="/app/chat" replace />} />
            <Route
              path="chat"
              element={
                <FeatureRoute feature={['chat_projects', 'embed_chat_widget', 'products_catalog', 'knowledge_base_chat']}>
                  <ChatProjects />
                </FeatureRoute>
              }
            />
            <Route
              path="chat/catalogs"
              element={
                <FeatureRoute feature={['products_catalog', 'product_projects', 'knowledge_base_ecommerce']}>
                  <ProductCatalogs />
                </FeatureRoute>
              }
            />
            <Route
              path="chat/catalogs/:catalogId"
              element={
                <FeatureRoute feature={['products_catalog', 'product_projects', 'knowledge_base_ecommerce', 'chat_projects']}>
                  <ProductCatalogLayout />
                </FeatureRoute>
              }
            >
              <Route index element={<Navigate to="products" replace />} />
              <Route path="products" element={<FeatureRoute feature="products_catalog"><Products /></FeatureRoute>} />
              <Route path="live-api" element={<FeatureRoute feature="products_catalog"><CatalogSync /></FeatureRoute>} />
              <Route path="knowledge-base" element={<FeatureRoute feature="knowledge_base_ecommerce"><CatalogKnowledgeBase /></FeatureRoute>} />
              <Route path="dictionary" element={<FeatureRoute feature="products_catalog"><CatalogDictionary /></FeatureRoute>} />
              <Route path="orders" element={<FeatureRoute feature="chat_projects"><CatalogOrderSettings /></FeatureRoute>} />
            </Route>
            <Route
              path="chat/projects/:projectId"
              element={
                <FeatureRoute feature={['chat_projects', 'embed_chat_widget', 'products_catalog', 'knowledge_base_chat']}>
                  <ChatProjectLayout />
                </FeatureRoute>
              }
            >
              <Route index element={<ChatProjectIndexRedirect />} />
              <Route path="support" element={<FeatureRoute feature={['chat_projects', 'embed_chat_widget']}><CustomerSupport /></FeatureRoute>} />
              <Route path="records" element={<FeatureRoute feature={['chat_projects', 'embed_chat_widget']}><ChatRecords /></FeatureRoute>} />
              <Route path="analysis" element={<ChatAnalysisLegacyRedirect />} />
              <Route path="knowledge-base" element={<FeatureRoute feature={['knowledge_base_chat', 'chat_projects', 'embed_chat_widget']}><ChatProjectKnowledgeBase /></FeatureRoute>} />
              <Route path="whatsapp" element={<FeatureRoute feature={['chat_projects', 'embed_chat_widget', 'whatsapp']}><WhatsAppSettings /></FeatureRoute>} />
              <Route path="appointments" element={<FeatureRoute feature={['chat_projects', 'embed_chat_widget']}><ChatProjectAppointments /></FeatureRoute>} />
            </Route>
            <Route
              path="analytics/chat"
              element={
                <FeatureRoute feature={['chat_projects', 'embed_chat_widget']}>
                  <ChatAnalyticsDashboard />
                </FeatureRoute>
              }
            />
            <Route path="integrations" element={<FeatureRoute feature={['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo']}><Integrations /></FeatureRoute>} />
            <Route path="appointments" element={<Appointments />} />
            <Route path="billing" element={<Billing />} />
            <Route path="usage" element={<Usage />} />
            <Route path="products" element={<Navigate to="/app/chat" replace />} />
            <Route path="whatsapp" element={<Navigate to="/app/chat" replace />} />
            <Route path="inbound" element={<FeatureRoute feature={['inbound_calling', 'outbound_calling']}><InboundSettings /></FeatureRoute>} />
            <Route
              path="documents"
              element={
                <FeatureRoute feature={['knowledge_base_calling', 'knowledge_base_chat']}>
                  <Documents />
                </FeatureRoute>
              }
            />
            <Route path="settings" element={<Settings />} />
          </Route>
          <Route path="/checkout" element={<ProtectedRoute><CheckoutPage /></ProtectedRoute>} />
          <Route path="/checkout/success" element={<ProtectedRoute><CheckoutSuccess /></ProtectedRoute>} />
          <Route path="/dashboard" element={<Navigate to="/app" replace />} />

          {/* Admin Panel */}
          <Route path="/admin">
            <Route index element={<AdminAuthRoute><AdminLogin /></AdminAuthRoute>} />
            <Route element={<AdminProtectedRoute><ErrorBoundary><AdminLayout /></ErrorBoundary></AdminProtectedRoute>}>
              <Route path="dashboard" element={<AdminPermissionRoute path="dashboard"><AdminDashboard /></AdminPermissionRoute>} />
              <Route path="tenants" element={<AdminPermissionRoute path="tenants"><AdminTenants /></AdminPermissionRoute>} />
              <Route path="tenants/:id" element={<AdminPermissionRoute path="tenants"><AdminTenantDetail /></AdminPermissionRoute>} />
              <Route path="modules" element={<AdminPermissionRoute path="modules"><AdminModules /></AdminPermissionRoute>} />
              <Route path="providers" element={<AdminPermissionRoute path="providers"><AdminProviders /></AdminPermissionRoute>} />
              <Route path="chatbots" element={<AdminPermissionRoute path="chatbots"><AdminChatbots /></AdminPermissionRoute>} />
              <Route path="panel/chat" element={<AdminPermissionRoute path="panel/chat"><AdminChatPanel /></AdminPermissionRoute>} />
              <Route path="panel/chat/clients/:tenantId" element={<AdminPermissionRoute path="panel/chat"><AdminChatPanelClientDetail /></AdminPermissionRoute>} />
              <Route path="panel/chat/clients/:tenantId/projects/:projectId" element={<AdminPermissionRoute path="panel/chat"><AdminChatPanelProjectDetail /></AdminPermissionRoute>} />
              <Route path="subscriptions" element={<AdminPermissionRoute path="subscriptions"><AdminBillingSubscriptions variant="subscriptions" /></AdminPermissionRoute>} />
              <Route path="subscriptions/:id" element={<AdminPermissionRoute path="subscriptions"><AdminSubscriptionDetail /></AdminPermissionRoute>} />
              <Route path="orders" element={<AdminPermissionRoute path="orders"><AdminBillingSubscriptions variant="orders" /></AdminPermissionRoute>} />
              <Route path="orders/:id" element={<AdminPermissionRoute path="orders"><AdminSubscriptionDetail /></AdminPermissionRoute>} />
              <Route path="payments" element={<Navigate to="/admin/payments/logs" replace />} />
              <Route path="payments/logs" element={<AdminPermissionRoute path="payments"><AdminPaymentLogs /></AdminPermissionRoute>} />
              <Route path="payments/transactions" element={<Navigate to="/admin/payments/logs" replace />} />
              <Route path="revenue" element={<AdminPermissionRoute path="revenue"><AdminBillingRevenue /></AdminPermissionRoute>} />
              <Route path="revenue/customers" element={<Navigate to="/admin/revenue?tab=customer" replace />} />
              <Route
                path="cancellations/:appealId/settlement"
                element={
                  <AdminPermissionRoute path="cancellations">
                    <AdminCancellationAppealSettlement />
                  </AdminPermissionRoute>
                }
              />
              <Route path="cancellations" element={<AdminPermissionRoute path="cancellations"><AdminCancellationAppeals /></AdminPermissionRoute>} />
              <Route path="usage-log" element={<AdminPermissionRoute path="usage-log"><AdminUsageLog /></AdminPermissionRoute>} />
              <Route path="usage-log/order/:orderId" element={<AdminPermissionRoute path="usage-log"><AdminUsageLogOrderDetail /></AdminPermissionRoute>} />
              <Route path="usage-log/:id" element={<AdminPermissionRoute path="usage-log"><AdminUsageLogDetail /></AdminPermissionRoute>} />
              <Route path="plans" element={<AdminPermissionRoute path="plans"><AdminPackages /></AdminPermissionRoute>} />
              <Route path="promos" element={<AdminPermissionRoute path="promos"><AdminPromos /></AdminPermissionRoute>} />
              <Route path="coupon-codes" element={<AdminPermissionRoute path="coupon-codes"><AdminCouponCodes /></AdminPermissionRoute>} />
              <Route path="calls" element={<AdminPermissionRoute path="calls"><AdminCalls /></AdminPermissionRoute>} />
              <Route path="campaigns" element={<AdminPermissionRoute path="campaigns"><AdminCampaigns /></AdminPermissionRoute>} />
              <Route path="integrations" element={<AdminPermissionRoute path="integrations"><AdminIntegrations /></AdminPermissionRoute>} />
              <Route path="integrations/:id" element={<AdminPermissionRoute path="integrations"><AdminIntegrationDetail /></AdminPermissionRoute>} />
              <Route path="knowledge-base" element={<AdminPermissionRoute path="knowledge-base"><AdminKnowledgeBase /></AdminPermissionRoute>} />
              <Route path="ai-control" element={<AdminPermissionRoute path="ai-control"><AdminAIControl /></AdminPermissionRoute>} />
              <Route path="config" element={<Navigate to="/admin/config/twilio" replace />} />
              <Route path="config/twilio" element={<AdminPermissionRoute path="config/twilio"><AdminConfigTwilio /></AdminPermissionRoute>} />
              <Route path="config/openai" element={<AdminPermissionRoute path="config/openai"><AdminConfigOpenAI /></AdminPermissionRoute>} />
              <Route path="config/elevenlabs" element={<AdminPermissionRoute path="config/elevenlabs"><AdminConfigElevenLabs /></AdminPermissionRoute>} />
              <Route path="settings" element={<AdminPermissionRoute path="settings"><AdminSystemSettings /></AdminPermissionRoute>} />
              <Route path="logs" element={<AdminPermissionRoute path="logs"><AdminLogs /></AdminPermissionRoute>} />
              <Route path="emails" element={<AdminPermissionRoute path="emails"><AdminEmailMonitor /></AdminPermissionRoute>} />
              <Route path="admins" element={<AdminPermissionRoute path="admins"><AdminAdmins /></AdminPermissionRoute>} />
              <Route path="api-costs" element={<AdminPermissionRoute path="api-costs"><AdminAPICosts /></AdminPermissionRoute>} />
              <Route path="errors" element={<AdminPermissionRoute path="errors"><AdminErrors /></AdminPermissionRoute>} />
              <Route path="website/contact" element={<AdminPermissionRoute path="website/contact"><AdminWebsiteContact /></AdminPermissionRoute>} />
            </Route>
          </Route>
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
