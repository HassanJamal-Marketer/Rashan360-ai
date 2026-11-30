import { useState } from 'react';
import { CheckCircle2, ShieldCheck } from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import { PROVISIONAL_CITIES, type AppLanguage } from '../../types/domain';
import { formatPKR } from '../../utils/finance';
import { AccessibleModal } from '../ui/AccessibleModal';
import { CurrencyInput, DateInput, FormField } from '../ui/FormControls';

export function OnboardingModal() {
  const {
    onboardingOpen,
    setOnboardingOpen,
    userPrefs,
    updatePrefs,
    language,
    t,
  } = useAppState();

  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [cityId, setCityId] = useState(userPrefs.cityId);
  const [prefLang, setPrefLang] = useState<AppLanguage>(userPrefs.language);
  const [householdSize, setHouseholdSize] = useState(userPrefs.householdSize);
  const [monthlyBudget, setMonthlyBudget] = useState(
    userPrefs.monthlyBudgetPkr || 25000
  );
  const [resetDate, setResetDate] = useState(userPrefs.budgetResetDate);
  const [error, setError] = useState<string | null>(null);

  const selectedCity = PROVISIONAL_CITIES.find((c) => c.id === cityId);

  const handleClose = () => {
    setOnboardingOpen(false);
    setStep(1);
    setError(null);
  };

  const handleSkip = () => {
    updatePrefs({ onboardingCompleted: true });
    handleClose();
  };

  const handleStep3Next = () => {
    if (householdSize < 1 || !Number.isFinite(householdSize)) {
      setError('Household size must be at least 1.');
      return;
    }
    if (monthlyBudget < 0 || !Number.isFinite(monthlyBudget)) {
      setError(t.validation.positiveBudget);
      return;
    }
    setError(null);
    setStep(4);
  };

  const handleFinish = () => {
    updatePrefs({
      onboardingCompleted: true,
      cityId,
      language: prefLang,
      householdSize,
      monthlyBudgetPkr: monthlyBudget,
      budgetResetDate: resetDate,
    });
    handleClose();
  };

  return (
    <AccessibleModal
      open={onboardingOpen}
      onClose={handleClose}
      title={`Step ${step} of 4 — ${
        step === 1
          ? t.onboarding.step1Title
          : step === 2
            ? t.onboarding.step2Title
            : step === 3
              ? t.onboarding.step3Title
              : t.onboarding.step4Title
      }`}
    >
      <div className="space-y-5">
        <div className="flex gap-1.5" aria-hidden="true">
          {[1, 2, 3, 4].map((idx) => (
            <div
              key={idx}
              className={`h-1.5 flex-1 rounded-full ${
                idx <= step ? 'bg-[#16A34A]' : 'bg-slate-200'
              }`}
            />
          ))}
        </div>

        {step === 1 && (
          <div className="space-y-3">
            <p className="text-sm leading-relaxed text-[#64748B]">
              {t.onboarding.step1Body}
            </p>
            <div className="flex items-start gap-2.5 rounded-xl bg-[#DCFCE7]/60 p-3.5 text-xs text-[#14532D]">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{t.onboarding.privacyNote}</span>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-3">
            <p className="text-sm text-[#64748B]">{t.onboarding.step2Body}</p>
            <FormField
              id="onboarding-city"
              label={t.common.city}
              hint={t.common.provisionalCityNote}
            >
              <select
                id="onboarding-city"
                value={cityId}
                onChange={(e) => setCityId(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
              >
                {PROVISIONAL_CITIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {language === 'ur' ? c.nameUr : c.nameEn} ({c.province})
                  </option>
                ))}
              </select>
            </FormField>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-3.5">
            <p className="text-sm text-[#64748B]">{t.onboarding.step3Body}</p>

            <div className="grid gap-3 sm:grid-cols-2">
              <FormField id="onboarding-size" label="Household size" required>
                <input
                  id="onboarding-size"
                  type="number"
                  min={1}
                  max={30}
                  value={householdSize}
                  onChange={(e) => setHouseholdSize(Number(e.target.value))}
                  className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm tabular-nums text-[#0F172A]"
                />
              </FormField>

              <FormField id="onboarding-lang" label={t.common.language}>
                <select
                  id="onboarding-lang"
                  value={prefLang}
                  onChange={(e) => setPrefLang(e.target.value as AppLanguage)}
                  className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
                >
                  <option value="en">English</option>
                  <option value="ur">اردو (Urdu RTL)</option>
                </select>
              </FormField>
            </div>

            <FormField
              id="onboarding-budget"
              label={t.home.monthlyBudget}
              required
            >
              <CurrencyInput
                id="onboarding-budget"
                value={monthlyBudget}
                onChange={setMonthlyBudget}
              />
            </FormField>

            <FormField
              id="onboarding-reset-date"
              label="Next salary or budget-reset date (optional)"
            >
              <DateInput
                id="onboarding-reset-date"
                value={resetDate}
                onChange={setResetDate}
              />
            </FormField>

            {error && (
              <p role="alert" className="text-xs font-medium text-[#DC2626]">
                {error}
              </p>
            )}
          </div>
        )}

        {step === 4 && (
          <div className="space-y-3">
            <p className="text-sm text-[#64748B]">{t.onboarding.step4Body}</p>
            <dl className="grid grid-cols-2 gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
              <div>
                <dt className="text-[#64748B]">{t.common.city}</dt>
                <dd className="mt-0.5 font-semibold text-[#0F172A]">
                  {selectedCity?.nameEn ?? cityId}
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">Household size</dt>
                <dd className="mt-0.5 font-semibold tabular-nums text-[#0F172A]">
                  {householdSize} members
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">{t.home.monthlyBudget}</dt>
                <dd className="mt-0.5 font-semibold tabular-nums text-[#14532D]">
                  {formatPKR(monthlyBudget)}
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">Budget-reset date</dt>
                <dd className="mt-0.5 font-semibold tabular-nums text-[#0F172A]">
                  {resetDate || 'Not set'}
                </dd>
              </div>
            </dl>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-4">
          <button
            type="button"
            onClick={handleSkip}
            className="inline-flex min-h-11 items-center rounded-lg px-3 py-2 text-xs font-medium text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A]"
          >
            {t.common.skip}
          </button>

          <div className="flex gap-2">
            {step > 1 && (
              <button
                type="button"
                onClick={() => setStep((s) => (s - 1) as 1 | 2 | 3 | 4)}
                className="inline-flex min-h-11 items-center rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-medium text-[#0F172A] hover:bg-slate-50"
              >
                {t.common.back}
              </button>
            )}

            {step < 3 && (
              <button
                type="button"
                onClick={() => setStep((s) => (s + 1) as 1 | 2 | 3 | 4)}
                className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
              >
                {t.common.next}
              </button>
            )}

            {step === 3 && (
              <button
                type="button"
                onClick={handleStep3Next}
                className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
              >
                {t.common.next}
              </button>
            )}

            {step === 4 && (
              <button
                type="button"
                onClick={handleFinish}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {t.onboarding.enterDashboard}
              </button>
            )}
          </div>
        </div>
      </div>
    </AccessibleModal>
  );
}
