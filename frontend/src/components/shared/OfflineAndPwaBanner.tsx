import { useEffect, useState } from 'react';
import { Download, RefreshCw, WifiOff, X } from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

const INSTALL_DISMISSED_KEY = 'rashan360.pwaInstallDismissed.v1';

export function OfflineAndPwaBanner() {
  const { language } = useAppState();
  const [isOffline, setIsOffline] = useState<boolean>(
    typeof navigator !== 'undefined' ? !navigator.onLine : false
  );
  const [backendReachable, setBackendReachable] = useState<boolean>(true);
  const [checking, setChecking] = useState<boolean>(false);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [installDismissed, setInstallDismissed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(INSTALL_DISMISSED_KEY) === '1';
    } catch {
      return false;
    }
  });

  const probeConnectivity = async () => {
    setChecking(true);
    try {
      const res = await fetch('/api/v1/health', { cache: 'no-store' });
      setBackendReachable(res.ok);
      setIsOffline(false);
    } catch {
      setBackendReachable(false);
      if (typeof navigator !== 'undefined' && !navigator.onLine) {
        setIsOffline(true);
      }
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    const onOffline = () => {
      setIsOffline(true);
      setBackendReachable(false);
    };
    const onOnline = () => {
      setIsOffline(false);
      void probeConnectivity();
    };
    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };

    window.addEventListener('offline', onOffline);
    window.addEventListener('online', onOnline);
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    return () => {
      window.removeEventListener('offline', onOffline);
      window.removeEventListener('online', onOnline);
      window.removeEventListener('beforeinstallprompt', onBeforeInstall);
    };
  }, []);

  const handleInstall = async () => {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const choice = await installPrompt.userChoice;
    if (choice.outcome === 'accepted' || choice.outcome === 'dismissed') {
      setInstallPrompt(null);
    }
  };

  const handleDismissInstall = () => {
    setInstallDismissed(true);
    try {
      window.localStorage.setItem(INSTALL_DISMISSED_KEY, '1');
    } catch {
      // Ignore storage errors
    }
  };

  const isUr = language === 'ur';

  return (
    <>
      {(isOffline || !backendReachable) && (
        <div
          role="status"
          aria-live="polite"
          data-testid="offline-status-banner"
          className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-950"
        >
          <div className="flex items-center gap-2">
            <WifiOff className="h-4 w-4 shrink-0 text-[#D97706]" aria-hidden="true" />
            <span>
              {isUr
                ? 'آف لائن یا سرور دستیاب نہیں: صرف محفوظ شدہ عوامی قیمتیں دستیاب ہیں۔ مالی تصدیقات اور AI معاون کے لیے انٹرنیٹ ضروری ہے۔'
                : 'Offline or backend unreachable: cached public PBS prices remain viewable, but AI assistant and financial confirmations require a live connection.'}
            </span>
          </div>
          <button
            type="button"
            disabled={checking}
            onClick={() => void probeConnectivity()}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-amber-900 px-3 text-xs font-semibold text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${checking ? 'animate-spin' : ''}`} aria-hidden="true" />
            {isUr ? 'دوبارہ کوشش کریں' : 'Retry'}
          </button>
        </div>
      )}

      {installPrompt && !installDismissed && (
        <div
          role="region"
          aria-label="Install Rashan360 app"
          className="flex flex-wrap items-center justify-between gap-2 border-b border-green-200 bg-[#DCFCE7] px-4 py-2 text-xs text-[#14532D]"
        >
          <span className="font-medium">
            {isUr
              ? 'راشن360 ایپ انسٹال کریں تاکہ آف لائن قیمتوں اور تیز رسائی کی سہولت ملے۔'
              : 'Install Rashan360 AI for faster mobile access and offline public market reference.'}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleInstall()}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[#14532D] px-3 text-xs font-semibold text-white"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              {isUr ? 'انسٹال کریں' : 'Install App'}
            </button>
            <button
              type="button"
              aria-label={isUr ? 'بند کریں' : 'Dismiss install prompt'}
              onClick={handleDismissInstall}
              className="p-1 text-[#14532D] hover:opacity-75"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </>
  );
}
