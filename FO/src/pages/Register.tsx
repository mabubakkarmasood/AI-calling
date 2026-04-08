import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Bot, Mail, CheckCircle, Loader2, Phone, FileText, ChevronLeft, ChevronRight, Sun, Moon, Zap, Shield, Tag } from 'lucide-react';
import toast from 'react-hot-toast';
import { authApi, billingApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { useThemeStore } from '../store/themeStore';

type Step = 'register' | 'verify' | 'pricing' | 'company-info';
interface PlanDisplay {
  id: string;
  name: string;
  price: number;
  listPrice?: number;
  calls: number;
  docs: number;
  features: string[];
  popular?: boolean;
  promotions?: { id: string; name: string; description?: string | null; starts_at: string | null; ends_at: string | null }[];
}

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
  const [loading, setLoading] = useState(false);
  const [sendingCode, setSendingCode] = useState(false);
  const [plans, setPlans] = useState<PlanDisplay[]>([]);
  const [plansLoading, setPlansLoading] = useState(false);
  const [pendingAuth, setPendingAuth] = useState<{ token: string; user: any } | null>(null);
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const { theme, toggleTheme } = useThemeStore();

  const activateAuthAndNavigate = (path: string) => {
    if (pendingAuth) {
      setAuth(pendingAuth.token, pendingAuth.user);
    }
    navigate(path);
  };

  useEffect(() => {
    const loadPlans = async () => {
      setPlansLoading(true);
      try {
        const { data } = await billingApi.getPlans();
        const plansData = data?.plans || {};
        const list: PlanDisplay[] = Object.entries(plansData).map(([slug, p]: [string, any]) => {
          const eff = p.price_monthly ?? 0;
          const reg = p.regular_price_monthly ?? eff;
          return {
            id: slug,
            name: p.name || slug,
            price: eff,
            listPrice: reg > eff + 0.001 ? reg : undefined,
            calls: p.max_calls_per_month ?? 0,
            docs: p.max_documents ?? 0,
            features: Array.isArray(p.features) ? p.features : [],
            popular: slug.toLowerCase() === 'pro',
            promotions: Array.isArray(p.promotions) ? p.promotions : [],
          };
        });
        if (!list.some((p) => p.id === 'free')) {
          list.unshift({
            id: 'free',
            name: 'Free',
            price: 0,
            calls: 0,
            docs: 0,
            features: ['No calls', 'No documents', 'Basic features'],
            promotions: [],
          });
        }
        const sorted = list.sort((a, b) => a.price - b.price);
        setPlans(sorted);
      } catch {
        // Keep registration usable even if billing/plans fails.
        const fallback: PlanDisplay[] = [
          { id: 'free', name: 'Free', price: 0, calls: 0, docs: 0, features: ['No calls', 'No documents', 'Basic features'], promotions: [] },
        ];
        setPlans(fallback);
      } finally {
        setPlansLoading(false);
      }
    };
    loadPlans();
  }, []);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 8) {
      toast.error('Password must be at least 8 characters');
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



  const handleCompleteRegistration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyName.trim()) {
      toast.error('Company name is required');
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
      });
      setPendingAuth({ token: data.access_token, user: data.user });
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
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 via-blue-50/30 to-purple-50/20 dark:from-gray-950 dark:via-gray-900 dark:to-slate-900 p-4 relative overflow-hidden">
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

      <div className={`w-full relative z-10 ${step === 'pricing' ? 'max-w-5xl' : 'max-w-md'}`}>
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
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8">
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
              <h2 className="text-xl font-semibold text-gray-900 mb-1 text-center">Choose your package</h2>
              <p className="text-sm text-gray-500 mb-6 text-center">Select the package that fits your needs</p>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {plansLoading && (
                  <div className="col-span-full text-center py-8 text-gray-500">
                    Loading packages...
                  </div>
                )}
                {!plansLoading && plans.map((plan, i) => (
                  <motion.div
                    key={plan.id}
                    initial={{ opacity: 0, y: 16 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.08 }}
                    whileHover={{ y: -4 }}
                    className={`p-5 border-2 rounded-2xl text-left transition-all flex flex-col relative ${
                      plan.popular
                        ? 'border-primary-500 bg-primary-50/80 dark:bg-primary-900/20 shadow-lg shadow-primary-500/10'
                        : 'border-gray-200/80 dark:border-gray-700/60 hover:border-primary-300 hover:bg-gray-50/80'
                    }`}
                  >
                    {plan.popular && (
                      <div className="absolute -top-3 left-1/2 -translate-x-1/2 px-3 py-0.5 bg-gradient-to-r from-primary-500 to-purple-500 text-white text-[10px] font-bold uppercase tracking-wider rounded-full">
                        Popular
                      </div>
                    )}
                    <div className="flex items-center justify-between mb-3">
                      <h3 className="font-bold text-gray-900 dark:text-white">{plan.name}</h3>
                    </div>
                    {plan.promotions && plan.promotions.length > 0 && (
                      <div className="mb-3 space-y-1">
                        {plan.promotions.map((pr) => (
                          <div key={pr.id} className="rounded-lg border border-rose-200/80 dark:border-rose-800/50 bg-rose-50/90 dark:bg-rose-950/25 px-2 py-1.5">
                            <div className="flex items-center gap-1 text-[11px] font-semibold text-rose-800 dark:text-rose-200">
                              <Tag className="w-3 h-3 shrink-0" /> {pr.name}
                            </div>
                            {pr.starts_at && pr.ends_at && (
                              <p className="text-[10px] text-rose-600/90 dark:text-rose-400/90 mt-0.5">
                                {new Date(pr.starts_at).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })} –{' '}
                                {new Date(pr.ends_at).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="mb-4 flex flex-col gap-2">
                      {plan.listPrice != null && (
                        <div className="flex flex-col gap-0">
                          <span className="text-[10px] font-medium uppercase tracking-wide text-gray-400 dark:text-gray-500">List price</span>
                          <span className="text-lg font-semibold text-gray-400 dark:text-gray-500 opacity-75">
                            <span className="line-through decoration-2">${plan.listPrice.toFixed(2)}</span>
                            <span className="text-sm font-normal text-gray-400 dark:text-gray-500 ml-0.5">/month</span>
                          </span>
                        </div>
                      )}
                      <div className="flex flex-col gap-0">
                        {plan.listPrice != null && (
                          <span className="text-[10px] font-semibold uppercase tracking-wide text-emerald-600 dark:text-emerald-400">
                            Promo price
                          </span>
                        )}
                        <span
                          className={`text-2xl font-bold tabular-nums ${
                            plan.listPrice != null ? 'text-emerald-600 dark:text-emerald-400' : 'text-gray-900 dark:text-white'
                          }`}
                        >
                          {plan.price === 0 ? 'Free' : `$${plan.price.toFixed(2)}`}
                          {plan.price > 0 && <span className="text-sm font-normal text-gray-500 dark:text-gray-400">/month</span>}
                        </span>
                      </div>
                    </div>
                    <div className="space-y-2 mb-4">
                      <div className="flex items-center gap-2 text-sm">
                        <Phone className="w-4 h-4 text-gray-500 flex-shrink-0" />
                        <span>{plan.calls === 0 ? 'No calls' : plan.calls >= 1000 ? `${(plan.calls / 1000).toFixed(1)}K calls/mo` : `${plan.calls} calls/mo`}</span>
                      </div>
                      <div className="flex items-center gap-2 text-sm">
                        <FileText className="w-4 h-4 text-gray-500 flex-shrink-0" />
                        <span>{plan.docs === 0 ? 'No documents' : `${plan.docs} documents`}</span>
                      </div>
                    </div>
                    <ul className="space-y-1.5 flex-1">
                      {plan.features.map((f, j) => (
                        <li key={`${plan.id}-${j}`} className="text-xs text-gray-600 flex items-start gap-1.5">
                          <CheckCircle className="w-3.5 h-3.5 text-green-500 flex-shrink-0 mt-0.5" />
                          {f}
                        </li>
                      ))}
                    </ul>
                    <div className="mt-4 pt-3 border-t border-gray-200/60 dark:border-gray-700/40">
                      {plan.id === 'free' ? (
                        <motion.button
                          whileHover={{ scale: 1.02 }}
                          whileTap={{ scale: 0.98 }}
                          type="button"
                          onClick={() => activateAuthAndNavigate('/')}
                          className="w-full py-2.5 rounded-xl text-sm font-semibold bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-200 hover:bg-gray-200 dark:hover:bg-gray-600 transition-colors"
                        >
                          Start Free
                        </motion.button>
                      ) : (
                        <motion.button
                          whileHover={{ scale: 1.02 }}
                          whileTap={{ scale: 0.98 }}
                          type="button"
                          onClick={() => activateAuthAndNavigate(`/checkout?plan=${plan.id}`)}
                          className="w-full py-2.5 rounded-xl text-sm font-semibold bg-gradient-to-r from-primary-500 to-primary-600 text-white hover:from-primary-600 hover:to-primary-700 shadow-md shadow-primary-500/20 transition-all"
                        >
                          Buy Package
                        </motion.button>
                      )}
                    </div>
                  </motion.div>
                ))}
              </div>

              <div className="mt-6 pt-4 border-t border-gray-200/60 dark:border-gray-700/40 text-center">
                <button
                  type="button"
                  onClick={() => activateAuthAndNavigate('/')}
                  className="text-sm text-gray-500 hover:text-primary-600 dark:text-gray-400 dark:hover:text-primary-400 transition-colors"
                >
                  Skip — continue with Free plan
                </button>
              </div>
            </motion.div>
          )}

          {/* Step 3: Company Info */}
          {step === 'company-info' && (
            <motion.div key="company" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} transition={{ duration: 0.3 }}
              className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8">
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
                <div className="flex gap-3">
                  <button type="button" onClick={() => setStep('verify')} className="btn-secondary flex-1 flex items-center justify-center gap-2">
                    <ChevronLeft className="w-4 h-4" /> Previous
                  </button>
                  <motion.button whileHover={{ scale: 1.01 }} whileTap={{ scale: 0.99 }} type="submit" disabled={loading} className="btn-primary flex-1 flex items-center justify-center gap-2">
                    {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                    {loading ? 'Creating account...' : 'Continue'}
                    <ChevronRight className="w-4 h-4" />
                  </motion.button>
                </div>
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
