import { useState } from 'react';

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';

import { useTranslation } from 'react-i18next';

import { BookOpen, FileText, ShieldCheck, Scale, Shield, Loader2, Search, Pencil, X, Check, Globe, Building2, RefreshCw } from 'lucide-react';

import { getGuidelines, getRatingFactors, getCoverageOptions, getClaimsPrecedents, getComplianceRules, searchKnowledge, updateGuidelines, getIndustryProfiles, getJurisdictionRules, getSyncStatus } from '../api/knowledge';

import EmptyState from '../components/EmptyState';

import { formatCurrency } from '../utils/formatCurrency';



type KnowledgeTab = 'guidelines' | 'rating' | 'coverage' | 'claims' | 'compliance' | 'industry' | 'jurisdiction';



const TABS: { key: KnowledgeTab; icon: typeof BookOpen }[] = [

  { key: 'guidelines', icon: BookOpen },

  { key: 'rating', icon: FileText },

  { key: 'coverage', icon: Shield },

  { key: 'claims', icon: Scale },

  { key: 'compliance', icon: ShieldCheck },

  { key: 'industry', icon: Building2 },

  { key: 'jurisdiction', icon: Globe },

];



const LOBS = ['cyber', 'general_liability', 'property'] as const;



const KNOWN_FIELDS = new Set([

  'target_industries',

  'revenue_range',

  'employee_range',

  'sic_codes',

  'min_security_score',

  'required_controls',

  'preferred_controls',

  'max_prior_incidents',

  'exclusions',

  'subjectivities',

  'common_costs',

  'red_flags',

  'common_patterns',

  'recovery_rate',

  'notification_deadlines',

  'requirement',

  'key_provisions',

  'penalties',

  'data_retention',

  'right_to_explanation',

  'regulatory_frameworks',

  'key_risks',

  'typical_claim_types',

  'avg_breach_cost_per_record',

  'regulatory_fine_exposure',

  'requirements',

  'notification_deadline',

  'key_regulations',

]);



function formatLabel(key: string): string {

  return key.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

}



function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {

  return (

    <div className={`rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)] ${className}`}>

      {children}

    </div>

  );

}



function LoadingState() {

  const { t } = useTranslation(['governance', 'common']);

  return (

    <div className="flex flex-col items-center justify-center py-16 text-center">

      <Loader2 size={28} className="animate-spin text-indigo-500 mb-3" />

      <p className="text-sm text-slate-500">{t('governance:knowledge.loading')}</p>

    </div>

  );

}



function ErrorState({ message }: { message: string }) {

  return (

    <div className="flex flex-col items-center justify-center py-16 text-center">

      <p className="text-sm text-red-500">{message}</p>

    </div>

  );

}



function FieldRow({ label, value }: { label: string; value: unknown }) {

  const { t } = useTranslation(['governance', 'common']);

  if (value == null) return null;



  let display: React.ReactNode;

  if (Array.isArray(value)) {

    display = value.length > 0 ? value.join(', ') : '—';

  } else if (typeof value === 'object') {

    display = (

      <pre className="mt-1 whitespace-pre-wrap text-xs text-slate-600 bg-slate-50 rounded-lg p-2">

        {JSON.stringify(value, null, 2)}

      </pre>

    );

  } else {

    display = String(value);

  }



  const labelText = KNOWN_FIELDS.has(label)

    ? String(t(`governance:knowledge.fields.${label}` as never))

    : formatLabel(label);



  return (

    <div className="py-1.5">

      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{labelText}</span>

      <div className="text-sm text-slate-700 mt-0.5">{display}</div>

    </div>

  );

}



function Badge({ children, color = 'indigo' }: { children: React.ReactNode; color?: string }) {

  const colors: Record<string, string> = {

    indigo: 'bg-indigo-50 text-indigo-600',

    green: 'bg-emerald-50 text-emerald-600',

    amber: 'bg-amber-50 text-amber-700',

    red: 'bg-red-50 text-red-600',

  };

  return (

    <span className={`text-xs font-semibold rounded-full px-2.5 py-0.5 ${colors[color] || colors.indigo}`}>

      {children}

    </span>

  );

}



/* ── Search Bar ── */

function SearchBar({ onSearch }: { onSearch: (q: string) => void }) {

  const { t } = useTranslation(['governance', 'common']);

  const [query, setQuery] = useState('');

  return (

    <div className="relative w-full max-w-md">

      <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />

      <input

        type="text"

        placeholder={t('governance:knowledge.search.placeholder')}

        value={query}

        onChange={(e) => setQuery(e.target.value)}

        onKeyDown={(e) => { if (e.key === 'Enter' && query.trim()) onSearch(query.trim()); }}

        className="w-full pl-9 pr-4 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-200 focus:border-indigo-400"

      />

    </div>

  );

}



/* ── Search Results ── */

function SearchResults({ query, onClose }: { query: string; onClose: () => void }) {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading, isError } = useQuery({

    queryKey: ['knowledge-search', query],

    queryFn: () => searchKnowledge(query),

    enabled: !!query,

  });



  return (

    <Card className="mb-6">

      <div className="flex items-center justify-between mb-3">

        <h3 className="text-sm font-semibold text-slate-800">

          {t('governance:knowledge.search.resultsTitle', { query })}

        </h3>

        <button onClick={onClose} className="p-1 hover:bg-slate-100 rounded-lg">

          <X size={16} className="text-slate-400" />

        </button>

      </div>

      {isLoading && <LoadingState />}

      {isError && <ErrorState message={t('governance:knowledge.search.failed')} />}

      {data && data.results?.length === 0 && <p className="text-sm text-slate-500">{t('governance:knowledge.search.noResults')}</p>}

      {data && data.results?.length > 0 && (

        <div className="space-y-3">

          {data.results.map((r: Record<string, unknown>, i: number) => (

            <div key={i} className="border-l-2 border-indigo-200 pl-3 py-1">

              <div className="flex items-center gap-2 mb-1">

                <Badge>{String(r.category || r.entityType || t('governance:knowledge.search.unknownCategory'))}</Badge>

                <span className="text-xs text-slate-400">{String(r.id)}</span>

              </div>

              <p className="text-sm text-slate-700">{String(r.content || '')}</p>

            </div>

          ))}

        </div>

      )}

    </Card>

  );

}



/* ── Guidelines Tab ── */

function GuidelinesTab() {

  const { t } = useTranslation(['governance', 'common']);

  const queryClient = useQueryClient();

  const [editing, setEditing] = useState<string | null>(null);

  const [editJson, setEditJson] = useState('');



  const queries = LOBS.map((lob) =>

    // eslint-disable-next-line react-hooks/rules-of-hooks

    useQuery({

      queryKey: ['knowledge-guidelines', lob],

      queryFn: () => getGuidelines(lob),

      retry: 1,

    }),

  );



  const mutation = useMutation({

    mutationFn: ({ lob, data }: { lob: string; data: Record<string, unknown> }) => updateGuidelines(lob, data),

    onSuccess: (_data, vars) => {

      queryClient.invalidateQueries({ queryKey: ['knowledge-guidelines', vars.lob] });

      setEditing(null);

    },

  });



  const isLoading = queries.some((q) => q.isLoading);

  const isError = queries.every((q) => q.isError);



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.guidelines.loadError')} />;



  const allEmpty = queries.every((q) => !q.data?.guidelines?.length);

  if (allEmpty) {

    return (

      <EmptyState

        icon={BookOpen}

        title={t('governance:knowledge.guidelines.emptyTitle')}

        description={t('governance:knowledge.guidelines.emptyDesc')}

      />

    );

  }



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">

      {queries.map((q, i) => {

        const lob = LOBS[i];

        const data = q.data;

        if (!data?.guidelines?.length) return null;



        return data.guidelines.map((g: Record<string, unknown>, gi: number) => {

          const isEditing = editing === lob;

          const appetite = g.appetite as Record<string, unknown> | undefined;

          const secReq = appetite?.security_requirements as Record<string, unknown> | undefined;



          return (

            <Card key={`${lob}-${gi}`}>

              <div className="flex items-center justify-between mb-3">

                <h3 className="text-sm font-semibold text-slate-800">{String(t(`governance:knowledge.lobs.${lob}` as never))}</h3>

                {!isEditing ? (

                  <button

                    onClick={() => { setEditing(lob); setEditJson(JSON.stringify(g, null, 2)); }}

                    className="p-1.5 hover:bg-slate-100 rounded-lg"

                    title={t('governance:knowledge.guidelines.editTitle')}

                  >

                    <Pencil size={14} className="text-slate-400" />

                  </button>

                ) : (

                  <div className="flex gap-1">

                    <button

                      onClick={() => {

                        try { mutation.mutate({ lob, data: JSON.parse(editJson) }); } catch { /* ignore parse errors */ }

                      }}

                      className="p-1.5 hover:bg-emerald-50 rounded-lg"

                      title={t('governance:knowledge.guidelines.saveTitle')}

                    >

                      <Check size={14} className="text-emerald-600" />

                    </button>

                    <button onClick={() => setEditing(null)} className="p-1.5 hover:bg-slate-100 rounded-lg" title={t('governance:knowledge.guidelines.cancelTitle')}>

                      <X size={14} className="text-slate-400" />

                    </button>

                  </div>

                )}

              </div>

              {isEditing ? (

                <textarea

                  value={editJson}

                  onChange={(e) => setEditJson(e.target.value)}

                  className="w-full h-64 text-xs font-mono border border-slate-200 rounded-lg p-2 focus:outline-none focus:ring-2 focus:ring-indigo-200"

                />

              ) : (

                <div className="divide-y divide-slate-100">

                  {appetite && (

                    <>

                      <FieldRow label="target_industries" value={(appetite.target_industries as string[])?.join(', ')} />

                      <FieldRow label="revenue_range" value={

                        appetite.revenue_range

                          ? `${formatCurrency((appetite.revenue_range as Record<string, number>).min, 'USD')} - ${formatCurrency((appetite.revenue_range as Record<string, number>).max, 'USD')}`

                          : undefined

                      } />

                      <FieldRow label="employee_range" value={appetite.employee_range} />

                      <FieldRow label="sic_codes" value={appetite.sic_codes} />

                      {secReq && (

                        <>

                          <FieldRow label="min_security_score" value={secReq.minimum_score} />

                          <FieldRow label="required_controls" value={secReq.required_controls} />

                          <FieldRow label="preferred_controls" value={secReq.preferred_controls} />

                        </>

                      )}

                      <FieldRow label="max_prior_incidents" value={appetite.max_prior_incidents} />

                    </>

                  )}

                  <FieldRow label="exclusions" value={g.exclusions} />

                  <FieldRow label="subjectivities" value={g.subjectivities} />

                </div>

              )}

            </Card>

          );

        });

      })}

    </div>

  );

}



/* ── Rating Factors Tab ── */

function RatingFactorsTab() {

  const { t } = useTranslation(['governance', 'common']);

  const queries = LOBS.map((lob) =>

    // eslint-disable-next-line react-hooks/rules-of-hooks

    useQuery({

      queryKey: ['knowledge-rating-factors', lob],

      queryFn: () => getRatingFactors(lob),

      retry: 1,

    }),

  );



  const isLoading = queries.some((q) => q.isLoading);

  const isError = queries.every((q) => q.isError);



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.rating.loadError')} />;



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">

      {queries.map((q, i) => {

        const lob = LOBS[i];

        const data = q.data;

        if (!data?.rating_factors) return null;

        const rf = data.rating_factors as Record<string, unknown>;



        return (

          <Card key={lob}>

            <h3 className="text-sm font-semibold text-slate-800 mb-3">{String(t(`governance:knowledge.lobs.${lob}` as never))}</h3>

            <div className="space-y-3">

              <div className="flex items-center gap-2">

                <span className="text-xs text-slate-500">{t('governance:knowledge.rating.baseRate')}</span>

                <Badge color="green">

                  {t('governance:knowledge.rating.per1kRevenue', { rate: String(rf.base_rate_per_1000) })}

                </Badge>

              </div>

              <div className="flex items-center gap-2">

                <span className="text-xs text-slate-500">{t('governance:knowledge.rating.minPremium')}</span>

                <Badge color="amber">{formatCurrency(rf.minimum_premium as number, 'USD')}</Badge>

              </div>

              {Object.entries(rf).filter(([k]) => k.endsWith('_factors')).map(([key, factors]) => (

                <div key={key}>

                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">{formatLabel(key)}</p>

                  <div className="bg-slate-50 rounded-lg p-2">

                    <table className="w-full text-xs">

                      <tbody>

                        {Object.entries(factors as Record<string, number>).map(([fk, fv]) => (

                          <tr key={fk} className="border-b border-slate-100 last:border-0">

                            <td className="py-1 text-slate-600">{formatLabel(fk)}</td>

                            <td className="py-1 text-right font-mono">

                              <span className={fv < 1 ? 'text-emerald-600' : fv > 1 ? 'text-red-600' : 'text-slate-600'}>

                                {fv}x

                              </span>

                            </td>

                          </tr>

                        ))}

                      </tbody>

                    </table>

                  </div>

                </div>

              ))}

            </div>

          </Card>

        );

      })}

    </div>

  );

}



/* ── Coverage Options Tab ── */

function CoverageOptionsTab() {

  const { t } = useTranslation(['governance', 'common']);

  const queries = LOBS.map((lob) =>

    // eslint-disable-next-line react-hooks/rules-of-hooks

    useQuery({

      queryKey: ['knowledge-coverage-options', lob],

      queryFn: () => getCoverageOptions(lob),

      retry: 1,

    }),

  );



  const isLoading = queries.some((q) => q.isLoading);

  const isError = queries.every((q) => q.isError);



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.coverage.loadError')} />;



  return (

    <div className="space-y-6">

      {queries.map((q, i) => {

        const lob = LOBS[i];

        const data = q.data;

        if (!data?.coverage_options?.length) return null;



        return (

          <div key={lob}>

            <h3 className="text-sm font-semibold text-slate-800 mb-3">{String(t(`governance:knowledge.lobs.${lob}` as never))}</h3>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">

              {data.coverage_options.map((cov: Record<string, unknown>, ci: number) => (

                <Card key={ci} className="flex flex-col">

                  <div className="flex items-start justify-between mb-2">

                    <h4 className="text-sm font-medium text-slate-800">{String(cov.name)}</h4>

                    <Badge color="green">{formatCurrency(cov.default_limit as number, 'USD')}</Badge>

                  </div>

                  <p className="text-xs text-slate-500 flex-1">{String(cov.description)}</p>

                </Card>

              ))}

            </div>

          </div>

        );

      })}

    </div>

  );

}



/* ── Claims Precedents Tab ── */

function ClaimsPrecedentsTab() {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading, isError } = useQuery({

    queryKey: ['knowledge-claims-precedents'],

    queryFn: getClaimsPrecedents,

    retry: 1,

  });



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.claims.loadError')} />;

  if (!data?.precedents?.length) {

    return (

      <EmptyState

        icon={Scale}

        title={t('governance:knowledge.claims.emptyTitle')}

        description={t('governance:knowledge.claims.emptyDesc')}

      />

    );

  }



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2">

      {data.precedents.map((p: Record<string, unknown>, i: number) => {

        const reserveRange = p.typical_reserve_range as number[] | undefined;

        const cases = p.case_examples as Record<string, unknown>[] | undefined;



        return (

          <Card key={i}>

            <div className="flex items-center gap-2 mb-3">

              <h3 className="text-sm font-semibold text-slate-800">

                {formatLabel(String(Object.keys(data.precedents.length > 1 ? {} : p)[0] || t('governance:knowledge.claims.typeFallback', { num: i + 1 })))}

              </h3>

              {p.average_resolution_days != null && (

                <Badge color="amber">

                  {t('governance:knowledge.claims.daysAvg', { days: String(p.average_resolution_days) })}

                </Badge>

              )}

            </div>

            {reserveRange && (

              <div className="mb-2">

                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">

                  {t('governance:knowledge.claims.reserveRange')}

                </span>

                <p className="text-sm text-slate-700">

                  {formatCurrency(reserveRange[0], 'USD')} — {formatCurrency(reserveRange[1], 'USD')}

                </p>

              </div>

            )}

            <FieldRow label="common_costs" value={p.common_costs} />

            <FieldRow label="red_flags" value={p.red_flags} />

            {p.common_patterns != null ? <FieldRow label="common_patterns" value={p.common_patterns} /> : null}

            {p.recovery_rate != null && <FieldRow label="recovery_rate" value={`${(p.recovery_rate as number) * 100}%`} />}

            {p.notification_deadlines != null ? <FieldRow label="notification_deadlines" value={p.notification_deadlines} /> : null}

            {cases && cases.length > 0 && (

              <div className="mt-2">

                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">

                  {t('governance:knowledge.claims.caseExamples')}

                </span>

                <div className="mt-1 space-y-2">

                  {cases.map((ex, ci) => (

                    <div key={ci} className="bg-slate-50 rounded-lg p-2 text-xs">

                      <p className="text-slate-700 mb-1">{String(ex.description)}</p>

                      <div className="flex gap-3 text-slate-500">

                        <span>{t('governance:knowledge.claims.reserve', { amount: formatCurrency(ex.reserve as number, 'USD') })}</span>

                        <span>{t('governance:knowledge.claims.settlement', { amount: formatCurrency(ex.settlement as number, 'USD') })}</span>

                        <span>{t('governance:knowledge.claims.durationDays', { days: String(ex.duration_days) })}</span>

                      </div>

                    </div>

                  ))}

                </div>

              </div>

            )}

          </Card>

        );

      })}

    </div>

  );

}



/* ── Compliance Rules Tab ── */

function ComplianceRulesTab() {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading, isError } = useQuery({

    queryKey: ['knowledge-compliance-rules'],

    queryFn: getComplianceRules,

    retry: 1,

  });



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.compliance.loadError')} />;

  if (!data?.rules?.length) {

    return (

      <EmptyState

        icon={ShieldCheck}

        title={t('governance:knowledge.compliance.emptyTitle')}

        description={t('governance:knowledge.compliance.emptyDesc')}

      />

    );

  }



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">

      {data.rules.map((r: Record<string, unknown>, i: number) => {

        const articles = r.articles as Record<string, Record<string, string>> | undefined;



        return (

          <Card key={i}>

            <h3 className="text-sm font-semibold text-slate-800 mb-3">

              {formatLabel(String(Object.keys(r)[0] || t('governance:knowledge.compliance.frameworkFallback', { num: i + 1 })))}

            </h3>

            {articles && (

              <div className="space-y-2 mb-3">

                {Object.entries(articles).map(([key, art]) => (

                  <div key={key} className="bg-slate-50 rounded-lg p-2">

                    <div className="flex items-center gap-2 mb-1">

                      <Badge>{key.replace('_', ' ').toUpperCase()}</Badge>

                      <span className="text-xs font-medium text-slate-700">{art.title}</span>

                    </div>

                    <p className="text-xs text-slate-500">{art.requirement}</p>

                    {art.implementation && (

                      <p className="text-xs text-emerald-600 mt-1">✓ {art.implementation}</p>

                    )}

                  </div>

                ))}

              </div>

            )}

            {r.requirement != null ? <FieldRow label="requirement" value={r.requirement} /> : null}

            {r.key_provisions != null ? <FieldRow label="key_provisions" value={r.key_provisions} /> : null}

            {r.penalties != null ? <FieldRow label="penalties" value={r.penalties} /> : null}

            {r.data_retention_days != null ? (

              <FieldRow

                label="data_retention"

                value={t('governance:knowledge.compliance.years', { count: Math.round((r.data_retention_days as number) / 365) })}

              />

            ) : null}

            {r.right_to_explanation != null && (

              <FieldRow label="right_to_explanation" value={r.right_to_explanation ? t('common:yes') : t('common:no')} />

            )}

          </Card>

        );

      })}

    </div>

  );

}



/* ── Industry Profiles Tab ── */

function IndustryProfilesTab() {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading, isError } = useQuery({

    queryKey: ['knowledge-industry-profiles'],

    queryFn: getIndustryProfiles,

    retry: 1,

  });



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.industry.loadError')} />;

  if (!data?.profiles?.length) {

    return (

      <EmptyState

        icon={Building2}

        title={t('governance:knowledge.industry.emptyTitle')}

        description={t('governance:knowledge.industry.emptyDesc')}

      />

    );

  }



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">

      {data.profiles.map((p: Record<string, unknown>, i: number) => (

        <Card key={i}>

          <div className="flex items-center gap-2 mb-3">

            <h3 className="text-sm font-semibold text-slate-800">

              {formatLabel(String(p.industry || t('governance:knowledge.industry.industryFallback', { num: i + 1 })))}

            </h3>

            {p.premium_adjustment != null && (

              <Badge color={(p.premium_adjustment as number) > 1 ? 'red' : 'green'}>

                {t('governance:knowledge.industry.premiumMultiplier', { factor: String(p.premium_adjustment) })}

              </Badge>

            )}

          </div>

          <FieldRow label="regulatory_frameworks" value={p.regulatory_frameworks} />

          <FieldRow label="key_risks" value={p.key_risks} />

          <FieldRow label="required_controls" value={p.required_controls} />

          <FieldRow label="typical_claim_types" value={p.typical_claim_types} />

          {p.avg_breach_cost_per_record != null && (

            <FieldRow label="avg_breach_cost_per_record" value={formatCurrency(p.avg_breach_cost_per_record as number, 'USD')} />

          )}

          <FieldRow label="regulatory_fine_exposure" value={p.regulatory_fine_exposure} />

        </Card>

      ))}

    </div>

  );

}



/* ── Jurisdiction Rules Tab ── */

function JurisdictionRulesTab() {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading, isError } = useQuery({

    queryKey: ['knowledge-jurisdiction-rules'],

    queryFn: getJurisdictionRules,

    retry: 1,

  });



  if (isLoading) return <LoadingState />;

  if (isError) return <ErrorState message={t('governance:knowledge.jurisdiction.loadError')} />;

  if (!data?.rules?.length) {

    return (

      <EmptyState

        icon={Globe}

        title={t('governance:knowledge.jurisdiction.emptyTitle')}

        description={t('governance:knowledge.jurisdiction.emptyDesc')}

      />

    );

  }



  return (

    <div className="grid gap-5 sm:grid-cols-1 lg:grid-cols-2 xl:grid-cols-3">

      {data.rules.map((r: Record<string, unknown>, i: number) => (

        <Card key={i}>

          <div className="flex items-center gap-2 mb-3">

            <h3 className="text-sm font-semibold text-slate-800">

              {String(r.territory || t('governance:knowledge.jurisdiction.territoryFallback', { num: i + 1 }))}

            </h3>

            <Badge>{String(r.framework || t('governance:knowledge.jurisdiction.unknownFramework'))}</Badge>

          </div>

          <FieldRow label="requirements" value={r.requirements} />

          <FieldRow label="notification_deadline" value={r.notification_deadline} />

          <FieldRow label="key_regulations" value={r.key_regulations} />

        </Card>

      ))}

    </div>

  );

}



/* ── Sync Status Badge ── */

function SyncStatusBadge() {

  const { t } = useTranslation(['governance', 'common']);

  const { data, isLoading } = useQuery({

    queryKey: ['knowledge-sync-status'],

    queryFn: getSyncStatus,

    refetchInterval: 30_000,

    retry: 1,

  });



  if (isLoading) return null;



  const source = data?.source || 'unknown';

  const cosmosAvailable = data?.cosmos_available || false;



  return (

    <div className="flex items-center gap-2 text-xs">

      <RefreshCw size={12} className={cosmosAvailable ? 'text-emerald-500' : 'text-amber-500'} />

      <span className={cosmosAvailable ? 'text-emerald-600 font-medium' : 'text-amber-600 font-medium'}>

        {cosmosAvailable

          ? t('governance:knowledge.sync.cosmosSynced')

          : t('governance:knowledge.sync.inMemoryFallback')}

      </span>

      <span className="text-slate-400">

        {t('governance:knowledge.sync.source', { source })}

      </span>

    </div>

  );

}



/* ── Main Page ── */

export default function KnowledgePage() {

  const { t } = useTranslation(['governance', 'common']);

  const [activeTab, setActiveTab] = useState<KnowledgeTab>('guidelines');

  const [searchQuery, setSearchQuery] = useState<string | null>(null);



  return (

    <div className="space-y-6">

      {/* Header */}

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">

        <div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t('governance:knowledge.title')}</h1>

          <p className="mt-1 text-sm text-slate-500">{t('governance:knowledge.subtitle')}</p>

          <div className="mt-2">

            <SyncStatusBadge />

          </div>

        </div>

        <SearchBar onSearch={(q) => setSearchQuery(q)} />

      </div>



      {/* Search results */}

      {searchQuery && <SearchResults query={searchQuery} onClose={() => setSearchQuery(null)} />}



      {/* Tabs */}

      <div className="flex gap-1 rounded-xl bg-slate-100/60 p-1 w-fit flex-wrap">

        {TABS.map(({ key }) => (

          <button

            key={key}

            onClick={() => setActiveTab(key)}

            className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${

              activeTab === key

                ? 'bg-indigo-50 text-indigo-600'

                : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'

            }`}

          >

            {String(t(`governance:knowledge.tabs.${key}` as never))}

          </button>

        ))}

      </div>



      {/* Tab content */}

      {activeTab === 'guidelines' && <GuidelinesTab />}

      {activeTab === 'rating' && <RatingFactorsTab />}

      {activeTab === 'coverage' && <CoverageOptionsTab />}

      {activeTab === 'claims' && <ClaimsPrecedentsTab />}

      {activeTab === 'compliance' && <ComplianceRulesTab />}

      {activeTab === 'industry' && <IndustryProfilesTab />}

      {activeTab === 'jurisdiction' && <JurisdictionRulesTab />}

    </div>

  );

}

