import { useMemo, useState } from 'react';
import {
  CheckCircle2,
  Info,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { DailyAllowanceCard } from '../components/shared/BudgetCards';
import { PageHeader } from '../components/shared/StatusComponents';
import {
  CurrencyInput,
  DateInput,
  FormField,
  QuantityInput,
} from '../components/ui/FormControls';
import { useAppState } from '../context/AppStateContext';
import { DEMO_PANTRY, DEMO_REQUIREMENTS } from '../data/demoFixtures';
import { AdaptiveReviewPanel } from '../features/adaptive/AdaptiveReviewPanel';
import { RescueOptimizationPanel } from '../features/rescue/RescueOptimizationPanel';
import { ShoppingPlanSummary } from '../features/rescue/RescueResultComponents';
import {
  api,
  householdApi,
  type BackendRescuePlanResponse,
  type BackendShoppingListOut,
} from '../services/api';
import {
  PROVISIONAL_CITIES,
  type GroceryRequirement,
  type MeasurementUnit,
  type PantryItem,
  type ShoppingPreferences,
} from '../types/domain';
import {
  calculateBudgetSummary,
  calculateDaysUntilReset,
  convertCompatibleUnits,
  formatPKR,
} from '../utils/finance';

const STEPS = [
  { id: 1, label: '1. Context' },
  { id: 2, label: '2. Pantry' },
  { id: 3, label: '3. Needs' },
  { id: 4, label: '4. Stores' },
  { id: 5, label: '5. Review' },
] as const;

export function RescuePage() {
  const {
    userPrefs,
    effectivePrefs,
    rescueDraft,
    saveRescueDraft,
    demoMode,
    t,
  } = useAppState();

  const [step, setStep] = useState<number>(1);
  const [cityId, setCityId] = useState<string>(
    rescueDraft?.cityId ?? userPrefs.cityId
  );
  const [householdSize, setHouseholdSize] = useState<number>(
    rescueDraft?.householdSize ?? userPrefs.householdSize
  );
  const [totalBudget, setTotalBudget] = useState<number>(
    rescueDraft?.totalBudgetPkr ?? userPrefs.monthlyBudgetPkr
  );
  const [alreadySpent, setAlreadySpent] = useState<number>(
    rescueDraft?.alreadySpentPkr ?? userPrefs.confirmedSpentPkr
  );
  const [resetDate, setResetDate] = useState<string>(
    rescueDraft?.budgetResetDate ?? userPrefs.budgetResetDate
  );
  const [durationDays, setDurationDays] = useState<number>(
    rescueDraft?.shoppingDurationDays ?? 14
  );
  const [reservePkr, setReservePkr] = useState<number>(0);
  const [livePlan, setLivePlan] = useState<BackendRescuePlanResponse | null>(null);
  const [liveShoppingList, setLiveShoppingList] = useState<BackendShoppingListOut | null>(null);
  const [planBusy, setPlanBusy] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const [planNotice, setPlanNotice] = useState<string | null>(null);

  const [pantry, setPantry] = useState<PantryItem[]>(
    () => rescueDraft?.pantry ?? []
  );
  const [requirements, setRequirements] = useState<GroceryRequirement[]>(
    () => rescueDraft?.requirements ?? []
  );
  const [prefs, setPrefs] = useState<ShoppingPreferences>(
    rescueDraft?.shoppingPreferences ?? {
      maxStores: 2,
      preferSingleStore: false,
      travelCostPkr: 0,
      deliveryCostPkr: 0,
      retailerTypes: ['supermarket', 'kiryana'],
      substitutionNote: '',
    }
  );

  const [rowError, setRowError] = useState<string | null>(null);
  const [draftSavedNotice, setDraftSavedNotice] = useState<string | null>(null);
  const [showGenerateNotice, setShowGenerateNotice] = useState(false);

  // Strict Demo Mode isolation: never leak synthetic fixtures into user state
  const activeCityId = demoMode ? effectivePrefs.cityId : cityId;
  const activeHouseholdSize = demoMode
    ? effectivePrefs.householdSize
    : householdSize;
  const activeTotalBudget = demoMode
    ? effectivePrefs.monthlyBudgetPkr
    : totalBudget;
  const activeAlreadySpent = demoMode
    ? effectivePrefs.confirmedSpentPkr
    : alreadySpent;
  const activeResetDate = demoMode
    ? effectivePrefs.budgetResetDate
    : resetDate;
  const activePantry = demoMode ? DEMO_PANTRY : pantry;
  const activeRequirements = demoMode ? DEMO_REQUIREMENTS : requirements;

  const budgetCalc = calculateBudgetSummary(
    activeTotalBudget,
    activeAlreadySpent
  );
  const resetInfo = calculateDaysUntilReset(activeResetDate);

  const addPantryItem = () => {
    setPantry((prev) => [
      ...prev,
      {
        id: `p-${Date.now()}-${prev.length}`,
        product: '',
        quantity: 1,
        unit: 'kg',
        notes: '',
      },
    ]);
  };

  const updatePantryItem = (id: string, patch: Partial<PantryItem>) => {
    if (patch.quantity !== undefined && patch.quantity < 0) {
      setRowError('Pantry quantity cannot be negative.');
      return;
    }
    setRowError(null);
    setPantry((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...patch } : item))
    );
  };

  const removePantryItem = (id: string) => {
    setPantry((prev) => prev.filter((item) => item.id !== id));
  };

  const addRequirement = () => {
    setRequirements((prev) => [
      ...prev,
      {
        id: `r-${Date.now()}-${prev.length}`,
        productName: '',
        requiredQuantity: 1,
        unit: 'kg',
        priority: 'unset',
        preferredBrand: '',
        allowSubstitution: true,
      },
    ]);
  };

  const updateRequirement = (
    id: string,
    patch: Partial<GroceryRequirement>
  ) => {
    if (patch.requiredQuantity !== undefined && patch.requiredQuantity < 0) {
      setRowError('Required grocery quantity cannot be negative.');
      return;
    }
    setRowError(null);
    setRequirements((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...patch } : item))
    );
  };

  const removeRequirement = (id: string) => {
    setRequirements((prev) => prev.filter((item) => item.id !== id));
  };

  const netRequirements = useMemo(() => {
    return activeRequirements.map((req) => {
      const normalizedReq = req.productName.trim().toLowerCase();
      let deducted = 0;
      let unitNote: string | null = null;

      if (normalizedReq) {
        for (const p of activePantry) {
          if (p.product.trim().toLowerCase() === normalizedReq) {
            const converted = convertCompatibleUnits(
              p.quantity,
              p.unit,
              req.unit
            );
            if (converted !== null) {
              deducted += converted;
            } else {
              unitNote = `Pantry unit (${p.unit}) incompatible with ${req.unit}`;
            }
          }
        }
      }

      const netQty = Math.max(0, Number((req.requiredQuantity - deducted).toFixed(3)));
      return { req, deducted, netQty, unitNote };
    });
  }, [activePantry, activeRequirements]);

  const handleSaveDraft = () => {
    if (demoMode) {
      setRowError('Disable Demo Mode to save a personal Rashan Rescue draft.');
      return;
    }
    if (!budgetCalc.isValid) {
      setRowError(budgetCalc.validationError);
      return;
    }
    saveRescueDraft({
      cityId: activeCityId,
      householdSize: activeHouseholdSize,
      totalBudgetPkr: activeTotalBudget,
      alreadySpentPkr: activeAlreadySpent,
      budgetResetDate: activeResetDate,
      shoppingDurationDays: durationDays,
      pantry: activePantry,
      requirements: activeRequirements,
      shoppingPreferences: prefs,
      updatedAt: new Date().toISOString(),
    });
    setDraftSavedNotice('Local Rashan Rescue draft saved.');
    setTimeout(() => setDraftSavedNotice(null), 4000);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.rescueTitle}
        subtitle={t.pages.rescueSubtitle}
        actions={
          <button
            type="button"
            onClick={handleSaveDraft}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
          >
            <Save className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
            {t.common.saveDraft}
          </button>
        }
      />

      {draftSavedNotice && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-green-200 bg-[#DCFCE7] px-4 py-2.5 text-xs font-semibold text-[#14532D]"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{draftSavedNotice}</span>
        </div>
      )}

      {rowError && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#DC2626]"
        >
          {rowError}
        </div>
      )}

      {!demoMode && <AdaptiveReviewPanel />}

      {/* Stepper */}
      <nav aria-label="Rashan Rescue steps" className="flex gap-1.5 overflow-x-auto pb-1">
        {STEPS.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => setStep(s.id)}
            aria-current={step === s.id ? 'step' : undefined}
            className={`min-h-11 shrink-0 rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${step === s.id
              ? 'bg-[#14532D] text-white'
              : 'border border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
              }`}
          >
            {s.label}
          </button>
        ))}
      </nav>

      {/* Step 1: Household Context */}
      {step === 1 && (
        <section className="space-y-5 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Step 1: Household Budget Context
          </h2>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <FormField id="rescue-city" label={t.common.city}>
              <select
                id="rescue-city"
                value={activeCityId}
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

            <FormField id="rescue-size" label="Household size">
              <input
                id="rescue-size"
                type="number"
                min={1}
                max={30}
                value={activeHouseholdSize}
                onChange={(e) => setHouseholdSize(Math.max(1, Number(e.target.value)))}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm tabular-nums"
              />
            </FormField>

            <FormField id="rescue-duration" label="Shopping duration (days)">
              <input
                id="rescue-duration"
                type="number"
                min={1}
                max={60}
                value={durationDays}
                onChange={(e) => setDurationDays(Math.max(1, Number(e.target.value)))}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm tabular-nums"
              />
            </FormField>

            <FormField
              id="rescue-budget"
              label="Total grocery budget"
              error={!budgetCalc.isValid ? budgetCalc.validationError : null}
            >
              <CurrencyInput
                id="rescue-budget"
                value={activeTotalBudget}
                onChange={setTotalBudget}
              />
            </FormField>

            <FormField id="rescue-spent" label="Amount already spent">
              <CurrencyInput
                id="rescue-spent"
                value={activeAlreadySpent}
                onChange={setAlreadySpent}
              />
            </FormField>

            <FormField
              id="rescue-reset-date"
              label="Next salary / budget-reset date"
              error={resetInfo.warning}
            >
              <DateInput
                id="rescue-reset-date"
                value={activeResetDate}
                onChange={setResetDate}
              />
            </FormField>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
              <p className="text-xs font-medium text-[#64748B]">
                Calculated Remaining Budget
              </p>
              <p
                data-testid="rescue-remaining-budget"
                className={`mt-1 text-xl font-bold tabular-nums ${budgetCalc.isOverspent ? 'text-[#DC2626]' : 'text-[#14532D]'
                  }`}
              >
                {formatPKR(budgetCalc.remainingPkr)}
              </p>
            </div>
            <DailyAllowanceCard
              remainingPkr={budgetCalc.remainingPkr}
              daysRemaining={resetInfo.daysRemaining}
              warning={resetInfo.warning}
            />
          </div>
        </section>
      )}

      {/* Step 2: Pantry Inventory */}
      {step === 2 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">
                Step 2: Existing Pantry Inventory
              </h2>
              <p className="text-xs text-[#64748B]">
                Items you already have at home will be deducted where units are compatible.
              </p>
            </div>
            <button
              type="button"
              onClick={addPantryItem}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#14532D] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#166534]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add pantry item
            </button>
          </div>

          {activePantry.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-5 text-center text-xs text-[#64748B]">
              No pantry items added yet. Click &ldquo;Add pantry item&rdquo; to record existing stock.
            </p>
          ) : (
            <div className="space-y-3">
              {activePantry.map((item) => (
                <div
                  key={item.id}
                  className="grid gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:grid-cols-12"
                >
                  <div className="sm:col-span-4">
                    <input
                      type="text"
                      aria-label="Pantry product name"
                      placeholder="Product (e.g. Chakki Atta)"
                      value={item.product}
                      onChange={(e) =>
                        updatePantryItem(item.id, { product: e.target.value })
                      }
                      className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
                    />
                  </div>
                  <div className="sm:col-span-4">
                    <QuantityInput
                      id={`pantry-qty-${item.id}`}
                      quantity={item.quantity}
                      unit={item.unit}
                      ariaLabelPrefix="Pantry item"
                      onQuantityChange={(q) =>
                        updatePantryItem(item.id, { quantity: q })
                      }
                      onUnitChange={(u: MeasurementUnit) =>
                        updatePantryItem(item.id, { unit: u })
                      }
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <input
                      type="text"
                      aria-label="Pantry notes"
                      placeholder="Optional notes"
                      value={item.notes}
                      onChange={(e) =>
                        updatePantryItem(item.id, { notes: e.target.value })
                      }
                      className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
                    />
                  </div>
                  <div className="flex justify-end sm:col-span-1">
                    <button
                      type="button"
                      onClick={() => removePantryItem(item.id)}
                      aria-label={`Remove pantry item ${item.product || 'row'}`}
                      className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-[#DC2626] hover:bg-red-50"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Step 3: Grocery Requirements */}
      {step === 3 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">
                Step 3: Grocery Requirements
              </h2>
              <p className="text-xs text-[#64748B]">
                Mark whether each item is essential or optional — Rashan360 never assumes essentiality automatically.
              </p>
            </div>
            <button
              type="button"
              onClick={addRequirement}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#14532D] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#166534]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add grocery item
            </button>
          </div>

          {activeRequirements.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-5 text-center text-xs text-[#64748B]">
              No grocery requirements added yet. Add staples you need before payday.
            </p>
          ) : (
            <div className="space-y-3">
              {activeRequirements.map((req) => (
                <div
                  key={req.id}
                  className="space-y-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5"
                >
                  <div className="grid gap-2.5 sm:grid-cols-12">
                    <div className="sm:col-span-4">
                      <input
                        type="text"
                        aria-label="Required product name"
                        placeholder="Product name (e.g. Cooking Oil)"
                        value={req.productName}
                        onChange={(e) =>
                          updateRequirement(req.id, {
                            productName: e.target.value,
                          })
                        }
                        className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
                      />
                    </div>
                    <div className="sm:col-span-4">
                      <QuantityInput
                        id={`req-qty-${req.id}`}
                        quantity={req.requiredQuantity}
                        unit={req.unit}
                        ariaLabelPrefix="Required grocery"
                        onQuantityChange={(q) =>
                          updateRequirement(req.id, { requiredQuantity: q })
                        }
                        onUnitChange={(u) =>
                          updateRequirement(req.id, { unit: u })
                        }
                      />
                    </div>
                    <div className="sm:col-span-3">
                      <select
                        aria-label="Priority classification"
                        value={req.priority}
                        onChange={(e) =>
                          updateRequirement(req.id, {
                            priority: e.target.value as GroceryRequirement['priority'],
                          })
                        }
                        className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
                      >
                        <option value="unset">Select priority...</option>
                        <option value="essential">Essential (User confirmed)</option>
                        <option value="optional">Optional</option>
                      </select>
                    </div>
                    <div className="flex justify-end sm:col-span-1">
                      <button
                        type="button"
                        onClick={() => removeRequirement(req.id)}
                        aria-label={`Remove requirement ${req.productName || 'row'}`}
                        className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-[#DC2626] hover:bg-red-50"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <input
                      type="text"
                      aria-label="Preferred brand"
                      placeholder="Preferred brand (optional)"
                      value={req.preferredBrand}
                      onChange={(e) =>
                        updateRequirement(req.id, {
                          preferredBrand: e.target.value,
                        })
                      }
                      className="min-h-10 flex-1 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
                    />
                    <label className="inline-flex min-h-10 items-center gap-2 text-xs text-[#0F172A]">
                      <input
                        type="checkbox"
                        checked={req.allowSubstitution}
                        onChange={(e) =>
                          updateRequirement(req.id, {
                            allowSubstitution: e.target.checked,
                          })
                        }
                        className="h-4 w-4 rounded accent-[#14532D]"
                      />
                      Allow substitution
                    </label>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Step 4: Shopping Preferences */}
      {step === 4 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Step 4: Shopping & Travel Constraints
          </h2>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <FormField id="pref-max-stores" label="Maximum number of stores">
              <input
                id="pref-max-stores"
                type="number"
                min={1}
                max={5}
                value={prefs.maxStores}
                onChange={(e) =>
                  setPrefs((p) => ({
                    ...p,
                    maxStores: Math.max(1, Number(e.target.value)),
                  }))
                }
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm tabular-nums"
              />
            </FormField>

            <FormField id="pref-travel" label="Estimated travel cost">
              <CurrencyInput
                id="pref-travel"
                value={prefs.travelCostPkr}
                onChange={(v) => setPrefs((p) => ({ ...p, travelCostPkr: v }))}
              />
            </FormField>

            <FormField id="pref-delivery" label="Estimated delivery fee">
              <CurrencyInput
                id="pref-delivery"
                value={prefs.deliveryCostPkr}
                onChange={(v) => setPrefs((p) => ({ ...p, deliveryCostPkr: v }))}
              />
            </FormField>
          </div>

          <label className="inline-flex min-h-11 items-center gap-2 text-sm text-[#0F172A]">
            <input
              type="checkbox"
              checked={prefs.preferSingleStore}
              onChange={(e) =>
                setPrefs((p) => ({ ...p, preferSingleStore: e.target.checked }))
              }
              className="h-4 w-4 accent-[#14532D]"
            />
            Prefer single-store shopping when price difference is small
          </label>
        </section>
      )}

      {/* Step 5: Review */}
      {step === 5 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Step 5: Review Household Plan Inputs
          </h2>

          <ShoppingPlanSummary
            estimatedTotalPkr={null}
            availableBudgetPkr={budgetCalc.remainingPkr}
            daysCovered={resetInfo.daysRemaining || durationDays}
            isDemo={demoMode}
          />

          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
              Net Grocery Quantities (After Compatible Pantry Deductions)
            </h3>
            {netRequirements.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No grocery requirements entered yet.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-[#E2E8F0]">
                <table className="w-full text-left text-xs sm:text-sm">
                  <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
                    <tr>
                      <th className="px-3 py-2 font-medium">Product</th>
                      <th className="px-3 py-2 font-medium">Required</th>
                      <th className="px-3 py-2 font-medium">Pantry Deducted</th>
                      <th className="px-3 py-2 font-medium">Net to Buy</th>
                      <th className="px-3 py-2 font-medium">Priority</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {netRequirements.map(({ req, deducted, netQty, unitNote }) => (
                      <tr key={req.id}>
                        <td className="px-3 py-2 font-medium text-[#0F172A]">
                          {req.productName || 'Unnamed item'}
                          {unitNote && (
                            <p className="text-[11px] text-[#D97706]">{unitNote}</p>
                          )}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {req.requiredQuantity} {req.unit}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-[#16A34A]">
                          -{deducted} {req.unit}
                        </td>
                        <td className="px-3 py-2 font-semibold tabular-nums">
                          {netQty} {req.unit}
                        </td>
                        <td className="px-3 py-2 capitalize text-[#64748B]">
                          {req.priority}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-end gap-3 pt-2">
            <label className="space-y-1 text-xs font-medium text-[#475569]">
              <span>Protected Emergency Reserve (PKR)</span>
              <input
                type="number"
                min="0"
                step="50"
                value={reservePkr}
                onChange={(e) => setReservePkr(Math.max(0, Number(e.target.value) || 0))}
                className="min-h-11 w-40 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm text-[#0F172A]"
              />
            </label>
            <button
              type="button"
              disabled={planBusy}
              onClick={async () => {
                if (demoMode) {
                  setShowGenerateNotice(true);
                  return;
                }
                const mappedReqs = activeRequirements
                  .filter((r) => r.productName.trim() && r.requiredQuantity > 0)
                  .map((r, idx) => {
                    const low = r.productName.toLowerCase();
                    const pid = low.includes('flour') || low.includes('aata') || low.includes('atta')
                      ? 'wheat_flour'
                      : low.includes('sugar') || low.includes('cheeni')
                        ? 'white_sugar'
                        : low.includes('ghee')
                          ? 'vegetable_ghee'
                          : low.includes('oil')
                            ? 'cooking_oil'
                            : low.includes('rice') || low.includes('chawal')
                              ? 'basmati_rice'
                              : low.includes('egg') || low.includes('anday')
                                ? 'eggs'
                                : low.includes('tea') || low.includes('patti')
                                  ? 'tea'
                                  : low.includes('daal') || low.includes('lentil')
                                    ? 'lentils'
                                    : 'wheat_flour';
                    return {
                      product_id: pid,
                      target_quantity: r.requiredQuantity,
                      unit: r.unit === 'pcs' ? 'unit' : r.unit,
                      priority: (r.priority === 'essential' ? 'ESSENTIAL' : 'OPTIONAL') as 'ESSENTIAL' | 'OPTIONAL',
                      priority_order: idx,
                      preferred_brand: r.preferredBrand || null,
                      allow_substitution: r.allowSubstitution,
                    };
                  });
                if (mappedReqs.length === 0) {
                  setPlanError('Add at least one grocery requirement in Step 3 before optimizing.');
                  return;
                }
                const mappedPantry = activePantry
                  .filter((p) => p.product.trim() && p.quantity > 0)
                  .map((p) => {
                    const low = p.product.toLowerCase();
                    const pid = low.includes('flour') || low.includes('aata') || low.includes('atta')
                      ? 'wheat_flour'
                      : low.includes('sugar') || low.includes('cheeni')
                        ? 'white_sugar'
                        : low.includes('ghee')
                          ? 'vegetable_ghee'
                          : low.includes('oil')
                            ? 'cooking_oil'
                            : low.includes('rice') || low.includes('chawal')
                              ? 'basmati_rice'
                              : low.includes('egg') || low.includes('anday')
                                ? 'eggs'
                                : low.includes('tea') || low.includes('patti')
                                  ? 'tea'
                                  : low.includes('daal') || low.includes('lentil')
                                    ? 'lentils'
                                    : 'wheat_flour';
                    return {
                      product_id: pid,
                      available_quantity: p.quantity,
                      unit: p.unit === 'pcs' ? 'unit' : p.unit,
                    };
                  });
                setPlanError(null);
                setPlanNotice(null);
                setLiveShoppingList(null);
                setPlanBusy(true);
                try {
                  const res = await api.optimizeRescuePlan({
                    city_id: activeCityId,
                    household_size: activeHouseholdSize,
                    budget: {
                      allocated_budget_minor: Math.round(activeTotalBudget * 100),
                      opening_spending_minor: Math.round(activeAlreadySpent * 100),
                      reset_date: activeResetDate || null,
                      custom_planning_days: durationDays,
                      reserve: {
                        mode: reservePkr > 0 ? 'fixed_pkr' : 'none',
                        fixed_minor: Math.round(reservePkr * 100),
                        percentage: 0,
                      },
                    },
                    pantry: mappedPantry,
                    requirements: mappedReqs,
                    maximum_stores: prefs.maxStores,
                    shopping_method: 'DELIVERY',
                    default_travel_cost_minor: prefs.travelCostPkr > 0 ? Math.round(prefs.travelCostPkr * 100) : null,
                  });
                  setLivePlan(res);
                } catch (err) {
                  setPlanError(err instanceof Error ? err.message : 'Plan optimization failed.');
                } finally {
                  setPlanBusy(false);
                }
              }}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534] disabled:opacity-60"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {planBusy ? 'Optimizing Plan...' : 'Generate Plan'}
            </button>
            <button
              type="button"
              onClick={handleSaveDraft}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-medium text-[#0F172A] hover:bg-slate-50"
            >
              <Save className="h-4 w-4" aria-hidden="true" />
              {t.common.saveDraft}
            </button>
          </div>

          {planError && (
            <p
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#DC2626]"
            >
              {planError}
            </p>
          )}
          {planNotice && (
            <p
              role="status"
              className="rounded-xl border border-green-200 bg-[#DCFCE7] px-4 py-2.5 text-xs font-semibold text-[#14532D]"
            >
              {planNotice}
            </p>
          )}

          {livePlan && !demoMode && (
            <RescueOptimizationPanel
              plan={livePlan}
              shoppingList={liveShoppingList}
              busy={planBusy}
              onApprove={async () => {
                setPlanBusy(true);
                setPlanError(null);
                try {
                  const approved = await api.confirmRescuePlan(
                    livePlan.plan_id,
                    livePlan.plan_version_id
                  );
                  setLivePlan(approved);
                  setPlanNotice('Plan approved and activated. Actual budget remains untouched until purchases are confirmed.');
                } catch (err) {
                  setPlanError(err instanceof Error ? err.message : 'Approval failed.');
                } finally {
                  setPlanBusy(false);
                }
              }}
              onCancel={async () => {
                setPlanBusy(true);
                try {
                  const cancelled = await api.cancelRescuePlan(livePlan.plan_id);
                  setLivePlan(cancelled);
                  setPlanNotice('Shopping plan cancelled.');
                } finally {
                  setPlanBusy(false);
                }
              }}
              onGenerateList={async () => {
                setPlanBusy(true);
                try {
                  const list = await api.generatePlanShoppingList(livePlan.plan_id);
                  setLiveShoppingList(list);
                } finally {
                  setPlanBusy(false);
                }
              }}
              onRecordPurchase={async (amountPkr) => {
                setPlanBusy(true);
                setPlanError(null);
                try {
                  await householdApi.confirmPurchase({
                    confirmed_total_minor: Math.round(amountPkr * 100),
                    idempotency_key: `rescue-${livePlan.plan_id}-${Math.round(amountPkr * 100)}`,
                  });
                  setPlanNotice(`Recorded confirmed actual purchase of PKR ${amountPkr.toLocaleString()}.`);
                } catch (err) {
                  setPlanError(err instanceof Error ? err.message : 'Could not record purchase.');
                } finally {
                  setPlanBusy(false);
                }
              }}
            />
          )}

          {showGenerateNotice && demoMode && (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-purple-200 bg-purple-50 p-3.5 text-xs text-purple-900"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">Demo Mode Active</p>
                <p className="mt-0.5">
                  Disable Demo Mode to run live Phase 7 Rashan Rescue budget optimization against verified retailer and private Kiryana prices.
                </p>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Step navigation buttons */}
      <div className="flex items-center justify-between">
        <button
          type="button"
          disabled={step === 1}
          onClick={() => setStep((s) => Math.max(1, s - 1))}
          className="inline-flex min-h-11 items-center rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-medium text-[#0F172A] disabled:opacity-40"
        >
          {t.common.back}
        </button>
        <button
          type="button"
          disabled={step === 5}
          onClick={() => setStep((s) => Math.min(5, s + 1))}
          className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {t.common.next}
        </button>
      </div>
    </div>
  );
}
