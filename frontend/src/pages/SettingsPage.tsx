import { useState } from 'react';
import { CheckCircle2, CloudUpload, FlaskConical, Shield, Trash2 } from 'lucide-react';
import { LanguageSelector } from '../components/shared/Selectors';
import {
  BackendStatus,
  PageHeader,
} from '../components/shared/StatusComponents';
import { ConfirmationDialog } from '../components/ui/AccessibleModal';
import { CurrencyInput, DateInput, FormField } from '../components/ui/FormControls';
import { useAppState } from '../context/AppStateContext';
import { householdApi } from '../services/api';
import { PROVISIONAL_CITIES } from '../types/domain';
import { toPaisa } from '../utils/finance';

export function SettingsPage() {
  const {
    userPrefs,
    updatePrefs,
    resetPrefs,
    rescueDraft,
    kiryanaDrafts,
    clearAllDrafts,
    demoMode,
    setDemoMode,
    backend,
    t,
  } = useAppState();

  const [size, setSize] = useState(userPrefs.householdSize);
  const [budget, setBudget] = useState(userPrefs.monthlyBudgetPkr);
  const [spent, setSpent] = useState(userPrefs.confirmedSpentPkr);
  const [resetDate, setResetDate] = useState(userPrefs.budgetResetDate);
  const [cityId, setCityId] = useState(userPrefs.cityId);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [confirmAction, setConfirmAction] = useState<
    'reset_prefs' | 'clear_drafts' | 'import_drafts' | 'delete_backend' | null
  >(null);

  const handleSaveHousehold = async () => {
    if (size < 1 || !Number.isFinite(size)) {
      setError('Household size must be at least 1.');
      return;
    }
    if (budget < 0 || spent < 0) {
      setError('Budget and confirmed spending must be non-negative.');
      return;
    }
    setError(null);
    updatePrefs({
      onboardingCompleted: true,
      householdSize: size,
      monthlyBudgetPkr: budget,
      confirmedSpentPkr: spent,
      budgetResetDate: resetDate,
      cityId,
    });
    // Best-effort sync to Phase 3 session-scoped backend when online
    try {
      await householdApi.getHousehold();
      await householdApi.updateHousehold({
        city_id: cityId,
        household_size: size,
        preferred_language: userPrefs.language,
      });
      if (budget > 0 && resetDate) {
        await householdApi.createBudget({
          reset_date: resetDate,
          allocated_budget_minor: toPaisa(budget),
          opening_spending_minor: toPaisa(spent),
        });
      }
      setSavedMsg('Household preferences saved locally and synced to backend.');
    } catch {
      setSavedMsg('Household preferences saved locally.');
    }
    setTimeout(() => setSavedMsg(null), 4000);
  };

  const executeConfirmedAction = async () => {
    if (confirmAction === 'reset_prefs') {
      resetPrefs();
      setSize(4);
      setBudget(0);
      setSpent(0);
      setResetDate('');
      setCityId('lahore');
      setSavedMsg('Preferences reset to defaults.');
    } else if (confirmAction === 'clear_drafts') {
      clearAllDrafts();
      setSavedMsg('All local grocery and quotation drafts cleared.');
    } else if (confirmAction === 'import_drafts') {
      try {
        await householdApi.getHousehold();
        if (rescueDraft) {
          for (const p of rescueDraft.pantry) {
            if (p.product.trim()) {
              await householdApi.createPantryItem({
                original_product_name: p.product.trim(),
                available_quantity: p.quantity,
                unit: p.unit,
                notes: p.notes || undefined,
              });
            }
          }
          for (const r of rescueDraft.requirements) {
            if (r.productName.trim() && r.requiredQuantity > 0) {
              await householdApi.createRequirement({
                original_product_name: r.productName.trim(),
                required_quantity: r.requiredQuantity,
                unit: r.unit,
                priority: r.priority === 'essential' ? 'essential' : 'optional',
                substitution_allowed: r.allowSubstitution,
              });
            }
          }
        }
        setSavedMsg('Confirmed local drafts imported into your private backend session.');
      } catch {
        setError('Could not import drafts while backend is unavailable.');
      }
    } else if (confirmAction === 'delete_backend') {
      try {
        await householdApi.getHousehold();
        await householdApi.deleteHouseholdData();
        setSavedMsg('All private backend household records deleted.');
      } catch {
        setError('Could not delete backend records while backend is unavailable.');
      }
    }
    setConfirmAction(null);
    setTimeout(() => setSavedMsg(null), 4000);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.settingsTitle}
        subtitle={t.pages.settingsSubtitle}
      />

      {savedMsg && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-green-200 bg-[#DCFCE7] px-4 py-2.5 text-xs font-semibold text-[#14532D]"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{savedMsg}</span>
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#DC2626]"
        >
          {error}
        </p>
      )}

      {/* Household */}
      <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <h2 className="text-base font-semibold text-[#0F172A]">
          Household Defaults
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <FormField id="set-city" label="Default city">
            <select
              id="set-city"
              value={cityId}
              onChange={(e) => setCityId(e.target.value)}
              className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            >
              {PROVISIONAL_CITIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nameEn}
                </option>
              ))}
            </select>
          </FormField>

          <FormField id="set-size" label="Household size">
            <input
              id="set-size"
              type="number"
              min={1}
              max={30}
              value={size}
              onChange={(e) => setSize(Number(e.target.value))}
              className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm tabular-nums"
            />
          </FormField>

          <FormField id="set-reset-date" label="Next salary / budget-reset date">
            <DateInput
              id="set-reset-date"
              value={resetDate}
              onChange={setResetDate}
            />
          </FormField>

          <FormField id="set-budget" label="Monthly grocery budget">
            <CurrencyInput
              id="set-budget"
              value={budget}
              onChange={setBudget}
            />
          </FormField>

          <FormField id="set-spent" label="Confirmed spending this cycle">
            <CurrencyInput id="set-spent" value={spent} onChange={setSpent} />
          </FormField>
        </div>

        <button
          type="button"
          onClick={() => void handleSaveHousehold()}
          className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
        >
          Save Household Preferences
        </button>
      </section>

      {/* Language */}
      <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <h2 className="text-base font-semibold text-[#0F172A]">
          Language &amp; Direction
        </h2>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-[#0F172A]">
              Interface language (English / Urdu RTL)
            </p>
            <p className="text-xs text-[#64748B]">
              Natural-language input also accepts Roman Urdu (e.g., &ldquo;12 din ka rashan&rdquo;). Full localization review is scheduled for Phase 12.
            </p>
          </div>
          <LanguageSelector />
        </div>
      </section>

      {/* Demo Mode & Data */}
      <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <FlaskConical
              className="mt-0.5 h-5 w-5 text-purple-700"
              aria-hidden="true"
            />
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">
                Synthetic Demonstration Mode
              </h2>
              <p className="text-xs text-[#64748B]">
                Default OFF. Preview the complete Lahore 5-member household workflow (PKR 25,000 budget, PKR 6,500 remaining, 12 days) without touching your personal preferences.
              </p>
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={demoMode}
            data-testid="demo-mode-switch"
            onClick={() => setDemoMode(!demoMode)}
            className={`inline-flex min-h-11 items-center rounded-full px-4 text-xs font-semibold transition-colors ${
              demoMode
                ? 'bg-purple-700 text-white'
                : 'border border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A]'
            }`}
          >
            {demoMode ? 'Demo Mode: ON' : 'Demo Mode: OFF'}
          </button>
        </div>

        <BackendStatus />
      </section>

      {/* Privacy */}
      <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <div className="flex items-center gap-2">
          <Shield className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
          <h2 className="text-base font-semibold text-[#0F172A]">
            Privacy &amp; Local Data Controls
          </h2>
        </div>
        <p className="text-xs leading-relaxed text-[#64748B]">
          Only non-sensitive household preferences and structured drafts are saved in your browser&apos;s localStorage under versioned keys (`rashan360.v1.*`). Raw receipt photos, WhatsApp screenshots, API keys, and payment details are never persisted in localStorage.
        </p>
        <div className="flex flex-wrap gap-2 pt-1">
          {(rescueDraft || kiryanaDrafts.length > 0) && (
            <button
              type="button"
              onClick={() => setConfirmAction('import_drafts')}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-green-200 bg-[#DCFCE7]/50 px-3.5 py-2 text-xs font-semibold text-[#14532D] hover:bg-[#DCFCE7]"
            >
              <CloudUpload className="h-4 w-4" aria-hidden="true" />
              Import Phase 2 Local Drafts to Backend
            </button>
          )}
          <button
            type="button"
            onClick={() => setConfirmAction('clear_drafts')}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#DC2626] hover:bg-red-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Clear Local Drafts
          </button>
          <button
            type="button"
            onClick={() => setConfirmAction('reset_prefs')}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#DC2626] hover:bg-red-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Reset Household Preferences
          </button>
          <button
            type="button"
            onClick={() => setConfirmAction('delete_backend')}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#DC2626] hover:bg-red-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Delete Backend Household Data
          </button>
        </div>
      </section>

      {/* About */}
      <section className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-5 text-xs text-[#64748B]">
        <h2 className="text-base font-semibold text-[#0F172A]">
          About Rashan360 AI
        </h2>
        <p>
          <strong className="text-[#0F172A]">Team:</strong> Agents of Change ·{' '}
          <strong className="text-[#0F172A]">Backend Version:</strong>{' '}
          <span data-testid="about-backend-version">
            {backend.version
              ? `v${backend.version.version} (${backend.version.environment})`
              : 'Unavailable'}
          </span>
        </p>
        <p>
          Rashan360 AI is an adaptive household grocery affordability and consumer protection agent built for Pakistani households. Official PBS feeds, Lahore retailer connectors, deterministic optimization, receipt OCR, and Gemini + Google ADK orchestration are implemented in Phases 3–12.
        </p>
      </section>

      <ConfirmationDialog
        open={confirmAction !== null}
        destructive={confirmAction !== 'import_drafts'}
        title={
          confirmAction === 'reset_prefs'
            ? 'Reset Household Preferences?'
            : confirmAction === 'import_drafts'
              ? 'Import Local Drafts to Backend?'
              : confirmAction === 'delete_backend'
                ? 'Delete Backend Household Data?'
                : 'Clear All Local Drafts?'
        }
        message={
          confirmAction === 'reset_prefs'
            ? 'This will reset your saved city, household size, monthly budget, and salary reset date back to default values.'
            : confirmAction === 'import_drafts'
              ? 'With your confirmation, structured Phase 2 local drafts will be imported into your private backend household session. Raw receipt images are never uploaded.'
              : confirmAction === 'delete_backend'
                ? 'This will delete all private household records stored in your backend session while preserving public official price data.'
                : 'This will permanently delete your locally saved Rashan Rescue and Kiryana Connect drafts from this browser.'
        }
        confirmLabel="Yes, confirm"
        cancelLabel={t.common.cancel}
        onConfirm={() => void executeConfirmedAction()}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}
