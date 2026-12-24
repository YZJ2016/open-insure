import { useTranslation } from 'react-i18next';
import { useAuth, ROLE_PROFILES, type UserRole } from '../context/AuthContext';
import LanguageSwitcher from '../components/LanguageSwitcher';

const ROLE_COLORS: Record<UserRole, string> = {
  ceo: 'bg-gradient-to-br from-amber-400 to-amber-500',
  cuo: 'bg-gradient-to-br from-indigo-500 to-indigo-600',
  senior_uw: 'bg-gradient-to-br from-blue-500 to-blue-600',
  uw_analyst: 'bg-gradient-to-br from-sky-400 to-sky-500',
  claims_manager: 'bg-gradient-to-br from-orange-400 to-orange-500',
  adjuster: 'bg-gradient-to-br from-yellow-400 to-yellow-500',
  cfo: 'bg-gradient-to-br from-emerald-500 to-emerald-600',
  compliance: 'bg-gradient-to-br from-red-400 to-red-500',
  product_mgr: 'bg-gradient-to-br from-purple-500 to-purple-600',
  operations: 'bg-gradient-to-br from-teal-400 to-teal-500',
  broker: 'bg-gradient-to-br from-pink-400 to-pink-500',
};

interface PersonaGroup {
  labelKey:
    | 'groups.leadership'
    | 'groups.underwriting'
    | 'groups.claims'
    | 'groups.financeCompliance'
    | 'groups.productOps'
    | 'groups.external';
  roles: UserRole[];
}

const PERSONA_GROUPS: PersonaGroup[] = [
  { labelKey: 'groups.leadership', roles: ['ceo', 'cuo'] },
  { labelKey: 'groups.underwriting', roles: ['senior_uw', 'uw_analyst'] },
  { labelKey: 'groups.claims', roles: ['claims_manager', 'adjuster'] },
  { labelKey: 'groups.financeCompliance', roles: ['cfo', 'compliance'] },
  { labelKey: 'groups.productOps', roles: ['product_mgr', 'operations'] },
  { labelKey: 'groups.external', roles: ['broker'] },
];

const Login: React.FC = () => {
  const { login } = useAuth();
  const { t } = useTranslation(['auth', 'common']);

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50/30 flex flex-col">
      <div className="flex justify-end px-6 pt-4">
        <LanguageSwitcher />
      </div>

      <div className="flex-1 flex items-center justify-center px-4 py-8">
        <div className="w-full max-w-3xl">
          {/* Logo + Header */}
          <div className="text-center mb-10">
            <div className="inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-indigo-600 text-lg font-bold text-white shadow-lg shadow-indigo-500/25 mb-4">
              AI
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {t('common:appName')}
            </h1>
            <p className="text-sm text-slate-500 mt-1">{t('common:appTagline')}</p>
          </div>

          {/* Sign-in card */}
          <div className="bg-white rounded-2xl shadow-[var(--shadow-md)] border border-slate-200/60 px-8 py-8">
            <h2 className="text-lg font-semibold text-slate-800 text-center mb-6">
              {t('auth:signInTitle')}
            </h2>

            <div className="space-y-6">
              {PERSONA_GROUPS.map((group) => (
                <div key={group.labelKey}>
                  <div className="flex items-center gap-2 mb-3">
                    <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-slate-400">
                      {t(`auth:${group.labelKey}`)}
                    </span>
                    <div className="h-px flex-1 bg-slate-100" />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {group.roles.map((role) => {
                      const profile = ROLE_PROFILES[role];
                      return (
                        <button
                          key={role}
                          onClick={() => login(role)}
                          className="group flex items-center gap-3 rounded-xl border border-slate-200/60 bg-white px-4 py-3 text-left transition-all duration-150 hover:border-indigo-300 hover:shadow-md hover:shadow-indigo-100/50 hover:scale-[1.01] active:scale-[0.98] focus-visible:outline-2 focus-visible:outline-indigo-500 focus-visible:outline-offset-2"
                        >
                          <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[11px] font-bold text-white shadow-sm ${ROLE_COLORS[role]}`}>
                            {profile.avatar}
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="text-[13px] font-semibold text-slate-800 truncate">{profile.name}</p>
                            <p className="text-[11px] text-slate-500 truncate">{profile.displayRole}</p>
                            <p className="text-[10px] text-slate-400 truncate mt-0.5">
                              {t(`auth:roleDescriptions.${role}`)}
                            </p>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <p className="text-center text-[11px] text-slate-400 mt-6">
            {t('auth:ssoFooter')}
          </p>
        </div>
      </div>
    </div>
  );
};

export default Login;
