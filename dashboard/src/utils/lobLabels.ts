/**
 * Shared LOB (Line of Business) display name mapper.
 * Resolves localized names via i18next and gracefully humanizes unknown slugs.
 */
import i18n from '../i18n';

function humanize(slug: string): string {
  return slug
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Full display name for a LOB slug (e.g. "tech_eo" -> "Technology E&O") */
export function lobDisplayName(lob: string | null | undefined): string {
  if (!lob || typeof lob !== 'string') return '—';
  const key = `lob:display.${lob}`;
  if (i18n.exists(key)) {
    return i18n.t(key as never);
  }
  return humanize(lob);
}

/** Short display name for table columns (e.g. "professional_liability" -> "Prof Liability") */
export function lobShortName(lob: string | null | undefined): string {
  if (!lob || typeof lob !== 'string') return '—';
  const key = `lob:short.${lob}`;
  if (i18n.exists(key)) {
    return i18n.t(key as never);
  }
  return humanize(lob);
}
