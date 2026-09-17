import { AnimatePresence, motion } from 'framer-motion';
import { BookOpen, Copy, X } from 'lucide-react';
import type { ReactNode } from 'react';
import toast from 'react-hot-toast';

export interface WhatsAppSetupGuideProps {
  open: boolean;
  onClose: () => void;
  webhookUrl: string;
  webhookVerifyToken: string;
  embedTemplateName: string;
  embedTemplateLanguage: string;
  embedTemplateBody: string;
}

function CopyBlock({ label, value }: { label: string; value: string }) {
  const copy = () => {
    if (!value) return;
    navigator.clipboard.writeText(value).then(
      () => toast.success('Copied'),
      () => toast.error('Copy failed'),
    );
  };

  return (
    <div>
      <p className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">{label}</p>
      <div className="flex gap-2">
        <code className="flex-1 block p-2 text-xs bg-gray-100 dark:bg-gray-900 rounded-lg font-mono break-all">
          {value || '—'}
        </code>
        {value && (
          <button
            type="button"
            onClick={copy}
            className="shrink-0 p-2 rounded-lg border border-gray-200 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700"
            aria-label={`Copy ${label}`}
          >
            <Copy className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className="flex-shrink-0 w-7 h-7 rounded-full bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-300 text-sm font-semibold flex items-center justify-center">
        {n}
      </span>
      <div className="flex-1 min-w-0 pb-5 border-b border-gray-100 dark:border-gray-700 last:border-0 last:pb-0">
        <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-1">{title}</h4>
        <div className="text-sm text-gray-600 dark:text-gray-400 space-y-2">{children}</div>
      </div>
    </li>
  );
}

export default function WhatsAppSetupGuideModal({
  open,
  onClose,
  webhookUrl,
  webhookVerifyToken,
  embedTemplateName,
  embedTemplateLanguage,
  embedTemplateBody,
}: WhatsAppSetupGuideProps) {
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <motion.button
            type="button"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="absolute inset-0 bg-black/40 backdrop-blur-sm"
            aria-label="Close guide"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.97, y: 8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: 8 }}
            transition={{ duration: 0.15 }}
            className="relative bg-white dark:bg-gray-800 rounded-2xl shadow-2xl max-w-2xl w-full max-h-[min(90vh,52rem)] flex flex-col"
          >
            <div className="flex items-start gap-3 p-5 border-b border-gray-200 dark:border-gray-700">
              <div className="p-2 rounded-xl bg-green-100 dark:bg-green-900/30 text-green-600">
                <BookOpen className="w-5 h-5" />
              </div>
              <div className="flex-1 min-w-0">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">WhatsApp setup guide</h3>
                <p className="text-sm text-gray-500 mt-0.5">
                  Connect Meta WhatsApp Cloud API to this chat agent — from app setup through live messaging.
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 rounded-lg"
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <ol className="flex-1 overflow-y-auto p-5 space-y-0 list-none">
              <Step n={1} title="Create or open your Meta app">
                <p>
                  Go to{' '}
                  <a href="https://developers.facebook.com" target="_blank" rel="noreferrer" className="text-primary-600 underline">
                    developers.facebook.com
                  </a>
                  , open your app (or create one), and add the <strong>WhatsApp</strong> product.
                </p>
                <p>In <strong>WhatsApp → API Setup</strong>, note your <strong>Phone number ID</strong> and <strong>WhatsApp Business Account ID</strong>.</p>
              </Step>

              <Step n={2} title="Complete business verification">
                <p>
                  In{' '}
                  <a href="https://business.facebook.com/settings" target="_blank" rel="noreferrer" className="text-primary-600 underline">
                    business.facebook.com → Business Settings
                  </a>
                  , complete <strong>Business verification</strong> (Security Center). Required for production numbers and Live mode.
                </p>
              </Step>

              <Step n={3} title="Switch app to Live (when ready)">
                <p>
                  In Meta Developer, toggle your app from <strong>Development</strong> to <strong>Live</strong>.
                  Request <strong>Advanced Access</strong> for <code className="text-xs">whatsapp_business_messaging</code> and{' '}
                  <code className="text-xs">whatsapp_business_management</code> if prompted.
                </p>
                <p className="text-xs text-amber-700 dark:text-amber-300">
                  Development mode only allows messaging test numbers. Live mode allows real customers.
                </p>
              </Step>

              <Step n={4} title="Create a system user">
                <p>
                  <strong>Business Settings → Users → System users → Add</strong>
                </p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>Name: any label (e.g. <code className="text-xs">your-brand-whatsapp</code>)</li>
                  <li>Role: <strong>Admin</strong></li>
                </ul>
              </Step>

              <Step n={5} title="Assign assets to the system user">
                <p>Open the system user → <strong>Add assets</strong>:</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li><strong>WhatsApp accounts</strong> — your WABA → Full control</li>
                  <li><strong>Apps</strong> — your Meta app → Full control</li>
                </ul>
              </Step>

              <Step n={6} title="Generate a permanent access token">
                <p>On the system user → <strong>Generate token</strong>:</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li>Select your Meta app</li>
                  <li>Permissions: <code className="text-xs">whatsapp_business_management</code>, <code className="text-xs">whatsapp_business_messaging</code></li>
                  <li>Expiration: <strong>Never</strong> (if offered)</li>
                </ul>
                <p className="text-xs">Copy the token once — Meta will not show it again. Do not use Graph API Explorer short-lived user tokens.</p>
              </Step>

              <Step n={7} title="Save credentials in Khuruf">
                <p>Paste into this WhatsApp settings page:</p>
                <ul className="list-disc pl-5 space-y-1">
                  <li><strong>Phone Number ID</strong> — from API Setup</li>
                  <li><strong>Access Token</strong> — system user token from step 6</li>
                  <li><strong>Business Account ID</strong> — your WABA ID</li>
                </ul>
                <p>Enable WhatsApp, click <strong>Save configuration</strong>, then <strong>Test connection</strong>.</p>
              </Step>

              <Step n={8} title="Configure the webhook (AI auto-replies)">
                <p>In Meta Developer → <strong>WhatsApp → Configuration</strong>:</p>
                <CopyBlock label="Callback URL" value={webhookUrl} />
                <CopyBlock
                  label="Verify token (must match platform config — not your access token)"
                  value={webhookVerifyToken}
                />
                <p className="pt-1">
                  Click <strong>Verify and save</strong>, then <strong>Subscribe</strong> and enable the <strong>messages</strong> field.
                  Without subscribe, inbound replies never reach Khuruf.
                </p>
              </Step>

              <Step n={9} title="Create the website welcome template in Meta">
                <p>
                  <strong>WhatsApp Manager → Message templates → Create</strong> — one time per WhatsApp Business Account.
                  Use these exact values (must match Khuruf):
                </p>
                <CopyBlock label="Template name" value={embedTemplateName} />
                <CopyBlock label="Language" value={embedTemplateLanguage} />
                <p>Category: <strong>Utility</strong> · Wait until status is <strong>Approved</strong>.</p>
                <CopyBlock label="Message body" value={embedTemplateBody} />
                <p className="text-xs">
                  {'{{1}}'} is filled with your company name when someone starts from the website embed. After they reply on WhatsApp, AI chat works normally.
                </p>
              </Step>

              <Step n={10} title="Test end-to-end">
                <ul className="list-disc pl-5 space-y-1">
                  <li><strong>Direct WhatsApp:</strong> message your business number → AI should reply (webhook working).</li>
                  <li><strong>Website embed:</strong> enter a phone number on the chat widget WhatsApp tab → welcome template arrives → reply → AI responds.</li>
                  <li>Use <strong>Send test message</strong> below only for numbers that already messaged you (or within 24h).</li>
                </ul>
              </Step>
            </ol>

            <div className="p-4 border-t border-gray-200 dark:border-gray-700 flex justify-end">
              <button type="button" onClick={onClose} className="btn-primary">
                Done
              </button>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
