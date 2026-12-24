import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts';
import {
  DollarSign, TrendingDown, TrendingUp, CreditCard, PiggyBank, Receipt, FileText,
} from 'lucide-react';
import StatCard from '../components/StatCard';
import { StatCardSkeleton, ChartSkeleton } from '../components/Skeleton';
import {
  getFinancialSummary,
  getCashFlow,
  getCommissions,
  getReconciliation,
  type FinancialSummary,
  type CashFlowResponse,
  type CommissionSummary,
  type ReconciliationItem,
} from '../api/finance';
import { getBillingAccount, type BillingAccount, type Invoice } from '../api/billing';
import { formatCurrency } from '../utils/formatCurrency';
import { formatDate } from '../utils/formatDate';

const money = (n: number) => formatCurrency(n, 'USD');
const pct = (n: number) => `${(n * 100).toFixed(1)}%`;

const STATUS_BADGE_COLORS: Record<string, string> = {
  paid: 'bg-green-100 text-green-700',
  pending: 'bg-blue-100 text-blue-700',
  overdue: 'bg-red-100 text-red-700',
  matched: 'bg-green-100 text-green-700',
  warning: 'bg-amber-100 text-amber-700',
};

const FinanceDashboard: React.FC = () => {
  const { t } = useTranslation(['analytics', 'common']);

  const statusBadge = (s: string) => (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_BADGE_COLORS[s] ?? 'bg-slate-100 text-slate-600'}`}>
      {t(`analytics:finance.statuses.${s}`, { defaultValue: s })}
    </span>
  );
  const { data: summary, isLoading: summaryLoading } = useQuery<FinancialSummary>({
    queryKey: ['finance-summary'],
    queryFn: getFinancialSummary,
  });

  const { data: cashFlow, isLoading: cashFlowLoading } = useQuery<CashFlowResponse>({
    queryKey: ['finance-cashflow'],
    queryFn: getCashFlow,
  });

  const { data: commissionData, isLoading: commissionsLoading } = useQuery<CommissionSummary>({
    queryKey: ['finance-commissions'],
    queryFn: getCommissions,
  });

  const { data: reconciliationData, isLoading: reconLoading } = useQuery<ReconciliationItem[]>({
    queryKey: ['finance-reconciliation'],
    queryFn: getReconciliation,
  });

  const isLoading = summaryLoading || cashFlowLoading || commissionsLoading || reconLoading;

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div>
          <div className="h-7 w-48 rounded-lg bg-slate-200 animate-pulse" />
          <div className="mt-2 h-4 w-96 rounded bg-slate-100 animate-pulse" />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <StatCardSkeleton />
          <StatCardSkeleton />
          <StatCardSkeleton />
        </div>
        <ChartSkeleton />
      </div>
    );
  }

  const premiumCards = [
    { key: 'written', title: t('analytics:finance.kpi.premiumWritten'), value: summary?.premium_written ?? 0, icon: <DollarSign size={20} /> },
    { key: 'earned', title: t('analytics:finance.kpi.premiumEarned'), value: summary?.premium_earned ?? 0, icon: <TrendingUp size={20} /> },
    { key: 'unearned', title: t('analytics:finance.kpi.premiumUnearned'), value: summary?.premium_unearned ?? 0, icon: <PiggyBank size={20} /> },
  ];

  const claimsCards = [
    { key: 'paid', title: t('analytics:finance.kpi.claimsPaid'), value: summary?.claims_paid ?? 0, icon: <CreditCard size={20} /> },
    { key: 'reserved', title: t('analytics:finance.kpi.claimsReserved'), value: summary?.claims_reserved ?? 0, icon: <Receipt size={20} /> },
    { key: 'incurred', title: t('analytics:finance.kpi.claimsIncurred'), value: summary?.claims_incurred ?? 0, icon: <TrendingDown size={20} /> },
  ];

  const cashFlowChartData = (cashFlow?.months ?? []).map(m => ({
    month: m.month.replace(/^\d{4}-/, ''),
    collections: m.collections,
    disbursements: m.disbursements,
  }));

  const commissions = commissionData?.entries ?? [];
  const reconciliation = reconciliationData ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t('analytics:finance.title')}</h1>
        <p className="text-sm text-slate-500 mt-0.5">
          {summary
            ? t('analytics:finance.subtitleWithRatios', {
                lossRatio: pct(summary.loss_ratio),
                combinedRatio: pct(summary.combined_ratio),
              })
            : t('analytics:finance.subtitle')}
        </p>
      </div>

      {/* Premium Cards */}
      <div>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('analytics:finance.sections.premium')}</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {premiumCards.map(c => (
            <StatCard key={c.key} title={c.title} value={money(c.value)} icon={c.icon} />
          ))}
        </div>
      </div>

      {/* Claims Cards */}
      <div>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('analytics:finance.sections.claims')}</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {claimsCards.map(c => (
            <StatCard key={c.key} title={c.title} value={money(c.value)} icon={c.icon} />
          ))}
        </div>
      </div>

      {/* Cash Flow Chart */}
      <div className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
        <h2 className="mb-4 text-sm font-semibold text-slate-800">
          {cashFlow
            ? t('analytics:finance.cashFlow.titleWithNet', { net: money(cashFlow.net_cash_flow) })
            : t('analytics:finance.cashFlow.title')}
        </h2>
        <ResponsiveContainer width="100%" height={260}>
          <AreaChart data={cashFlowChartData}>
            <defs>
              <linearGradient id="gradCollections" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#22c55e" stopOpacity={0.15} />
                <stop offset="100%" stopColor="#22c55e" stopOpacity={0} />
              </linearGradient>
              <linearGradient id="gradDisbursements" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ef4444" stopOpacity={0.15} />
                <stop offset="100%" stopColor="#ef4444" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#f1f5f9" vertical={false} />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickFormatter={(v: number) => `$${(v / 1_000_000).toFixed(1)}M`} axisLine={false} tickLine={false} />
            <Tooltip
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                return (
                  <div className="rounded-lg border border-slate-200/60 bg-white/95 px-3 py-2 shadow-lg backdrop-blur-sm">
                    <p className="text-[11px] font-medium text-slate-400">{label}</p>
                    {payload.map((p: any) => (
                      <p key={p.dataKey} className="text-sm font-bold text-slate-800">{p.name}: {money(Number(p.value))}</p>
                    ))}
                  </div>
                );
              }}
            />
            <Area type="monotone" dataKey="collections" stroke="#22c55e" strokeWidth={2} fill="url(#gradCollections)" name={t('analytics:finance.cashFlow.collections')} />
            <Area type="monotone" dataKey="disbursements" stroke="#ef4444" strokeWidth={2} fill="url(#gradDisbursements)" name={t('analytics:finance.cashFlow.disbursements')} />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Commission Table */}
      <div className="rounded-xl border border-slate-200/60 bg-white overflow-hidden shadow-[var(--shadow-xs)]">
        <div className="px-5 py-4 border-b border-slate-100">
          <h2 className="text-sm font-semibold text-slate-800">
            {commissionData
              ? t('analytics:finance.commissions.titleWithTotal', { total: money(commissionData.total_commissions) })
              : t('analytics:finance.commissions.title')}
          </h2>
        </div>
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-slate-50/80 backdrop-blur-sm text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.broker')}</th>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.policies')}</th>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.premium')}</th>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.rate')}</th>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.commission')}</th>
              <th className="px-4 py-3">{t('analytics:finance.commissions.columns.status')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {commissions.map(c => (
              <tr key={c.broker} className="hover:bg-slate-50/50 transition-colors">
                <td className="px-4 py-3 font-medium text-slate-900">{c.broker}</td>
                <td className="px-4 py-3 text-slate-600">{c.policies}</td>
                <td className="px-4 py-3 font-mono text-xs">{money(c.premium)}</td>
                <td className="px-4 py-3 text-slate-600">{pct(c.commission_rate)}</td>
                <td className="px-4 py-3 font-mono text-xs font-semibold">{money(c.commission_amount)}</td>
                <td className="px-4 py-3">{statusBadge(c.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Reconciliation Table */}
      <div className="rounded-xl border border-slate-200/60 bg-white overflow-hidden shadow-[var(--shadow-xs)]">
        <div className="px-5 py-4 border-b border-slate-100">
          <h2 className="text-sm font-semibold text-slate-800">{t('analytics:finance.reconciliation.title')}</h2>
        </div>
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-slate-50/80 backdrop-blur-sm text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">{t('analytics:finance.reconciliation.columns.item')}</th>
              <th className="px-4 py-3">{t('analytics:finance.reconciliation.columns.expected')}</th>
              <th className="px-4 py-3">{t('analytics:finance.reconciliation.columns.actual')}</th>
              <th className="px-4 py-3">{t('analytics:finance.reconciliation.columns.variance')}</th>
              <th className="px-4 py-3">{t('analytics:finance.reconciliation.columns.status')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {reconciliation.map(r => (
              <tr key={r.item} className="hover:bg-slate-50/50 transition-colors">
                <td className="px-4 py-3 font-medium text-slate-900">{r.item}</td>
                <td className="px-4 py-3 font-mono text-xs">{money(r.expected)}</td>
                <td className="px-4 py-3 font-mono text-xs">{money(r.actual)}</td>
                <td className="px-4 py-3 font-mono text-xs">
                  <span className={r.variance < 0 ? 'text-red-600 font-semibold' : 'text-green-600'}>
                    {r.variance !== 0 ? money(r.variance) : '—'}
                  </span>
                </td>
                <td className="px-4 py-3">{statusBadge(r.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Billing Account Lookup */}
      <BillingLookup />
    </div>
  );
};

/* ---- Billing Account Lookup Panel ---- */

function BillingLookup() {
  const { t } = useTranslation(['analytics', 'common']);
  const [accountId, setAccountId] = useState('');
  const [queryId, setQueryId] = useState<string | null>(null);

  const { data: account, isLoading, isError } = useQuery<BillingAccount>({
    queryKey: ['billing-account', queryId],
    queryFn: () => getBillingAccount(queryId!),
    enabled: !!queryId,
  });

  const invoiceStatusColor: Record<string, string> = {
    issued: 'bg-blue-100 text-blue-700',
    paid: 'bg-green-100 text-green-700',
    past_due: 'bg-red-100 text-red-700',
    void: 'bg-slate-100 text-slate-500',
    draft: 'bg-amber-100 text-amber-700',
  };

  return (
    <div className="rounded-xl border border-slate-200/60 bg-white overflow-hidden shadow-[var(--shadow-xs)]">
      <div className="px-5 py-4 border-b border-slate-100">
        <h2 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
          <FileText size={16} /> {t('analytics:finance.billing.title')}
        </h2>
      </div>
      <div className="px-5 py-4">
        <div className="flex gap-2 mb-4">
          <input
            type="text"
            value={accountId}
            onChange={e => setAccountId(e.target.value)}
            placeholder={t('analytics:finance.billing.placeholder')}
            className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-300"
          />
          <button
            onClick={() => setQueryId(accountId)}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 transition-colors"
          >
            {t('analytics:finance.billing.lookup')}
          </button>
        </div>

        {isLoading && <p className="text-sm text-slate-400">{t('common:states.loading')}</p>}
        {isError && <p className="text-sm text-red-500">{t('analytics:finance.billing.notFound')}</p>}

        {account && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">{t('analytics:finance.billing.status')}</p>
                <p className="mt-0.5 font-semibold text-slate-800 capitalize">
                  {t(`common:statuses.${account.status}`, { defaultValue: account.status.replace('_', ' ') })}
                </p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">{t('analytics:finance.billing.totalPremium')}</p>
                <p className="mt-0.5 font-semibold text-slate-800">{money(account.total_premium)}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">{t('analytics:finance.billing.totalPaid')}</p>
                <p className="mt-0.5 font-semibold text-green-700">{money(account.total_paid)}</p>
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-400 font-medium">{t('analytics:finance.billing.balanceDue')}</p>
                <p className={`mt-0.5 font-semibold ${account.balance_due > 0 ? 'text-red-600' : 'text-green-700'}`}>{money(account.balance_due)}</p>
              </div>
            </div>

            {account.invoices.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">{t('analytics:finance.billing.invoices')}</h3>
                <table className="w-full text-sm">
                  <thead className="bg-slate-50/80 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <tr>
                      <th className="px-3 py-2">{t('analytics:finance.billing.columns.description')}</th>
                      <th className="px-3 py-2">{t('analytics:finance.billing.columns.amount')}</th>
                      <th className="px-3 py-2">{t('analytics:finance.billing.columns.dueDate')}</th>
                      <th className="px-3 py-2">{t('analytics:finance.billing.columns.status')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(account.invoices as Invoice[]).map((inv) => (
                      <tr key={inv.invoice_id} className="hover:bg-slate-50/50">
                        <td className="px-3 py-2 text-slate-800">{inv.description}</td>
                        <td className="px-3 py-2 font-mono text-xs">{money(inv.amount)}</td>
                        <td className="px-3 py-2 text-slate-600">{formatDate(inv.due_date)}</td>
                        <td className="px-3 py-2">
                          <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${invoiceStatusColor[inv.status] ?? 'bg-slate-100 text-slate-600'}`}>
                            {t(`analytics:finance.statuses.${inv.status}`, { defaultValue: inv.status })}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default FinanceDashboard;
