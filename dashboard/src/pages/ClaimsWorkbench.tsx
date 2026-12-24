import React, { useState, useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import StatusBadge from '../components/StatusBadge';
import ConfidenceBar from '../components/ConfidenceBar';
import { StatCardSkeleton } from '../components/Skeleton';
import TimelineEvent from '../components/TimelineEvent';
import { getClaimsQueue } from '../api/workbench';
import { formatDate } from '../utils/formatDate';
import { formatCurrency } from '../utils/formatCurrency';
import client from '../api/client';
import type { ClaimsQueueItem, ClaimStatus, ClaimSeverity } from '../types';

const statusVariant: Record<ClaimStatus, 'blue' | 'yellow' | 'orange' | 'green' | 'red' | 'purple' | 'cyan'> = {
  reported: 'cyan',
  open: 'blue',
  investigating: 'yellow',
  reserved: 'orange',
  closed: 'green',
  denied: 'red',
  litigation: 'purple',
};

const severityVariant: Record<ClaimSeverity, 'gray' | 'yellow' | 'orange' | 'red'> = {
  low: 'gray',
  medium: 'yellow',
  high: 'orange',
  critical: 'red',
};

const money = (n: number) => formatCurrency(n, 'USD');

type Tab = 'assessment' | 'timeline' | 'documents' | 'financials';
type ClaimActionKey = 'updateReserve' | 'approveSettlement' | 'escalateToCco' | 'closeClaim';

const ClaimsWorkbench: React.FC = () => {
  const { t } = useTranslation(['workbenches', 'common']);
  const { data: queue = [], isLoading, refetch } = useQuery({ queryKey: ['claims-queue'], queryFn: getClaimsQueue });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>('assessment');

  // Action state
  const [activeAction, setActiveAction] = useState<ClaimActionKey | null>(null);
  const [actionAmount, setActionAmount] = useState('');
  const [actionPayee, setActionPayee] = useState('');
  const [actionReason, setActionReason] = useState('');
  const [closeReason, setCloseReason] = useState('settled');

  const selected = queue.find((q) => q.id === selectedId) ?? null;

  const handleSelect = (item: ClaimsQueueItem) => {
    setSelectedId(item.id);
    setTab('assessment');
    setActiveAction(null);
  };

  const settlementAuthority = 250_000;
  const needsEscalation = selected ? Number(actionAmount) > settlementAuthority : false;

  const handleSubmitAction = useCallback(async () => {
    if (!selected || !activeAction) return;
    try {
      if (activeAction === 'updateReserve') {
        await client.post(`/claims/${selected.id}/reserve`, {
          category: 'indemnity',
          amount: parseFloat(actionAmount) || 0,
          currency: 'USD',
          notes: actionReason,
        });
      } else if (activeAction === 'approveSettlement') {
        await client.post(`/claims/${selected.id}/payment`, {
          amount: parseFloat(actionAmount) || 0,
          payee: actionPayee,
          payment_type: 'settlement',
          notes: actionReason,
        });
      } else if (activeAction === 'closeClaim') {
        await client.post(`/claims/${selected.id}/close`, {
          reason: closeReason,
          notes: actionReason,
        });
      } else if (activeAction === 'escalateToCco') {
        await client.post(`/claims/${selected.id}/reserve`, {
          category: 'indemnity',
          amount: parseFloat(actionAmount) || 0,
          currency: 'USD',
          notes: `[ESCALATED TO CCO] ${actionReason}`,
        });
      }
      await refetch();
    } catch (err) {
      console.error(`Failed to ${activeAction}:`, err);
      alert(t('workbenches:claims.actionFailedAlert', { message: err instanceof Error ? err.message : '' }));
    } finally {
      setActiveAction(null);
      setActionAmount('');
      setActionPayee('');
      setActionReason('');
    }
  }, [selected, activeAction, actionAmount, actionReason, actionPayee, closeReason, refetch, t]);

  if (isLoading) return <div className="flex h-64 items-center justify-center"><StatCardSkeleton /></div>;

  return (
    <div className="flex h-[calc(100vh-7rem)] gap-4">
      {/* ── Left Panel: Claims Queue ── */}
      <div className="w-[40%] shrink-0 overflow-hidden rounded-xl border border-slate-200/60 bg-white shadow-[var(--shadow-xs)]">
        <div className="border-b border-slate-200/60 px-4 py-3">
          <h1 className="text-lg font-semibold text-slate-800">{t('workbenches:claims.title')}</h1>
          <p className="text-[11px] text-slate-500">{t('workbenches:claims.assignedCount', { count: queue.length })}</p>
        </div>
        <div className="overflow-y-auto custom-scrollbar" style={{ maxHeight: 'calc(100% - 56px)' }}>
          <table className="min-w-full divide-y divide-slate-100">
            <thead className="sticky top-0 bg-slate-50/80 backdrop-blur-sm">
              <tr>
                <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.claimNumber')}</th>
                <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.policy')}</th>
                <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.status')}</th>
                <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.severity')}</th>
                <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.lossDate')}</th>
                <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.reserve')}</th>
                <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.columns.days')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {queue.map((item) => (
                <tr
                  key={item.id}
                  className={`cursor-pointer transition-colors ${selectedId === item.id ? 'bg-indigo-50/60' : 'hover:bg-slate-50'}`}
                  onClick={() => handleSelect(item)}
                >
                  <td className="px-3 py-2 font-mono text-xs text-slate-700">{item.claim_number}</td>
                  <td className="px-3 py-2 font-mono text-xs text-slate-500 max-w-[100px] truncate" title={item.policy_id}>{item.policy_number || (item.policy_id ? item.policy_id.substring(0, 8) + '—' : '—')}</td>
                  <td className="px-3 py-2"><StatusBadge label={item.status} variant={statusVariant[item.status]} /></td>
                  <td className="px-3 py-2"><StatusBadge label={item.severity} variant={severityVariant[item.severity]} /></td>
                  <td className="px-3 py-2 text-xs text-slate-600">{formatDate(item.loss_date)}</td>
                  <td className="px-3 py-2 text-right font-mono text-xs text-slate-700">{money(item.reserve)}</td>
                  <td className="px-3 py-2 text-right text-xs text-slate-600">{item.days_open > 0 ? item.days_open : (item.loss_date ? Math.max(1, Math.floor((Date.now() - new Date(item.loss_date).getTime()) / 86_400_000)) : 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Right Panel: Detail ── */}
      <div className="flex-1 overflow-hidden rounded-xl border border-slate-200/60 bg-white shadow-[var(--shadow-xs)]">
        {!selected ? (
          <div className="flex h-full items-center justify-center text-slate-400">
            {t('workbenches:claims.selectClaim')}
          </div>
        ) : (
          <div className="flex h-full flex-col">
            {/* Header */}
            <div className="flex items-center justify-between border-b border-slate-200/60 px-5 py-3">
              <div>
                <div className="flex items-center gap-3">
                  <h2 className="text-lg font-semibold text-slate-800">{selected.claim_number}</h2>
                  <StatusBadge label={selected.severity} variant={severityVariant[selected.severity]} />
                </div>
                <p className="text-[11px] text-slate-500">
                  {selected.insured_name} · {selected.policy_number}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <div className="text-right">
                  <p className="text-[11px] text-slate-500">{t('workbenches:claims.fraudScore')}</p>
                  <p className={`text-sm font-bold ${selected.fraud_score > 0.5 ? 'text-red-600' : selected.fraud_score > 0.2 ? 'text-amber-600' : 'text-green-600'}`}>
                    {Math.round(selected.fraud_score * 100)}%
                  </p>
                </div>
              </div>
            </div>

            {/* Tabs */}
            <div className="flex border-b border-slate-200/60 px-5">
              {([
                ['assessment', t('workbenches:claims.tabs.assessment')],
                ['timeline', t('workbenches:claims.tabs.timeline')],
                ['documents', t('workbenches:claims.tabs.documents')],
                ['financials', t('workbenches:claims.tabs.financials')],
              ] as const).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${tab === key ? 'border-indigo-500 text-indigo-600' : 'border-transparent text-slate-500 hover:text-slate-700'}`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Tab Content */}
            <div className="flex-1 overflow-y-auto custom-scrollbar p-5">
              {tab === 'assessment' && (
                <div className="space-y-5">
                  {/* Coverage Verification */}
                  <div>
                    <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.coverageVerification')}</h3>
                    <div className={`rounded-xl border p-4 ${selected.coverage_verification.status === 'verified' ? 'border-green-200 bg-green-50' : selected.coverage_verification.status === 'pending' ? 'border-amber-200 bg-amber-50' : 'border-red-200 bg-red-50'}`}>
                      <div className="flex items-center gap-2 mb-2">
                        <StatusBadge label={selected.coverage_verification.status} variant={selected.coverage_verification.status === 'verified' ? 'green' : selected.coverage_verification.status === 'pending' ? 'yellow' : 'red'} />
                        <span className="text-[13px] text-slate-700">
                          {selected.coverage_verification.policy_active ? t('workbenches:claims.coverage.policyActive') : t('workbenches:claims.coverage.policyInactive')} ·{' '}
                          {selected.coverage_verification.within_coverage ? t('workbenches:claims.coverage.withinCoverage') : t('workbenches:claims.coverage.coverageQuestion')}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600">{selected.coverage_verification.notes}</p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {selected.coverage_verification.exclusions_checked.map((ex, i) => (
                          <span key={i} className="rounded bg-white px-2 py-0.5 text-[11px] text-slate-500 border border-slate-200/60">{ex} ✓</span>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Reserve Recommendation */}
                  <div>
                    <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.reserveRecommendation')}</h3>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="rounded-xl border border-slate-200/60 p-3">
                        <p className="text-[11px] text-slate-500">{t('workbenches:claims.fields.indemnity')}</p>
                        <p className="text-lg font-semibold text-slate-800">{money(selected.reserve_recommendation.recommended_indemnity)}</p>
                      </div>
                      <div className="rounded-xl border border-slate-200/60 p-3">
                        <p className="text-[11px] text-slate-500">{t('workbenches:claims.fields.expense')}</p>
                        <p className="text-lg font-semibold text-slate-800">{money(selected.reserve_recommendation.recommended_expense)}</p>
                      </div>
                    </div>
                    <div className="mt-2 flex items-center gap-2">
                      <span className="text-[11px] text-slate-500">{t('workbenches:claims.fields.confidence')}</span>
                      <div className="w-32"><ConfidenceBar value={selected.reserve_recommendation.confidence} /></div>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">{selected.reserve_recommendation.basis}</p>
                  </div>

                  {/* Comparable Claims */}
                  <div>
                    <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.comparableClaims')}</h3>
                    <div className="overflow-x-auto rounded-xl border border-slate-200/60">
                      <table className="min-w-full text-[13px]">
                        <thead className="bg-slate-50/80 backdrop-blur-sm">
                          <tr>
                            <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.comparable.claimNumber')}</th>
                            <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.comparable.type')}</th>
                            <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.comparable.settled')}</th>
                            <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.comparable.duration')}</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-50">
                          {selected.comparable_claims.map((cc, i) => (
                            <tr key={i}>
                              <td className="px-3 py-2 font-mono text-xs text-slate-700">{cc.claim_number}</td>
                              <td className="px-3 py-2 text-slate-600">{cc.type}</td>
                              <td className="px-3 py-2 text-right font-mono text-slate-700">{money(cc.settled_amount)}</td>
                              <td className="px-3 py-2 text-right text-slate-600">{t('workbenches:claims.comparable.daysValue', { days: cc.duration_days })}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Fraud Indicators */}
                  {selected.fraud_indicators.length > 0 && (
                    <div>
                      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.fraudIndicators')}</h3>
                      <div className="space-y-2">
                        {selected.fraud_indicators.map((fi, i) => (
                          <div key={i} className="flex items-center gap-3 rounded-xl border border-slate-200/60 px-3 py-2">
                            <StatusBadge label={fi.severity} variant={fi.severity === 'high' ? 'red' : fi.severity === 'medium' ? 'yellow' : 'green'} />
                            <div>
                              <p className="text-[13px] font-medium text-slate-700">{fi.indicator}</p>
                              <p className="text-[11px] text-slate-500">{fi.description}</p>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {tab === 'timeline' && (
                <div>
                  <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.claimTimeline')}</h3>
                  {selected.timeline.map((ev, i) => (
                    <TimelineEvent
                      key={i}
                      timestamp={ev.timestamp}
                      actor={ev.actor}
                      action={ev.event}
                      details={ev.details}
                      isAgent={ev.is_agent}
                      isLast={i === selected.timeline.length - 1}
                    />
                  ))}
                </div>
              )}

              {tab === 'documents' && (
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.claimDocuments')}</h3>
                  {selected.claim_documents.map((doc) => (
                    <div key={doc.id} className="flex items-center justify-between rounded-xl border border-slate-200/60 p-3">
                      <div>
                        <p className="text-[13px] font-medium text-slate-800">{doc.name}</p>
                        <p className="text-[11px] text-slate-400">
                          <StatusBadge label={doc.category.replace(/_/g, ' ')} variant="gray" className="mr-2" />
                          {formatDate(doc.uploaded_at)}
                        </p>
                      </div>
                      <button className="text-[11px] text-indigo-600 hover:text-indigo-800">{t('workbenches:claims.view')}</button>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'financials' && (
                <div className="space-y-5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.financialSummary')}</h3>
                  <div className="grid grid-cols-3 gap-4">
                    <div className="rounded-xl border border-slate-200/60 p-4">
                      <p className="text-[11px] text-slate-500">{t('workbenches:claims.financials.indemnityReserve')}</p>
                      <p className="text-xl font-semibold text-slate-800">{money(selected.financials.indemnity_reserve)}</p>
                    </div>
                    <div className="rounded-xl border border-slate-200/60 p-4">
                      <p className="text-[11px] text-slate-500">{t('workbenches:claims.financials.expenseReserve')}</p>
                      <p className="text-xl font-semibold text-slate-800">{money(selected.financials.expense_reserve)}</p>
                    </div>
                    <div className="rounded-xl border border-blue-200 bg-blue-50 p-4">
                      <p className="text-[11px] text-blue-600">{t('workbenches:claims.financials.totalIncurred')}</p>
                      <p className="text-xl font-bold text-blue-900">{money(selected.financials.total_incurred)}</p>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-4">
                    <div className="rounded-xl border border-slate-200/60 p-4">
                      <p className="text-[11px] text-slate-500">{t('workbenches:claims.financials.indemnityPaid')}</p>
                      <p className="text-xl font-semibold text-slate-800">{money(selected.financials.indemnity_paid)}</p>
                    </div>
                    <div className="rounded-xl border border-slate-200/60 p-4">
                      <p className="text-[11px] text-slate-500">{t('workbenches:claims.financials.expensePaid')}</p>
                      <p className="text-xl font-semibold text-slate-800">{money(selected.financials.expense_paid)}</p>
                    </div>
                    <div className="rounded-xl border border-slate-200/60 p-4">
                      <p className="text-[11px] text-slate-500">{t('workbenches:claims.financials.recovery')}</p>
                      <p className="text-xl font-semibold text-slate-800">{money(selected.financials.recovery)}</p>
                    </div>
                  </div>

                  {/* Summary bar */}
                  <div className="rounded-xl border border-slate-200/60 p-4">
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:claims.sections.reserveUtilization')}</h4>
                    <div className="flex items-center gap-3">
                      <div className="flex-1">
                        <div className="h-3 w-full overflow-hidden rounded-full bg-slate-200">
                          <div
                            className="h-3 rounded-full bg-indigo-500"
                            style={{ width: `${selected.financials.total_incurred > 0 ? ((selected.financials.indemnity_paid + selected.financials.expense_paid) / selected.financials.total_incurred) * 100 : 0}%` }}
                          />
                        </div>
                      </div>
                      <span className="text-[11px] text-slate-600">
                        {t('workbenches:claims.financials.paidOfTotal', {
                          paid: money(selected.financials.indemnity_paid + selected.financials.expense_paid),
                          total: money(selected.financials.total_incurred),
                        })}
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* ── Action Panel ── */}
            <div className="border-t border-slate-100 bg-slate-50/50 px-5 py-3">
              {activeAction && (
                <div className="mb-3 rounded-xl border border-indigo-200/60 bg-indigo-50/50 p-4">
                  <p className="mb-2 text-[13px] font-semibold text-slate-800">{t(`workbenches:claims.actions.${activeAction}`)}</p>
                  {(activeAction === 'updateReserve' || activeAction === 'approveSettlement') && (
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="text-[11px] text-slate-500">{t('workbenches:claims.form.amount')}</label>
                        <input type="number" className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-400 focus:ring-1 focus:ring-indigo-400 outline-none transition" placeholder={t('workbenches:claims.form.amountPlaceholder')} value={actionAmount} onChange={(e) => setActionAmount(e.target.value)} />
                      </div>
                      {activeAction === 'approveSettlement' && (
                        <div>
                          <label className="text-[11px] text-slate-500">{t('workbenches:claims.form.payee')}</label>
                          <input type="text" className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-400 focus:ring-1 focus:ring-indigo-400 outline-none transition" value={actionPayee} onChange={(e) => setActionPayee(e.target.value)} />
                        </div>
                      )}
                    </div>
                  )}
                  {activeAction === 'closeClaim' && (
                    <div>
                      <label className="text-[11px] text-slate-500">{t('workbenches:claims.form.closeReason')}</label>
                      <select className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-400 focus:ring-1 focus:ring-indigo-400 outline-none transition" value={closeReason} onChange={(e) => setCloseReason(e.target.value)}>
                        <option value="settled">{t('workbenches:claims.closeReasons.settled')}</option>
                        <option value="withdrawn">{t('workbenches:claims.closeReasons.withdrawn')}</option>
                        <option value="denied">{t('workbenches:claims.closeReasons.denied')}</option>
                        <option value="subrogation">{t('workbenches:claims.closeReasons.subrogation')}</option>
                      </select>
                    </div>
                  )}
                  <div className="mt-2">
                    <label className="text-[11px] text-slate-500">{t('workbenches:claims.form.reasonNotes')}</label>
                    <textarea className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:border-indigo-400 focus:ring-1 focus:ring-indigo-400 outline-none transition" rows={2} placeholder={t('workbenches:claims.form.reasonPlaceholder')} value={actionReason} onChange={(e) => setActionReason(e.target.value)} />
                  </div>
                  {needsEscalation && activeAction === 'approveSettlement' && (
                    <div className="mt-2 rounded bg-amber-50 border border-amber-200 px-3 py-1.5 text-xs text-amber-800">
                      {t('workbenches:claims.escalationWarning', { limit: money(settlementAuthority) })}
                    </div>
                  )}
                  <div className="mt-2 flex gap-2">
                    <button onClick={handleSubmitAction} disabled={!actionReason.trim()} className="rounded-lg bg-indigo-600 px-3 py-1.5 text-[13px] font-medium text-white hover:bg-indigo-700 shadow-sm shadow-indigo-500/20 active:scale-[0.98] disabled:opacity-50 transition">
                      {t('common:actions.submit')}
                    </button>
                    <button onClick={() => setActiveAction(null)} className="rounded-lg border border-slate-200 px-3 py-1.5 text-[13px] text-slate-600 hover:bg-slate-100 transition">{t('common:actions.cancel')}</button>
                  </div>
                </div>
              )}

              {!activeAction && (
                <div className="flex items-center gap-3">
                  <button onClick={() => setActiveAction('updateReserve')} className="rounded-lg bg-indigo-600 px-4 py-2 text-[13px] font-medium text-white hover:bg-indigo-700 shadow-sm shadow-indigo-500/20 active:scale-[0.98] transition">
                    {t('workbenches:claims.actions.updateReserve')}
                  </button>
                  <button onClick={() => setActiveAction('approveSettlement')} className="rounded-lg bg-green-600 px-4 py-2 text-[13px] font-medium text-white hover:bg-green-700 shadow-sm shadow-green-500/20 active:scale-[0.98] transition">
                    {t('workbenches:claims.actions.approveSettlement')}
                  </button>
                  <button onClick={() => setActiveAction('escalateToCco')} className="rounded-lg bg-amber-500 px-4 py-2 text-[13px] font-medium text-white hover:bg-amber-600 shadow-sm shadow-amber-500/20 active:scale-[0.98] transition">
                    {t('workbenches:claims.actions.escalateToCco')}
                  </button>
                  <button onClick={() => setActiveAction('closeClaim')} className="rounded-lg bg-slate-600 px-4 py-2 text-[13px] font-medium text-white hover:bg-slate-700 shadow-sm shadow-slate-500/20 active:scale-[0.98] transition">
                    {t('workbenches:claims.actions.closeClaim')}
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default ClaimsWorkbench;
