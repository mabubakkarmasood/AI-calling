import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { useAuthStore } from './store/authStore';
import { useAdminStore } from './store/adminStore';
import { useThemeStore } from './store/themeStore';
import Layout from './components/layout/Layout';
import Login from './pages/Login';
import Register from './pages/Register';
import AdminLogin from './pages/admin/AdminLogin';
import AdminLayout from './pages/admin/AdminLayout';
import AdminDashboard from './pages/admin/AdminDashboard';
import AdminTenants from './pages/admin/AdminTenants';
import AdminTenantDetail from './pages/admin/AdminTenantDetail';
import AdminModules from './pages/admin/AdminModules';
import AdminProviders from './pages/admin/AdminProviders';
import AdminPackages from './pages/admin/AdminPackages';
import AdminPromos from './pages/admin/AdminPromos';
import AdminChatbots from './pages/admin/AdminChatbots';
import AdminAdmins from './pages/admin/AdminAdmins';
import AdminBillingSubscriptions from './pages/admin/AdminBillingSubscriptions';
import AdminBillingRevenue from './pages/admin/AdminBillingRevenue';
import AdminCalls from './pages/admin/AdminCalls';
import AdminCampaigns from './pages/admin/AdminCampaigns';
import AdminIntegrations from './pages/admin/AdminIntegrations';
import AdminKnowledgeBase from './pages/admin/AdminKnowledgeBase';
import AdminAIControl from './pages/admin/AdminAIControl';
import AdminSystemSettings from './pages/admin/AdminSystemSettings';
import AdminLogs from './pages/admin/AdminLogs';
import AdminEmailMonitor from './pages/admin/AdminEmailMonitor';
import AdminSubscriptionDetail from './pages/admin/AdminSubscriptionDetail';
import AdminIntegrationDetail from './pages/admin/AdminIntegrationDetail';
import AdminAPICosts from './pages/admin/AdminAPICosts';
import AdminErrors from './pages/admin/AdminErrors';
import Dashboard from './pages/Dashboard';
import Leads from './pages/Leads';
import Lists from './pages/Lists';
import Campaigns from './pages/Campaigns';
import CallHistory from './pages/CallHistory';
import AINotetaker from './pages/AINotetaker';
import Documents from './pages/Documents';
import Integrations from './pages/Integrations';
import Billing from './pages/Billing';
import CheckoutPage from './pages/Checkout';
import CheckoutSuccess from './pages/CheckoutSuccess';
import Settings from './pages/Settings';
import LeadFollowup from './pages/LeadFollowup';
import EmbedChat from './pages/EmbedChat';
import CustomerSupport from './pages/CustomerSupport';
import WhatsAppSettings from './pages/WhatsAppSettings';
import Products from './pages/Products';
import InboundSettings from './pages/InboundSettings';
import { usePlanFeatures } from './hooks/usePlanFeatures';


function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function AuthRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (isAuthenticated) return <Navigate to="/" replace />;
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
  'revenue': 'billing',
  'plans': 'plans',
  'promos': 'promos',
  'calls': 'calls',
  'campaigns': 'calls',
  'integrations': 'integrations',
  'knowledge-base': 'system',
  'ai-control': 'system',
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
  const { loading, hasFeature } = usePlanFeatures();
  if (!feature) return <>{children}</>;
  if (loading) return null;
  if (!hasFeature(feature)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  const theme = useThemeStore((s) => s.theme);
  const isDark = theme === 'dark';
  return (
    <>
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
      <Routes>
        <Route path="/login" element={<AuthRoute><Login /></AuthRoute>} />
        <Route path="/register" element={<AuthRoute><Register /></AuthRoute>} />
        <Route path="/embed/chat/:tenantId" element={<EmbedChat />} />
        <Route path="/" element={<ProtectedRoute><Layout /></ProtectedRoute>}>
          <Route index element={<Dashboard />} />
          <Route path="leads" element={<FeatureRoute feature={['lead_management', 'outbound_calling']}><Leads /></FeatureRoute>} />
          <Route path="leads/followup" element={<FeatureRoute feature="lead_followup_page"><LeadFollowup /></FeatureRoute>} />
          <Route path="lists" element={<FeatureRoute feature="lists"><Lists /></FeatureRoute>} />
          <Route path="campaigns" element={<FeatureRoute feature="campaigns"><Campaigns /></FeatureRoute>} />
          <Route path="calls" element={<FeatureRoute feature="outbound_calling"><CallHistory /></FeatureRoute>} />
          <Route path="ai-notes" element={<FeatureRoute feature="ai_notes"><AINotetaker /></FeatureRoute>} />
          <Route path="customer-support" element={<FeatureRoute feature="customer_support_mode"><CustomerSupport /></FeatureRoute>} />
          <Route path="documents" element={<FeatureRoute feature={['knowledge_base_calling', 'knowledge_base_chat']}><Documents /></FeatureRoute>} />
          <Route path="integrations" element={<FeatureRoute feature={['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo']}><Integrations /></FeatureRoute>} />
          <Route path="billing" element={<Billing />} />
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
          <Route element={<AdminProtectedRoute><AdminLayout /></AdminProtectedRoute>}>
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
            <Route path="revenue" element={<AdminPermissionRoute path="revenue"><AdminBillingRevenue /></AdminPermissionRoute>} />
            <Route path="plans" element={<AdminPermissionRoute path="plans"><AdminPackages /></AdminPermissionRoute>} />
            <Route path="promos" element={<AdminPermissionRoute path="promos"><AdminPromos /></AdminPermissionRoute>} />
            <Route path="calls" element={<AdminPermissionRoute path="calls"><AdminCalls /></AdminPermissionRoute>} />
            <Route path="campaigns" element={<AdminPermissionRoute path="campaigns"><AdminCampaigns /></AdminPermissionRoute>} />
            <Route path="integrations" element={<AdminPermissionRoute path="integrations"><AdminIntegrations /></AdminPermissionRoute>} />
            <Route path="integrations/:id" element={<AdminPermissionRoute path="integrations"><AdminIntegrationDetail /></AdminPermissionRoute>} />
            <Route path="knowledge-base" element={<AdminPermissionRoute path="knowledge-base"><AdminKnowledgeBase /></AdminPermissionRoute>} />
            <Route path="ai-control" element={<AdminPermissionRoute path="ai-control"><AdminAIControl /></AdminPermissionRoute>} />
            <Route path="settings" element={<AdminPermissionRoute path="settings"><AdminSystemSettings /></AdminPermissionRoute>} />
            <Route path="logs" element={<AdminPermissionRoute path="logs"><AdminLogs /></AdminPermissionRoute>} />
            <Route path="emails" element={<AdminPermissionRoute path="emails"><AdminEmailMonitor /></AdminPermissionRoute>} />
            <Route path="admins" element={<AdminPermissionRoute path="admins"><AdminAdmins /></AdminPermissionRoute>} />
            <Route path="api-costs" element={<AdminPermissionRoute path="api-costs"><AdminAPICosts /></AdminPermissionRoute>} />
            <Route path="errors" element={<AdminPermissionRoute path="errors"><AdminErrors /></AdminPermissionRoute>} />
          </Route>
        </Route>
      </Routes>
    </>
  );
}
