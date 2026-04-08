import { useEffect, useState } from 'react';
import { DollarSign, TrendingUp, TrendingDown, PieChart as PieIcon } from 'lucide-react';
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import ChartCard from '../../components/admin/ChartCard';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface RevenueData {
  mrr: number;
  arr: number;
  total_active_tenants: number;
  churned_tenants: number;
  churn_rate: number;
  plan_distribution: { plan: string; count: number; revenue: number }[];
}

const COLORS = ['#10b981', '#3b82f6', '#f59e0b', '#8b5cf6', '#ec4899', '#6366f1'];

export default function AdminBillingRevenue() {
  const [data, setData] = useState<RevenueData | null>(null);
  const [loading, setLoading] = useState(true);
  const { getPlanName } = useAdminPlanNames();

  useEffect(() => {
    adminApi.getBillingRevenue()
      .then(({ data }) => setData(data))
      .catch(() => toast.error('Failed to load revenue'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
        <DollarSign className="w-6 h-6" /> Revenue Overview
      </h1>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="MRR" value={`$${(data?.mrr ?? 0).toLocaleString()}`} icon={DollarSign} color="from-green-500 to-emerald-600" />
        <StatCard label="ARR" value={`$${(data?.arr ?? 0).toLocaleString()}`} icon={TrendingUp} color="from-blue-500 to-indigo-600" />
        <StatCard label="Active Tenants" value={data?.total_active_tenants ?? 0} icon={TrendingUp} color="from-emerald-500 to-teal-500" />
        <StatCard label="Churn Rate" value={`${data?.churn_rate ?? 0}%`} icon={TrendingDown} color={data?.churn_rate && data.churn_rate > 5 ? 'from-red-500 to-rose-600' : 'from-gray-400 to-gray-500'} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Package Distribution" subtitle="Active clients by package">
          <ResponsiveContainer width="100%" height={300}>
            <PieChart>
              <Pie data={data?.plan_distribution || []} dataKey="count" nameKey="plan" cx="50%" cy="50%" outerRadius={100} label={({ name, value }: any) => `${getPlanName(name)} (${value})`}>
                {(data?.plan_distribution || []).map((_, i) => (
                  <Cell key={i} fill={COLORS[i % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-4">Revenue by Package</h3>
          <div className="space-y-3">
            {(data?.plan_distribution || []).map((p, i) => (
              <div key={p.plan} className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS[i % COLORS.length] }} />
                  <span className="text-sm font-medium">{getPlanName(p.plan)}</span>
                  <span className="text-xs text-gray-400">{p.count} tenants</span>
                </div>
                <span className="font-mono text-sm font-medium">${p.revenue.toLocaleString()}/mo</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
