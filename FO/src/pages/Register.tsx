import { useEffect, useState, useMemo } from 'react';
import { getCountryOptions } from '../utils/countryOptions';
import { Link, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Bot, Mail, Loader2, ChevronLeft, ChevronRight, Sun, Moon, Zap, Shield } from 'lucide-react';
import toast from 'react-hot-toast';
import { authApi, tenantApi } from '../services/api';
import { fetchBillingPlansCached } from '../utils/billingPlansCache';
import { useAuthStore } from '../store/authStore';
import { useThemeStore } from '../store/themeStore';
import PackagePickCard, { type PackagePickPlan } from '../components/billing/PackagePickCard';

/** Phone field: decimal digits only (ASCII 0–9), max length for E.164-style storage. */
function sanitizePhoneDigits(raw: string): string {
  return raw.replace(/[^0-9]/g, '').slice(0, 16);
}

/** City / state: strip every Unicode numeric character (digits only removed, letters kept). */
function sanitizePlaceText(raw: string): string {
  return raw.replace(/\p{Nd}/gu, '');
}

type Step = 'register' | 'verify' | 'pricing' | 'company-info';
type PlanDisplay = PackagePickPlan;

const stepOrder: Step[] = ['register', 'verify', 'company-info', 'pricing'];

export default function Register() {
  const [step, setStep] = useState<Step>('register');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [verificationCode, setVerificationCode] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [companyDescription, setCompanyDescription] = useState('');
  const [agentName, setAgentName] = useState('');
  const [contactPhone, setContactPhone] = useState('');
  const [addressLine1, setAddressLine1] = useState('');
  const [addressCity, setAddressCity] = useState('');
  const [addressState, setAddressState] = useState('');
  const [addressPostal, setAddressPostal] = useState('');
  const [addressCountry, setAddressCountry] = useState('US');
  const countryOptions = useMemo(() => getCountryOptions(), []);
  const [loading, setLoading] = useState(false);
  const [sendingCode, setSendingCode] = useState(false);
  const [plans, setPlans] = useState<PlanDisplay[]>([]);
  const [plansLoading, setPlansLoading] = useState(false);
  /** Set when GET /billing/plans fails (network, 5xx, etc.) — distinct from empty catalog */
  const [plansError, setPlansError] = useState<string | null>(null);
  const [pendingAuth, setPendingAuth] = useState<{ token: string; user: any; refreshToken?: string } | null>(null);
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const { theme, toggleTheme } = useThemeStore();

  const activateAuthAndNavigate = (path: string) => {
    if (pendingAuth) {
      setAuth(pendingAuth.token, pendingAuth.user, pendingAuth.refreshToken);
    }
    navigate(path);
  };

  /** Load when user reaches package selection — not only on first paint (avoids silent empty grid after API errors). */
  useEffect(() => {
    if (step !== 'pricing') return;
    let cancelled = false;
    const loadPlans = async () => {
      setPlansLoading(true);
      setPlansError(null);
      try {
        const { data } = await fetchBillingPlansCached();
        const plansData = data?.plans || {};
        const list: PlanDisplay[] = Object.entries(plansData).map(([slug, p]: [string, any]) => {
          const eff = p.price_monthly ?? 0;
          const reg = p.regular_price_monthly ?? eff;
          return {
            id: slug,
            name: p.name || slug,
            price: eff,
            listPrice: reg > eff + 0.001 ? reg : undefined,
            periodPrices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
            periodListPrices: p.period_list_prices && typeof p.period_list_prices === 'object' ? p.period_list_prices : undefined,
            billingPeriodsOffered: Array.isArray(p.billing_periods_offered) ? p.billing_periods_offered : undefined,
            billing_period_months: typeof p.billing_period_months === 'number' ? p.billing_period_months : 1,
            calls: p.max_calls_per_month ?? 0,
            docs: p.max_documents ?? 0,
            features: Array.isArray(p.features) ? p.features : [],
            feature_limits: p.feature_limits && typeof p.feature_limits === 'object' ? p.feature_limits : undefined,
            popular: false,
            promotions: Array.isArray(p.promotions) ? p.promotions : [],
          };
        });
        const paid = list.filter((p) => p.price > 0).sort((a, b) => a.price - b.price);
        const withPopular = paid.map((p, i, arr) => ({
          ...p,
          popular: arr.length >= 2 && i === 1,
        }));
        if (!cancelled) setPlans(withPopular);
      } catch (err: unknown) {
        if (!cancelled) {
          setPlans([]);
          const detail =
            (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
          const msg =
            typeof detail === 'string'
              ? detail
              : (err as Error)?.message || 'Could not reach the server or load packages.';
          setPlansError(msg);
          toast.error(msg);
        }
      } finally {
        if (!cancelled) setPlansLoading(false);
      }
    };
    void loadPlans();
    return () => {
      cancelled = true;
    };
  }, [step]);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 8) {
      toast.error('Password must be at least 8 characters');
      return;
    }
    if (!contactPhone.trim()) {
      toast.error('Phone number is required');
      return;
    }
    if (!addressLine1.trim()) {
      toast.error('Street address is required');
      return;
    }
    if (!addressCity.trim()) {
      toast.error('City is required');
      return;
    }
    if (!addressState.trim()) {
      toast.error('State / province is required');
      return;
    }
    if (!addressPostal.trim()) {
      toast.error('ZIP / postal code is required');
      return;
    }
    if (!addressCountry.trim()) {
      toast.error('Country is required');
      return;
    }
    setLoading(true);
    try {
      await authApi.register({ email, password, full_name: fullName });
      toast.success('Verification code sent to your email!');
      setStep('verify');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  const handleResendCode = async () => {
    setSendingCode(true);
    try {
      await authApi.sendVerificationCode(email);
      toast.success('Verification code resent!');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to resend code');
    } finally {
      setSendingCode(false);
    }
  };

  const handleVerifyCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await authApi.verifyCode(email, verificationCode);
      toast.success('Email verified!');
      setStep('company-info');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Invalid verification code');
    } finally {
      setLoading(false);
    }
  };



  const goToPreviousStep = () => {
    const idx = stepOrder.indexOf(step);
    if (idx <= 0) return;
    const prev = stepOrder[idx - 1];
    if (step === 'verify' && prev === 'register') {
      setVerificationCode('');
    }
    setStep(prev);
  };

  const handleCompleteRegistration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyName.trim()) {
      toast.error('Company name is required');
      return;
    }

    // Already created the account on the first Continue; user came back from packages — do not call complete-registration again
    if (pendingAuth) {
      setLoading(true);
      const prevAccess = localStorage.getItem('access_token');
      const prevRefresh = localStorage.getItem('refresh_token');
      localStorage.setItem('access_token', pendingAuth.token);
      if (pendingAuth.refreshToken) {
        localStorage.setItem('refresh_token', pendingAuth.refreshToken);
      }
      try {
        await tenantApi.update({
          name: companyName.trim(),
          company_description: companyDescription ?? '',
          agent_name: agentName.trim() || undefined,
          contact_phone: contactPhone.trim(),
          billing_address_line1: addressLine1.trim(),
          billing_address_city: addressCity.trim(),
          billing_address_state: addressState.trim(),
          billing_address_postal_code: addressPostal.trim(),
          billing_address_country: addressCountry.trim().toUpperCase().slice(0, 2),
        });
      } catch (err: any) {
        toast.error(err.response?.data?.detail || 'Could not save company details');
      } finally {
        if (prevAccess) localStorage.setItem('access_token', prevAccess);
        else localStorage.removeItem('access_token');
        if (prevRefresh) localStorage.setItem('refresh_token', prevRefresh);
        else localStorage.removeItem('refresh_token');
        setLoading(false);
      }
      setStep('pricing');
      return;
    }

    setLoading(true);
    try {
      const { data } = await authApi.completeRegistration({
        email,
        password,
        full_name: fullName,
        company_name: companyName,
        company_description: companyDescription,
        agent_name: agentName.trim() || undefined,
        subscription_plan: 'free',
        contact_phone: contactPhone.trim(),
        billing_address_line1: addressLine1.trim(),
        billing_address_city: addressCity.trim(),
        billing_address_state: addressState.trim(),
        billing_address_postal_code: addressPostal.trim(),
        billing_address_country: addressCountry.trim().toUpperCase().slice(0, 2),
      });
      setPendingAuth({ token: data.access_token, user: data.user, refreshToken: data.refresh_token });
      toast.success('Account created! Now choose a package.');
      setStep('pricing');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  const currentStepIndex = stepOrder.indexOf(step);

  return (
    <div className="min-h-screen flex flex-col items-center py-10 sm:py-12 px-4 bg-gradient-to-br from-slate-50 via-blue-50/30 to-purple-50/20 dark:from-gray-950 dark:via-gray-900 dark:to-slate-900 relative overflow-x-hidden">
      {/* Floating orbs */}
      <div className="floating-orb floating-orb-1" />
      <div className="floating-orb floating-orb-2" />
      <div className="floating-orb floating-orb-3" />

      {/* Grid pattern */}
      <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(0,0,0,0.02)_1px,transparent_1px),linear-gradient(to_bottom,rgba(0,0,0,0.02)_1px,transparent_1px)] bg-[size:4rem_4rem] dark:bg-[linear-gradient(to_right,rgba(255,255,255,0.02)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.02)_1px,transparent_1px)]" />

      {/* Floating 3D elements */}
      <motion.div
        animate={{ y: [-10, 10, -10], rotate: [0, 5, 0] }}
        transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }}
        className="absolute top-[18%] right-[12%] hidden lg:block"
      >
        <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-primary-400/20 to-purple-400/20 dark:from-primary-400/10 dark:to-purple-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 flex items-center justify-center shadow-xl" style={{ transform: 'perspective(800px) rotateY(-15deg) rotateX(10deg)' }}>
          <Zap className="w-6 h-6 text-primary-500/60 dark:text-primary-400/40" />
        </div>
      </motion.div>

      <motion.div
        animate={{ y: [8, -12, 8], rotate: [0, -6, 0] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut', delay: 1 }}
        className="absolute bottom-[25%] left-[10%] hidden lg:block"
      >
        <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-emerald-400/20 to-cyan-400/20 dark:from-emerald-400/10 dark:to-cyan-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 flex items-center justify-center shadow-xl" style={{ transform: 'perspective(800px) rotateY(15deg) rotateX(-10deg)' }}>
          <Shield className="w-5 h-5 text-emerald-500/60 dark:text-emerald-400/40" />
        </div>
      </motion.div>

      <motion.button
        whileHover={{ scale: 1.1 }}
        whileTap={{ scale: 0.9 }}
        onClick={toggleTheme}
        className="absolute top-5 right-5 p-2.5 text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-white rounded-xl bg-white/60 dark:bg-gray-800/60 backdrop-blur-sm border border-gray-200/40 dark:border-gray-700/40 transition-colors z-10 shadow-sm"
        title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
      >
        {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
      </motion.button>

      <div
        className={`w-full relative z-10 ${
          step === 'pricing' ? 'max-w-[1920px] px-4 sm:px-6 lg:px-8' : step === 'register' ? 'max-w-xl' : 'max-w-md'
        }`}
      >
        {/* Logo */}
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.4 }}
          className="flex items-center justify-center gap-3 mb-6"
        >
          <div className="relative">
            <div className="flex items-center justify-center w-14 h-14 bg-gradient-to-br from-primary-500 to-primary-700 rounded-2xl shadow-xl shadow-primary-500/30">
              <Bot className="w-8 h-8 text-white" />
            </div>
            <div className="absolute -top-1 -right-1 w-4 h-4 bg-emerald-400 rounded-full border-[3px] border-white dark:border-gray-900 animate-pulse-soft" />
          </div>
          <div>
            <h1 className="text-2xl font-bold bg-gradient-to-r from-gray-900 to-gray-600 dark:from-white dark:to-gray-300 bg-clip-text text-transparent">AI Caller</h1>
            <p className="text-xs text-gray-400 uppercase tracking-[0.2em] font-semibold">Enterprise Platform</p>
          </div>
        </motion.div>

        {/* Progress bar */}
        <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }} className="flex items-center justify-center gap-2 mb-6">
          {stepOrder.map((s, i) => (
            <div key={s} className="flex items-center gap-2">
              <div className={`w-2.5 h-2.5 rounded-full transition-all duration-300 ${i <= currentStepIndex ? 'bg-primary-500 scale-110' : 'bg-gray-300 dark:bg-gray-600'}`} />
              {i < stepOrder.length - 1 && <div className={`w-8 h-0.5 transition-all duration-300 ${i < currentStepIndex ? 'bg-primary-500' : 'bg-gray-200 dark:bg-gray-700'}`} />}
            </div>
          ))}
        </motion.div>

        <AnimatePresence mode="wait">
          {/* Step 1: Register */}
          {step === 'register' && (
            <motion.div key="register" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} transition={{ duration: 0.3 }}
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8 max-w-xl w-full mx-auto">
              <h2 className="text-xl font-semibold text-gray-900 mb-1">Create your account</h2>
              <p className="text-sm text-gray-500 mb-6">Start automating your cold calls today</p>

              <form onSubmit={handleRegister} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Full Name</label>
                  <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} className="input-field" placeholder="John Doe" required />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Email</label>
                  <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="input-field" placeholder="you@company.com" required />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Password</label>
                  <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="input-field" placeholder="Minimum 8 characters" required minLength={8} />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Phone number</label>
                  <input
                    type="tel"
                    inputMode="numeric"
                    autoComplete="tel-national"
                    value={contactPhone}
                    onChange={(e) => setContactPhone(sanitizePhoneDigits(e.target.value))}
                    className="input-field"
                    placeholder="15551234567 (digits only)"
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Street address</label>
                  <input type="text" value={addressLine1} onChange={(e) => setAddressLine1(e.target.value)} className="input-field" placeholder="123 Main St, Suite 100" required />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">City</label>
                    <input
                      type="text"
                      inputMode="text"
                      autoComplete="address-level2"
                      value={addressCity}
                      onChange={(e) => setAddressCity(sanitizePlaceText(e.target.value))}
                      className="input-field"
                      placeholder="Letters only"
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">State / province</label>
                    <input
                      type="text"
                      inputMode="text"
                      autoComplete="address-level1"
                      value={addressState}
                      onChange={(e) => setAddressState(sanitizePlaceText(e.target.value))}
                      className="input-field"
                      placeholder="Letters only"
                      required
                    />
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">ZIP / postal code</label>
                    <input type="text" value={addressPostal} onChange={(e) => setAddressPostal(e.target.value)} className="input-field" required />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1.5">Country</label>
                    <select
                      value={addressCountry}
                      onChange={(e) => setAddressCountry(e.target.value)}
                      className="input-field"
                      required
                    >
                      {countryOptions.map(({ code, name }) => (
                        <option key={code} value={code}>
                          {name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <motion.button whileHover={{ scale: 1.01 }} whileTap={{ scale: 0.99 }} type="submit" disabled={loading} className="btn-primary w-full">
                  {loading ? 'Sending verification code...' : 'Continue'}
                </motion.button>
              </form>

              <p className="mt-6 text-center text-sm text-gray-500">
                Already have an account?{' '}
                <Link to="/login" className="text-primary-600 hover:text-primary-700 font-semibold transition-colors">Sign in</Link>
              </p>
            </motion.div>
          )}

          {/* Step 2: Verify Code */}
          {step === 'verify' && (
            <motion.div key="verify" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} transition={{ duration: 0.3 }}
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8">
              <div className="mb-6 flex justify-start">
                <button
                  type="button"
                  onClick={goToPreviousStep}
                  className="btn-secondary inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm"
                >
                  <ChevronLeft className="h-4 w-4 shrink-0" />
                  Previous
                </button>
              </div>
              <motion.div initial={{ scale: 0.8 }} animate={{ scale: 1 }} className="flex items-center justify-center w-16 h-16 bg-gradient-to-br from-green-100 to-emerald-50 dark:from-green-900/30 dark:to-emerald-800/20 rounded-2xl mx-auto mb-4">
                <Mail className="w-8 h-8 text-green-600" />
              </motion.div>
              <h2 className="text-xl font-semibold text-gray-900 mb-1 text-center">Verify your email</h2>
              <p className="text-sm text-gray-500 mb-6 text-center">
                We sent a verification code to <strong>{email}</strong>
              </p>
              <form onSubmit={handleVerifyCode} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Verification Code</label>
                  <input type="text" value={verificationCode} onChange={(e) => setVerificationCode(e.target.value.replace(/\D/g, '').slice(0, 6))} className="input-field text-center text-2xl tracking-widest font-mono" placeholder="000000" maxLength={6} required />
                </div>
                <motion.button whileHover={{ scale: 1.01 }} whileTap={{ scale: 0.99 }} type="submit" disabled={loading} className="btn-primary w-full">
                  {loading ? 'Verifying...' : 'Verify Email'}
                </motion.button>
                <button type="button" onClick={handleResendCode} disabled={sendingCode} className="btn-secondary w-full">
                  {sendingCode ? (<><Loader2 className="w-4 h-4 animate-spin inline mr-2" />Sending...</>) : 'Resend Code'}
                </button>
              </form>
            </motion.div>
          )}

          {/* Step 4: Pricing */}
          {step === 'pricing' && (
            <motion.div key="pricing" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} transition={{ duration: 0.3 }}
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8">
              <div className="mb-6 flex justify-start">
                <button
                  type="button"
                  onClick={goToPreviousStep}
                  className="btn-secondary inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm"
                >
                  <ChevronLeft className="h-4 w-4 shrink-0" />
                  Previous
                </button>
              </div>
              <h2 className="text-xl font-semibold text-gray-900 mb-1 text-center">Choose your package</h2>
              <p className="text-sm text-gray-500 mb-6 text-center">Select the package that fits your needs</p>

              <div
                className={`mx-auto grid w-full max-w-[1920px] items-stretch gap-5 px-0 md:gap-6 lg:gap-8 ${
                  plans.length >= 4
                    ? 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4'
                    : plans.length === 3
                      ? 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
                      : plans.length === 2
                        ? 'grid-cols-1 sm:grid-cols-2'
                        : 'grid-cols-1 mx-auto w-full max-w-[720px]'
                }`}
              >
                {plansLoading && (
                  <div className="col-span-full text-center py-8 text-gray-500">
                    Loading packages...
                  </div>
                )}
                {!plansLoading && plans.length === 0 && (
                  <div className="col-span-full rounded-xl border border-amber-200/80 bg-amber-50/60 dark:border-amber-900/50 dark:bg-amber-950/25 px-4 py-6 text-center text-sm text-amber-950 dark:text-amber-100">
                    {plansError ? (
                      <>
                        <p className="font-medium">Packages could not be loaded.</p>
                        <p className="mt-1 text-amber-900/90 dark:text-amber-200/90">{plansError}</p>
                        <p className="mt-2 text-xs text-amber-800/80 dark:text-amber-300/80">
                          Check that the API is running and <code className="rounded bg-white/60 px-1 dark:bg-black/30">VITE_API_URL</code> points to it, then use Previous and continue again to retry.
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="font-medium">No paid packages are available.</p>
                        <p className="mt-1 text-amber-900/90 dark:text-amber-200/90">
                          Add at least one <strong>active</strong> package in Admin → Packages (the free tier is not shown here).
                        </p>
                      </>
                    )}
                  </div>
                )}
                {!plansLoading && plans.map((plan, i) => (
                  <motion.div
                    key={plan.id}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.06 }}
                    className="min-w-0 h-full"
                  >
                    <PackagePickCard
                      plan={plan}
                      onSelect={() => activateAuthAndNavigate(`/checkout?plan=${plan.id}`)}
                    />
                  </motion.div>
                ))}
              </div>

              <div className="mt-6 pt-4 border-t border-gray-200/60 dark:border-gray-700/40 text-center">
                <p className="text-xs text-gray-400 dark:text-gray-500">
                  A subscription is required to access the platform
                </p>
              </div>
            </motion.div>
          )}

          {/* Step 3: Company Info */}
          {step === 'company-info' && (
            <motion.div key="company" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} transition={{ duration: 0.3 }}
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8">
              <div className="mb-6 flex justify-start">
                <button
                  type="button"
                  onClick={goToPreviousStep}
                  className="btn-secondary inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm"
                >
                  <ChevronLeft className="h-4 w-4 shrink-0" />
                  Previous
                </button>
              </div>
              <h2 className="text-xl font-semibold text-gray-900 mb-1">Company Information</h2>
              <p className="text-sm text-gray-500 mb-6">Tell us about your company</p>

              <form onSubmit={handleCompleteRegistration} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Company Name *</label>
                  <input type="text" value={companyName} onChange={(e) => setCompanyName(e.target.value)} className="input-field" placeholder="Acme Corp" required />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Agent Name</label>
                  <input type="text" value={agentName} onChange={(e) => setAgentName(e.target.value)} className="input-field" placeholder="e.g. Sarah — AI will say 'Hi, this is Sarah from Acme Corp'" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Company Description</label>
                  <textarea value={companyDescription} onChange={(e) => setCompanyDescription(e.target.value)} className="input-field" placeholder="What does your company do?" rows={4} />
                </div>
                <motion.button whileHover={{ scale: 1.01 }} whileTap={{ scale: 0.99 }} type="submit" disabled={loading} className="btn-primary w-full flex items-center justify-center gap-2">
                  {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                  {loading ? 'Creating account...' : 'Continue'}
                  <ChevronRight className="w-4 h-4" />
                </motion.button>
              </form>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Trust badges */}
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.5 }} className="flex items-center justify-center gap-6 mt-6 text-[11px] text-gray-400 dark:text-gray-600">
          <span className="flex items-center gap-1"><div className="w-1.5 h-1.5 rounded-full bg-emerald-400" />256-bit SSL</span>
          <span className="flex items-center gap-1"><div className="w-1.5 h-1.5 rounded-full bg-primary-400" />Enterprise Grade</span>
          <span className="flex items-center gap-1"><div className="w-1.5 h-1.5 rounded-full bg-purple-400" />SOC 2</span>
        </motion.div>
      </div>
    </div>
  );
}
