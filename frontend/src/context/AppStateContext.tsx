import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { DEMO_HOUSEHOLD } from '../data/demoFixtures';
import { TRANSLATIONS, type TranslationDictionary } from '../i18n/translations';
import { ApiError, catalogApi, systemApi } from '../services/api';
import type {
  AppLanguage,
  HouseholdPreferences,
  KiryanaQuotationDraft,
  RescueDraft,
} from '../types/domain';
import type {
  BackendDataStatus,
  HealthResponse,
  VersionResponse,
} from '../types/system';

export const STORAGE_KEYS = {
  PREFS: 'rashan360.v1.prefs',
  RESCUE_DRAFT: 'rashan360.v1.rescueDraft',
  KIRYANA_DRAFTS: 'rashan360.v1.kiryanaDrafts',
  DEMO_MODE: 'rashan360.v1.demoMode',
} as const;

export const DEFAULT_PREFS: HouseholdPreferences = {
  onboardingCompleted: false,
  cityId: 'lahore',
  language: 'en',
  householdSize: 4,
  monthlyBudgetPkr: 0,
  confirmedSpentPkr: 0,
  budgetResetDate: '',
};

function safeReadJson<T>(
  key: string,
  validator: (value: unknown) => value is T,
  fallback: T
): T {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return fallback;
    const parsed: unknown = JSON.parse(raw);
    if (validator(parsed)) {
      return parsed;
    }
    // Remove corrupted or incompatible value cleanly
    window.localStorage.removeItem(key);
    return fallback;
  } catch {
    try {
      window.localStorage.removeItem(key);
    } catch {
      // Ignore storage access errors
    }
    return fallback;
  }
}

function safeWriteJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore quota or private-browsing storage errors
  }
}

function isValidPrefs(value: unknown): value is HouseholdPreferences {
  if (!value || typeof value !== 'object') return false;
  const obj = value as Record<string, unknown>;
  return (
    typeof obj.onboardingCompleted === 'boolean' &&
    typeof obj.cityId === 'string' &&
    (obj.language === 'en' || obj.language === 'ur') &&
    typeof obj.householdSize === 'number' &&
    Number.isFinite(obj.householdSize) &&
    obj.householdSize >= 1 &&
    typeof obj.monthlyBudgetPkr === 'number' &&
    Number.isFinite(obj.monthlyBudgetPkr) &&
    obj.monthlyBudgetPkr >= 0 &&
    typeof obj.confirmedSpentPkr === 'number' &&
    Number.isFinite(obj.confirmedSpentPkr) &&
    obj.confirmedSpentPkr >= 0 &&
    typeof obj.budgetResetDate === 'string'
  );
}

function isValidRescueDraft(value: unknown): value is RescueDraft {
  if (!value || typeof value !== 'object') return false;
  const obj = value as Record<string, unknown>;
  return (
    typeof obj.cityId === 'string' &&
    typeof obj.householdSize === 'number' &&
    Array.isArray(obj.pantry) &&
    Array.isArray(obj.requirements)
  );
}

function isValidKiryanaList(value: unknown): value is KiryanaQuotationDraft[] {
  return Array.isArray(value) && value.every((item) => item && typeof item === 'object' && typeof (item as Record<string, unknown>).id === 'string');
}

function isValidBoolean(value: unknown): value is boolean {
  return typeof value === 'boolean';
}

export interface BackendConnectionState {
  loading: boolean;
  health: HealthResponse | null;
  version: VersionResponse | null;
  dataStatus: BackendDataStatus | null;
  error: string | null;
  lastCheckedAt: string | null;
  refresh: () => Promise<void>;
}

interface AppStateContextValue {
  /** Persisted user preferences (never overwritten by demo mode). */
  userPrefs: HouseholdPreferences;
  /** Effective preferences (DEMO_HOUSEHOLD when demoMode is ON, else userPrefs). */
  effectivePrefs: HouseholdPreferences;
  updatePrefs: (patch: Partial<HouseholdPreferences>) => void;
  resetPrefs: () => void;

  /** Language & RTL */
  language: AppLanguage;
  dir: 'ltr' | 'rtl';
  t: TranslationDictionary;
  setLanguage: (lang: AppLanguage) => void;
  setCity: (cityId: string) => void;

  /** Demo mode (default OFF, strictly isolated) */
  demoMode: boolean;
  setDemoMode: (enabled: boolean) => void;

  /** Onboarding modal visibility */
  onboardingOpen: boolean;
  setOnboardingOpen: (open: boolean) => void;

  /** Local drafts (structured non-sensitive data only; never raw images) */
  rescueDraft: RescueDraft | null;
  saveRescueDraft: (draft: RescueDraft) => void;
  clearRescueDraft: () => void;

  kiryanaDrafts: KiryanaQuotationDraft[];
  saveKiryanaDraft: (draft: KiryanaQuotationDraft) => void;
  deleteKiryanaDraft: (id: string) => void;
  clearAllDrafts: () => void;

  /** Live backend health/version */
  backend: BackendConnectionState;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [userPrefs, setUserPrefs] = useState<HouseholdPreferences>(() =>
    safeReadJson(STORAGE_KEYS.PREFS, isValidPrefs, DEFAULT_PREFS)
  );
  const [demoMode, setDemoModeState] = useState<boolean>(() =>
    safeReadJson(STORAGE_KEYS.DEMO_MODE, isValidBoolean, false)
  );
  const [rescueDraft, setRescueDraft] = useState<RescueDraft | null>(() =>
    safeReadJson<RescueDraft | null>(
      STORAGE_KEYS.RESCUE_DRAFT,
      (v): v is RescueDraft | null => v === null || isValidRescueDraft(v),
      null
    )
  );
  const [kiryanaDrafts, setKiryanaDrafts] = useState<KiryanaQuotationDraft[]>(
    () =>
      safeReadJson(STORAGE_KEYS.KIRYANA_DRAFTS, isValidKiryanaList, [])
  );
  const [onboardingOpen, setOnboardingOpen] = useState<boolean>(false);

  // Live backend status
  const [backendLoading, setBackendLoading] = useState<boolean>(true);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [version, setVersion] = useState<VersionResponse | null>(null);
  const [dataStatus, setDataStatus] = useState<BackendDataStatus | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);

  const refreshBackend = useCallback(async (signal?: AbortSignal) => {
    setBackendLoading(true);
    setBackendError(null);
    try {
      const [h, v] = await Promise.all([
        systemApi.getHealth(signal),
        systemApi.getVersion(signal),
      ]);
      const ds = await catalogApi.getDataStatus(signal).catch(() => null);
      setHealth(h);
      setVersion(v);
      setDataStatus(ds);
      setLastCheckedAt(new Date().toISOString());
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      setHealth(null);
      setVersion(null);
      setDataStatus(null);
      if (err instanceof ApiError) {
        setBackendError(`${err.message} (HTTP ${err.status})`);
      } else if (err instanceof Error) {
        setBackendError(err.message);
      } else {
        setBackendError('Unable to reach the Rashan360 backend.');
      }
    } finally {
      setBackendLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    Promise.all([
      systemApi.getHealth(controller.signal),
      systemApi.getVersion(controller.signal),
    ])
      .then(async ([h, v]) => {
        const ds = await catalogApi
          .getDataStatus(controller.signal)
          .catch(() => null);
        if (!active) return;
        setHealth(h);
        setVersion(v);
        setDataStatus(ds);
        setBackendError(null);
        setLastCheckedAt(new Date().toISOString());
        setBackendLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setHealth(null);
        setVersion(null);
        setDataStatus(null);
        if (err instanceof ApiError) {
          setBackendError(`${err.message} (HTTP ${err.status})`);
        } else if (err instanceof Error) {
          setBackendError(err.message);
        } else {
          setBackendError('Unable to reach the Rashan360 backend.');
        }
        setBackendLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  // Sync language & dir to <html>
  const language: AppLanguage = userPrefs.language;
  const dir: 'ltr' | 'rtl' = language === 'ur' ? 'rtl' : 'ltr';

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = dir;
  }, [language, dir]);

  const updatePrefs = useCallback((patch: Partial<HouseholdPreferences>) => {
    setUserPrefs((prev) => {
      const next: HouseholdPreferences = { ...prev, ...patch };
      safeWriteJson(STORAGE_KEYS.PREFS, next);
      return next;
    });
  }, []);

  const resetPrefs = useCallback(() => {
    setUserPrefs(DEFAULT_PREFS);
    safeWriteJson(STORAGE_KEYS.PREFS, DEFAULT_PREFS);
  }, []);

  const setLanguage = useCallback(
    (lang: AppLanguage) => updatePrefs({ language: lang }),
    [updatePrefs]
  );

  const setCity = useCallback(
    (cityId: string) => updatePrefs({ cityId }),
    [updatePrefs]
  );

  const setDemoMode = useCallback((enabled: boolean) => {
    setDemoModeState(enabled);
    safeWriteJson(STORAGE_KEYS.DEMO_MODE, enabled);
  }, []);

  const saveRescueDraft = useCallback((draft: RescueDraft) => {
    setRescueDraft(draft);
    safeWriteJson(STORAGE_KEYS.RESCUE_DRAFT, draft);
  }, []);

  const clearRescueDraft = useCallback(() => {
    setRescueDraft(null);
    try {
      window.localStorage.removeItem(STORAGE_KEYS.RESCUE_DRAFT);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const saveKiryanaDraft = useCallback((draft: KiryanaQuotationDraft) => {
    setKiryanaDrafts((prev) => {
      const filtered = prev.filter((item) => item.id !== draft.id);
      const next = [draft, ...filtered];
      safeWriteJson(STORAGE_KEYS.KIRYANA_DRAFTS, next);
      return next;
    });
  }, []);

  const deleteKiryanaDraft = useCallback((id: string) => {
    setKiryanaDrafts((prev) => {
      const next = prev.filter((item) => item.id !== id);
      safeWriteJson(STORAGE_KEYS.KIRYANA_DRAFTS, next);
      return next;
    });
  }, []);

  const clearAllDrafts = useCallback(() => {
    setRescueDraft(null);
    setKiryanaDrafts([]);
    try {
      window.localStorage.removeItem(STORAGE_KEYS.RESCUE_DRAFT);
      window.localStorage.removeItem(STORAGE_KEYS.KIRYANA_DRAFTS);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const effectivePrefs = useMemo<HouseholdPreferences>(() => {
    if (demoMode) {
      return { ...DEMO_HOUSEHOLD, language: userPrefs.language };
    }
    return userPrefs;
  }, [demoMode, userPrefs]);

  const value = useMemo<AppStateContextValue>(
    () => ({
      userPrefs,
      effectivePrefs,
      updatePrefs,
      resetPrefs,
      language,
      dir,
      t: TRANSLATIONS[language],
      setLanguage,
      setCity,
      demoMode,
      setDemoMode,
      onboardingOpen,
      setOnboardingOpen,
      rescueDraft,
      saveRescueDraft,
      clearRescueDraft,
      kiryanaDrafts,
      saveKiryanaDraft,
      deleteKiryanaDraft,
      clearAllDrafts,
      backend: {
        loading: backendLoading,
        health,
        version,
        dataStatus,
        error: backendError,
        lastCheckedAt,
        refresh: () => refreshBackend(),
      },
    }),
    [
      userPrefs,
      effectivePrefs,
      updatePrefs,
      resetPrefs,
      language,
      dir,
      setLanguage,
      setCity,
      demoMode,
      setDemoMode,
      onboardingOpen,
      rescueDraft,
      saveRescueDraft,
      clearRescueDraft,
      kiryanaDrafts,
      saveKiryanaDraft,
      deleteKiryanaDraft,
      clearAllDrafts,
      backendLoading,
      health,
      version,
      dataStatus,
      backendError,
      lastCheckedAt,
      refreshBackend,
    ]
  );

  return (
    <AppStateContext.Provider value={value}>
      {children}
    </AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error('useAppState must be used inside AppStateProvider');
  }
  return ctx;
}
