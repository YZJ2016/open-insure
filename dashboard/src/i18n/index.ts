import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';

import enCommon from './locales/en/common.json';
import enNav from './locales/en/nav.json';
import enAuth from './locales/en/auth.json';
import enLob from './locales/en/lob.json';
import enErrors from './locales/en/errors.json';

import jaCommon from './locales/ja/common.json';
import jaNav from './locales/ja/nav.json';
import jaAuth from './locales/ja/auth.json';
import jaLob from './locales/ja/lob.json';
import jaErrors from './locales/ja/errors.json';

import zhCommon from './locales/zh-CN/common.json';
import zhNav from './locales/zh-CN/nav.json';
import zhAuth from './locales/zh-CN/auth.json';
import zhLob from './locales/zh-CN/lob.json';
import zhErrors from './locales/zh-CN/errors.json';

export const LANGUAGE_STORAGE_KEY = 'openinsure_lang';

export type SupportedLocale = 'en' | 'ja' | 'zh-CN';

export interface LanguageOption {
  code: SupportedLocale;
  nativeLabel: string;
  shortLabel: string;
  intlLocale: string;
}

export const SUPPORTED_LANGUAGES: readonly LanguageOption[] = [
  { code: 'en', nativeLabel: 'English', shortLabel: 'EN', intlLocale: 'en-US' },
  { code: 'ja', nativeLabel: '日本語', shortLabel: '日本語', intlLocale: 'ja-JP' },
  { code: 'zh-CN', nativeLabel: '简体中文', shortLabel: '中文', intlLocale: 'zh-CN' },
] as const;

export const resources = {
  en: {
    common: enCommon,
    nav: enNav,
    auth: enAuth,
    lob: enLob,
    errors: enErrors,
  },
  ja: {
    common: jaCommon,
    nav: jaNav,
    auth: jaAuth,
    lob: jaLob,
    errors: jaErrors,
  },
  'zh-CN': {
    common: zhCommon,
    nav: zhNav,
    auth: zhAuth,
    lob: zhLob,
    errors: zhErrors,
  },
} as const;

export function normalizeLocale(raw?: string | null): SupportedLocale {
  if (!raw) return 'en';
  const cleaned = raw.trim().replace('_', '-').toLowerCase();
  if (cleaned === 'ja' || cleaned.startsWith('ja-')) return 'ja';
  if (
    cleaned === 'zh' ||
    cleaned === 'zh-cn' ||
    cleaned.startsWith('zh-hans') ||
    cleaned === 'zh-sg'
  ) {
    return 'zh-CN';
  }
  return 'en';
}

export function getIntlLocale(lang?: string): string {
  const normalized = normalizeLocale(lang ?? i18n.resolvedLanguage ?? i18n.language);
  const found = SUPPORTED_LANGUAGES.find((l) => l.code === normalized);
  return found?.intlLocale ?? 'en-US';
}

function syncDocumentLang(lang: string): void {
  if (typeof document !== 'undefined') {
    document.documentElement.lang = normalizeLocale(lang);
  }
}

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    fallbackLng: 'en',
    supportedLngs: ['en', 'ja', 'zh-CN'],
    defaultNS: 'common',
    ns: ['common', 'nav', 'auth', 'lob', 'errors'],
    interpolation: {
      escapeValue: false, // React already escapes values
    },
    detection: {
      order: ['localStorage', 'navigator'],
      lookupLocalStorage: LANGUAGE_STORAGE_KEY,
      caches: ['localStorage'],
      convertDetectedLanguage: (lng: string) => normalizeLocale(lng),
    },
  });

syncDocumentLang(i18n.resolvedLanguage ?? i18n.language ?? 'en');
i18n.on('languageChanged', syncDocumentLang);

export default i18n;
