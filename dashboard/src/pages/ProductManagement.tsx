import React, { useState, useMemo } from 'react';

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';

import { useTranslation } from 'react-i18next';

import {

  Package, Plus, ChevronRight, ArrowLeft, Save, Rocket, GitBranch,

  Shield, BarChart3, FileText, Settings, History, Globe, AlertTriangle,

  Pencil, Check, X, GripVertical, Trash2,

} from 'lucide-react';

import {

  AreaChart, Area, XAxis, YAxis, CartesianGrid,

  Tooltip, ResponsiveContainer, PieChart, Pie, Cell,

} from 'recharts';

import StatusBadge from '../components/StatusBadge';

import StatCard from '../components/StatCard';

import { useToast } from '../components/useToast';

import { ToastContainer } from '../components/Toast';

import { formatDate } from '../utils/formatDate';

import { formatCurrency, formatNumber } from '../utils/formatCurrency';

import {

  getProducts, getProduct, updateProduct, publishProduct,

  createProductVersion, getProductPerformance, createProduct,

} from '../api/products';

import type {

  ProductDetail, CoverageDefinition, RatingFactorTable,

  AppetiteRule, AuthorityLimit, ProductPerformance,

} from '../api/products';



/* ── Helpers ── */



const money = (n: number) => formatCurrency(n, 'USD');

const pct = (n: number) => `${Math.round(n * 100)}%`;

const statusVariant = (s: string) =>

  ({ active: 'green', draft: 'yellow', retired: 'gray', sunset: 'orange' }[s] ?? 'gray') as

    'green' | 'yellow' | 'gray' | 'orange';

const KNOWN_LOBS = new Set(['cyber', 'tech_eo', 'mpl']);

const KNOWN_PRODUCT_STATUSES = new Set(['active', 'draft', 'retired', 'sunset']);



/** Strip spurious backslash-escaping from dollar signs (e.g. \$50M → $50M). */

const unescDollar = (s: string | undefined | null): string =>

  (s ?? '').replace(/\\\$/g, '$');



type Tab = 'overview' | 'coverages' | 'rating' | 'appetite' | 'authority' | 'performance' | 'history';



/* ── Main Component ── */



const ProductManagement: React.FC = () => {

  const { t } = useTranslation(['governance', 'common']);

  const queryClient = useQueryClient();

  const { toasts, addToast, dismissToast } = useToast();

  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<Tab>('overview');

  const [statusFilter, setStatusFilter] = useState<string>('all');

  const [showCreate, setShowCreate] = useState(false);



  const getLobLabel = (l: string) =>

    KNOWN_LOBS.has(l) ? String(t(`governance:products.lobs.${l}` as never)) : l;



  const getStatusLabel = (s: string) =>

    KNOWN_PRODUCT_STATUSES.has(s) ? String(t(`governance:products.statuses.${s}` as never)) : s;



  /* ── Queries ── */

  const { data: products = [], isLoading } = useQuery({

    queryKey: ['products'],

    queryFn: getProducts,

  });



  const { data: detail } = useQuery({

    queryKey: ['product', selectedId],

    queryFn: () => getProduct(selectedId!),

    enabled: !!selectedId,

  });



  const { data: perf } = useQuery<ProductPerformance>({

    queryKey: ['product-performance', selectedId],

    queryFn: () => getProductPerformance(selectedId!),

    enabled: !!selectedId && activeTab === 'performance',

  });



  /* ── Mutations ── */

  const saveMutation = useMutation({

    mutationFn: (p: { id: string; body: Partial<ProductDetail> }) => updateProduct(p.id, p.body),

    onSuccess: () => {

      queryClient.invalidateQueries({ queryKey: ['products'] });

      queryClient.invalidateQueries({ queryKey: ['product', selectedId] });

      addToast('success', t('governance:products.toasts.saved'));

    },

    onError: () => addToast('error', t('governance:products.toasts.saveFailed')),

  });



  const publishMutation = useMutation({

    mutationFn: (id: string) => publishProduct(id),

    onSuccess: () => {

      queryClient.invalidateQueries({ queryKey: ['products'] });

      queryClient.invalidateQueries({ queryKey: ['product', selectedId] });

      addToast('success', t('governance:products.toasts.published'));

    },

    onError: (e: Error) => addToast('error', e.message || t('governance:products.toasts.publishFailed')),

  });



  const versionMutation = useMutation({

    mutationFn: (id: string) => createProductVersion(id),

    onSuccess: () => {

      queryClient.invalidateQueries({ queryKey: ['products'] });

      queryClient.invalidateQueries({ queryKey: ['product', selectedId] });

      addToast('success', t('governance:products.toasts.versionCreated'));

    },

    onError: () => addToast('error', t('governance:products.toasts.versionFailed')),

  });



  const createMutation = useMutation({

    mutationFn: (body: Partial<ProductDetail>) => createProduct(body),

    onSuccess: (p) => {

      queryClient.invalidateQueries({ queryKey: ['products'] });

      setSelectedId(p.id);

      setShowCreate(false);

      addToast('success', t('governance:products.toasts.created'));

    },

    onError: () => addToast('error', t('governance:products.toasts.createFailed')),

  });



  const filtered = useMemo(() => {

    if (statusFilter === 'all') return products;

    return products.filter((p) => p.status === statusFilter);

  }, [products, statusFilter]);



  /* ── Sub-views ── */



  if (showCreate) {

    return (

      <>

        <CreateProductView

          onCancel={() => setShowCreate(false)}

          onCreate={(body) => createMutation.mutate(body)}

          isLoading={createMutation.isPending}

        />

        <ToastContainer toasts={toasts} onDismiss={dismissToast} />

      </>

    );

  }



  if (selectedId && detail) {

    return (

      <>

        <ProductDetailView

          product={detail}

          performance={perf ?? null}

          activeTab={activeTab}

          onTabChange={setActiveTab}

          onBack={() => { setSelectedId(null); setActiveTab('overview'); }}

          onSave={(body) => saveMutation.mutate({ id: detail.id, body })}

          onPublish={() => publishMutation.mutate(detail.id)}

          onNewVersion={() => versionMutation.mutate(detail.id)}

          isSaving={saveMutation.isPending}

        />

        <ToastContainer toasts={toasts} onDismiss={dismissToast} />

      </>

    );

  }



  /* ── Product List ── */

  return (

    <div className="space-y-6">

      {/* Header */}

      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">

        <div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t('governance:products.title')}</h1>

          <p className="mt-1 text-sm text-slate-500">{t('governance:products.subtitle')}</p>

        </div>

        <button

          onClick={() => setShowCreate(true)}

          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-indigo-500/20 transition-all hover:bg-indigo-700 active:scale-[0.98]"

        >

          <Plus size={16} />

          {t('governance:products.createProduct')}

        </button>

      </div>



      {/* Filters */}

      <div className="flex items-center gap-2">

        {(['all', 'active', 'draft', 'retired', 'sunset'] as const).map((s) => (

          <button

            key={s}

            onClick={() => setStatusFilter(s)}

            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${

              statusFilter === s

                ? 'bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200'

                : 'text-slate-500 hover:bg-slate-100'

            }`}

          >

            {String(t(`governance:products.filters.${s}` as never))}

          </button>

        ))}

      </div>



      {/* Product Cards */}

      {isLoading ? (

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">

          {[1, 2, 3].map((i) => (

            <div key={i} className="h-48 animate-pulse rounded-2xl border border-slate-200/60 bg-white" />

          ))}

        </div>

      ) : filtered.length === 0 ? (

        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">

          <Package size={40} className="text-slate-300" />

          <p className="mt-3 text-sm font-medium text-slate-500">{t('governance:products.empty.title')}</p>

          <p className="mt-1 text-xs text-slate-400">{t('governance:products.empty.subtitle')}</p>

        </div>

      ) : (

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">

          {filtered.map((p) => (

            <button

              key={p.id}

              onClick={() => setSelectedId(p.id)}

              className="group relative flex flex-col rounded-2xl border border-slate-200/60 bg-white p-5 text-left shadow-[var(--shadow-card)] transition-all duration-200 hover:shadow-[var(--shadow-md)] hover:border-slate-200 active:scale-[0.99]"

            >

              <div className="flex items-start justify-between">

                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-50 to-indigo-100/60 text-indigo-600 ring-1 ring-indigo-100">

                  <Package size={18} />

                </div>

                <StatusBadge label={getStatusLabel(p.status)} variant={statusVariant(p.status)} size="sm" />

              </div>

              <h3 className="mt-3 text-sm font-semibold text-slate-900">{p.name}</h3>

              <p className="mt-1 text-xs text-slate-500 line-clamp-2">{unescDollar(p.description)}</p>

              <div className="mt-auto flex items-center gap-3 pt-4 border-t border-slate-100">

                <span className="text-[10px] font-medium uppercase tracking-wider text-slate-400">

                  {getLobLabel(p.product_line)}

                </span>

                <span className="text-[10px] text-slate-300">—</span>

                <span className="text-[10px] text-slate-400">v{p.version}</span>

                <span className="text-[10px] text-slate-300">—</span>

                <span className="text-[10px] text-slate-400">

                  {t('governance:products.card.coveragesCount', { count: p.coverages?.length ?? 0 })}

                </span>

              </div>

              <ChevronRight

                size={16}

                className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-300 opacity-0 transition-opacity group-hover:opacity-100"

              />

            </button>

          ))}

        </div>

      )}



      <ToastContainer toasts={toasts} onDismiss={dismissToast} />

    </div>

  );

};



/* 鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲

   Product Detail / Editor View

   鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲鈺愨晲 */



interface DetailProps {

  product: ProductDetail;

  performance: ProductPerformance | null;

  activeTab: Tab;

  onTabChange: (t: Tab) => void;

  onBack: () => void;

  onSave: (body: Partial<ProductDetail>) => void;

  onPublish: () => void;

  onNewVersion: () => void;

  isSaving: boolean;

}



const TABS: { key: Tab; icon: React.ElementType }[] = [

  { key: 'overview',    icon: FileText },

  { key: 'coverages',   icon: Shield },

  { key: 'rating',      icon: Settings },

  { key: 'appetite',    icon: AlertTriangle },

  { key: 'authority',   icon: Shield },

  { key: 'performance', icon: BarChart3 },

  { key: 'history',     icon: History },

];



const ProductDetailView: React.FC<DetailProps> = ({

  product, performance, activeTab, onTabChange, onBack, onSave, onPublish, onNewVersion, isSaving,

}) => {

  const { t } = useTranslation(['governance', 'common']);

  const [editName, setEditName] = useState(product.name);

  const [editDesc, setEditDesc] = useState(unescDollar(product.description));

  const [editCoverages, setEditCoverages] = useState<CoverageDefinition[]>(product.coverages ?? []);

  const [editFactors, setEditFactors] = useState<RatingFactorTable[]>(product.rating_factor_tables ?? []);

  const [editAppetite, setEditAppetite] = useState<AppetiteRule[]>(product.appetite_rules ?? []);

  const [editAuthority, setEditAuthority] = useState<AuthorityLimit>(

    product.authority_limits ?? { max_auto_bind_premium: 0, max_auto_bind_limit: 0, requires_senior_review_above: 0, requires_cuo_review_above: 0 },

  );

  const [editTerritories, setEditTerritories] = useState<string[]>(product.territories ?? []);

  const [dirty, setDirty] = useState(false);



  const getLobLabel = (l: string) =>

    KNOWN_LOBS.has(l) ? String(t(`governance:products.lobs.${l}` as never)) : l;



  const getStatusLabel = (s: string) =>

    KNOWN_PRODUCT_STATUSES.has(s) ? String(t(`governance:products.statuses.${s}` as never)) : s;



  const markDirty = () => { if (!dirty) setDirty(true); };



  const handleSave = () => {

    onSave({

      name: editName,

      description: editDesc,

      coverages: editCoverages as unknown as CoverageDefinition[],

      rating_factor_tables: editFactors as unknown as RatingFactorTable[],

      appetite_rules: editAppetite as unknown as AppetiteRule[],

      authority_limits: editAuthority as unknown as AuthorityLimit,

      territories: editTerritories,

    });

    setDirty(false);

  };



  return (

    <div className="space-y-6">

      {/* Top bar */}

      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">

        <div className="flex items-center gap-3">

          <button onClick={onBack} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 transition-colors">

            <ArrowLeft size={18} />

          </button>

          <div>

            <div className="flex items-center gap-2">

              <h1 className="text-xl font-bold tracking-tight text-slate-900">{product.name}</h1>

              <StatusBadge label={getStatusLabel(product.status)} variant={statusVariant(product.status)} size="sm" />

            </div>

            <p className="text-xs text-slate-400">

              {getLobLabel(product.product_line)} · v{product.version} · {t('governance:products.detail.coveragesCount', { count: product.coverages.length })}

            </p>

          </div>

        </div>

        <div className="flex items-center gap-2">

          {dirty && (

            <button

              onClick={handleSave}

              disabled={isSaving}

              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm transition-all hover:bg-slate-50 disabled:opacity-50"

            >

              <Save size={14} />

              {isSaving ? t('governance:products.detail.saving') : t('governance:products.detail.saveDraft')}

            </button>

          )}

          {product.status === 'active' && (

            <button

              onClick={onNewVersion}

              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 shadow-sm transition-all hover:bg-slate-50"

            >

              <GitBranch size={14} />

              {t('governance:products.detail.newVersion')}

            </button>

          )}

          {product.status === 'draft' && (

            <button

              onClick={onPublish}

              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm shadow-emerald-500/20 transition-all hover:bg-emerald-700 active:scale-[0.98]"

            >

              <Rocket size={14} />

              {t('governance:products.detail.publish')}

            </button>

          )}

        </div>

      </div>



      {/* Tabs */}

      <div className="flex items-center gap-1 overflow-x-auto rounded-xl border border-slate-200/60 bg-white p-1 shadow-[var(--shadow-xs)]">

        {TABS.map(({ key, icon: Icon }) => (

          <button

            key={key}

            onClick={() => onTabChange(key)}

            className={`flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-xs font-medium transition-all ${

              activeTab === key

                ? 'bg-indigo-50 text-indigo-700'

                : 'text-slate-500 hover:bg-slate-50 hover:text-slate-700'

            }`}

          >

            <Icon size={14} />

            {String(t(`governance:products.tabs.${key}` as never))}

          </button>

        ))}

      </div>



      {/* Tab Content */}

      <div className="rounded-2xl border border-slate-200/60 bg-white p-6 shadow-[var(--shadow-card)]">

        {activeTab === 'overview' && (

          <OverviewTab

            product={product}

            editName={editName} setEditName={(v) => { setEditName(v); markDirty(); }}

            editDesc={editDesc} setEditDesc={(v) => { setEditDesc(v); markDirty(); }}

            editTerritories={editTerritories} setEditTerritories={(v) => { setEditTerritories(v); markDirty(); }}

          />

        )}

        {activeTab === 'coverages' && (

          <CoveragesTab

            coverages={editCoverages}

            onChange={(c) => { setEditCoverages(c); markDirty(); }}

          />

        )}

        {activeTab === 'rating' && (

          <RatingFactorsTab

            tables={editFactors}

            baseRate={product.rating_rules?.base_rate as number | undefined}

            onChange={(t) => { setEditFactors(t); markDirty(); }}

          />

        )}

        {activeTab === 'appetite' && (

          <AppetiteTab

            rules={editAppetite}

            onChange={(r) => { setEditAppetite(r); markDirty(); }}

          />

        )}

        {activeTab === 'authority' && (

          <AuthorityTab

            limits={editAuthority}

            onChange={(l) => { setEditAuthority(l); markDirty(); }}

          />

        )}

        {activeTab === 'performance' && (

          <PerformanceTab performance={performance} />

        )}

        {activeTab === 'history' && (

          <HistoryTab history={product.version_history ?? []} currentVersion={product.version} />

        )}

      </div>

    </div>

  );

};



/* ── Overview Tab ── */



const OverviewTab: React.FC<{

  product: ProductDetail;

  editName: string; setEditName: (v: string) => void;

  editDesc: string; setEditDesc: (v: string) => void;

  editTerritories: string[]; setEditTerritories: (v: string[]) => void;

}> = ({ product, editName, setEditName, editDesc, setEditDesc, editTerritories, setEditTerritories }) => {

  const { t } = useTranslation(['governance', 'common']);

  const lobDisplay = KNOWN_LOBS.has(product.product_line)

    ? String(t(`governance:products.lobs.${product.product_line}` as never))

    : product.product_line;



  return (

    <div className="space-y-6">

      <div className="grid gap-6 sm:grid-cols-2">

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.productName')}</label>

          <input

            value={editName}

            onChange={(e) => setEditName(e.target.value)}

            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100 outline-none transition-all"

          />

        </div>

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.productLine')}</label>

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">

            {lobDisplay}

          </div>

        </div>

      </div>

      <div>

        <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.description')}</label>

        <textarea

          value={editDesc}

          onChange={(e) => setEditDesc(e.target.value)}

          rows={3}

          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100 outline-none transition-all resize-none"

        />

      </div>

      <div className="grid gap-6 sm:grid-cols-3">

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.version')}</label>

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">{product.version}</div>

        </div>

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.effectiveDate')}</label>

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">

            {formatDate(product.effective_date)}

          </div>

        </div>

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.expirationDate')}</label>

          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700">

            {formatDate(product.expiration_date)}

          </div>

        </div>

      </div>

      <div>

        <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.territories')}</label>

        <div className="flex flex-wrap gap-2">

          {editTerritories.map((terr) => (

            <span key={terr} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 ring-1 ring-indigo-100">

              <Globe size={11} />

              {terr}

              <button onClick={() => setEditTerritories(editTerritories.filter((x) => x !== terr))} className="ml-0.5 text-indigo-400 hover:text-indigo-600">

                <X size={11} />

              </button>

            </span>

          ))}

          <TerritoryAdder current={editTerritories} onAdd={(terr) => setEditTerritories([...editTerritories, terr])} />

        </div>

      </div>

      {product.forms && product.forms.length > 0 && (

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.overview.requiredForms')}</label>

          <ul className="space-y-1">

            {product.forms.map((f) => (

              <li key={f} className="flex items-center gap-2 text-sm text-slate-700">

                <FileText size={13} className="text-slate-400" />

                {f}

              </li>

            ))}

          </ul>

        </div>

      )}

    </div>

  );

};



const TerritoryAdder: React.FC<{ current: string[]; onAdd: (t: string) => void }> = ({ current, onAdd }) => {

  const { t } = useTranslation(['governance', 'common']);

  const [adding, setAdding] = useState(false);

  const [val, setVal] = useState('');

  if (!adding) {

    return (

      <button onClick={() => setAdding(true)} className="inline-flex items-center gap-1 rounded-full border border-dashed border-slate-300 px-2.5 py-1 text-xs text-slate-400 hover:border-indigo-300 hover:text-indigo-600 transition-colors">

        <Plus size={11} /> {t('governance:products.overview.addTerritory')}

      </button>

    );

  }

  return (

    <span className="inline-flex items-center gap-1">

      <input

        autoFocus

        value={val}

        onChange={(e) => setVal(e.target.value.toUpperCase())}

        onKeyDown={(e) => {

          if (e.key === 'Enter' && val && !current.includes(val)) { onAdd(val); setVal(''); setAdding(false); }

          if (e.key === 'Escape') { setAdding(false); setVal(''); }

        }}

        className="w-16 rounded border border-indigo-300 px-2 py-0.5 text-xs outline-none"

        placeholder={t('governance:products.overview.territoryPlaceholder')}

      />

      <button onClick={() => { if (val && !current.includes(val)) { onAdd(val); } setVal(''); setAdding(false); }}>

        <Check size={13} className="text-emerald-500" />

      </button>

      <button onClick={() => { setAdding(false); setVal(''); }}>

        <X size={13} className="text-slate-400" />

      </button>

    </span>

  );

};



/* ── Coverages Tab ── */



const CoveragesTab: React.FC<{

  coverages: CoverageDefinition[];

  onChange: (c: CoverageDefinition[]) => void;

}> = ({ coverages, onChange }) => {

  const { t } = useTranslation(['governance', 'common']);

  const [editingIdx, setEditingIdx] = useState<number | null>(null);



  const handleAdd = () => {

    onChange([...coverages, {

      name: t('governance:products.coverages.newCoverageName'), description: '', default_limit: 1_000_000,

      max_limit: 5_000_000, default_deductible: 10_000, is_optional: true,

    }]);

    setEditingIdx(coverages.length);

  };



  const handleUpdate = (idx: number, field: keyof CoverageDefinition, value: string | number | boolean) => {

    const updated = [...coverages];

    updated[idx] = { ...updated[idx], [field]: value };

    onChange(updated);

  };



  const handleRemove = (idx: number) => {

    onChange(coverages.filter((_, i) => i !== idx));

    setEditingIdx(null);

  };



  const handleDrag = (from: number, to: number) => {

    if (to < 0 || to >= coverages.length) return;

    const arr = [...coverages];

    const [item] = arr.splice(from, 1);

    arr.splice(to, 0, item);

    onChange(arr);

    setEditingIdx(to);

  };



  return (

    <div className="space-y-4">

      <div className="flex items-center justify-between">

        <h3 className="text-sm font-semibold text-slate-900">{t('governance:products.coverages.title')}</h3>

        <button onClick={handleAdd} className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700">

          <Plus size={14} /> {t('governance:products.coverages.add')}

        </button>

      </div>

      <div className="space-y-3">

        {coverages.map((c, i) => (

          <div key={i} className="rounded-xl border border-slate-200/60 bg-slate-50/50 p-4 transition-all hover:border-slate-200">

            <div className="flex items-start gap-3">

              <button className="mt-1 cursor-grab text-slate-300 hover:text-slate-400" title={t('governance:products.coverages.dragToReorder')}

                onClick={() => { if (i > 0) handleDrag(i, i - 1); }}>

                <GripVertical size={16} />

              </button>

              <div className="flex-1 min-w-0">

                {editingIdx === i ? (

                  <div className="space-y-3">

                    <input value={c.name} onChange={(e) => handleUpdate(i, 'name', e.target.value)}

                      className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium outline-none focus:border-indigo-300" />

                    <textarea value={c.description} onChange={(e) => handleUpdate(i, 'description', e.target.value)}

                      rows={2} className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs outline-none focus:border-indigo-300 resize-none" />

                    <div className="grid grid-cols-3 gap-3">

                      <div>

                        <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.coverages.defaultLimit')}</label>

                        <input type="number" value={c.default_limit} onChange={(e) => handleUpdate(i, 'default_limit', Number(e.target.value))}

                          className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none" />

                      </div>

                      <div>

                        <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.coverages.maxLimit')}</label>

                        <input type="number" value={c.max_limit} onChange={(e) => handleUpdate(i, 'max_limit', Number(e.target.value))}

                          className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none" />

                      </div>

                      <div>

                        <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.coverages.defaultDeductible')}</label>

                        <input type="number" value={c.default_deductible} onChange={(e) => handleUpdate(i, 'default_deductible', Number(e.target.value))}

                          className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none" />

                      </div>

                    </div>

                    <label className="flex items-center gap-2 text-xs text-slate-600">

                      <input type="checkbox" checked={c.is_optional} onChange={(e) => handleUpdate(i, 'is_optional', e.target.checked)}

                        className="rounded border-slate-300 text-indigo-600" />

                      {t('governance:products.coverages.optionalCoverage')}

                    </label>

                    <div className="flex gap-2">

                      <button onClick={() => setEditingIdx(null)} className="text-xs text-indigo-600 font-medium hover:text-indigo-700">{t('governance:products.coverages.done')}</button>

                      <button onClick={() => handleRemove(i)} className="text-xs text-red-500 font-medium hover:text-red-600">{t('governance:products.coverages.remove')}</button>

                    </div>

                  </div>

                ) : (

                  <div className="cursor-pointer" onClick={() => setEditingIdx(i)}>

                    <div className="flex items-center gap-2">

                      <span className="text-sm font-medium text-slate-900">{c.name}</span>

                      {c.is_optional && <StatusBadge label={t('governance:products.coverages.optional')} variant="gray" size="sm" showDot={false} />}

                      <Pencil size={12} className="text-slate-300 ml-auto" />

                    </div>

                    {c.description && <p className="mt-0.5 text-xs text-slate-500">{unescDollar(c.description)}</p>}

                    <div className="mt-3 space-y-2">

                      <div>

                        <div className="flex items-center justify-between mb-1">

                          <span className="text-[10px] font-medium uppercase tracking-wider text-slate-400">{t('governance:products.coverages.defaultLimit')}</span>

                          <span className="text-xs font-semibold text-indigo-600 tabular-nums">{money(c.default_limit)}</span>

                        </div>

                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">

                          <div className="h-2 rounded-full bg-gradient-to-r from-indigo-500 to-indigo-400 transition-all duration-500" style={{ width: `${Math.min(100, (c.default_limit / c.max_limit) * 100)}%` }} />

                        </div>

                        <div className="flex justify-end mt-0.5">

                          <span className="text-[10px] text-slate-400">{t('governance:products.coverages.maxLabel', { amount: money(c.max_limit) })}</span>

                        </div>

                      </div>

                      <div className="flex items-center gap-2 rounded-lg bg-amber-50/60 border border-amber-100 px-3 py-1.5">

                        <Shield size={12} className="text-amber-500" />

                        <span className="text-[10px] font-medium text-amber-700">{t('governance:products.coverages.deductibleLabel', { amount: money(c.default_deductible) })}</span>

                      </div>

                    </div>

                  </div>

                )}

              </div>

            </div>

          </div>

        ))}

      </div>

    </div>

  );

};



/* ── Rating Factors Tab ── */



const RatingFactorsTab: React.FC<{

  tables: RatingFactorTable[];

  baseRate: number | undefined;

  onChange: (t: RatingFactorTable[]) => void;

}> = ({ tables, baseRate, onChange }) => {

  const { t } = useTranslation(['governance', 'common']);

  const [editCell, setEditCell] = useState<{ table: number; row: number; field: string } | null>(null);



  const handleCellChange = (tIdx: number, rIdx: number, field: string, value: string | number) => {

    const updated = tables.map((tbl, ti) => {

      if (ti !== tIdx) return tbl;

      return {

        ...tbl,

        entries: tbl.entries.map((e, ei) => ei === rIdx ? { ...e, [field]: value } : e),

      };

    });

    onChange(updated);

  };



  const handleAddEntry = (tIdx: number) => {

    const updated = tables.map((tbl, ti) =>

      ti === tIdx ? { ...tbl, entries: [...tbl.entries, { key: '', multiplier: 1.0, description: '' }] } : tbl,

    );

    onChange(updated);

  };



  const handleRemoveEntry = (tIdx: number, rIdx: number) => {

    const updated = tables.map((tbl, ti) =>

      ti === tIdx ? { ...tbl, entries: tbl.entries.filter((_, i) => i !== rIdx) } : tbl,

    );

    onChange(updated);

  };



  const handleAddTable = () => {

    onChange([...tables, { name: 'new_factor', description: t('governance:products.rating.newFactorDesc'), entries: [] }]);

  };



  const handleRemoveTable = (tIdx: number) => {

    onChange(tables.filter((_, i) => i !== tIdx));

  };



  return (

    <div className="space-y-6">

      {baseRate != null && (

        <div className="rounded-xl bg-indigo-50/60 border border-indigo-100 p-4">

          <p className="text-xs font-medium text-indigo-600">{t('governance:products.rating.baseRate')}</p>

          <p className="text-2xl font-bold text-indigo-900">{money(baseRate)}</p>

          <p className="text-xs text-indigo-500 mt-1">{t('governance:products.rating.baseRateDesc')}</p>

        </div>

      )}



      {tables.map((table, tIdx) => (

        <div key={tIdx} className="space-y-3">

          <div className="flex items-center justify-between">

            <div>

              <h4 className="text-sm font-semibold text-slate-900 capitalize">{table.name.replace(/_/g, ' ')}</h4>

              {table.description && <p className="text-xs text-slate-500">{table.description}</p>}

            </div>

            <div className="flex items-center gap-2">

              <button onClick={() => handleAddEntry(tIdx)} className="text-xs text-indigo-600 hover:text-indigo-700 font-medium">

                <Plus size={13} className="inline mr-0.5" />{t('governance:products.rating.addRow')}

              </button>

              <button onClick={() => handleRemoveTable(tIdx)} className="text-xs text-red-400 hover:text-red-500">

                <Trash2 size={13} />

              </button>

            </div>

          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200/60">

            <table className="w-full text-xs">

              <thead>

                <tr className="bg-slate-50 text-left">

                  <th className="px-3 py-2 font-semibold text-slate-600">{t('governance:products.rating.colKey')}</th>

                  <th className="px-3 py-2 font-semibold text-slate-600 w-28">{t('governance:products.rating.colMultiplier')}</th>

                  <th className="px-3 py-2 font-semibold text-slate-600">{t('governance:products.rating.colDescription')}</th>

                  <th className="px-3 py-2 w-10" />

                </tr>

              </thead>

              <tbody>

                {table.entries.map((entry, rIdx) => (

                  <tr key={rIdx} className="border-t border-slate-100 hover:bg-slate-50/50">

                    <td className="px-3 py-2">

                      {editCell?.table === tIdx && editCell.row === rIdx && editCell.field === 'key' ? (

                        <input autoFocus value={entry.key}

                          onChange={(e) => handleCellChange(tIdx, rIdx, 'key', e.target.value)}

                          onBlur={() => setEditCell(null)} onKeyDown={(e) => e.key === 'Enter' && setEditCell(null)}

                          className="w-full rounded border border-indigo-300 px-1.5 py-0.5 text-xs outline-none" />

                      ) : (

                        <span className="cursor-pointer text-slate-700 hover:text-indigo-600" onClick={() => setEditCell({ table: tIdx, row: rIdx, field: 'key' })}>

                          {entry.key || <span className="text-slate-300 italic">{t('governance:products.rating.clickToEdit')}</span>}

                        </span>

                      )}

                    </td>

                    <td className="px-3 py-2">

                      {editCell?.table === tIdx && editCell.row === rIdx && editCell.field === 'multiplier' ? (

                        <input autoFocus type="number" step="0.01" value={entry.multiplier}

                          onChange={(e) => handleCellChange(tIdx, rIdx, 'multiplier', parseFloat(e.target.value) || 1)}

                          onBlur={() => setEditCell(null)} onKeyDown={(e) => e.key === 'Enter' && setEditCell(null)}

                          className="w-full rounded border border-indigo-300 px-1.5 py-0.5 text-xs outline-none" />

                      ) : (

                        <div className="flex items-center gap-2 cursor-pointer" onClick={() => setEditCell({ table: tIdx, row: rIdx, field: 'multiplier' })}>

                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100">

                            <div className={`h-1.5 rounded-full transition-all duration-300 ${entry.multiplier < 1 ? 'bg-emerald-400' : entry.multiplier > 1.2 ? 'bg-red-400' : 'bg-amber-400'}`} style={{ width: `${Math.min(100, (entry.multiplier / 2) * 100)}%` }} />

                          </div>

                          <span className={`font-mono font-medium text-xs ${entry.multiplier < 1 ? 'text-emerald-600' : entry.multiplier > 1 ? 'text-red-600' : 'text-slate-600'}`}>

                            {entry.multiplier.toFixed(2)}脳

                          </span>

                        </div>

                      )}

                    </td>

                    <td className="px-3 py-2">

                      {editCell?.table === tIdx && editCell.row === rIdx && editCell.field === 'description' ? (

                        <input autoFocus value={entry.description}

                          onChange={(e) => handleCellChange(tIdx, rIdx, 'description', e.target.value)}

                          onBlur={() => setEditCell(null)} onKeyDown={(e) => e.key === 'Enter' && setEditCell(null)}

                          className="w-full rounded border border-indigo-300 px-1.5 py-0.5 text-xs outline-none" />

                      ) : (

                        <span className="cursor-pointer text-slate-500 hover:text-indigo-600" onClick={() => setEditCell({ table: tIdx, row: rIdx, field: 'description' })}>

                          {entry.description || <span className="text-slate-300 italic">—</span>}

                        </span>

                      )}

                    </td>

                    <td className="px-3 py-2 text-center">

                      <button onClick={() => handleRemoveEntry(tIdx, rIdx)} className="text-slate-300 hover:text-red-500">

                        <X size={13} />

                      </button>

                    </td>

                  </tr>

                ))}

              </tbody>

            </table>

          </div>

        </div>

      ))}



      <button onClick={handleAddTable} className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:text-indigo-700">

        <Plus size={14} /> {t('governance:products.rating.addTable')}

      </button>

    </div>

  );

};



/* ── Appetite Rules Tab ── */



const AppetiteTab: React.FC<{

  rules: AppetiteRule[];

  onChange: (r: AppetiteRule[]) => void;

}> = ({ rules, onChange }) => {

  const { t } = useTranslation(['governance', 'common']);

  const handleUpdate = (idx: number, field: keyof AppetiteRule, value: unknown) => {

    const updated = rules.map((r, i) => i === idx ? { ...r, [field]: value } : r);

    onChange(updated);

  };



  const handleAdd = () => {

    onChange([...rules, { name: t('governance:products.appetite.newRuleName'), field: '', operator: 'eq', value: '', description: '' }]);

  };



  const handleRemove = (idx: number) => {

    onChange(rules.filter((_, i) => i !== idx));

  };



  return (

    <div className="space-y-4">

      <div className="flex items-center justify-between">

        <div>

          <h3 className="text-sm font-semibold text-slate-900">{t('governance:products.appetite.title')}</h3>

          <p className="text-xs text-slate-500">{t('governance:products.appetite.subtitle')}</p>

        </div>

        <button onClick={handleAdd} className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700">

          <Plus size={14} /> {t('governance:products.appetite.addRule')}

        </button>

      </div>

      <div className="space-y-3">

        {rules.map((rule, i) => (

          <div key={i} className="rounded-xl border border-slate-200/60 bg-white p-4 space-y-3 transition-all hover:shadow-[var(--shadow-sm)] hover:border-slate-200">

            <div className="flex items-center gap-3">

              <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${rule.field && String(rule.value) ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-400'}`}>

                {rule.field && String(rule.value) ? <Check size={16} /> : <AlertTriangle size={14} />}

              </div>

              <input value={rule.name} onChange={(e) => handleUpdate(i, 'name', e.target.value)}

                className="flex-1 rounded border border-transparent bg-transparent px-1 py-0.5 text-sm font-medium text-slate-900 outline-none hover:border-slate-200 focus:border-indigo-300" />

              <button onClick={() => handleRemove(i)} className="text-slate-300 hover:text-red-500"><Trash2 size={14} /></button>

            </div>

            <div className="grid grid-cols-3 gap-3">

              <div>

                <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.appetite.field')}</label>

                <input value={rule.field} onChange={(e) => handleUpdate(i, 'field', e.target.value)}

                  className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none" placeholder={t('governance:products.appetite.fieldPlaceholder')} />

              </div>

              <div>

                <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.appetite.operator')}</label>

                <select value={rule.operator} onChange={(e) => handleUpdate(i, 'operator', e.target.value)}

                  className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none bg-white">

                  <option value="in">{t('governance:products.appetite.operators.in')}</option>

                  <option value="not_in">{t('governance:products.appetite.operators.not_in')}</option>

                  <option value="gte">{t('governance:products.appetite.operators.gte')}</option>

                  <option value="lte">{t('governance:products.appetite.operators.lte')}</option>

                  <option value="between">{t('governance:products.appetite.operators.between')}</option>

                  <option value="eq">{t('governance:products.appetite.operators.eq')}</option>

                </select>

              </div>

              <div>

                <label className="text-[10px] font-medium text-slate-400 uppercase">{t('governance:products.appetite.value')}</label>

                <input

                  value={typeof rule.value === 'string' ? rule.value : JSON.stringify(rule.value)}

                  onChange={(e) => {

                    try { handleUpdate(i, 'value', JSON.parse(e.target.value)); }

                    catch { handleUpdate(i, 'value', e.target.value); }

                  }}

                  className="w-full rounded border border-slate-200 px-2 py-1 text-xs outline-none font-mono"

                />

              </div>

            </div>

            <input value={unescDollar(rule.description)} onChange={(e) => handleUpdate(i, 'description', e.target.value)}

              placeholder={t('governance:products.appetite.descPlaceholder')}

              className="w-full rounded border border-transparent bg-transparent px-1 py-0.5 text-xs text-slate-500 outline-none hover:border-slate-200 focus:border-indigo-300" />

          </div>

        ))}

      </div>

    </div>

  );

};



/* ── Authority Tab ── */



const AuthorityTab: React.FC<{

  limits: AuthorityLimit;

  onChange: (l: AuthorityLimit) => void;

}> = ({ limits, onChange }) => {

  const { t } = useTranslation(['governance', 'common']);

  const fields: { key: keyof AuthorityLimit; label: string; desc: string }[] = [

    {

      key: 'max_auto_bind_premium',

      label: t('governance:products.authority.maxAutoBindPremium'),

      desc: t('governance:products.authority.maxAutoBindPremiumDesc'),

    },

    {

      key: 'max_auto_bind_limit',

      label: t('governance:products.authority.maxAutoBindLimit'),

      desc: t('governance:products.authority.maxAutoBindLimitDesc'),

    },

    {

      key: 'requires_senior_review_above',

      label: t('governance:products.authority.seniorReviewAbove'),

      desc: t('governance:products.authority.seniorReviewAboveDesc'),

    },

    {

      key: 'requires_cuo_review_above',

      label: t('governance:products.authority.cuoReviewAbove'),

      desc: t('governance:products.authority.cuoReviewAboveDesc'),

    },

  ];



  return (

    <div className="space-y-6">

      <div>

        <h3 className="text-sm font-semibold text-slate-900">{t('governance:products.authority.title')}</h3>

        <p className="text-xs text-slate-500">{t('governance:products.authority.subtitle')}</p>

      </div>

      <div className="grid gap-4 sm:grid-cols-2">

        {fields.map(({ key, label, desc }) => (

          <div key={key} className="rounded-xl border border-slate-200/60 bg-slate-50/50 p-4">

            <label className="block text-xs font-medium text-slate-700 mb-1">{label}</label>

            <p className="text-[10px] text-slate-400 mb-2">{desc}</p>

            <div className="flex items-center gap-1">

              <span className="text-sm text-slate-400">$</span>

              <input

                type="number"

                value={limits[key]}

                onChange={(e) => onChange({ ...limits, [key]: Number(e.target.value) })}

                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-900 outline-none focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100"

              />

            </div>

          </div>

        ))}

      </div>

    </div>

  );

};



/* ── Performance Tab ── */



const CHART_COLORS = ['#6366f1', '#14b8a6', '#f59e0b', '#ef4444', '#8b5cf6'];



const PerformanceTab: React.FC<{ performance: ProductPerformance | null }> = ({ performance }) => {

  const { t } = useTranslation(['governance', 'common']);

  if (!performance) {

    return <div className="flex items-center justify-center py-12 text-sm text-slate-400">{t('governance:products.performance.loading')}</div>;

  }



  const bindData = [

    { name: t('governance:products.performance.bound'), value: performance.bound_count },

    { name: t('governance:products.performance.declined'), value: performance.declined_count },

    { name: t('governance:products.performance.pending'), value: Math.max(0, performance.submissions_count - performance.bound_count - performance.declined_count) },

  ];



  return (

    <div className="space-y-6">

      {/* KPIs */}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">

        <StatCard title={t('governance:products.performance.policiesInForce')} value={formatNumber(performance.policies_in_force)} icon={<FileText size={18} />} />

        <StatCard title={t('governance:products.performance.gwp')} value={money(performance.total_gwp)} icon={<BarChart3 size={18} />} />

        <StatCard title={t('governance:products.performance.lossRatio')} value={pct(performance.loss_ratio)} icon={<AlertTriangle size={18} />}

          trend={{ value: Math.round(performance.loss_ratio * 100), positive: performance.loss_ratio < 0.6 }} />

        <StatCard title={t('governance:products.performance.bindRate')} value={pct(performance.bind_rate)} icon={<Check size={18} />}

          trend={{ value: Math.round(performance.bind_rate * 100), positive: performance.bind_rate > 0.4 }} />

      </div>



      {/* Charts */}

      <div className="grid gap-6 lg:grid-cols-2">

        {/* Premium Trend */}

        <div className="rounded-xl border border-slate-200/60 bg-white p-5">

          <h4 className="text-sm font-semibold text-slate-900 mb-4">{t('governance:products.performance.premiumTrend')}</h4>

          <ResponsiveContainer width="100%" height={220}>

            <AreaChart data={performance.premium_trend}>

              <defs>

                <linearGradient id="premGrad" x1="0" y1="0" x2="0" y2="1">

                  <stop offset="0%" stopColor="#6366f1" stopOpacity={0.15} />

                  <stop offset="100%" stopColor="#6366f1" stopOpacity={0} />

                </linearGradient>

              </defs>

              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />

              <XAxis dataKey="month" tick={{ fontSize: 11 }} stroke="#94a3b8" />

              <YAxis tick={{ fontSize: 11 }} stroke="#94a3b8" tickFormatter={(v: number) => `$${(v / 1000).toFixed(0)}k`} />

              <Tooltip formatter={(v: unknown) => [money(Number(v)), t('governance:products.performance.premium')]} />

              <Area type="monotone" dataKey="premium" stroke="#6366f1" fill="url(#premGrad)" strokeWidth={2} />

            </AreaChart>

          </ResponsiveContainer>

        </div>



        {/* Submission Pipeline */}

        <div className="rounded-xl border border-slate-200/60 bg-white p-5">

          <h4 className="text-sm font-semibold text-slate-900 mb-4">{t('governance:products.performance.submissionPipeline')}</h4>

          <div className="flex items-center justify-center">

            <ResponsiveContainer width="100%" height={220}>

              <PieChart>

                <Pie data={bindData} cx="50%" cy="50%" innerRadius={55} outerRadius={85} paddingAngle={3} dataKey="value"

                  label={({ name, percent }: { name?: string; percent?: number }) => `${name ?? ''} ${((percent ?? 0) * 100).toFixed(0)}%`}>

                  {bindData.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}

                </Pie>

                <Tooltip />

              </PieChart>

            </ResponsiveContainer>

          </div>

        </div>

      </div>



      {/* Summary bar */}

      <div className="grid grid-cols-3 gap-4">

        <div className="rounded-xl bg-indigo-50/60 border border-indigo-100 p-4 text-center">

          <p className="text-2xl font-bold text-indigo-900">{performance.submissions_count}</p>

          <p className="text-xs text-indigo-600 mt-1">{t('governance:products.performance.totalSubmissions')}</p>

        </div>

        <div className="rounded-xl bg-emerald-50/60 border border-emerald-100 p-4 text-center">

          <p className="text-2xl font-bold text-emerald-900">{money(performance.avg_premium)}</p>

          <p className="text-xs text-emerald-600 mt-1">{t('governance:products.performance.avgPremium')}</p>

        </div>

        <div className="rounded-xl bg-amber-50/60 border border-amber-100 p-4 text-center">

          <p className="text-2xl font-bold text-amber-900">{performance.bound_count}</p>

          <p className="text-xs text-amber-600 mt-1">{t('governance:products.performance.policiesBound')}</p>

        </div>

      </div>

    </div>

  );

};



/* ── History Tab ── */



const HistoryTab: React.FC<{ history: { version: string; created_at: string; created_by: string; change_summary: string }[]; currentVersion: string }> = ({ history, currentVersion }) => {

  const { t } = useTranslation(['governance', 'common']);

  return (

    <div className="space-y-4">

      <h3 className="text-sm font-semibold text-slate-900">{t('governance:products.history.title')}</h3>

      {(!history || history.length === 0) ? (

        <p className="text-xs text-slate-400">{t('governance:products.history.empty')}</p>

      ) : (

        <div className="relative border-l-2 border-indigo-100 ml-3 space-y-6 pl-6">

          {/* Current */}

          <div className="relative">

            <div className="absolute -left-[31px] top-0 flex h-5 w-5 items-center justify-center rounded-full bg-indigo-600 ring-4 ring-white">

              <div className="h-2 w-2 rounded-full bg-white" />

            </div>

            <p className="text-sm font-semibold text-slate-900">v{currentVersion} <span className="ml-1 text-xs font-normal text-indigo-600">{t('governance:products.history.current')}</span></p>

            <p className="text-xs text-slate-400">{t('governance:products.history.inProgress')}</p>

          </div>

          {/* Past versions */}

          {[...history].reverse().map((v, i) => (

            <div key={i} className="relative">

              <div className="absolute -left-[31px] top-0 flex h-5 w-5 items-center justify-center rounded-full bg-slate-200 ring-4 ring-white">

                <div className="h-2 w-2 rounded-full bg-slate-400" />

              </div>

              <p className="text-sm font-medium text-slate-700">v{v.version}</p>

              <p className="text-xs text-slate-500 mt-0.5">{v.change_summary}</p>

              <p className="text-[10px] text-slate-400 mt-1">

                {v.created_by} · {formatDate(v.created_at)}

              </p>

            </div>

          ))}

        </div>

      )}

    </div>

  );

};



/* ── Create Product View ── */



const CreateProductView: React.FC<{

  onCancel: () => void;

  onCreate: (body: Partial<ProductDetail>) => void;

  isLoading: boolean;

}> = ({ onCancel, onCreate, isLoading }) => {

  const { t } = useTranslation(['governance', 'common']);

  const [name, setName] = useState('');

  const [productLine, setProductLine] = useState<string>('cyber');

  const [description, setDescription] = useState('');



  return (

    <div className="space-y-6">

      <div className="flex items-center gap-3">

        <button onClick={onCancel} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><ArrowLeft size={18} /></button>

        <h1 className="text-xl font-bold tracking-tight text-slate-900">{t('governance:products.create.title')}</h1>

      </div>

      <div className="rounded-2xl border border-slate-200/60 bg-white p-6 shadow-[var(--shadow-card)] space-y-6">

        <div className="grid gap-6 sm:grid-cols-2">

          <div>

            <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.create.productName')}</label>

            <input value={name} onChange={(e) => setName(e.target.value)} placeholder={t('governance:products.create.namePlaceholder')}

              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-300 focus:ring-2 focus:ring-indigo-100" />

          </div>

          <div>

            <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.create.productLine')}</label>

            <select value={productLine} onChange={(e) => setProductLine(e.target.value)}

              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-300">

              <option value="cyber">{t('governance:products.lobs.cyber')}</option>

              <option value="tech_eo">{t('governance:products.lobs.tech_eo')}</option>

              <option value="mpl">{t('governance:products.lobs.mpl')}</option>

            </select>

          </div>

        </div>

        <div>

          <label className="block text-xs font-medium text-slate-500 mb-1.5">{t('governance:products.create.description')}</label>

          <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3}

            placeholder={t('governance:products.create.descPlaceholder')}

            className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-300 resize-none" />

        </div>

        <div className="flex justify-end gap-3">

          <button onClick={onCancel} className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50">{t('governance:products.create.cancel')}</button>

          <button

            onClick={() => onCreate({ name, product_line: productLine, description })}

            disabled={!name || isLoading}

            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm shadow-indigo-500/20 hover:bg-indigo-700 disabled:opacity-50 active:scale-[0.98]"

          >

            {isLoading ? t('governance:products.create.creating') : t('governance:products.create.submit')}

          </button>

        </div>

      </div>

    </div>

  );

};



/* ── Skeleton components ── */



export const ProductCardSkeleton: React.FC = () => (

  <div className="h-48 animate-pulse rounded-2xl border border-slate-200/60 bg-white p-5">

    <div className="flex items-start justify-between">

      <div className="h-10 w-10 rounded-xl bg-slate-100" />

      <div className="h-5 w-16 rounded-full bg-slate-100" />

    </div>

    <div className="mt-3 h-4 w-3/4 rounded bg-slate-100" />

    <div className="mt-2 h-3 w-full rounded bg-slate-100" />

    <div className="mt-auto pt-8">

      <div className="h-3 w-1/2 rounded bg-slate-100" />

    </div>

  </div>

);



export default ProductManagement;

