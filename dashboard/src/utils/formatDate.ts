/**
 * Shared date formatting utilities for the OpenInsure dashboard.
 * Validates dates before rendering and formats according to the active locale.
 */
import { getIntlLocale } from '../i18n';

/**
 * Safely parse a date value. Returns null if the input is not a valid date.
 */
function safeParseDate(value: string | number | Date | null | undefined): Date | null {
  if (value == null || value === '') return null;
  const d = value instanceof Date ? value : new Date(value);
  return isNaN(d.getTime()) ? null : d;
}

/**
 * Format a date for display. Returns "—" for invalid/missing dates.
 *
 * @param value - Date string, timestamp, or Date object
 * @param style - 'short' for date only, 'long' for date + time
 * @param locale - Optional explicit locale override (defaults to active i18n language)
 */
export function formatDate(
  value: string | number | Date | null | undefined,
  style: 'short' | 'long' = 'short',
  locale?: string,
): string {
  const d = safeParseDate(value);
  if (!d) return '—';

  const intlLocale = getIntlLocale(locale);

  if (style === 'long') {
    return d.toLocaleString(intlLocale, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  return d.toLocaleDateString(intlLocale, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

/**
 * Format a date as a full timestamp string.
 */
export function formatTimestamp(
  value: string | number | Date | null | undefined,
  locale?: string,
): string {
  return formatDate(value, 'long', locale);
}
