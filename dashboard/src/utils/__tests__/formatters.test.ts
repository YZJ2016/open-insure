import { describe, it, expect, beforeEach } from 'vitest';
import i18n from '../../i18n';
import { formatDate } from '../formatDate';
import { formatCurrency, formatNumber } from '../formatCurrency';
import { lobDisplayName, lobShortName } from '../lobLabels';

describe('Locale-aware formatters', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('en');
  });

  it('formats dates according to active locale', async () => {
    const iso = '2026-12-24T12:00:00Z';
    expect(formatDate(iso, 'short', 'en')).toContain('2026');
    expect(formatDate(iso, 'short', 'ja')).toContain('2026');
    expect(formatDate(iso, 'short', 'zh-CN')).toContain('2026');
    expect(formatDate(null)).toBe('—');
    expect(formatDate('invalid-date')).toBe('—');
  });

  it('preserves business currency regardless of UI locale', () => {
    const usdInJa = formatCurrency(12500.5, 'USD', 'ja');
    const usdInZh = formatCurrency(12500.5, 'USD', 'zh-CN');
    expect(usdInJa).toContain('12,500.5');
    expect(usdInJa).toMatch(/\$|USD/);
    expect(usdInZh).toContain('12,500.5');
    expect(usdInZh).toMatch(/\$|USD/);

    const jpyInEn = formatCurrency(150000, 'JPY', 'en');
    expect(jpyInEn).toContain('150,000');
    expect(jpyInEn).toMatch(/¥|￥|JPY/);

    expect(formatCurrency(null)).toBe('—');
  });

  it('formats numbers with locale separators', () => {
    expect(formatNumber(1234567, undefined, 'en')).toBe('1,234,567');
    expect(formatNumber(undefined)).toBe('—');
  });

  it('resolves LOB display and short names in en, ja, and zh-CN', async () => {
    await i18n.changeLanguage('en');
    expect(lobDisplayName('cyber')).toBe('Cyber Liability');
    expect(lobShortName('cyber')).toBe('Cyber');

    await i18n.changeLanguage('ja');
    expect(lobDisplayName('cyber')).toBe('サイバー賠償責任保険');
    expect(lobShortName('cyber')).toBe('サイバー');

    await i18n.changeLanguage('zh-CN');
    expect(lobDisplayName('cyber')).toBe('网络安全责任险');
    expect(lobShortName('cyber')).toBe('网络险');

    // Unknown slug humanizes gracefully
    expect(lobDisplayName('space_satellite')).toBe('Space Satellite');
  });
});
