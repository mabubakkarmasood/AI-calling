import { lazy, Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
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

// -- Lazy-loaded pages (route-based code splitting) --
const Login = lazy(() => import('./pages/Login'));
const Register = lazy(() => import('./pages/Register'));
const EmbedChat = lazy(() => import('./pages/EmbedChat'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Leads = lazy(() => import('./pages/Leads'));
const Lists = lazy(() => import('./pages/Lists'));
const Campaigns = lazy(() => import('./pages/Campaigns'));
const CallHistory = lazy(() => import('./pages/CallHistory'));
const AINotetaker = lazy(() => import('./pages/AINotetaker'));
const Documents = lazy(() => import('./pages/Documents'));
const Integrations = lazy(() => import('./pages/Integrations'));
const Billing = lazy(() => import('./pages/Billing'));
const Usage = lazy(() => import('./pages/Usage'));
const CheckoutPage = lazy(() => import('./pages/Checkout'));
const CheckoutSuccess = lazy(() => import('./pages/CheckoutSuccess'));
const Settings = lazy(() => import('./pages/Settings'));
const LeadFollowup = lazy(() => import('./pages/LeadFollowup'));
const BulkEmail = lazy(() => import('./pages/BulkEmail'));
const CustomerSupport = lazy(() => import('./pages/CustomerSupport'));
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
const AdminSystemSettings = lazy(() => import('./pages/admin/AdminSystemSettings'));
const AdminLogs = lazy(() => import('./pages/admin/AdminLogs'));
const AdminEmailMonitor = lazy(() => import('./pages/admin/AdminEmailMonitor'));
const AdminSubscriptionDetail = lazy(() => import('./pages/admin/AdminSubscriptionDetail'));
const AdminIntegrationDetail = lazy(() => import('./pages/admin/AdminIntegrationDetail'));
const AdminAPICosts = lazy(() => import('./pages/admin/AdminAPICosts'));
const AdminErrors = lazy(() => import('./pages/admin/AdminErrors'));
const AdminPaymentLogs = lazy(() => import('./pages/admin/AdminPaymentLogs'));
const AdminCancellationAppeals = lazy(() => import('./pages/admin/AdminCancellationAppeals'));
const AdminCancellationAppealSettlement = lazy(() => import('./pages/admin/AdminCancellationAppealSettlement'));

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
    return <Navigate to="/" replace />;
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
    return <Navigate to="/" replace />;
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
  'settings': 'system',
  'logs': 'system',
  'emails': 'system',
  'admins': 'super_admin',
  'api-costs': 'system',
  'errors': 'system',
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

function FeatureRoute({ children, feature }: { children: React.ReactNode; feature?: string | string[] }) {
  const { loading, hasFeature, features } = usePlanFeatures();
  if (!feature) return <>{children}</>;
  if (loading && features.length === 0) {
    return <PageSkeleton />;
  }
  if (!hasFeature(feature)) return <Navigate to="/" replace />;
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
          <Route path="/login" element={<AuthRoute><Login /></AuthRoute>} />
          <Route path="/register" element={<AuthRoute><Register /></AuthRoute>} />
          <Route path="/embed/chat/:tenantId" element={<EmbedChat />} />
          <Route path="/onboarding" element={<ProtectedRoute><PackagesOnlyRoute><Onboarding /></PackagesOnlyRoute></ProtectedRoute>} />
          <Route path="/" element={<ProtectedRoute><SubscribedRoute><Layout /></SubscribedRoute></ProtectedRoute>}>
            <Route index element={<Dashboard />} />
            <Route path="leads" element={<FeatureRoute feature={['lead_management', 'outbound_calling']}><Leads /></FeatureRoute>} />
            <Route path="leads/followup" element={<FeatureRoute feature="lead_followup_page"><LeadFollowup /></FeatureRoute>} />
            <Route path="bulk-email" element={<FeatureRoute feature="bulk_email"><BulkEmail /></FeatureRoute>} />
            <Route path="lists" element={<FeatureRoute feature={['lists', 'bulk_email']}><Lists /></FeatureRoute>} />
            <Route path="campaigns" element={<FeatureRoute feature="campaigns"><Campaigns /></FeatureRoute>} />
            <Route path="calls" element={<FeatureRoute feature="outbound_calling"><CallHistory /></FeatureRoute>} />
            <Route path="ai-notes" element={<FeatureRoute feature="ai_notes"><AINotetaker /></FeatureRoute>} />
            <Route path="customer-support" element={<FeatureRoute feature="customer_support_mode"><CustomerSupport /></FeatureRoute>} />
            <Route path="documents" element={<FeatureRoute feature={['knowledge_base_calling', 'knowledge_base_chat']}><Documents /></FeatureRoute>} />
            <Route path="integrations" element={<FeatureRoute feature={['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo']}><Integrations /></FeatureRoute>} />
            <Route path="billing" element={<Billing />} />
            <Route path="usage" element={<Usage />} />
            <Route path="products" element={<FeatureRoute feature="products_catalog"><Products /></FeatureRoute>} />
            <Route path="whatsapp" element={<FeatureRoute feature="whatsapp"><WhatsAppSettings /></FeatureRoute>} />
            <Route path="inbound" element={<FeatureRoute feature="inbound_calling"><InboundSettings /></FeatureRoute>} />
            <Route path="settings" element={<Settings />} />
          </Route>
          <Route path="/checkout" element={<ProtectedRoute><CheckoutPage /></ProtectedRoute>} />
          <Route path="/checkout/success" element={<ProtectedRoute><CheckoutSuccess /></ProtectedRoute>} />
          <Route path="/dashboard" element={<Navigate to="/" replace />} />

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
              <Route path="subscriptions" element={<AdminPermissionRoute path="subscriptions"><AdminBillingSubscriptions variant="subscriptions" /></AdminPermissionRoute>} />
              <Route path="subscriptions/:id" element={<AdminPermissionRoute path="subscriptions"><AdminSubscriptionDetail /></AdminPermissionRoute>} />
              <Route path="orders" element={<AdminPermissionRoute path="orders"><AdminBillingSubscriptions variant="orders" /></AdminPermissionRoute>} />
              <Route path="orders/:id" element={<AdminPermissionRoute path="orders"><AdminSubscriptionDetail /></AdminPermissionRoute>} />
              <Route path="payments" element={<Navigate to="/admin/payments/logs" replace />} />
              <Route path="payments/logs" element={<AdminPermissionRoute path="payments"><AdminPaymentLogs /></AdminPermissionRoute>} />
              <Route path="payments/transactions" element={<Navigate to="/admin/payments/logs" replace />} />
              <Route path="revenue" element={<AdminPermissionRoute path="revenue"><AdminBillingRevenue /></AdminPermissionRoute>} />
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
              <Route path="settings" element={<AdminPermissionRoute path="settings"><AdminSystemSettings /></AdminPermissionRoute>} />
              <Route path="logs" element={<AdminPermissionRoute path="logs"><AdminLogs /></AdminPermissionRoute>} />
              <Route path="emails" element={<AdminPermissionRoute path="emails"><AdminEmailMonitor /></AdminPermissionRoute>} />
              <Route path="admins" element={<AdminPermissionRoute path="admins"><AdminAdmins /></AdminPermissionRoute>} />
              <Route path="api-costs" element={<AdminPermissionRoute path="api-costs"><AdminAPICosts /></AdminPermissionRoute>} />
              <Route path="errors" element={<AdminPermissionRoute path="errors"><AdminErrors /></AdminPermissionRoute>} />
            </Route>
          </Route>
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
