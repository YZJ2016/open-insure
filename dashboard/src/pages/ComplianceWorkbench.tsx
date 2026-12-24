import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, Cell, CartesianGrid } from 'recharts';
import StatusBadge from '../components/StatusBadge';
import ConfidenceBar from '../components/ConfidenceBar';
import EmptyState from '../components/EmptyState';
import { getDecisionAudit, getOverrideLog, getBiasChartData, getComplianceWorkbenchData, getBiasReport } from '../api/workbench';
import { formatDate } from '../utils/formatDate';
import { formatCurrency, formatNumber } from '../utils/formatCurrency';
import type { BiasAnalysis } from '../types';
import { Server, ClipboardList, BarChart3, RotateCcw } from 'lucide-react';
import { ChartSkeleton } from '../components/Skeleton';

const ComplianceWorkbench: React.FC = () => {
  const { t } = useTranslation(['workbenches', 'common']);
  const { data: compliance } = useQuery({ queryKey: ['compliance-wb'], queryFn: getComplianceWorkbenchData });
  const { data: auditItems = [] } = useQuery({ queryKey: ['decision-audit'], queryFn: getDecisionAudit });
  const { data: overrides = [] } = useQuery({ queryKey: ['override-log'], queryFn: getOverrideLog });
  const { data: biasData } = useQuery({ queryKey: ['bias-charts'], queryFn: getBiasChartData });
  const queryClient = useQueryClient();
  const { data: biasReport, isLoading: biasReportLoading } = useQuery({ queryKey: ['bias-report'], queryFn: getBiasReport, retry: false });
  const generateReport = useMutation({
    mutationFn: getBiasReport,
    onSuccess: (data) => queryClient.setQueryData(['bias-report'], data),
  });

  const [auditState, setAuditState] = useState<Record<string, { reviewed: boolean; flagged: boolean }>>({});

  const getAuditState = (id: string) => auditState[id] ?? { reviewed: false, flagged: false };

  const markReviewed = (id: string) => {
    setAuditState((prev) => ({ ...prev, [id]: { ...getAuditState(id), reviewed: true } }));
  };

  const flagIssue = (id: string) => {
    setAuditState((prev) => ({ ...prev, [id]: { ...getAuditState(id), flagged: true } }));
  };

  const aiSystems = compliance?.ai_systems ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t('workbenches:compliance.title')}</h1>
        <p className="text-sm text-slate-500 mt-0.5">{t('workbenches:compliance.subtitle')}</p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* ── Panel 1: AI System Inventory ── */}
        <div className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
          <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('workbenches:compliance.sections.aiInventory')}</h2>
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="sticky top-0 z-10 bg-slate-50/80 backdrop-blur-sm">
                <tr>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.name')}</th>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.version')}</th>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.riskClass')}</th>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.status')}</th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.decisions')}</th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wider text-slate-400">{t('workbenches:compliance.inventory.avgConf')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {aiSystems.length === 0 ? (
                  <tr>
                    <td colSpan={6}>
                      <EmptyState
                        icon={Server}
                        title={t('workbenches:compliance.inventory.emptyTitle')}
                        description={t('workbenches:compliance.inventory.emptyDesc')}
                      />
                    </td>
                  </tr>
                ) : aiSystems.map((sys) => (
                  <tr key={sys.id}>
                    <td className="px-3 py-2 font-medium text-slate-900">{sys.name}</td>
                    <td className="px-3 py-2 font-mono text-xs text-slate-500">v{sys.version}</td>
                    <td className="px-3 py-2">
                      <StatusBadge
                        label={sys.risk_category === 'high' ? t('workbenches:compliance.inventory.highRiskEuAiAct') : sys.risk_category}
                        variant={sys.risk_category === 'high' ? 'red' : sys.risk_category === 'limited' ? 'yellow' : 'green'}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge label={sys.status} variant={sys.status === 'active' ? 'green' : sys.status === 'testing' ? 'yellow' : 'gray'} />
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-slate-700">{sys.decisions_count || '—'}</td>
                    <td className="px-3 py-2 text-right font-mono text-slate-700">
                      {(sys as any).avg_confidence
                        ? `${Math.round((sys as any).avg_confidence * 100)}%`
                        : compliance ? `${Math.round(compliance.avg_confidence * 100)}%` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>            </table>
          </div>
        </div>

        {/* ── Panel 2: Decision Audit ── */}
        <div className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
          <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('workbenches:compliance.sections.decisionAudit')}</h2>
          <div className="space-y-3 max-h-[400px] overflow-y-auto">
            {auditItems.length === 0 ? (
              <EmptyState
                icon={ClipboardList}
                title={t('workbenches:compliance.audit.emptyTitle')}
                description={t('workbenches:compliance.audit.emptyDesc')}
                action={{ label: t('workbenches:compliance.audit.viewAgentDecisions'), href: "/agent-decisions" }}
              />
            ) : auditItems.map((item) => {
              const state = getAuditState(item.id);
              return (
                <div key={item.id} className={`rounded-lg border p-3 ${state.flagged ? 'border-red-200 bg-red-50' : state.reviewed ? 'border-green-200 bg-green-50' : 'border-slate-200'}`}>
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium text-slate-900">{item.agent}</span>
                      <StatusBadge label={item.decision_type} variant="blue" />
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-20"><ConfidenceBar value={item.confidence} /></div>
                      <span className="text-xs text-slate-400">{formatDate(item.timestamp, 'long')}</span>
                    </div>
                  </div>
                  <p className="text-xs text-slate-500 mb-1"><strong>{t('workbenches:compliance.audit.input')}</strong> {item.input_summary}</p>
                  <p className="text-xs text-slate-700 mb-1"><strong>{t('workbenches:compliance.audit.output')}</strong> {item.output}</p>
                  <details className="text-xs text-slate-500">
                    <summary className="cursor-pointer text-blue-600 hover:text-blue-800">{t('workbenches:compliance.audit.reasoningChain')}</summary>
                    <ol className="mt-1 ml-4 list-decimal space-y-0.5">
                      {item.reasoning_chain.map((step, i) => <li key={i}>{step}</li>)}
                    </ol>
                  </details>
                  <div className="mt-2 flex gap-2">
                    <button
                      onClick={() => markReviewed(item.id)}
                      disabled={state.reviewed}
                      className="rounded bg-green-600 px-2 py-1 text-xs text-white hover:bg-green-700 disabled:opacity-50"
                    >
                      {state.reviewed ? t('workbenches:compliance.audit.reviewed') : t('workbenches:compliance.audit.markReviewed')}
                    </button>
                    <button
                      onClick={() => flagIssue(item.id)}
                      disabled={state.flagged}
                      className="rounded bg-red-600 px-2 py-1 text-xs text-white hover:bg-red-700 disabled:opacity-50"
                    >
                      {state.flagged ? t('workbenches:compliance.audit.flagged') : t('workbenches:compliance.audit.flagIssue')}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* ── Panel 3: Bias Monitoring ── */}
        <div className="rounded-xl border border-slate-200/60 bg-white p-5 lg:col-span-2 shadow-[var(--shadow-xs)]">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-slate-800">{t('workbenches:compliance.sections.biasMonitoring')}</h2>
            <div className="flex items-center gap-3">
              {biasReport && (
                <StatusBadge
                  label={biasReport.overall_status === 'compliant' ? t('workbenches:compliance.bias.compliant') : t('workbenches:compliance.bias.flagged')}
                  variant={biasReport.overall_status === 'compliant' ? 'green' : 'red'}
                />
              )}
              <button
                onClick={() => generateReport.mutate()}
                disabled={generateReport.isPending}
                className="rounded bg-indigo-600 px-3 py-1 text-xs text-white shadow-sm shadow-indigo-500/20 active:scale-[0.98] hover:bg-indigo-700 disabled:opacity-50"
              >
                {generateReport.isPending ? t('workbenches:compliance.bias.generating') : t('workbenches:compliance.bias.generateReport')}
              </button>
            </div>
          </div>

          {/* Real bias report results */}
          {biasReport && (
            <div className="space-y-5">
              <div className="grid grid-cols-3 gap-3 text-xs">
                <div className="rounded bg-slate-50 px-3 py-2">
                  <span className="text-slate-500">{t('workbenches:compliance.bias.submissionsAnalyzed')}</span>
                  <p className="text-lg font-semibold text-slate-900">{formatNumber(biasReport.total_submissions_analyzed ?? 0)}</p>
                </div>
                <div className="rounded bg-slate-50 px-3 py-2">
                  <span className="text-slate-500">{t('workbenches:compliance.bias.euAiAct')}</span>
                  <p className="text-xs font-medium text-slate-700 mt-1">{biasReport.eu_ai_act_reference}</p>
                </div>
                <div className="rounded bg-slate-50 px-3 py-2">
                  <span className="text-slate-500">{t('workbenches:compliance.bias.recommendation')}</span>
                  <p className="text-xs font-medium text-slate-700 mt-1">{biasReport.recommendation}</p>
                </div>
              </div>

              {(biasReport.analyses ?? []).map((analysis: BiasAnalysis, idx: number) => {
                const chartData = Object.entries(analysis.groups).map(([name, g]) => ({
                  name,
                  rate: g.rate,
                  total: g.total,
                  flagged: analysis.flagged_groups.includes(name),
                }));
                return (
                  <div key={idx} className="rounded border border-slate-100 p-3">
                    <div className="flex items-center justify-between mb-2">
                      <h3 className="text-xs font-semibold text-slate-800">{analysis.metric}</h3>
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-slate-500">{t('workbenches:compliance.bias.fourFifthsRatio')}</span>
                        <span className={`text-xs font-mono font-bold ${analysis.passes_threshold ? 'text-green-600' : 'text-red-600'}`}>
                          {(analysis.four_fifths_ratio ?? 0).toFixed(4)}
                        </span>
                        <StatusBadge
                          label={analysis.passes_threshold ? t('workbenches:compliance.bias.pass') : t('workbenches:compliance.bias.fail')}
                          variant={analysis.passes_threshold ? 'green' : 'red'}
                        />
                      </div>
                    </div>
                    <ResponsiveContainer width="100%" height={180}>
                      <BarChart data={chartData} barCategoryGap="20%" maxBarSize={40}>
                        <CartesianGrid stroke="#f1f5f9" vertical={false} />
                        <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                        <YAxis domain={[0, 1]} axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
                        <Tooltip
                          content={({ active, payload, label }) => {
                            if (!active || !payload?.length) return null;
                            return (
                              <div className="rounded-lg border border-slate-200/60 bg-white/95 px-3 py-2 shadow-lg backdrop-blur-sm">
                                <p className="text-[11px] font-medium text-slate-400">{label}</p>
                                <p className="text-sm font-bold text-slate-800">{t('workbenches:compliance.bias.approvalRateTooltip', { rate: Math.round(Number(payload[0].value) * 100) })}</p>
                              </div>
                            );
                          }}
                        />
                        <Bar dataKey="rate" radius={[6, 6, 0, 0]}>
                          {chartData.map((entry, i) => (
                            <Cell key={i} fill={entry.flagged ? '#ef4444' : '#3b82f6'} />
                          ))}
                        </Bar>
                        <ReferenceLine y={0.8} stroke="#ef4444" strokeDasharray="4 4" label={{ value: t('workbenches:compliance.bias.fourFifthsLabel'), fill: '#ef4444', fontSize: 10 }} />
                      </BarChart>
                    </ResponsiveContainer>
                    {analysis.flagged_groups.length > 0 && (
                      <div className="mt-2 rounded bg-red-50 px-3 py-2 text-xs text-red-700">
                        <strong>{t('workbenches:compliance.bias.flaggedGroups')}</strong> {analysis.flagged_groups.join(', ')}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Fallback: static mock charts when no report loaded yet */}
          {!biasReport && biasData && (
            <div className="space-y-5">
              {/* Approval rates by sector */}
              <div>
                <h3 className="mb-2 text-xs font-semibold text-slate-800">{t('workbenches:compliance.bias.approvalBySector')}</h3>
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart data={biasData.approval_by_sector} barCategoryGap="20%" maxBarSize={40}>
                    <CartesianGrid stroke="#f1f5f9" vertical={false} />
                    <XAxis dataKey="sector" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <YAxis domain={[0, 1]} axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
                    <Tooltip
                      content={({ active, payload, label }) => {
                        if (!active || !payload?.length) return null;
                        return (
                          <div className="rounded-lg border border-slate-200/60 bg-white/95 px-3 py-2 shadow-lg backdrop-blur-sm">
                            <p className="text-[11px] font-medium text-slate-400">{label}</p>
                            <p className="text-sm font-bold text-slate-800">{t('workbenches:compliance.bias.approvalRateTooltip', { rate: Math.round(Number(payload[0].value) * 100) })}</p>
                          </div>
                        );
                      }}
                    />
                    <Bar dataKey="rate" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                    <ReferenceLine y={0.8} stroke="#ef4444" strokeDasharray="4 4" label={{ value: t('workbenches:compliance.bias.fourFifthsLabel'), fill: '#ef4444', fontSize: 10 }} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Premium distribution by company size */}
              <div>
                <h3 className="mb-2 text-xs font-semibold text-slate-800">{t('workbenches:compliance.bias.premiumBySize')}</h3>
                <ResponsiveContainer width="100%" height={160}>
                  <BarChart data={biasData.premium_by_size} barCategoryGap="20%" maxBarSize={40}>
                    <CartesianGrid stroke="#f1f5f9" vertical={false} />
                    <XAxis dataKey="size" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                    <YAxis axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} tickFormatter={(v: number) => `$${(v / 1000).toFixed(0)}K`} />
                    <Tooltip
                      content={({ active, payload, label }) => {
                        if (!active || !payload?.length) return null;
                        return (
                          <div className="rounded-lg border border-slate-200/60 bg-white/95 px-3 py-2 shadow-lg backdrop-blur-sm">
                            <p className="text-[11px] font-medium text-slate-400">{label}</p>
                            <p className="text-sm font-bold text-slate-800">{formatCurrency(Number(payload[0].value), 'USD')}</p>
                          </div>
                        );
                      }}
                    />
                    <Bar dataKey="median" fill="#8b5cf6" radius={[6, 6, 0, 0]} name={t('workbenches:compliance.bias.medianPremium')} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Disparate Impact Ratios */}
              <div>
                <h3 className="mb-2 text-xs font-semibold text-slate-800">{t('workbenches:compliance.bias.disparateImpact')}</h3>
                <div className="space-y-2">
                  {biasData.disparate_impact.map((di, i) => (
                    <div key={i} className="flex items-center gap-3">
                      <span className="w-32 text-xs text-slate-600">{di.category}</span>
                      <div className="flex-1">
                        <div className="relative h-4 w-full overflow-hidden rounded-full bg-slate-200">
                          <div
                            className={`h-4 rounded-full ${di.ratio >= di.threshold ? 'bg-green-500' : 'bg-red-500'}`}
                            style={{ width: `${di.ratio * 100}%` }}
                          />
                          <div
                            className="absolute top-0 h-4 w-0.5 bg-red-600"
                            style={{ left: `${di.threshold * 100}%` }}
                            title={t('workbenches:compliance.bias.thresholdTitle', { threshold: di.threshold })}
                          />
                        </div>
                      </div>
                      <span className="w-12 text-right text-xs font-mono text-slate-700">{di.ratio.toFixed(2)}</span>
                      {di.ratio < di.threshold && (
                        <StatusBadge label={t('workbenches:compliance.bias.alert')} variant="red" />
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {biasReportLoading && (
            <div className="py-4">
              <ChartSkeleton height={180} />
            </div>
          )}

          {!biasReportLoading && !biasReport && !biasData && (
            <EmptyState
              icon={BarChart3}
              title={t('workbenches:compliance.bias.emptyTitle')}
              description={t('workbenches:compliance.bias.emptyDesc')}
            />
          )}
        </div>

        {/* ── Panel 4: Override Log ── */}
        <div className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
          <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('workbenches:compliance.sections.overrideLog')}</h2>
          <div className="space-y-3 max-h-[400px] overflow-y-auto">
            {overrides.length === 0 ? (
              <EmptyState
                icon={RotateCcw}
                title={t('workbenches:compliance.overrides.emptyTitle')}
                description={t('workbenches:compliance.overrides.emptyDesc')}
              />
            ) : overrides.map((ov) => (
              <div key={ov.id} className="rounded-xl border border-slate-200/60 p-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-sm font-medium text-slate-900">{ov.who}</span>
                  <span className="text-xs text-slate-400">{formatDate(ov.timestamp, 'long')}</span>
                </div>
                <p className="text-xs text-slate-500 mb-1"><strong>{t('workbenches:compliance.overrides.decisionType')}</strong> {ov.decision_type}</p>
                <div className="grid grid-cols-2 gap-2 mb-1">
                  <div className="rounded bg-red-50 px-2 py-1 text-xs text-red-700">
                    <strong>{t('workbenches:compliance.overrides.original')}</strong> {ov.original_recommendation}
                  </div>
                  <div className="rounded bg-green-50 px-2 py-1 text-xs text-green-700">
                    <strong>{t('workbenches:compliance.overrides.override')}</strong> {ov.override_to}
                  </div>
                </div>
                <p className="text-xs text-slate-600"><strong>{t('workbenches:compliance.overrides.reason')}</strong> {ov.reason}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export default ComplianceWorkbench;
