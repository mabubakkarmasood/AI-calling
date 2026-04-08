import { useEffect, useState } from 'react';
import { Settings, AlertOctagon, Save } from 'lucide-react';
import { adminApi } from '../../services/api';
import { useAdminStore } from '../../store/adminStore';
import toast from 'react-hot-toast';

export default function AdminSystemSettings() {
  const [config, setConfig] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<string | null>(null);
  const admin = useAdminStore((s) => s.admin);

  useEffect(() => {
    adminApi.getSystemConfig()
      .then(({ data }) => setConfig(data))
      .catch(() => toast.error('Failed to load config'))
      .finally(() => setLoading(false));
  }, []);

  const killSwitchEnabled = config?.global_kill_switch?.enabled || false;

  const handleToggleKillSwitch = () => {
    const action = killSwitchEnabled ? 'DISABLE' : 'ENABLE';
    if (!confirm(`Are you sure you want to ${action} the global kill switch? This will ${killSwitchEnabled ? 'allow' : 'stop'} all outbound calls.`)) return;
    adminApi.toggleKillSwitch()
      .then(({ data }) => {
        setConfig(prev => ({
          ...prev,
          global_kill_switch: { ...prev.global_kill_switch, enabled: data.kill_switch_enabled },
        }));
        toast.success(`Kill switch ${data.kill_switch_enabled ? 'ENABLED' : 'DISABLED'}`);
      })
      .catch((e) => toast.error(e.response?.data?.detail || 'Failed'));
  };

  const handleUpdateConfig = (key: string, value: any) => {
    setSaving(key);
    adminApi.updateSystemConfig(key, { value })
      .then(() => {
        setConfig(prev => ({ ...prev, [key]: value }));
        toast.success(`${key} updated`);
      })
      .catch(() => toast.error('Failed to update'))
      .finally(() => setSaving(null));
  };

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  const editableConfigs = [
    { key: 'max_calls_per_minute', label: 'Max Calls Per Minute', field: 'value', type: 'number' },
    { key: 'max_retries', label: 'Max Retries', field: 'value', type: 'number' },
    { key: 'default_plan', label: 'Default Package', field: 'value', type: 'text' },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
        <Settings className="w-6 h-6" /> System Settings
      </h1>

      {admin?.role === 'super_admin' && (
        <div className={`rounded-2xl border-2 p-6 shadow-sm ${killSwitchEnabled ? 'border-red-500 bg-red-50 dark:bg-red-900/20' : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80'}`}>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <AlertOctagon className={`w-8 h-8 ${killSwitchEnabled ? 'text-red-500' : 'text-gray-400'}`} />
              <div>
                <h3 className="text-lg font-bold text-gray-900 dark:text-white">Global Kill Switch</h3>
                <p className="text-sm text-gray-500">{killSwitchEnabled ? 'ALL outbound calling is STOPPED' : 'System is operating normally'}</p>
              </div>
            </div>
            <button onClick={handleToggleKillSwitch}
              className={`px-6 py-3 rounded-xl font-bold text-white transition-colors ${killSwitchEnabled ? 'bg-emerald-500 hover:bg-emerald-600' : 'bg-red-500 hover:bg-red-600'}`}>
              {killSwitchEnabled ? 'Disable Kill Switch' : 'Enable Kill Switch'}
            </button>
          </div>
          {config.global_kill_switch?.toggled_by && (
            <p className="text-xs text-gray-400 mt-3">Last toggled by {config.global_kill_switch.toggled_by} at {config.global_kill_switch.toggled_at}</p>
          )}
        </div>
      )}

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm space-y-6">
        <h3 className="font-semibold text-gray-900 dark:text-white">Configuration</h3>
        {editableConfigs.map((cfg) => {
          const currentValue = config[cfg.key]?.[cfg.field] ?? '';
          return (
            <div key={cfg.key} className="flex items-center justify-between gap-4">
              <div>
                <label className="text-sm font-medium text-gray-700 dark:text-gray-300">{cfg.label}</label>
                <p className="text-xs text-gray-400">Config key: {cfg.key}</p>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type={cfg.type}
                  defaultValue={currentValue}
                  id={`config-${cfg.key}`}
                  className="w-32 px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm"
                />
                <button
                  disabled={saving === cfg.key}
                  onClick={() => {
                    const input = document.getElementById(`config-${cfg.key}`) as HTMLInputElement;
                    const val = cfg.type === 'number' ? Number(input.value) : input.value;
                    handleUpdateConfig(cfg.key, { [cfg.field]: val });
                  }}
                  className="p-2 rounded-lg bg-amber-500 text-white hover:bg-amber-600 disabled:opacity-50"
                >
                  <Save className="w-4 h-4" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
