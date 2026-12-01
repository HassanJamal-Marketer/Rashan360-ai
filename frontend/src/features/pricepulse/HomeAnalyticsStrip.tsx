import { useEffect, useState } from 'react';
import { BarChart3 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useAppState } from '../../context/AppStateContext';
import { analyticsApi, type BackendInsightsResponse } from '../../services/api';

export function HomeAnalyticsStrip() {
  const { demoMode } = useAppState();
  const [data, setData] = useState<BackendInsightsResponse | null>(null);

  useEffect(() => {
    if (demoMode) return;
    const controller = new AbortController();
    let active = true;
    analyticsApi
      .getInsights(controller.signal)
      .then((res) => {
        if (active) setData(res);
      })
      .catch(() => {
        // Offline or uninitialized
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode]);

  if (demoMode || !data || data.insights.length === 0) {
    return null;
  }

  return (
    <section
      aria-label="Household price and spending insights"
      data-testid="home-analytics-strip"
      className="space-y-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-semibold text-[#0F172A]">
          <BarChart3 className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
          <span>PricePulse & Spending Intelligence</span>
        </div>
        <Link to="/prices" className="font-semibold text-[#14532D] underline">
          Open PricePulse
        </Link>
      </div>
      <ul className="space-y-1.5 text-[#334155]">
        {data.insights.slice(0, 3).map((item, idx) => (
          <li key={`${item.category}-${idx}`} className="leading-relaxed">
            • {item.message}
          </li>
        ))}
      </ul>
    </section>
  );
}
