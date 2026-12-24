import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ArrowLeft, Loader2, CheckCircle, AlertCircle } from 'lucide-react';
import FormField from '../components/FormField';
import { createSubmission } from '../api/submissions';
import { lobDisplayName } from '../utils/lobLabels';

const US_STATES = [
  'AL','AK','AZ','AR','CA','CO','CT','DE','FL','GA','HI','ID','IL','IN','IA',
  'KS','KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ',
  'NM','NY','NC','ND','OH','OK','OR','PA','RI','SC','SD','TN','TX','UT','VT',
  'VA','WA','WV','WI','WY','DC',
];

const LOB_VALUES = [
  'cyber',
  'professional_liability',
  'dnol',
  'epli',
  'general_liability',
] as const;

const CHANNEL_VALUES = [
  'email',
  'api',
  'portal',
  'broker_platform',
] as const;

interface FormData {
  companyName: string;
  contactName: string;
  contactEmail: string;
  contactPhone: string;
  street: string;
  city: string;
  state: string;
  zip: string;
  lob: string;
  channel: string;
  effectiveDate: string;
  expirationDate: string;
  annualRevenue: number | '';
  employeeCount: number | '';
  industrySic: string;
  securityMaturity: number;
  hasMfa: boolean;
  hasEndpointProtection: boolean;
  hasBackupStrategy: boolean;
  hasIncidentResponsePlan: boolean;
  priorCyberIncidents: number | '';
}

const initial: FormData = {
  companyName: '',
  contactName: '',
  contactEmail: '',
  contactPhone: '',
  street: '',
  city: '',
  state: '',
  zip: '',
  lob: '',
  channel: '',
  effectiveDate: '',
  expirationDate: '',
  annualRevenue: '',
  employeeCount: '',
  industrySic: '',
  securityMaturity: 5,
  hasMfa: false,
  hasEndpointProtection: false,
  hasBackupStrategy: false,
  hasIncidentResponsePlan: false,
  priorCyberIncidents: '',
};

const NewSubmission: React.FC = () => {
  const { t } = useTranslation(['details', 'common']);
  const navigate = useNavigate();
  const [form, setForm] = useState<FormData>(initial);
  const [errors, setErrors] = useState<Partial<Record<keyof FormData, string>>>({});
  const [submitting, setSubmitting] = useState(false);
  const [toast, setToast] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const lobOptions = LOB_VALUES.map((value) => ({
    value,
    label: lobDisplayName(value),
  }));

  const channelOptions = CHANNEL_VALUES.map((value) => ({
    value,
    label: t(`details:newSubmission.channels.${value}`),
  }));

  const set = <K extends keyof FormData>(key: K, value: FormData[K]) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  // Real-time inline validation (#286)
  const [touched, setTouched] = useState<Partial<Record<keyof FormData, boolean>>>({});

  const markTouched = (key: keyof FormData) =>
    setTouched((prev) => ({ ...prev, [key]: true }));

  const validateField = (key: keyof FormData, value: unknown): string | undefined => {
    switch (key) {
      case 'companyName':
        return !(value as string)?.trim() ? t('details:newSubmission.validation.companyNameRequired') : undefined;
      case 'contactName':
        return !(value as string)?.trim() ? t('details:newSubmission.validation.contactNameRequired') : undefined;
      case 'contactEmail':
        if (!(value as string)?.trim()) return t('details:newSubmission.validation.emailRequired');
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value as string)) return t('details:newSubmission.validation.invalidEmailFormat');
        return undefined;
      case 'lob':
        return !(value as string) ? t('details:newSubmission.validation.lobRequired') : undefined;
      default:
        return undefined;
    }
  };

  const getFieldError = (key: keyof FormData): string | undefined => {
    if (errors[key]) return errors[key];
    if (touched[key]) return validateField(key, form[key]);
    return undefined;
  };

  const handleFieldChange = <K extends keyof FormData>(key: K, value: FormData[K]) => {
    set(key, value);
    if (touched[key] || errors[key]) {
      const fieldError = validateField(key, value);
      setErrors((prev) => {
        const next = { ...prev };
        if (fieldError) next[key] = fieldError;
        else delete next[key];
        return next;
      });
    }
  };

  const validate = (): boolean => {
    const e: Partial<Record<keyof FormData, string>> = {};
    if (!form.companyName.trim()) e.companyName = t('details:newSubmission.validation.companyNameRequired');
    if (!form.contactName.trim()) e.contactName = t('details:newSubmission.validation.contactNameRequired');
    if (!form.contactEmail.trim()) e.contactEmail = t('details:newSubmission.validation.emailRequired');
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.contactEmail)) e.contactEmail = t('details:newSubmission.validation.invalidEmailFormat');
    if (!form.lob) e.lob = t('details:newSubmission.validation.lobRequired');
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const handleSubmit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!validate()) return;
    setSubmitting(true);
    setToast(null);
    try {
      const payload = {
        applicant_name: form.companyName,
        applicant_email: form.contactEmail || undefined,
        line_of_business: form.lob,
        channel: form.channel || undefined,
        effective_date: form.effectiveDate || undefined,
        expiration_date: form.expirationDate || undefined,
        risk_data: {
          annual_revenue: form.annualRevenue || undefined,
          employee_count: form.employeeCount || undefined,
          industry: form.industrySic || undefined,
        },
        metadata: {
          contact_name: form.contactName || undefined,
          contact_phone: form.contactPhone || undefined,
          address: {
            street: form.street || undefined,
            city: form.city || undefined,
            state: form.state || undefined,
            zip: form.zip || undefined,
          },
        },
        ...(form.lob === 'cyber' && {
          cyber_risk_data: {
            security_maturity_score: form.securityMaturity,
            has_mfa: form.hasMfa,
            has_endpoint_protection: form.hasEndpointProtection,
            has_backup_strategy: form.hasBackupStrategy,
            has_incident_response_plan: form.hasIncidentResponsePlan,
            prior_incidents: form.priorCyberIncidents || 0,
          },
        }),
      };
      const created = await createSubmission(payload);
      setToast({ type: 'success', message: t('details:newSubmission.toast.createdSuccess') });
      setTimeout(() => navigate(`/submissions/${created.id}`), 800);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : t('details:newSubmission.toast.createFailed');
      setToast({ type: 'error', message: msg });
    } finally {
      setSubmitting(false);
    }
  };

  const isCyber = form.lob === 'cyber';

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <button onClick={() => navigate('/submissions')} className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-500 transition-all hover:bg-slate-50 hover:text-slate-700 hover:border-slate-300">
          <ArrowLeft size={18} />
        </button>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">{t('details:newSubmission.title')}</h1>
      </div>

      {/* Toast */}
      {toast && (
        <div
          className={`flex items-center gap-2 rounded-lg px-4 py-3 text-sm font-medium ${
            toast.type === 'success'
              ? 'bg-green-50 text-green-800 border border-green-200'
              : 'bg-red-50 text-red-800 border border-red-200'
          }`}
        >
          {toast.type === 'success' ? <CheckCircle size={16} /> : <AlertCircle size={16} />}
          {toast.message}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Applicant Information */}
        <section className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
          <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('details:newSubmission.sections.applicantInfo')}</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField type="text" label={t('details:newSubmission.fields.companyName')} name="companyName" value={form.companyName} onChange={(v) => handleFieldChange('companyName', v)} onBlur={() => markTouched('companyName')} error={getFieldError('companyName')} required />
            <FormField type="text" label={t('details:newSubmission.fields.contactName')} name="contactName" value={form.contactName} onChange={(v) => handleFieldChange('contactName', v)} onBlur={() => markTouched('contactName')} error={getFieldError('contactName')} required />
            <FormField type="email" label={t('details:newSubmission.fields.contactEmail')} name="contactEmail" value={form.contactEmail} onChange={(v) => handleFieldChange('contactEmail', v)} onBlur={() => markTouched('contactEmail')} error={getFieldError('contactEmail')} required />
            <FormField type="tel" label={t('details:newSubmission.fields.contactPhone')} name="contactPhone" value={form.contactPhone} onChange={(v) => handleFieldChange('contactPhone', v)} />
            <FormField type="text" label={t('details:newSubmission.fields.streetAddress')} name="street" value={form.street} onChange={(v) => set('street', v)} className="sm:col-span-2" />
            <FormField type="text" label={t('details:newSubmission.fields.city')} name="city" value={form.city} onChange={(v) => set('city', v)} />
            <div className="grid grid-cols-2 gap-4">
              <FormField type="select" label={t('details:newSubmission.fields.state')} name="state" value={form.state} onChange={(v) => set('state', v)} options={US_STATES.map((s) => ({ value: s, label: s }))} placeholder={t('details:newSubmission.fields.selectState')} />
              <FormField type="text" label={t('details:newSubmission.fields.zipCode')} name="zip" value={form.zip} onChange={(v) => set('zip', v)} />
            </div>
          </div>
        </section>

        {/* Submission Details */}
        <section className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
          <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('details:newSubmission.sections.submissionDetails')}</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField type="select" label={t('details:newSubmission.fields.lineOfBusiness')} name="lob" value={form.lob} onChange={(v) => handleFieldChange('lob', v)} onBlur={() => markTouched('lob')} options={lobOptions} placeholder={t('details:newSubmission.fields.selectLob')} error={getFieldError('lob')} required />
            <FormField type="select" label={t('details:newSubmission.fields.channel')} name="channel" value={form.channel} onChange={(v) => set('channel', v)} options={channelOptions} placeholder={t('details:newSubmission.fields.selectChannel')} />
            <FormField type="date" label={t('details:newSubmission.fields.requestedEffectiveDate')} name="effectiveDate" value={form.effectiveDate} onChange={(v) => set('effectiveDate', v)} />
            <FormField type="date" label={t('details:newSubmission.fields.requestedExpirationDate')} name="expirationDate" value={form.expirationDate} onChange={(v) => set('expirationDate', v)} />
          </div>
        </section>

        {/* Cyber Risk Data */}
        {isCyber && (
          <section className="rounded-xl border border-slate-200/60 bg-white p-5 shadow-[var(--shadow-xs)]">
            <h2 className="mb-4 text-sm font-semibold text-slate-800">{t('details:newSubmission.sections.cyberRiskData')}</h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <FormField type="currency" label={t('details:newSubmission.fields.annualRevenue')} name="annualRevenue" value={form.annualRevenue} onChange={(v) => set('annualRevenue', v)} placeholder="0" />
              <FormField type="number" label={t('details:newSubmission.fields.employeeCount')} name="employeeCount" value={form.employeeCount} onChange={(v) => set('employeeCount', v)} min={0} />
              <FormField type="text" label={t('details:newSubmission.fields.industrySicCode')} name="industrySic" value={form.industrySic} onChange={(v) => set('industrySic', v)} />
              <FormField type="slider" label={t('details:newSubmission.fields.securityMaturityScore')} name="securityMaturity" value={form.securityMaturity} onChange={(v) => set('securityMaturity', v)} min={1} max={10} />
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <FormField type="checkbox" label={t('details:newSubmission.fields.hasMfa')} name="hasMfa" checked={form.hasMfa} onChange={(v) => set('hasMfa', v)} />
              <FormField type="checkbox" label={t('details:newSubmission.fields.endpointProtection')} name="hasEndpointProtection" checked={form.hasEndpointProtection} onChange={(v) => set('hasEndpointProtection', v)} />
              <FormField type="checkbox" label={t('details:newSubmission.fields.backupStrategy')} name="hasBackupStrategy" checked={form.hasBackupStrategy} onChange={(v) => set('hasBackupStrategy', v)} />
              <FormField type="checkbox" label={t('details:newSubmission.fields.incidentResponsePlan')} name="hasIncidentResponsePlan" checked={form.hasIncidentResponsePlan} onChange={(v) => set('hasIncidentResponsePlan', v)} />
            </div>
            <div className="mt-4 max-w-xs">
              <FormField type="number" label={t('details:newSubmission.fields.priorCyberIncidents')} name="priorCyberIncidents" value={form.priorCyberIncidents} onChange={(v) => set('priorCyberIncidents', v)} min={0} />
            </div>
          </section>
        )}

        {/* Actions */}
        <div className="flex items-center justify-end gap-3">
          <button type="button" onClick={() => navigate('/submissions')} className="rounded-lg border border-slate-200/60 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-all">
            {t('common:actions.cancel')}
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-5 py-2 text-sm font-medium text-white shadow-sm shadow-indigo-500/20 hover:bg-indigo-700 active:scale-[0.98] disabled:opacity-50 transition-all"
          >
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? t('details:newSubmission.actions.submitting') : t('common:actions.submit')}
          </button>
        </div>
      </form>
    </div>
  );
};

export default NewSubmission;
