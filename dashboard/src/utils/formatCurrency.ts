/**
 * Locale-aware currency and number formatting utilities.
 *
 * Monetary values strictly preserve their business currency (e.g. USD, JPY, CNY)
 * regardless of the active UI language.
 */
import { getIntlLocale } from '../i18n';

export function formatCurrency(
  value: number | string | null | undefined,
  currency: string = 'USD',
  locale?: string,
): string {
  if (value == null || value === '') return '—';
  const num = typeof value === 'string' ? Number(value) : value;
  if (!Number.isFinite(num)) return '—';

  const code = (currency || 'USD').toUpperCase();
  const intlLocale = getIntlLocale(locale);
  const maximumFractionDigits = code === 'JPY' ? 0 : 2;

  try {
    return new Intl.NumberFormat(intlLocale, {
      style: 'currency',
      currency: code,
      maximumFractionDigits,
    }).format(num);
  } catch {
    return `${code} ${new Intl.NumberFormat(intlLocale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(num)}`;
  }
}

export function formatNumber(
  value: number | string | null | undefined,
  options?: Intl.NumberFormatOptions,
  locale?: string,
): string {
  if (value == null || value === '') return '—';
  const num = typeof value === 'string' ? Number(value) : value;
  if (!Number.isFinite(num)) return '—';
  return new Intl.NumberFormat(getIntlLocale(locale), options).format(num);
}
