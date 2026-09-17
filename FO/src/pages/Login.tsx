import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Bot, Eye, EyeOff, Mail, Sun, Moon, Phone, Zap, BarChart3 } from 'lucide-react';
import toast from 'react-hot-toast';
import { authApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { requiresPackageSelection } from '../utils/subscriptionAccess';
import { useThemeStore } from '../store/themeStore';

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [verificationCode, setVerificationCode] = useState('');
  const [verifying, setVerifying] = useState(false);
  const navigate = useNavigate();
  const setAuth = useAuthStore((s) => s.setAuth);
  const { theme, toggleTheme } = useThemeStore();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { data } = await authApi.login({ email, password });
      if (!data?.access_token || !data?.user) {
        throw new Error('Invalid response from server');
      }
      setAuth(data.access_token, data.user, data.refresh_token);
      toast.success('Welcome back!');
      if (requiresPackageSelection(data.user)) {
        navigate('/onboarding', { replace: true });
      } else {
        navigate('/app', { replace: true });
      }
    } catch (err: any) {
      const isTimeout = err.code === 'ECONNABORTED' || err.message?.includes('timeout');
      const detail = err.response?.data?.detail || err.message || '';
      if (err.response?.status === 403 && String(detail).includes('Email not verified')) {
        setNeedsVerification(true);
        toast.success('Verification code sent to your email. Please verify to continue.');
      } else if (isTimeout) {
        toast.error('Server not responding. Check: 1) Backend running (uvicorn on port 8000) 2) Restart frontend after .env change 3) Open http://127.0.0.1:8000/health in browser');
      } else {
        const msg =
          String(detail) === 'Invalid email or password'
            ? 'Invalid email or password — the server cannot tell which is wrong. Check the email and the password you set at signup.'
            : detail || 'Login failed';
        toast.error(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyAndLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setVerifying(true);
    try {
      await authApi.verifyCode(email, verificationCode);
      toast.success('Email verified!');
      const { data } = await authApi.login({ email, password });
      if (!data?.access_token || !data?.user) {
        throw new Error('Invalid response from server');
      }
      setAuth(data.access_token, data.user, data.refresh_token);
      toast.success('Welcome back!');
      if (requiresPackageSelection(data.user)) {
        navigate('/onboarding', { replace: true });
      } else {
        navigate('/app', { replace: true });
      }
    } catch (err: any) {
      toast.error(err.response?.data?.detail || err.message || 'Invalid code or login failed');
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 via-blue-50/30 to-purple-50/20 dark:from-gray-950 dark:via-gray-900 dark:to-slate-900 p-4 relative overflow-hidden">
      {/* Animated floating orbs */}
      <div className="floating-orb floating-orb-1" />
      <div className="floating-orb floating-orb-2" />
      <div className="floating-orb floating-orb-3" />

      {/* Floating 3D decorative elements */}
      <motion.div
        animate={{ y: [-10, 10, -10], rotate: [0, 5, 0] }}
        transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }}
        className="absolute top-[15%] right-[15%] hidden lg:block"
      >
        <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-primary-400/20 to-purple-400/20 dark:from-primary-400/10 dark:to-purple-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 flex items-center justify-center shadow-xl" style={{ transform: 'perspective(800px) rotateY(-15deg) rotateX(10deg)' }}>
          <Phone className="w-7 h-7 text-primary-500/60 dark:text-primary-400/40" />
        </div>
      </motion.div>

      <motion.div
        animate={{ y: [10, -15, 10], rotate: [0, -8, 0] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut', delay: 1 }}
        className="absolute bottom-[20%] left-[12%] hidden lg:block"
      >
        <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-emerald-400/20 to-cyan-400/20 dark:from-emerald-400/10 dark:to-cyan-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 flex items-center justify-center shadow-xl" style={{ transform: 'perspective(800px) rotateY(15deg) rotateX(-10deg)' }}>
          <Zap className="w-6 h-6 text-emerald-500/60 dark:text-emerald-400/40" />
        </div>
      </motion.div>

      <motion.div
        animate={{ y: [-8, 12, -8], rotate: [0, 10, 0] }}
        transition={{ duration: 8, repeat: Infinity, ease: 'easeInOut', delay: 2 }}
        className="absolute top-[35%] left-[8%] hidden lg:block"
      >
        <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-amber-400/20 to-orange-400/20 dark:from-amber-400/10 dark:to-orange-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 flex items-center justify-center shadow-xl" style={{ transform: 'perspective(800px) rotateY(20deg) rotateX(5deg)' }}>
          <BarChart3 className="w-5 h-5 text-amber-500/60 dark:text-amber-400/40" />
        </div>
      </motion.div>

      <motion.div
        animate={{ y: [5, -10, 5] }}
        transition={{ duration: 5, repeat: Infinity, ease: 'easeInOut', delay: 0.5 }}
        className="absolute bottom-[30%] right-[10%] hidden lg:block"
      >
        <div className="w-10 h-10 rounded-full bg-gradient-to-br from-pink-400/20 to-rose-400/20 dark:from-pink-400/10 dark:to-rose-400/10 backdrop-blur-sm border border-white/30 dark:border-white/10 shadow-xl" />
      </motion.div>

      {/* Grid pattern overlay */}
      <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(0,0,0,0.02)_1px,transparent_1px),linear-gradient(to_bottom,rgba(0,0,0,0.02)_1px,transparent_1px)] bg-[size:4rem_4rem] dark:bg-[linear-gradient(to_right,rgba(255,255,255,0.02)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.02)_1px,transparent_1px)]" />

      {/* Theme toggle */}
      <motion.button
        whileHover={{ scale: 1.1 }}
        whileTap={{ scale: 0.9 }}
        onClick={toggleTheme}
        className="absolute top-5 right-5 p-2.5 text-gray-400 hover:text-gray-600 dark:text-gray-500 dark:hover:text-white rounded-xl bg-white/60 dark:bg-gray-800/60 backdrop-blur-sm border border-gray-200/40 dark:border-gray-700/40 transition-colors z-10 shadow-sm"
        title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
      >
        {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
      </motion.button>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: 'easeOut' }}
        className="w-full max-w-md relative z-10"
      >
        {/* Logo */}
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.1, duration: 0.4 }}
          className="flex items-center justify-center gap-3 mb-8"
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

        {/* Login Card */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2, duration: 0.5 }}
          className="bg-white/80 dark:bg-gray-800/80 backdrop-blur-xl rounded-2xl shadow-xl shadow-gray-200/50 dark:shadow-black/20 border border-gray-200/60 dark:border-gray-700/60 p-8"
        >
          {!needsVerification ? (
            <>
              <h2 className="text-xl font-semibold text-gray-900 mb-1">Sign in</h2>
              <p className="text-sm text-gray-500 mb-6">Enter your credentials to access your account</p>

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Email</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="input-field"
                    placeholder="you@company.com"
                    required
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">Password</label>
                    <Link
                      to="/forgot-password"
                      className="text-sm text-primary-600 hover:text-primary-700 dark:text-primary-400 dark:hover:text-primary-300 font-medium transition-colors"
                    >
                      Forgot password?
                    </Link>
                  </div>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="input-field pr-10"
                      placeholder="Enter your password"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <motion.button
                  whileHover={{ scale: 1.01 }}
                  whileTap={{ scale: 0.99 }}
                  type="submit"
                  disabled={loading}
                  className="btn-primary w-full"
                >
                  {loading ? (
                    <span className="flex items-center justify-center gap-2">
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      Signing in...
                    </span>
                  ) : (
                    'Sign in'
                  )}
                </motion.button>
              </form>
            </>
          ) : (
            <>
              <motion.div
                initial={{ scale: 0.8, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                className="flex items-center justify-center w-16 h-16 bg-gradient-to-br from-amber-100 to-amber-50 dark:from-amber-900/30 dark:to-amber-800/20 rounded-2xl mx-auto mb-4"
              >
                <Mail className="w-8 h-8 text-amber-600" />
              </motion.div>
              <h2 className="text-xl font-semibold text-gray-900 mb-1 text-center">Verify your email</h2>
              <p className="text-sm text-gray-500 mb-6 text-center">
                We sent a verification code to <strong>{email}</strong>
                <br />
                <span className="text-xs text-amber-600 mt-1 block">Check your inbox or server logs (if SMTP not configured)</span>
              </p>

              <form onSubmit={handleVerifyAndLogin} className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1.5">Verification Code</label>
                  <input
                    type="text"
                    value={verificationCode}
                    onChange={(e) => setVerificationCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    className="input-field text-center text-2xl tracking-widest font-mono"
                    placeholder="000000"
                    maxLength={6}
                    required
                  />
                </div>

                <motion.button whileHover={{ scale: 1.01 }} whileTap={{ scale: 0.99 }} type="submit" disabled={verifying} className="btn-primary w-full">
                  {verifying ? 'Verifying...' : 'Verify & Sign in'}
                </motion.button>

                <button
                  type="button"
                  onClick={() => setNeedsVerification(false)}
                  className="btn-secondary w-full"
                >
                  Back to login
                </button>
              </form>
            </>
          )}

          <p className="mt-6 text-center text-sm text-gray-500">
            Don't have an account?{' '}
            <Link to="/register" className="text-primary-600 hover:text-primary-700 font-semibold transition-colors">
              Sign up
            </Link>
          </p>
        </motion.div>

        {/* Trust badges */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.6 }}
          className="flex items-center justify-center gap-6 mt-6 text-[11px] text-gray-400 dark:text-gray-600"
        >
          <span className="flex items-center gap-1">
            <div className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            256-bit SSL
          </span>
          <span className="flex items-center gap-1">
            <div className="w-1.5 h-1.5 rounded-full bg-primary-400" />
            Enterprise Grade
          </span>
          <span className="flex items-center gap-1">
            <div className="w-1.5 h-1.5 rounded-full bg-purple-400" />
            SOC 2
          </span>
        </motion.div>
      </motion.div>
    </div>
  );
}
