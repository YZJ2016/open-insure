import React, { useState, useRef, useEffect } from 'react';
import { Globe, Check, ChevronDown } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useQueryClient } from '@tanstack/react-query';
import {
  SUPPORTED_LANGUAGES,
  normalizeLocale,
  type SupportedLocale,
} from '../i18n';

interface LanguageSwitcherProps {
  compact?: boolean;
}

const LanguageSwitcher: React.FC<LanguageSwitcherProps> = ({ compact = false }) => {
  const { i18n, t } = useTranslation('common');
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  // QueryClient may not be mounted on standalone pages/tests; access safely
  let queryClient: ReturnType<typeof useQueryClient> | null = null;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    queryClient = useQueryClient();
  } catch {
    queryClient = null;
  }

  const currentCode = normalizeLocale(i18n.resolvedLanguage ?? i18n.language);
  const currentOption =
    SUPPORTED_LANGUAGES.find((l) => l.code === currentCode) ?? SUPPORTED_LANGUAGES[0];

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSelect = async (code: SupportedLocale) => {
    setOpen(false);
    if (code === currentCode) return;
    await i18n.changeLanguage(code);
    if (queryClient) {
      await queryClient.invalidateQueries();
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex items-center gap-1.5 rounded-lg border border-slate-200/70 bg-white/80 px-2.5 py-1.5 text-[12px] font-medium text-slate-600 transition-all hover:bg-slate-100/80 hover:text-slate-900"
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={t('selectLanguage')}
      >
        <Globe size={14} className="text-slate-400 shrink-0" />
        <span>{compact ? currentOption.shortLabel : currentOption.nativeLabel}</span>
        <ChevronDown
          size={12}
          className={`text-slate-400 transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div
          role="listbox"
          aria-label={t('language')}
          className="absolute right-0 top-full mt-1.5 w-36 rounded-xl border border-slate-200/70 bg-white/95 py-1 shadow-lg shadow-slate-200/40 backdrop-blur-sm z-50"
        >
          {SUPPORTED_LANGUAGES.map((lang) => {
            const active = lang.code === currentCode;
            return (
              <button
                key={lang.code}
                type="button"
                role="option"
                aria-selected={active}
                onClick={() => handleSelect(lang.code)}
                className={`flex w-full items-center justify-between px-3 py-2 text-[12px] transition-colors ${
                  active
                    ? 'bg-indigo-50/70 font-semibold text-indigo-700'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                <span>{lang.nativeLabel}</span>
                {active && <Check size={13} className="text-indigo-600" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default LanguageSwitcher;
