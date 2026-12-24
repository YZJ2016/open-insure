import React, { useState, useMemo, useCallback } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useQuery, keepPreviousData } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Plus, Play, Sparkles, Eye, Loader2, Search, ChevronLeft, ChevronRight } from 'lucide-react';
import DataTable, { type Column } from '../components/DataTable';
import StatusBadge from '../components/StatusBadge';
import ConfirmDialog from '../components/ConfirmDialog';
import { TableSkeleton } from '../components/Skeleton';
import { ToastContainer } from '../components/Toast';
import { useToast } from '../components/useToast';
import { getSubmissionsPaginated } from '../api/submissions';
import client from '../api/client';
import type { Submission, SubmissionStatus } from '../types';
import { lobShortName } from '../utils/lobLabels';
import { formatDate } from '../utils/formatDate';
import { formatCurrency } from '../utils/formatCurrency';

const statusVariant: Record<SubmissionStatus, 'blue' | 'yellow' | 'orange' | 'green' | 'purple' | 'red' | 'cyan'> = {
  received: 'blue',
  triaging: 'yellow',
  underwriting: 'orange',
  quoted: 'green',
  bound: 'purple',
  declined: 'red',
  referred: 'cyan',
};

const priorityVariant = (p: string) =>
  p === 'urgent' ? 'red' : p === 'high' ? 'orange' : p === 'medium' ? 'yellow' : 'gray';


const Submissions: React.FC = () => {
  const navigate = useNavigate();
  const { t } = useTranslation(['submissions', 'common']);
  const PAGE_SIZE = 20;
  const [currentPage, setCurrentPage] = useState(1);
  const skip = (currentPage - 1) * PAGE_SIZE;

  const { data: pageData, isLoading, refetch } = useQuery({
    queryKey: ['submissions', currentPage],
    queryFn: () => getSubmissionsPaginated(skip, PAGE_SIZE),
    placeholderData: keepPreviousData,
  });

  const submissions: Submission[] = pageData?.items ?? [];
  const totalItems = pageData?.total ?? 0;
  const totalPages = Math.ceil(totalItems / PAGE_SIZE);

  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [lobFilter, setLobFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');

  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const { toasts, addToast, dismissToast } = useToast();

  // Bind confirmation dialog state
  const [bindConfirm, setBindConfirm] = useState<{ id: string; event: React.MouseEvent } | null>(null);

  const formatMoney = (n: number) => formatCurrency(n, 'USD');

  const handleAction = useCallback(async (id: string, action: 'triage' | 'quote' | 'bind', e: React.MouseEvent) => {
    e.stopPropagation();
    setActionLoading(`${id}-${action}`);
    try {
      const { data } = await client.post(`/submissions/${id}/${action}`);
      await refetch();
      if (action === 'triage') {
        const score = data?.risk_score ?? data?.risk_data?.risk_score ?? '—';
        const rec = data?.recommendation ?? data?.risk_data?.recommendation ?? '';
        addToast(
          'success',
          rec
            ? t('submissions:toasts.triagedWithRec', { score, rec })
            : t('submissions:toasts.triaged', { score }),
        );
      } else if (action === 'quote') {
        const premium = data?.premium ?? data?.quote?.premium;
        addToast(
          'success',
          premium != null
            ? t('submissions:toasts.quotedWithPremium', { premium: formatMoney(premium) })
            : t('submissions:toasts.quoted'),
        );
      } else if (action === 'bind') {
        const policyId = data?.policy_id ?? data?.policy_number ?? '';
        addToast(
          'success',
          policyId
            ? t('submissions:toasts.boundWithPolicy', { policyId })
            : t('submissions:toasts.bound'),
        );
      }
    } catch (err: unknown) {
      // On timeout/network errors, check if the action actually succeeded server-side
      const isTimeout = (err as { code?: string })?.code === 'ECONNABORTED'
        || (err as { message?: string })?.message?.includes('timeout');
      if (isTimeout) {
        try {
          const { data: updated } = await client.get(`/submissions/${id}`);
          const expectedStatus = action === 'triage' ? 'underwriting' : action === 'quote' ? 'quoted' : 'bound';
          if (updated?.status === expectedStatus) {
            await refetch();
            addToast('success', t('submissions:toasts.completedSlow', { action: t(`submissions:actions.${action}`) }));
            return;
          }
        } catch { /* ignore verification errors */ }
      }
      const msg = (err as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail
        ?? (err as { message?: string })?.message ?? 'Unknown error';
      addToast('error', t('submissions:toasts.failed', { action: t(`submissions:actions.${action}`), msg }));
    } finally {
      setActionLoading(null);
    }
  }, [refetch, addToast, t]);

  const filtered = useMemo(() => {
    let list = submissions;
    if (statusFilter !== 'all') list = list.filter((s) => s.status === statusFilter);
    if (lobFilter !== 'all') list = list.filter((s) => s.lob === lobFilter);
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter((s) =>
        s.applicant_name?.toLowerCase().includes(q) ||
        s.company_name?.toLowerCase().includes(q) ||
        (s.submission_number || s.id)?.toLowerCase().includes(q)
      );
    }
    return list;
  }, [submissions, statusFilter, lobFilter, searchQuery]);

  const columns: Column<Submission>[] = [
    { key: 'id', header: t('submissions:columns.id'), render: (r) => <span className="font-mono text-xs">{r.submission_number || r.id}</span>, sortable: true, sortValue: (r) => r.submission_number || r.id },
    { key: 'applicant', header: t('submissions:columns.applicant'), render: (r) => (
        <div>
          <p className="font-medium text-slate-900">{r.applicant_name}</p>
          <p className="text-xs text-slate-400">{r.company_name}</p>
        </div>
      ), sortable: true, sortValue: (r) => r.applicant_name },
    { key: 'lob', header: t('submissions:columns.lob'), render: (r) => lobShortName(r.lob), sortable: true, sortValue: (r) => r.lob, className: 'hidden md:table-cell' },
    { key: 'status', header: t('submissions:columns.status'), render: (r) => <StatusBadge label={r.status} variant={statusVariant[r.status] || 'gray'} /> },
    { key: 'risk', header: t('submissions:columns.riskScore'), render: (r) => (
        <span className={`font-mono text-sm ${r.risk_score >= 7 ? 'text-red-600 font-semibold' : r.risk_score >= 4 ? 'text-amber-600' : 'text-slate-600'}`}>
          {r.risk_score || '—'}
        </span>
      ), sortable: true, sortValue: (r) => r.risk_score, className: 'hidden lg:table-cell' },
    { key: 'priority', header: t('submissions:columns.priority'), render: (r) => <StatusBadge label={r.priority} variant={priorityVariant(r.priority)} />, className: 'hidden lg:table-cell' },
    { key: 'assigned', header: t('submissions:columns.assignedTo'), render: (r) => r.assigned_to ?? <span className="text-slate-300">{t('submissions:unassigned')}</span>, className: 'hidden lg:table-cell' },
    { key: 'date', header: t('submissions:columns.received'), render: (r) => formatDate(r.received_date), sortable: true, sortValue: (r) => r.received_date, className: 'hidden md:table-cell' },
    { key: 'actions', header: t('submissions:columns.actions'), render: (r) => {
      const loading = actionLoading?.startsWith(r.id);
      return (
        <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
          {r.status === 'received' && (
            <button
              onClick={(e) => handleAction(r.id, 'triage', e)}
              disabled={!!loading}
              className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-2.5 py-1 text-xs font-medium text-white shadow-sm hover:bg-blue-700 active:scale-[0.97] disabled:opacity-50 transition-all"
            >
              {actionLoading === `${r.id}-triage` ? <Loader2 size={11} className="animate-spin" /> : <Sparkles size={11} />}
              {t('submissions:actions.triage')}
            </button>
          )}
          {r.status === 'underwriting' && (
            <button
              onClick={(e) => handleAction(r.id, 'quote', e)}
              disabled={!!loading}
              className="inline-flex items-center gap-1 rounded-md bg-green-600 px-2.5 py-1 text-xs font-medium text-white shadow-sm hover:bg-green-700 active:scale-[0.97] disabled:opacity-50 transition-all"
            >
              {actionLoading === `${r.id}-quote` ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
              {t('submissions:actions.quote')}
            </button>
          )}
          {r.status === 'quoted' && (
            <button
              onClick={(e) => { e.stopPropagation(); setBindConfirm({ id: r.id, event: e }); }}
              disabled={!!loading}
              className="inline-flex items-center gap-1 rounded-md bg-purple-600 px-2.5 py-1 text-xs font-medium text-white shadow-sm hover:bg-purple-700 active:scale-[0.97] disabled:opacity-50 transition-all"
            >
              {actionLoading === `${r.id}-bind` ? <Loader2 size={11} className="animate-spin" /> : null}
              {t('submissions:actions.bind')}
            </button>
          )}
          <button
            onClick={(e) => { e.stopPropagation(); navigate(`/submissions/${r.id}`); }}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200/60 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50 transition-all"
          >
            <Eye size={11} />
            {t('submissions:actions.view')}
          </button>
        </div>
      );
    }},
  ];

  if (isLoading) return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="skeleton-text" style={{ width: '160px', height: '28px' }} />
        <div className="skeleton" style={{ width: '140px', height: '36px', borderRadius: '0.5rem' }} />
      </div>
      <TableSkeleton rows={8} columns={8} />
    </div>
  );

  return (
    <div className="space-y-4">
      <ToastContainer toasts={toasts} onDismiss={dismissToast} />

      {/* AI processing overlay (#127) */}
      {actionLoading && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-sm" role="alertdialog" aria-label={t('submissions:aiProcessingAria')} aria-busy="true">
          <div className="flex flex-col items-center gap-4 rounded-2xl border border-slate-200/60 bg-white px-10 py-8 shadow-xl">
            <Loader2 size={36} className="animate-spin text-indigo-600" />
            <div className="text-center">
              <p className="text-base font-semibold text-slate-900">{t('submissions:aiProcessing')}</p>
              <p className="mt-1 text-sm text-slate-500">{t('submissions:aiProcessingHint')}</p>
            </div>
          </div>
        </div>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">{t('submissions:title')}</h1>
          <p className="text-sm text-slate-500 mt-0.5">{t('submissions:subtitle')}</p>
        </div>
        <Link to="/submissions/new" className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm shadow-indigo-500/20 hover:bg-indigo-700 active:scale-[0.98] transition-all">
          <Plus size={16} /> {t('submissions:newSubmission')}
        </Link>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden="true" />
          <input
            type="text"
            placeholder={t('submissions:searchPlaceholder')}
            value={searchQuery}
            onChange={(e) => { setSearchQuery(e.target.value); setCurrentPage(1); }}
            className="rounded-lg border border-slate-200/60 bg-white pl-9 pr-3 py-2 text-sm text-slate-600 placeholder:text-slate-400 focus:border-indigo-400 focus:ring-1 focus:ring-indigo-400 outline-none transition w-full sm:w-64"
            aria-label={t('submissions:searchAria')}
          />
        </div>
        <select
          className="rounded-lg border border-slate-200/60 bg-white px-3 py-2 text-sm text-slate-600"
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setCurrentPage(1); }}
          aria-label={t('submissions:filterStatusAria')}
        >
          <option value="all">{t('submissions:allStatuses')}</option>
          {Object.keys(statusVariant).map((s) => (
            <option key={s} value={s}>{t(`common:statuses.${s}` as never, { defaultValue: s })}</option>
          ))}
        </select>
        <select
          className="rounded-lg border border-slate-200/60 bg-white px-3 py-2 text-sm text-slate-600"
          value={lobFilter}
          onChange={(e) => { setLobFilter(e.target.value); setCurrentPage(1); }}
          aria-label={t('submissions:filterLobAria')}
        >
          <option value="all">{t('submissions:allLobs')}</option>
          {[...new Set(submissions.map((s) => s.lob))].sort().map((k) => (
            <option key={k} value={k}>{lobShortName(k)}</option>
          ))}
        </select>
        <span className="text-[11px] font-medium text-slate-400">{t('submissions:countSummary', { total: totalItems, shown: filtered.length })}</span>
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        keyExtractor={(r) => r.id}
        onRowClick={(r) => navigate(`/submissions/${r.id}`)}
      />

      {/* Bind confirmation dialog */}
      <ConfirmDialog
        open={!!bindConfirm}
        title={t('submissions:confirmBind.title')}
        message={t('submissions:confirmBind.message')}
        confirmLabel={t('submissions:confirmBind.confirm')}
        cancelLabel={t('common:actions.cancel')}
        variant="warning"
        onConfirm={() => {
          if (bindConfirm) {
            handleAction(bindConfirm.id, 'bind', bindConfirm.event);
            setBindConfirm(null);
          }
        }}
        onCancel={() => setBindConfirm(null)}
      />

      <div className="flex items-center justify-between rounded-xl border border-slate-200/60 bg-white px-4 py-3">
        <span className="text-xs text-slate-500">
          {totalItems > 0
            ? t('submissions:showingRange', { from: skip + 1, to: Math.min(skip + PAGE_SIZE, totalItems), total: totalItems })
            : t('submissions:noSubmissions')}
        </span>
        <div className="flex items-center gap-2">
          <button
            disabled={currentPage <= 1}
            onClick={() => setCurrentPage((p) => p - 1)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200/60 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <ChevronLeft size={14} /> {t('submissions:previous')}
          </button>
          <span className="text-sm text-slate-700">{t('submissions:pageOf', { current: currentPage, total: totalPages || 1 })}</span>
          <button
            disabled={currentPage >= totalPages}
            onClick={() => setCurrentPage((p) => p + 1)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200/60 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {t('submissions:next')} <ChevronRight size={14} />
          </button>
        </div>
      </div>
    </div>
  );
};

export default Submissions;
