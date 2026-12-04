import { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';

const SPLASH_SESSION_KEY = 'rashan360.v1.splashShown';

function shouldShowSplash(): boolean {
  if (import.meta.env.MODE === 'test') return false;
  if (typeof navigator !== 'undefined' && navigator.webdriver) return false;
  try {
    return window.sessionStorage.getItem(SPLASH_SESSION_KEY) !== '1';
  } catch {
    return true;
  }
}

export function SplashScreen() {
  const [visible, setVisible] = useState<boolean>(() => shouldShowSplash());
  const [fading, setFading] = useState(false);
  const [progress, setProgress] = useState(12);

  useEffect(() => {
    if (!visible) return;

    try {
      window.sessionStorage.setItem(SPLASH_SESSION_KEY, '1');
    } catch {
      // Ignore private-browsing storage restrictions
    }

    const reducedMotion =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const holdMs = reducedMotion ? 1100 : 2200;
    const fadeMs = reducedMotion ? 150 : 380;

    const rafId = window.requestAnimationFrame(() => {
      setProgress(100);
    });

    const fadeTimer = window.setTimeout(() => {
      setFading(true);
    }, holdMs);

    const hideTimer = window.setTimeout(() => {
      setVisible(false);
    }, holdMs + fadeMs);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearTimeout(fadeTimer);
      window.clearTimeout(hideTimer);
    };
  }, [visible]);

  if (!visible) return null;

  const dismissNow = () => {
    setFading(true);
    window.setTimeout(() => setVisible(false), 180);
  };

  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading Rashan360 AI"
      onClick={dismissNow}
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#F8FAFC] px-6 text-center transition-opacity duration-300 ${
        fading ? 'pointer-events-none opacity-0' : 'opacity-100'
      }`}
    >
      <div className="w-full max-w-md rounded-2xl border border-[#DCFCE7] bg-white px-7 py-9 shadow-sm">
        <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#14532D] text-white shadow-sm">
          <ShieldCheck className="h-7 w-7" aria-hidden="true" />
        </div>

        <h1 className="text-3xl font-bold tracking-tight text-[#0F172A]">
          Rashan360 AI
        </h1>
        <p
          dir="rtl"
          lang="ur"
          className="mt-1.5 text-xl font-semibold text-[#14532D]"
        >
          راشن 360 اے آئی
        </p>

        <div className="mx-auto my-5 h-px w-16 bg-[#DCFCE7]" />

        <p className="text-base font-medium text-[#0F172A]">
          Every Rupee Matters. Every Household Counts.
        </p>
        <p
          dir="rtl"
          lang="ur"
          className="mt-2 text-base font-medium text-[#16A34A]"
        >
          ہر روپیہ قیمتی ہے۔ ہر گھرانہ اہم ہے۔
        </p>

        <div className="mx-auto mt-7 h-1.5 w-48 overflow-hidden rounded-full bg-[#DCFCE7]">
          <div
            className="h-full rounded-full bg-[#16A34A] transition-all ease-out"
            style={{
              width: `${progress}%`,
              transitionDuration: '2100ms',
            }}
          />
        </div>

        <p className="mt-3 text-xs text-[#64748B]">
          Tap anywhere to continue
        </p>
      </div>
    </div>
  );
}
