import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  FlaskConical,
  Info,
  Plus,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CitySelector } from '../components/shared/Selectors';
import {
  DataSourceBadge,
  EmptyState,
  LoadingSkeleton,
  PageHeader,
} from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import { DEMO_OFFICIAL_PRICES, DEMO_TREND_POINTS } from '../data/demoFixtures';
import {
  analyticsApi,
  type BackendCityComparisonResponse,
  type BackendInsightsResponse,
  type BackendMarketMoversResponse,
  type BackendMarketTrendsResponse,
  type BackendPersonalBasket,
  type BackendPersonalBasketIndexResponse,
  type BackendSpendingSummaryResponse,
} from '../services/api';

type PricePulseTab = 'trends' | 'cities' | 'inflation' | 'spending';

const PBS_COMMODITIES = [
  { id: 'wheat_flour', label: 'Wheat Flour (Atta)', unit: 'kg' as const },
  { id: 'white_sugar', label: 'White Sugar', unit: 'kg' as const },
  { id: 'basmati_rice', label: 'Basmati Rice', unit: 'kg' as const },
  { id: 'cooking_oil', label: 'Cooking Oil', unit: 'L' as const },
  { id: 'vegetable_ghee', label: 'Vegetable Ghee', unit: 'kg' as const },
  { id: 'fresh_milk', label: 'Fresh Milk', unit: 'L' as const },
  { id: 'eggs', label: 'Eggs (Farm)', unit: 'unit' as const },
  { id: 'chicken', label: 'Chicken (Live)', unit: 'kg' as const },
  { id: 'lentils', label: 'Lentils (Daal)', unit: 'kg' as const },
  { id: 'chickpeas', label: 'Chickpeas (Chana)', unit: 'kg' as const },
  { id: 'tea', label: 'Black Tea', unit: 'kg' as const },
  { id: 'garlic', label: 'Garlic', unit: 'kg' as const },
  { id: 'onions', label: 'Onions', unit: 'kg' as const },
  { id: 'tomatoes', label: 'Tomatoes', unit: 'kg' as const },
  { id: 'potatoes', label: 'Potatoes', unit: 'kg' as const },
];

function pbsSourceUrlFromRef(ref?: string | null): string {
  const m = ref?.match(/Annex_(\d{2}\.\d{2}\.\d{4})\.xlsx/);
  if (m) {
    return `https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_${m[1]}.xlsx`;
  }
  return 'https://www.pbs.gov.pk/content/weekly-sensitive-price-indicator-spi-for-the-week-ended-on-26-11-2026';
}

export function PricesPage() {
  const { demoMode, setDemoMode, effectivePrefs, t } = useAppState();
  const [tab, setTab] = useState<PricePulseTab>('trends');
  const [selectedCommodity, setSelectedCommodity] = useState('white_sugar');
  const [priceKind, setPriceKind] = useState<'PBS_AVERAGE' | 'PBS_MINIMUM' | 'PBS_MAXIMUM'>(
    'PBS_AVERAGE'
  );

  // Market Trends & Movers state
  const [trends, setTrends] = useState<BackendMarketTrendsResponse | null>(null);
  const [movers, setMovers] = useState<BackendMarketMoversResponse | null>(null);
  const [trendsLoading, setTrendsLoading] = useState(false);

  // City Comparison state
  const [cityComp, setCityComp] = useState<BackendCityComparisonResponse | null>(null);
  const [cityLoading, setCityLoading] = useState(false);

  // Personal Inflation Basket state
  const [baskets, setBaskets] = useState<BackendPersonalBasket[]>([]);
  const [selectedBasketId, setSelectedBasketId] = useState<string>('');
  const [basketIndex, setBasketIndex] = useState<BackendPersonalBasketIndexResponse | null>(null);
  const [basketLoading, setBasketLoading] = useState(false);
  const [basketName, setBasketName] = useState('My Monthly Staples Basket');
  const [baselineDate, setBaselineDate] = useState('2026-11-12');
  const [basketRows, setBasketRows] = useState<
    { canonical_product_id: string; fixed_quantity: string; normalized_unit: 'kg' | 'L' | 'unit' }[]
  >([
    { canonical_product_id: 'wheat_flour', fixed_quantity: '10', normalized_unit: 'kg' },
    { canonical_product_id: 'white_sugar', fixed_quantity: '5', normalized_unit: 'kg' },
    { canonical_product_id: 'basmati_rice', fixed_quantity: '5', normalized_unit: 'kg' },
  ]);
  const [basketNotice, setBasketNotice] = useState<string | null>(null);
  const [basketError, setBasketError] = useState<string | null>(null);
  const [creatingBasket, setCreatingBasket] = useState(false);

  // Confirmed Spending & Insights state
  const [spending, setSpending] = useState<BackendSpendingSummaryResponse | null>(null);
  const [insights, setInsights] = useState<BackendInsightsResponse | null>(null);
  const [spendingLoading, setSpendingLoading] = useState(false);

  // Load Market Trends + Movers
  useEffect(() => {
    if (demoMode || tab !== 'trends') return;
    const controller = new AbortController();
    let active = true;
    Promise.resolve()
      .then(() => {
        if (active) setTrendsLoading(true);
        return Promise.all([
          analyticsApi.getMarketTrends(
            { city_id: effectivePrefs.cityId, product_id: selectedCommodity, price_kind: priceKind },
            controller.signal
          ),
          analyticsApi.getMarketMovers(
            { city_id: effectivePrefs.cityId, price_kind: priceKind, limit: 6 },
            controller.signal
          ),
        ]);
      })
      .then(([tr, mv]) => {
        if (!active) return;
        setTrends(tr);
        setMovers(mv);
        setTrendsLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setTrendsLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, tab, effectivePrefs.cityId, selectedCommodity, priceKind]);

  // Load City Comparison
  useEffect(() => {
    if (demoMode || tab !== 'cities') return;
    const controller = new AbortController();
    let active = true;
    Promise.resolve()
      .then(() => {
        if (active) setCityLoading(true);
        return analyticsApi.compareCities(
          {
            product_id: selectedCommodity,
            reference_city_id: effectivePrefs.cityId,
            price_kind: priceKind,
          },
          controller.signal
        );
      })
      .then((res) => {
        if (!active) return;
        setCityComp(res);
        setCityLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setCityLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, tab, effectivePrefs.cityId, selectedCommodity, priceKind]);

  // Load Personal Baskets
  useEffect(() => {
    if (demoMode || tab !== 'inflation') return;
    const controller = new AbortController();
    let active = true;
    Promise.resolve()
      .then(() => {
        if (active) setBasketLoading(true);
        return analyticsApi.listBaskets(controller.signal);
      })
      .then((list) => {
        if (!active) return;
        setBaskets(list);
        const target = selectedBasketId || list[0]?.id || '';
        if (target) {
          setSelectedBasketId(target);
          return analyticsApi.getBasketIndex(target, controller.signal);
        }
        return null;
      })
      .then((idx) => {
        if (!active) return;
        if (idx) setBasketIndex(idx);
        setBasketLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setBasketLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, tab, selectedBasketId]);

  // Load Confirmed Spending & Insights
  useEffect(() => {
    if (demoMode || tab !== 'spending') return;
    const controller = new AbortController();
    let active = true;
    Promise.resolve()
      .then(() => {
        if (active) setSpendingLoading(true);
        return Promise.all([
          analyticsApi.getSpendingSummary(controller.signal),
          analyticsApi.getInsights(controller.signal),
        ]);
      })
      .then(([sp, ins]) => {
        if (!active) return;
        setSpending(sp);
        setInsights(ins);
        setSpendingLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setSpendingLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, tab]);

  const handleCreateBasket = async () => {
    setCreatingBasket(true);
    setBasketError(null);
    setBasketNotice(null);
    try {
      if (!document.cookie.includes('rashan360_csrf=')) {
        await analyticsApi.listBaskets();
      }
      const created = await analyticsApi.createBasket({
        name: basketName.trim() || 'My Personal Grocery Basket',
        city_id: effectivePrefs.cityId,
        baseline_date: baselineDate,
        price_kind: priceKind,
        items: basketRows,
      });
      setBaskets((prev) => [created, ...prev]);
      setSelectedBasketId(created.id);
      const idx = await analyticsApi.getBasketIndex(created.id);
      setBasketIndex(idx);
      setBasketNotice(`Saved immutable basket v1 "${created.name}".`);
    } catch (err) {
      setBasketError(err instanceof Error ? err.message : 'Unable to save personal basket.');
    } finally {
      setCreatingBasket(false);
    }
  };

  const trendChartData = (trends?.series ?? []).map((pt) => ({
    date: pt.observation_date,
    min: pt.pbs_minimum_pkr ? Number(pt.pbs_minimum_pkr) : null,
    avg: pt.pbs_average_pkr ? Number(pt.pbs_average_pkr) : null,
    max: pt.pbs_maximum_pkr ? Number(pt.pbs_maximum_pkr) : null,
  }));

  const cityChartData = (cityComp?.cities ?? []).map((c) => ({
    city: c.city_name,
    price: Number(c.observed_price_pkr),
  }));

  const contribChartData = (basketIndex?.contributions ?? []).map((c) => ({
    name: c.product_name,
    change: Number(c.cost_change_pkr),
  }));

  const categoryChartData = (spending?.categories ?? []).map((c) => ({
    name: c.category_name,
    amount: Number(c.amount_pkr),
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.pricesTitle}
        subtitle="Authentic PBS market trends, cross-city comparisons, personal fixed-basket inflation, and confirmed household spending."
        actions={
          <div className="flex items-center gap-2">
            <CitySelector compact />
            <DataSourceBadge
              sourceType={demoMode ? 'synthetic_demo' : 'pbs_surveyed_avg'}
            />
          </div>
        }
      />

      {demoMode && (
        <section className="space-y-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              <FlaskConical className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
              <span>Demo Mode Active — Synthetic demonstration prices isolated from authentic PBS data</span>
            </div>
            <button
              type="button"
              onClick={() => setDemoMode(false)}
              className="rounded-lg bg-[#14532D] px-3 py-1.5 text-xs font-semibold text-white"
            >
              Switch to Authentic PBS Data
            </button>
          </div>
          <p>
            Sample synthetic items: {DEMO_OFFICIAL_PRICES.length} demo records · {DEMO_TREND_POINTS.length} trend points.
          </p>
        </section>
      )}

      {/* Navigation Tabs */}
      <nav aria-label="PricePulse analytics tabs" className="flex flex-wrap gap-2">
        {(
          [
            { id: 'trends', label: 'Market Trends' },
            { id: 'cities', label: 'City Comparison' },
            { id: 'inflation', label: 'Personal Inflation' },
            { id: 'spending', label: 'My Spending' },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            aria-pressed={tab === item.id}
            className={`min-h-11 rounded-xl px-4 py-2 text-xs font-semibold transition-colors ${
              tab === item.id
                ? 'bg-[#14532D] text-white'
                : 'border border-[#E2E8F0] bg-white text-[#475569] hover:text-[#0F172A]'
            }`}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {/* TAB 1: MARKET TRENDS */}
      {!demoMode && tab === 'trends' && (
        <div className="space-y-5">
          <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  Historical PBS Market Trends
                </h2>
                <p className="text-xs text-[#475569]">
                  Actual stored PBS Weekly SPI observations — missing dates are never interpolated.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <select
                  aria-label="Select commodity"
                  value={selectedCommodity}
                  onChange={(e) => setSelectedCommodity(e.target.value)}
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A]"
                >
                  {PBS_COMMODITIES.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Select price observation type"
                  value={priceKind}
                  onChange={(e) =>
                    setPriceKind(e.target.value as 'PBS_AVERAGE' | 'PBS_MINIMUM' | 'PBS_MAXIMUM')
                  }
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A]"
                >
                  <option value="PBS_AVERAGE">PBS Surveyed Average</option>
                  <option value="PBS_MINIMUM">PBS Surveyed Minimum</option>
                  <option value="PBS_MAXIMUM">PBS Surveyed Maximum</option>
                </select>
              </div>
            </div>

            {trendsLoading ? (
              <LoadingSkeleton lines={4} />
            ) : trends && trends.series.length > 0 ? (
              <>
                <div className="grid gap-3 sm:grid-cols-3 text-xs">
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Commodity & Unit</p>
                    <p className="font-semibold text-[#0F172A]">
                      {trends.product_name} (per {trends.normalized_unit})
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Observed Period Change</p>
                    <p className="font-semibold text-[#0F172A]">
                      {trends.period_change.available
                        ? `PKR ${trends.period_change.absolute_change_pkr} (${trends.period_change.percentage_change_display}%)`
                        : 'Unavailable'}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Available Observation Dates</p>
                    <p className="font-semibold text-[#0F172A]">
                      {trends.available_dates.join(', ')}
                    </p>
                  </div>
                </div>

                <div className="h-64 w-full" aria-label="Historical price line chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={trendChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="min" name="PBS Min (PKR)" stroke="#16A34A" strokeWidth={2} />
                      <Line type="monotone" dataKey="avg" name="PBS Avg (PKR)" stroke="#14532D" strokeWidth={2.5} />
                      <Line type="monotone" dataKey="max" name="PBS Max (PKR)" stroke="#D97706" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {/* Accessible table alternative */}
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E2E8F0] text-[#475569]">
                        <th className="py-2 pr-3">Observation Date</th>
                        <th className="py-2 pr-3">PBS Min</th>
                        <th className="py-2 pr-3">PBS Avg</th>
                        <th className="py-2 pr-3">PBS Max</th>
                        <th className="py-2">Source</th>
                      </tr>
                    </thead>
                    <tbody>
                      {trends.series.map((pt) => (
                        <tr key={pt.observation_date} className="border-b border-slate-100">
                          <td className="py-2 pr-3 font-medium text-[#0F172A]">{pt.observation_date}</td>
                          <td className="py-2 pr-3">{pt.pbs_minimum_pkr ? `PKR ${pt.pbs_minimum_pkr}` : '—'}</td>
                          <td className="py-2 pr-3 font-semibold">{pt.pbs_average_pkr ? `PKR ${pt.pbs_average_pkr}` : '—'}</td>
                          <td className="py-2 pr-3">{pt.pbs_maximum_pkr ? `PKR ${pt.pbs_maximum_pkr}` : '—'}</td>
                          <td className="py-2 text-[#475569]">
                            <a
                              href={pbsSourceUrlFromRef(pt.source_reference)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-medium text-[#14532D] underline hover:text-[#15803D]"
                            >
                              {pt.source_reference || 'Official PBS Weekly SPI (pbs.gov.pk)'}
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <p className="flex items-start gap-1.5 text-[11px] text-[#475569]">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {trends.methodology_note}{' '}
                    Verify official releases directly at{' '}
                    <a
                      href="https://www.pbs.gov.pk/content/weekly-sensitive-price-indicator-spi-for-the-week-ended-on-26-11-2026"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-[#14532D] underline"
                    >
                      Pakistan Bureau of Statistics (pbs.gov.pk)
                    </a>{' '}
                    and Lahore retail pilot listings at{' '}
                    <a
                      href="https://www.getavenzo.com"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-[#14532D] underline"
                    >
                      Avenzo (getavenzo.com)
                    </a>
                    .
                  </span>
                </p>
              </>
            ) : (
              <EmptyState
                title="No historical observations for this selection"
                description="Try selecting another PBS staple commodity or verified city."
              />
            )}
          </section>

          {/* Market Movers */}
          {movers && movers.comparable_count > 0 && (
            <section className="grid gap-4 md:grid-cols-2">
              <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4 space-y-2.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#DC2626]">
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                  <span>Largest Price Increases ({movers.baseline_date} → {movers.current_date})</span>
                </div>
                {movers.increases.length === 0 ? (
                  <p className="text-xs text-[#475569]">No comparable increases observed in this period.</p>
                ) : (
                  movers.increases.map((m) => (
                    <div key={m.product_id} className="flex items-center justify-between text-xs border-b border-slate-100 pb-1.5">
                      <span className="font-medium text-[#0F172A]">{m.product_name}</span>
                      <span className="font-semibold text-[#DC2626]">
                        PKR {m.previous_price_pkr} → {m.current_price_pkr} (+{m.percentage_change_display}%)
                      </span>
                    </div>
                  ))
                )}
              </div>

              <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4 space-y-2.5">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#15803D]">
                  <ArrowDownRight className="h-4 w-4" aria-hidden="true" />
                  <span>Largest Price Decreases ({movers.baseline_date} → {movers.current_date})</span>
                </div>
                {movers.decreases.length === 0 ? (
                  <p className="text-xs text-[#475569]">No comparable decreases observed in this period.</p>
                ) : (
                  movers.decreases.map((m) => (
                    <div key={m.product_id} className="flex items-center justify-between text-xs border-b border-slate-100 pb-1.5">
                      <span className="font-medium text-[#0F172A]">{m.product_name}</span>
                      <span className="font-semibold text-[#15803D]">
                        PKR {m.previous_price_pkr} → {m.current_price_pkr} ({m.percentage_change_display}%)
                      </span>
                    </div>
                  ))
                )}
              </div>
            </section>
          )}
        </div>
      )}

      {/* TAB 2: CITY COMPARISON */}
      {!demoMode && tab === 'cities' && (
        <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Cross-City PBS Price Comparison
              </h2>
              <p className="text-xs text-[#475569]">
                Compares identical commodity, unit, observation date, and price kind across verified PBS cities.
              </p>
            </div>
            <select
              aria-label="Compare commodity across cities"
              value={selectedCommodity}
              onChange={(e) => setSelectedCommodity(e.target.value)}
              className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A]"
            >
              {PBS_COMMODITIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          {cityLoading ? (
            <LoadingSkeleton lines={4} />
          ) : cityComp && cityComp.cities.length > 0 ? (
            <>
              <div className="h-64 w-full" aria-label="Cross-city price comparison bar chart">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cityChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="city" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="price" name={`Observed Price (PKR/${cityComp.normalized_unit})`} fill="#14532D" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] text-[#475569]">
                      <th className="py-2 pr-3">City</th>
                      <th className="py-2 pr-3">Observed Price</th>
                      <th className="py-2 pr-3">Diff vs {cityComp.reference_city_name}</th>
                      <th className="py-2">Observation Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cityComp.cities.map((c) => (
                      <tr key={c.city_id} className="border-b border-slate-100">
                        <td className="py-2 pr-3 font-medium text-[#0F172A]">
                          {c.city_name} {c.is_reference_city ? '(Selected)' : ''}
                        </td>
                        <td className="py-2 pr-3 font-semibold">
                          PKR {c.observed_price_pkr}/{c.normalized_unit}
                        </td>
                        <td className="py-2 pr-3">
                          {c.difference_from_reference_pkr
                            ? `PKR ${c.difference_from_reference_pkr} (${c.difference_from_reference_pct}%)`
                            : '—'}
                        </td>
                        <td className="py-2 text-[#475569]">{c.observation_date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="text-[11px] text-[#475569]">{cityComp.note}</p>
            </>
          ) : (
            <EmptyState
              title="No cross-city comparison data available"
              description="Select a verified PBS staple commodity to compare cities."
            />
          )}
        </section>
      )}

      {/* TAB 3: PERSONAL INFLATION */}
      {!demoMode && tab === 'inflation' && (
        <div className="space-y-5">
          <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  Personal Fixed-Quantity Grocery Basket
                </h2>
                <p className="text-xs text-[#475569]">
                  Measures personal grocery basket inflation for your fixed items — NOT official Pakistan CPI.
                </p>
              </div>
              {baskets.length > 0 && (
                <select
                  aria-label="Select saved personal basket"
                  value={selectedBasketId}
                  onChange={(e) => setSelectedBasketId(e.target.value)}
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
                >
                  {baskets.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} (v{b.active_version?.version_number ?? 1})
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-xs font-medium text-[#334155]">
                Basket Name
                <input
                  type="text"
                  value={basketName}
                  onChange={(e) => setBasketName(e.target.value)}
                  className="mt-1 block w-full min-h-10 rounded-lg border border-[#E2E8F0] px-3 text-xs"
                />
              </label>
              <label className="text-xs font-medium text-[#334155]">
                Baseline Observation Date (PBS Weekly SPI)
                <select
                  value={baselineDate}
                  onChange={(e) => setBaselineDate(e.target.value)}
                  className="mt-1 block w-full min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
                >
                  <option value="2026-11-12">2026-11-12 (Week 1)</option>
                  <option value="2026-11-19">2026-11-19 (Week 2)</option>
                  <option value="2026-11-26">2026-11-26 (Week 3)</option>
                </select>
              </label>
            </div>

            <div className="space-y-2">
              {basketRows.map((row, idx) => (
                <div key={`${row.canonical_product_id}-${idx}`} className="flex flex-wrap gap-2 items-center">
                  <select
                    aria-label={`Basket product ${idx + 1}`}
                    value={row.canonical_product_id}
                    onChange={(e) => {
                      const prod = PBS_COMMODITIES.find((c) => c.id === e.target.value);
                      setBasketRows((prev) =>
                        prev.map((r, i) =>
                          i === idx
                            ? {
                                ...r,
                                canonical_product_id: e.target.value,
                                normalized_unit: prod?.unit ?? 'kg',
                              }
                            : r
                        )
                      );
                    }}
                    className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
                  >
                    {PBS_COMMODITIES.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label} ({c.unit})
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label={`Quantity ${idx + 1}`}
                    type="number"
                    min="0.25"
                    step="0.25"
                    value={row.fixed_quantity}
                    onChange={(e) =>
                      setBasketRows((prev) =>
                        prev.map((r, i) => (i === idx ? { ...r, fixed_quantity: e.target.value } : r))
                      )
                    }
                    className="w-24 min-h-10 rounded-lg border border-[#E2E8F0] px-2.5 text-xs"
                  />
                  <span className="text-xs text-[#475569]">{row.normalized_unit}</span>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  setBasketRows((prev) => [
                    ...prev,
                    { canonical_product_id: 'cooking_oil', fixed_quantity: '3', normalized_unit: 'L' },
                  ])
                }
                className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] px-3 text-xs font-semibold text-[#0F172A]"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add Item
              </button>
              <button
                type="button"
                disabled={creatingBasket}
                onClick={handleCreateBasket}
                className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#14532D] px-4 text-xs font-semibold text-white disabled:opacity-50"
              >
                <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
                {creatingBasket ? 'Saving…' : 'Confirm & Calculate Personal Inflation'}
              </button>
            </div>

            {basketNotice && (
              <p role="status" className="rounded-lg bg-[#DCFCE7] px-3 py-2 text-xs font-medium text-[#14532D]">
                {basketNotice}
              </p>
            )}
            {basketError && (
              <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-[#DC2626]">
                {basketError}
              </p>
            )}
          </section>

          {basketLoading ? (
            <LoadingSkeleton lines={4} />
          ) : basketIndex ? (
            <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[#0F172A]">
                  {basketIndex.basket_name} — v{basketIndex.version_number} ({basketIndex.baseline_date} → {basketIndex.current_date})
                </h3>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#334155]">
                  Coverage: {basketIndex.coverage.matched_item_count}/{basketIndex.coverage.total_item_count} ({basketIndex.coverage.coverage_pct}%)
                </span>
              </div>

              {!basketIndex.coverage.is_complete_coverage && (
                <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" aria-hidden="true" />
                  <div>
                    <p className="font-semibold">Incomplete Comparable Coverage — Full Basket Inflation Unavailable</p>
                    <p>
                      Matched {basketIndex.coverage.matched_item_count} of {basketIndex.coverage.total_item_count} items.
                      {basketIndex.matched_subset
                        ? ` Matched-subset indicator only: ${basketIndex.matched_subset.matched_subset_inflation_display}% (NOT full basket inflation).`
                        : ''}
                    </p>
                  </div>
                </div>
              )}

              {basketIndex.full_basket.available && (
                <div className="grid gap-3 sm:grid-cols-4 text-xs">
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Baseline Basket Cost</p>
                    <p className="font-semibold text-[#0F172A]">PKR {basketIndex.full_basket.baseline_basket_pkr}</p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Current Basket Cost</p>
                    <p className="font-semibold text-[#0F172A]">PKR {basketIndex.full_basket.current_basket_pkr}</p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Personal Basket Inflation</p>
                    <p className="font-semibold text-[#14532D]">
                      {basketIndex.full_basket.personal_inflation_display}% (PKR {basketIndex.full_basket.additional_funds_required_pkr})
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Purchasing Power vs Baseline</p>
                    <p className="font-semibold text-[#0F172A]">
                      {basketIndex.full_basket.purchasing_power?.purchasing_power_display}% (Loss: {basketIndex.full_basket.purchasing_power?.purchasing_power_loss_display}%)
                    </p>
                  </div>
                </div>
              )}

              {contribChartData.length > 0 && (
                <div className="h-56 w-full" aria-label="Item inflation contributions chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={contribChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="change" name="Cost Change (PKR)" fill="#16A34A" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}

              <p className="text-[11px] text-[#475569]">{basketIndex.methodology_disclaimer}</p>
            </section>
          ) : null}
        </div>
      )}

      {/* TAB 4: MY SPENDING */}
      {!demoMode && tab === 'spending' && (
        <div className="space-y-5">
          {spendingLoading ? (
            <LoadingSkeleton lines={4} />
          ) : spending ? (
            <>
              <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-4">
                <div className="flex items-center gap-2">
                  <BarChart3 className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
                  <h2 className="text-sm font-semibold text-[#0F172A]">
                    Confirmed Household Spending & Budget Utilization
                  </h2>
                </div>

                <div className="grid gap-3 sm:grid-cols-4 text-xs">
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Confirmed Purchases</p>
                    <p className="font-semibold text-[#0F172A]">
                      PKR {spending.spending.recorded_confirmed_purchases_pkr} ({spending.spending.confirmed_purchase_count})
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Unallocated Opening Spending</p>
                    <p className="font-semibold text-[#0F172A]">
                      PKR {spending.spending.unallocated_historical_spending_pkr}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Total Accounted Spending</p>
                    <p className="font-semibold text-[#14532D]">
                      PKR {spending.spending.total_accounted_spending_pkr}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] p-3">
                    <p className="text-[#475569]">Budget Utilization</p>
                    <p className="font-semibold text-[#0F172A]">
                      {spending.budget_utilization?.utilization_pct
                        ? `${spending.budget_utilization.utilization_pct}%`
                        : 'Unavailable'}
                    </p>
                  </div>
                </div>

                {spending.budget_utilization && (
                  <div className="grid gap-3 sm:grid-cols-3 text-xs">
                    <div className="rounded-xl border border-slate-100 p-3">
                      <p className="text-[#475569]">Actual Remaining Budget</p>
                      <p className="font-semibold text-[#0F172A]">
                        PKR {spending.budget_utilization.actual_remaining_budget_pkr}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-100 p-3">
                      <p className="text-[#475569]">Protected Reserve</p>
                      <p className="font-semibold text-[#0F172A]">
                        PKR {spending.budget_utilization.protected_reserve_pkr}
                      </p>
                    </div>
                    <div className="rounded-xl border border-slate-100 p-3">
                      <p className="text-[#475569]">Projected Remaining Shopping</p>
                      <p className="font-semibold text-[#0F172A]">
                        {spending.future_projection?.estimated_remaining_shopping_cost_pkr
                          ? `PKR ${spending.future_projection.estimated_remaining_shopping_cost_pkr}`
                          : 'No approved plan'}
                      </p>
                    </div>
                  </div>
                )}

                {categoryChartData.length > 0 && (
                  <div className="h-56 w-full" aria-label="Confirmed spending by category chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={categoryChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Bar dataKey="amount" name="Confirmed Spending (PKR)" fill="#14532D" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                <p className="text-[11px] text-[#475569]">
                  {spending.spending.opening_spending_disclosure ||
                    'Only confirmed purchases are counted. Unconfirmed receipts and unpurchased plans are never counted as spent.'}
                </p>
              </section>

              <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-2 text-xs">
                <h3 className="font-semibold text-[#0F172A]">HaqCheck Receipt Intelligence Summary</h3>
                <p className="text-[#475569]">
                  Confirmed Receipts: <strong>{spending.receipt_intelligence.confirmed_receipt_count}</strong> ·
                  Audited: <strong>{spending.receipt_intelligence.audited_receipt_count}</strong> ·
                  Arithmetic Discrepancies: <strong>PKR {spending.receipt_intelligence.arithmetic_discrepancy_pkr}</strong> ·
                  Shelf-Price Discrepancies: <strong>PKR {spending.receipt_intelligence.shelf_price_discrepancy_pkr}</strong>
                </p>
                <p className="text-[11px] text-[#475569]">{spending.receipt_intelligence.note}</p>
              </section>

              {insights && insights.insights.length > 0 && (
                <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-2 text-xs">
                  <h3 className="font-semibold text-[#0F172A]">Deterministic Household Insights</h3>
                  <ul className="space-y-1.5 text-[#334155]">
                    {insights.insights.map((ins, idx) => (
                      <li key={`${ins.category}-${idx}`}>• {ins.message}</li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          ) : (
            <EmptyState
              title="No confirmed spending analytics available yet"
              description="Configure a budget cycle or confirm purchases to see reconciled spending analytics."
            />
          )}
        </div>
      )}
    </div>
  );
}
