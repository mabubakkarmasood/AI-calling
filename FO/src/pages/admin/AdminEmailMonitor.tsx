import { useEffect, useState } from 'react';
import { Mail, Check, X } from 'lucide-react';
import { adminApi } from '../../services/api';
import DataTable, { type Column } from '../../components/admin/DataTable';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface EmailRow {
  tenant_id: string;
  tenant_name: string;
  email_provider: string;
  sending_email: string | null;
  is_configured: boolean;
  has_gmail: boolean;
  has_smtp: boolean;
  has_sendgrid: boolean;
  has_brevo: boolean;
}

export default function AdminEmailMonitor() {
  const [data, setData] = useState<EmailRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi.getEmailStats()
      .then(({ data }) => setData(data))
      .catch(() => toast.error('Failed to load'))
      .finally(() => setLoading(false));
  }, []);

  const columns: Column<EmailRow>[] = [
    { key: 'tenant_name', header: 'Tenant', render: (r) => <span className="font-medium text-gray-900 dark:text-white">{r.tenant_name}</span> },
    { key: 'email_provider', header: 'Provider', render: (r) => <StatusBadge status={r.email_provider === 'none' ? 'not_configured' : r.email_provider} /> },
    { key: 'sending_email', header: 'From Email', render: (r) => <span className="text-xs font-mono">{r.sending_email || '-'}</span> },
    { key: 'is_configured', header: 'Status', render: (r) => <StatusBadge status={r.is_configured ? 'active' : 'inactive'} /> },
    { key: 'has_gmail', header: 'Gmail', render: (r) => r.has_gmail ? <Check className="w-4 h-4 text-emerald-500" /> : <X className="w-4 h-4 text-gray-300" /> },
    { key: 'has_smtp', header: 'SMTP', render: (r) => r.has_smtp ? <Check className="w-4 h-4 text-emerald-500" /> : <X className="w-4 h-4 text-gray-300" /> },
    { key: 'has_sendgrid', header: 'SendGrid', render: (r) => r.has_sendgrid ? <Check className="w-4 h-4 text-emerald-500" /> : <X className="w-4 h-4 text-gray-300" /> },
    { key: 'has_brevo', header: 'Brevo', render: (r) => r.has_brevo ? <Check className="w-4 h-4 text-emerald-500" /> : <X className="w-4 h-4 text-gray-300" /> },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
        <Mail className="w-6 h-6" /> Email Monitoring
      </h1>
      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
        <DataTable columns={columns} data={data} loading={loading} emptyMessage="No email data" />
      </div>
    </div>
  );
}
