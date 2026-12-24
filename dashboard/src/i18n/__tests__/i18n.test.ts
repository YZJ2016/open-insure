import { describe, it, expect, beforeEach } from 'vitest';
import i18n, {
  resources,
  SUPPORTED_LANGUAGES,
  normalizeLocale,
  getIntlLocale,
} from '../index';

function flattenKeys(obj: Record<string, unknown>, prefix = ''): Record<string, string> {
  const result: Record<string, string> = {};
  for (const [k, v] of Object.entries(obj)) {
    const full = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      Object.assign(result, flattenKeys(v as Record<string, unknown>, full));
    } else {
      result[full] = String(v);
    }
  }
  return result;
}

function extractPlaceholders(str: string): string[] {
  const matches = str.match(/\{\{([^}]+)\}\}/g) ?? [];
  return [...new Set(matches)].sort();
}

describe('Frontend i18n configuration & catalog parity', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('en');
  });

  it('normalizes browser locale variants to en, ja, or zh-CN', () => {
    expect(normalizeLocale('en-US')).toBe('en');
    expect(normalizeLocale('en')).toBe('en');
    expect(normalizeLocale('ja-JP')).toBe('ja');
    expect(normalizeLocale('ja')).toBe('ja');
    expect(normalizeLocale('zh')).toBe('zh-CN');
    expect(normalizeLocale('zh-CN')).toBe('zh-CN');
    expect(normalizeLocale('zh-Hans')).toBe('zh-CN');
    expect(normalizeLocale('zh_CN')).toBe('zh-CN');
    expect(normalizeLocale('fr-FR')).toBe('en');
    expect(normalizeLocale(undefined)).toBe('en');
  });

  it('maps supported locales to Intl locales', () => {
    expect(getIntlLocale('en')).toBe('en-US');
    expect(getIntlLocale('ja')).toBe('ja-JP');
    expect(getIntlLocale('zh-CN')).toBe('zh-CN');
  });

  it('has 100% key and placeholder parity across en, ja, and zh-CN namespaces', () => {
    const namespaces = Object.keys(resources.en) as Array<keyof typeof resources.en>;
    expect(namespaces.length).toBeGreaterThan(0);

    for (const ns of namespaces) {
      const enFlat = flattenKeys(resources.en[ns] as unknown as Record<string, unknown>);
      const enKeys = Object.keys(enFlat).sort();

      for (const lang of SUPPORTED_LANGUAGES) {
        const langFlat = flattenKeys(
          resources[lang.code][ns] as unknown as Record<string, unknown>,
        );
        const langKeys = Object.keys(langFlat).sort();

        expect(langKeys, `Key mismatch in ${lang.code}/${ns}.json`).toEqual(enKeys);

        for (const key of enKeys) {
          expect(
            langFlat[key].trim().length,
            `Empty translation at ${lang.code}/${ns}:${key}`,
          ).toBeGreaterThan(0);

          expect(
            extractPlaceholders(langFlat[key]),
            `Placeholder mismatch at ${lang.code}/${ns}:${key}`,
          ).toEqual(extractPlaceholders(enFlat[key]));
        }
      }
    }
  });

  it('updates document.documentElement.lang when language changes', async () => {
    await i18n.changeLanguage('ja');
    expect(document.documentElement.lang).toBe('ja');

    await i18n.changeLanguage('zh-CN');
    expect(document.documentElement.lang).toBe('zh-CN');

    await i18n.changeLanguage('en');
    expect(document.documentElement.lang).toBe('en');
  });
});
