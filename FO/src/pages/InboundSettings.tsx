import { useState, useEffect } from 'react';
import {
  PhoneIncoming,
  Save,
  Loader2,
  Plus,
  Trash2,
  ToggleLeft,
  ToggleRight,
  Settings,
  MessageSquare,
  Workflow,
  Clock,
  Headphones,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { inboundApi } from '../services/api';
import { cn } from '../lib/utils';

interface IVROption {
  digit: string;
  label: string;
  prompt_type: string;
  action: 'ai_route' | 'live_agent';
}

const PROMPT_TYPES = [
  { value: 'general', label: 'General' },
  { value: 'sales', label: 'Sales' },
  { value: 'support', label: 'Support' },
  { value: 'billing', label: 'Billing' },
  { value: 'technical', label: 'Technical' },
];

export default function InboundSettings() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [mode, setMode] = useState('straight_ai');
  const [greeting, setGreeting] = useState('');
  const [prompt, setPrompt] = useState('');
  const [ivrOptions, setIvrOptions] = useState<IVROption[]>([]);
  const [afterHoursMsg, setAfterHoursMsg] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [liveTransferEnabled, setLiveTransferEnabled] = useState(false);
  const [liveTransferNumber, setLiveTransferNumber] = useState('');
  const [liveTransferLabel, setLiveTransferLabel] = useState('Live agent');

  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    try {
      const { data } = await inboundApi.getConfig();
      setEnabled(data.inbound_enabled ?? false);
      setMode(data.inbound_mode || 'straight_ai');
      setGreeting(data.inbound_greeting || '');
      setPrompt(data.inbound_prompt || '');
      setIvrOptions(
        (data.inbound_ivr_options || []).map((opt: IVROption) => ({
          ...opt,
          action: opt.action === 'live_agent' ? 'live_agent' : 'ai_route',
          prompt_type: opt.prompt_type || 'general',
        }))
      );
      setAfterHoursMsg(data.inbound_after_hours_message || '');
      setPhoneNumber(data.phone_number || '');
      setLiveTransferEnabled(data.inbound_live_transfer_enabled ?? false);
      setLiveTransferNumber(data.inbound_live_transfer_number || '');
      setLiveTransferLabel(data.inbound_live_transfer_label || 'Live agent');
    } catch {
      toast.error('Failed to load inbound config');
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async () => {
    const enableForSave =
      enabled ||
      Boolean(greeting.trim()) ||
      Boolean(prompt.trim()) ||
      (mode === 'ivr' && ivrOptions.length > 0);
    if (enableForSave && !enabled) {
      setEnabled(true);
    }
    setSaving(true);
    try {
      await inboundApi.updateConfig({
        inbound_enabled: enableForSave,
        inbound_mode: mode,
        inbound_greeting: greeting,
        inbound_prompt: prompt,
        inbound_ivr_options: mode === 'ivr' ? ivrOptions : undefined,
        inbound_after_hours_message: afterHoursMsg,
        inbound_live_transfer_enabled: liveTransferEnabled,
        inbound_live_transfer_number: liveTransferNumber,
        inbound_live_transfer_label: liveTransferLabel,
      });
      toast.success('Inbound settings saved');
    } catch {
      toast.error('Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const addIVROption = () => {
    const nextDigit = String(ivrOptions.length + 1);
    setIvrOptions([...ivrOptions, { digit: nextDigit, label: '', prompt_type: 'general', action: 'ai_route' }]);
  };

  const removeIVROption = (idx: number) => {
    setIvrOptions(ivrOptions.filter((_, i) => i !== idx));
  };

  const updateIVROption = (idx: number, field: keyof IVROption, value: string) => {
    setIvrOptions(ivrOptions.map((opt, i) => (i === idx ? { ...opt, [field]: value } : opt)));
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <div className="relative">
          <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
        </div>
        <p className="text-sm text-gray-400 animate-pulse">Loading...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-3">
            <PhoneIncoming className="w-7 h-7 text-primary-600" />
            Inbound Call Settings
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Configure how your AI agent handles incoming calls
          </p>
        </div>
        <button onClick={handleSave} disabled={saving} className="btn-primary flex items-center gap-2">
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          Save Settings
        </button>
      </div>

      {/* Phone number info */}
      {phoneNumber && (
        <div className="card bg-gradient-to-r from-primary-50 to-indigo-50 dark:from-primary-950/30 dark:to-indigo-950/30 border-primary-200 dark:border-primary-800">
          <div className="flex items-center gap-3">
            <PhoneIncoming className="w-5 h-5 text-primary-600" />
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-white">
                Your phone number: <span className="font-mono text-primary-600 dark:text-primary-400">{phoneNumber}</span>
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Calls to this number will be handled by your AI agent when inbound is enabled
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Enable/Disable toggle */}
      <div className="card">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Settings className="w-5 h-5 text-gray-400" />
              Inbound Calls
            </h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              Enable AI-powered answering for incoming calls to your number
            </p>
          </div>
          <button
            onClick={() => setEnabled(!enabled)}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all',
              enabled
                ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
                : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400'
            )}
          >
            {enabled ? <ToggleRight className="w-5 h-5" /> : <ToggleLeft className="w-5 h-5" />}
            {enabled ? 'Enabled' : 'Disabled'}
          </button>
        </div>
      </div>

      {/* Mode selector */}
      <div className="card">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-4">
          <Workflow className="w-5 h-5 text-gray-400" />
          Call Routing Mode
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <button
            onClick={() => setMode('straight_ai')}
            className={cn(
              'p-4 rounded-xl border-2 text-left transition-all',
              mode === 'straight_ai'
                ? 'border-primary-500 bg-primary-50 dark:bg-primary-950/30'
                : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600'
            )}
          >
            <div className="flex items-center gap-3 mb-2">
              <div className={cn('w-10 h-10 rounded-lg flex items-center justify-center', mode === 'straight_ai' ? 'bg-primary-100 dark:bg-primary-900/50' : 'bg-gray-100 dark:bg-gray-800')}>
                <MessageSquare className={cn('w-5 h-5', mode === 'straight_ai' ? 'text-primary-600' : 'text-gray-400')} />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900 dark:text-white">Straight to AI</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">Recommended</p>
              </div>
            </div>
            <p className="text-sm text-gray-600 dark:text-gray-400">
              Caller connects directly to the AI agent. Best for most businesses. Fast, natural conversation.
            </p>
          </button>

          <button
            onClick={() => setMode('ivr')}
            className={cn(
              'p-4 rounded-xl border-2 text-left transition-all',
              mode === 'ivr'
                ? 'border-primary-500 bg-primary-50 dark:bg-primary-950/30'
                : 'border-gray-200 dark:border-gray-700 hover:border-gray-300 dark:hover:border-gray-600'
            )}
          >
            <div className="flex items-center gap-3 mb-2">
              <div className={cn('w-10 h-10 rounded-lg flex items-center justify-center', mode === 'ivr' ? 'bg-primary-100 dark:bg-primary-900/50' : 'bg-gray-100 dark:bg-gray-800')}>
                <Workflow className={cn('w-5 h-5', mode === 'ivr' ? 'text-primary-600' : 'text-gray-400')} />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900 dark:text-white">IVR Menu</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">Advanced</p>
              </div>
            </div>
            <p className="text-sm text-gray-600 dark:text-gray-400">
              Caller hears a menu first ("Press 1 for Sales, 2 for Support..."). Routes to specialized AI agent per option.
            </p>
          </button>
        </div>
      </div>

      {/* Hot transfer */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Headphones className="w-5 h-5 text-gray-400" />
              Live Agent / Hot Transfer
            </h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              When someone asks for a human on inbound or outbound AI calls, the agent transfers here. IVR can also route a menu digit to this number.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setLiveTransferEnabled(!liveTransferEnabled)}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all',
              liveTransferEnabled
                ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300'
                : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400'
            )}
          >
            {liveTransferEnabled ? <ToggleRight className="w-5 h-5" /> : <ToggleLeft className="w-5 h-5" />}
            {liveTransferEnabled ? 'Enabled' : 'Disabled'}
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="text-xs font-medium text-gray-500 dark:text-gray-400">Transfer phone number</label>
            <input
              type="tel"
              value={liveTransferNumber}
              onChange={(e) => setLiveTransferNumber(e.target.value)}
              placeholder="+1 555 0100"
              className="input-field w-full mt-1"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-gray-500 dark:text-gray-400">Spoken label</label>
            <input
              type="text"
              value={liveTransferLabel}
              onChange={(e) => setLiveTransferLabel(e.target.value)}
              placeholder="Live agent or Manager"
              className="input-field w-full mt-1"
            />
          </div>
        </div>
      </div>

      {/* Greeting */}
      <div className="card">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-2">
          <MessageSquare className="w-5 h-5 text-gray-400" />
          Custom Greeting
        </h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-3">
          The first thing the AI says when it picks up. Leave empty for the default.
        </p>
        <textarea
          value={greeting}
          onChange={(e) => setGreeting(e.target.value)}
          placeholder="Thanks for calling Acme Corp, this is Sarah. How can I help you today?"
          className="input-field w-full h-24 resize-none"
        />
        <p className="text-xs text-gray-400 mt-1">
          Tip: Keep it under 2 sentences. Callers prefer short greetings.
        </p>
      </div>

      {/* Custom prompt */}
      <div className="card">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-2">
          <Settings className="w-5 h-5 text-gray-400" />
          Custom AI Prompt (Optional)
        </h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-3">
          Override the default inbound AI behavior. Use placeholders: {'{company_name}'}, {'{agent_name}'}, {'{company_description}'}, {'{knowledge_context}'}
        </p>
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Leave empty to use the built-in receptionist prompt. Only customize if you need specific behavior."
          className="input-field w-full h-40 resize-none font-mono text-xs"
        />
      </div>

      {/* IVR Options */}
      {mode === 'ivr' && (
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <Workflow className="w-5 h-5 text-gray-400" />
                IVR Menu Options
              </h2>
              <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
                Define the options callers hear (e.g., "Press 1 for Sales")
              </p>
            </div>
            <button onClick={addIVROption} className="btn-secondary flex items-center gap-1 text-sm">
              <Plus className="w-4 h-4" /> Add Option
            </button>
          </div>

          {ivrOptions.length === 0 ? (
            <div className="text-center py-8 text-gray-400">
              <Workflow className="w-8 h-8 mx-auto mb-2 opacity-40" />
              <p className="text-sm">No IVR options yet. Add one to get started.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {ivrOptions.map((opt, idx) => (
                <div key={idx} className="flex items-center gap-3 p-3 bg-gray-50 dark:bg-gray-800/50 rounded-xl">
                  <div className="flex items-center justify-center w-10 h-10 rounded-lg bg-primary-100 dark:bg-primary-900/50 text-primary-700 dark:text-primary-300 font-bold text-sm flex-shrink-0">
                    {opt.digit}
                  </div>
                  <input
                    type="text"
                    value={opt.digit}
                    onChange={(e) => updateIVROption(idx, 'digit', e.target.value)}
                    className="input-field w-16 text-center"
                    placeholder="#"
                    maxLength={1}
                  />
                  <input
                    type="text"
                    value={opt.label}
                    onChange={(e) => updateIVROption(idx, 'label', e.target.value)}
                    className="input-field flex-1"
                    placeholder="Sales"
                  />
                  <select
                    value={opt.action || 'ai_route'}
                    onChange={(e) => updateIVROption(idx, 'action', e.target.value)}
                    className="input-field w-40"
                  >
                    <option value="ai_route">AI agent</option>
                    <option value="live_agent">Live agent</option>
                  </select>
                  {opt.action !== 'live_agent' && (
                    <select
                      value={opt.prompt_type}
                      onChange={(e) => updateIVROption(idx, 'prompt_type', e.target.value)}
                      className="input-field w-36"
                    >
                      {PROMPT_TYPES.map((pt) => (
                        <option key={pt.value} value={pt.value}>{pt.label}</option>
                      ))}
                    </select>
                  )}
                  <button
                    onClick={() => removeIVROption(idx)}
                    className="p-2 text-red-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg transition"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* After hours message */}
      <div className="card">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2 mb-2">
          <Clock className="w-5 h-5 text-gray-400" />
          After-Hours Message
        </h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-3">
          Optional message played outside business hours (future feature — saved for later use)
        </p>
        <textarea
          value={afterHoursMsg}
          onChange={(e) => setAfterHoursMsg(e.target.value)}
          placeholder="Thank you for calling. Our office hours are Monday to Friday, 9 AM to 5 PM. Please leave a message or call back during business hours."
          className="input-field w-full h-24 resize-none"
        />
      </div>

      {/* Setup guide */}
      <div className="card bg-gradient-to-br from-blue-50 to-indigo-50 dark:from-blue-950/20 dark:to-indigo-950/20 border-blue-200 dark:border-blue-800">
        <h3 className="text-sm font-semibold text-blue-900 dark:text-blue-200 mb-3">How Inbound Calls Work</h3>
        <ol className="space-y-2 text-sm text-blue-800 dark:text-blue-300">
          <li className="flex items-start gap-2">
            <span className="bg-blue-200 dark:bg-blue-800 text-blue-900 dark:text-blue-200 rounded-full w-5 h-5 flex items-center justify-center text-xs font-bold flex-shrink-0 mt-0.5">1</span>
            <span>When someone calls your Twilio number, the AI agent answers automatically.</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="bg-blue-200 dark:bg-blue-800 text-blue-900 dark:text-blue-200 rounded-full w-5 h-5 flex items-center justify-center text-xs font-bold flex-shrink-0 mt-0.5">2</span>
            <span>The AI greets them and listens to their request, searching your knowledge base for answers.</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="bg-blue-200 dark:bg-blue-800 text-blue-900 dark:text-blue-200 rounded-full w-5 h-5 flex items-center justify-center text-xs font-bold flex-shrink-0 mt-0.5">3</span>
            <span>If the caller wants to schedule a meeting, the AI checks your calendar and books it.</span>
          </li>
          <li className="flex items-start gap-2">
            <span className="bg-blue-200 dark:bg-blue-800 text-blue-900 dark:text-blue-200 rounded-full w-5 h-5 flex items-center justify-center text-xs font-bold flex-shrink-0 mt-0.5">4</span>
            <span>All inbound calls appear in your Call History with full transcripts and AI notes.</span>
          </li>
        </ol>
      </div>
    </div>
  );
}
