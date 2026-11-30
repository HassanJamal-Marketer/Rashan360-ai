import { useEffect, useMemo, useState } from 'react';
import { FlaskConical, Info, Search } from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BudgetProgress } from '../components/shared/BudgetCards';
import { GovernmentPriceDetail } from '../components/shared/GovernmentPriceDetail';
import { CitySelector } from '../components/shared/Selectors';
import {
  DataSourceBadge,
  EmptyState,
  LoadingSkeleton,
  PageHeader,
} from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import { DEMO_OFFICIAL_PRICES, DEMO_TREND_POINTS } from '../data/demoFixtures';
import { pricesApi } from '../services/api';
import type {
  LatestOfficialPrice,
  OfficialHistoryPoint,
} from '../types/system';
import { calculateBudgetSummary, formatPKR } from '../utils/finance';

type PricePulseTab = 'official' | 'trends' | 'inflation' | 'spending';

export function PricesPage() {
  const { demoMode, setDemoMode, effectivePrefs, t } = useAppState();
  const [tab, setTab] = useState<PricePulseTab>('official');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [selectedCommodity, setSelectedCommodity] = useState('wheat_flour');
  const [detailRecord, setDetailRecord] = useState<LatestOfficialPrice | null>(
    null
  );

  // Live backend PBS state (isolated from Demo Mode)
  const [livePrices, setLivePrices] = useState<LatestOfficialPrice[]>([]);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveHistory, setLiveHistory] = useState<OfficialHistoryPoint[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  useEffect(() => {
    if (demoMode) return;
    const controller = new AbortController();
    let active = true;

    Promise.resolve()
      .then(() => {
        if (active) setLiveLoading(true);
        return pricesApi.getLatest(
          {
            city_id: effectivePrefs.cityId,
            category_id: category,
            q: search,
          },
          controller.signal
        );
      })
      .then((rows) => {
        if (!active) return;
        setLivePrices(rows);
        setLiveLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setLivePrices([]);
        setLiveLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, effectivePrefs.cityId, category, search]);

  useEffect(() => {
    if (demoMode || tab !== 'trends') return;
    const controller = new AbortController();
    let active = true;

    Promise.resolve()
      .then(() => {
        if (active) setHistoryLoading(true);
        return pricesApi.getHistory(
          {
            city_id: effectivePrefs.cityId,
            product_id: selectedCommodity,
            price_kind: 'PBS_AVERAGE',
          },
          controller.signal
        );
      })
      .then((rows) => {
        if (!active) return;
        setLiveHistory(rows);
        setHistoryLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setLiveHistory([]);
        setHistoryLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode, tab, effectivePrefs.cityId, selectedCommodity]);

  const filteredDemoOfficial = useMemo(() => {
    if (!demoMode) return [];
    return DEMO_OFFICIAL_PRICES.filter((item) => {
      if (
        search &&
        !item.commodity.toLowerCase().includes(search.toLowerCase())
      ) {
        return false;
      }
      if (category !== 'all' && item.category !== category) return false;
      return true;
    });
  }, [demoMode, search, category]);

  const demoTrendSeries = useMemo(() => {
    if (!demoMode) return [];
    return DEMO_TREND_POINTS.filter((p) =>
      selectedCommodity === 'white_sugar'
        ? p.commodity === 'Sugar (White)'
        : p.commodity === 'Wheat Flour Bag (10 kg)'
    );
  }, [demoMode, selectedCommodity]);

  const liveChartData = useMemo(
    () =>
      liveHistory.map((pt) => ({
        date: pt.observation_date,
        avgPkr: Number(pt.amount_pkr),
        unitPrice: pt.normalized_unit_price,
        unit: pt.normalized_unit,
      })),
    [liveHistory]
  );

  const budgetCalc = calculateBudgetSummary(
    effectivePrefs.monthlyBudgetPkr,
    effectivePrefs.confirmedSpentPkr
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.pricesTitle}
        subtitle={t.pages.pricesSubtitle}
        actions={<CitySelector id="prices-city-selector" compact />}
      />

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="PricePulse sections"
        className="flex gap-1.5 overflow-x-auto pb-1"
      >
        {(
          [
            { id: 'official', label: 'Official Market Prices' },
            { id: 'trends', label: 'Historical Trends' },
            { id: 'inflation', label: 'Personal Inflation' },
            { id: 'spending', label: 'Household Spending' },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={`min-h-11 shrink-0 rounded-xl px-4 py-2 text-xs font-semibold ${
              tab === item.id
                ? 'bg-[#14532D] text-white'
                : 'border border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {/* Tab 1: Official Market Prices */}
      {tab === 'official' && (
        <section className="space-y-4">
          <div className="grid gap-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-4 sm:grid-cols-2">
            <div className="relative">
              <Search
                className="pointer-events-none absolute start-3 top-3.5 h-4 w-4 text-[#64748B]"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search commodities"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search commodity (e.g. Wheat Flour, Sugar)..."
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] py-2 ps-9 pe-3 text-sm"
              />
            </div>
            <select
              aria-label="Commodity category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            >
              <option value="all">All categories</option>
              <option value="flour_grains">Flour &amp; Grains</option>
              <option value="rice">Rice</option>
              <option value="pulses">Pulses</option>
              <option value="oil_ghee">Cooking Oil &amp; Ghee</option>
              <option value="sugar_sweeteners">Sugar &amp; Sweeteners</option>
              <option value="dairy">Dairy</option>
              <option value="eggs">Eggs</option>
              <option value="vegetables">Vegetables</option>
            </select>
          </div>

          <div className="flex items-start gap-2 rounded-xl border border-blue-200 bg-blue-50/70 p-3 text-xs text-blue-950">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2563EB]" aria-hidden="true" />
            <span>
              PBS market prices represent surveyed weekly market averages and are not legally enforceable maximum retail prices. District notified maximums are currently unavailable (no verified public download feed).
            </span>
          </div>

          {demoMode ? (
            <div className="overflow-x-auto rounded-2xl border border-[#E2E8F0] bg-white">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Commodity</th>
                    <th className="px-3 py-3 font-medium">Date</th>
                    <th className="px-3 py-3 text-right font-medium">Min</th>
                    <th className="px-3 py-3 text-right font-medium">Avg</th>
                    <th className="px-3 py-3 text-right font-medium">Max</th>
                    <th className="px-3 py-3 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {filteredDemoOfficial.map((row) => (
                    <tr key={row.id}>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-[#0F172A]">{row.commodity}</p>
                        <p className="text-xs text-[#64748B]">{row.specification}</p>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-[#64748B]">{row.publicationDate}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{formatPKR(row.minPkr)}</td>
                      <td className="px-3 py-3 text-right font-semibold tabular-nums text-[#14532D]">{formatPKR(row.avgPkr)}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{formatPKR(row.maxPkr)}</td>
                      <td className="px-3 py-3"><DataSourceBadge sourceType={row.sourceType} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : liveLoading ? (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <LoadingSkeleton lines={4} />
            </div>
          ) : livePrices.length === 0 ? (
            <EmptyState
              title="No Official PBS Observations Found for Selection"
              description="No authentic PBS observations match this city and filter yet. Rashan360 never substitutes another city's prices or fabricates missing observations."
              action={
                <button
                  type="button"
                  onClick={() => setDemoMode(true)}
                  className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-purple-200 bg-purple-50 px-4 py-2 text-xs font-semibold text-purple-900"
                >
                  <FlaskConical className="h-4 w-4" aria-hidden="true" />
                  Preview Synthetic Demo Prices
                </button>
              }
            />
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-[#E2E8F0] bg-white">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
                  <tr>
                    <th className="px-4 py-3 font-medium">Commodity &amp; Package</th>
                    <th className="px-3 py-3 font-medium">Date</th>
                    <th className="px-3 py-3 text-right font-medium">Min</th>
                    <th className="px-3 py-3 text-right font-medium">Avg</th>
                    <th className="px-3 py-3 text-right font-medium">Max</th>
                    <th className="px-3 py-3 text-right font-medium">Normalized</th>
                    <th className="px-3 py-3 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {livePrices.map((row) => (
                    <tr
                      key={`${row.canonical_product_id}-${row.city_id}-${row.source_reference}`}
                      className="hover:bg-[#F8FAFC]"
                    >
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => setDetailRecord(row)}
                          className="text-left font-semibold text-[#14532D] hover:underline"
                        >
                          {row.product_name}
                        </button>
                        <p className="text-xs text-[#64748B]">
                          {row.original_package_quantity} {row.original_package_unit} · {row.city_name}
                        </p>
                      </td>
                      <td className="px-3 py-3 tabular-nums text-[#64748B]">
                        {row.observation_date}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums">
                        {row.min_pkr ? `PKR ${row.min_pkr}` : '—'}
                      </td>
                      <td className="px-3 py-3 text-right font-semibold tabular-nums text-[#14532D]">
                        {row.avg_pkr ? `PKR ${row.avg_pkr}` : '—'}
                      </td>
                      <td className="px-3 py-3 text-right tabular-nums">
                        {row.max_pkr ? `PKR ${row.max_pkr}` : '—'}
                      </td>
                      <td className="px-3 py-3 text-right text-xs tabular-nums text-[#64748B]">
                        {row.normalized_avg_unit_price
                          ? `PKR ${Number(row.normalized_avg_unit_price).toFixed(2)}/${row.normalized_unit}`
                          : '—'}
                      </td>
                      <td className="px-3 py-3">
                        <DataSourceBadge sourceType="pbs_surveyed_avg" />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Tab 2: Historical Trends */}
      {tab === 'trends' && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              {demoMode
                ? 'Synthetic 4-Week Price Trend (DEMO DATA)'
                : `Authentic PBS Weekly Trend (${effectivePrefs.cityId})`}
            </h2>
            <select
              aria-label="Select commodity for trend chart"
              value={selectedCommodity}
              onChange={(e) => setSelectedCommodity(e.target.value)}
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs font-medium"
            >
              <option value="wheat_flour">Wheat Flour (20 kg Bag)</option>
              <option value="white_sugar">White Sugar (1 kg)</option>
              <option value="fresh_milk">Fresh Milk (1 L)</option>
              <option value="eggs">Eggs (1 Dozen)</option>
              <option value="tomatoes">Tomatoes (1 kg)</option>
              <option value="onions">Onions (1 kg)</option>
            </select>
          </div>

          {demoMode ? (
            <div className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <div className="h-64 w-full" aria-label="Historical price trend chart">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={demoTrendSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="week" stroke="#64748B" fontSize={12} />
                    <YAxis stroke="#64748B" fontSize={12} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="avgPkr"
                      name="Synthetic Avg (PKR)"
                      stroke="#14532D"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: '#16A34A' }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          ) : historyLoading ? (
            <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <LoadingSkeleton lines={4} />
            </div>
          ) : liveChartData.length < 2 ? (
            <EmptyState
              title="Insufficient Historical Observations"
              description="At least two compatible PBS publication dates are required to plot a historical trend without fabricating or interpolating missing weeks."
            />
          ) : (
            <div className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <div className="h-64 w-full" aria-label="Historical PBS price trend chart">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={liveChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="date" stroke="#64748B" fontSize={12} />
                    <YAxis stroke="#64748B" fontSize={12} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="avgPkr"
                      name="PBS Surveyed Avg (PKR)"
                      stroke="#14532D"
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: '#16A34A' }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto rounded-xl border border-[#E2E8F0]">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#F8FAFC] text-[#64748B]">
                    <tr>
                      <th className="px-3 py-2 font-medium">Observation Date</th>
                      <th className="px-3 py-2 text-right font-medium">PBS Avg (PKR)</th>
                      <th className="px-3 py-2 text-right font-medium">Normalized Unit Price</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {liveChartData.map((pt) => (
                      <tr key={pt.date}>
                        <td className="px-3 py-2 tabular-nums">{pt.date}</td>
                        <td className="px-3 py-2 text-right font-semibold tabular-nums">
                          PKR {pt.avgPkr.toFixed(2)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-[#64748B]">
                          PKR {Number(pt.unitPrice).toFixed(2)}/{pt.unit}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Tab 3: Personal Inflation */}
      {tab === 'inflation' && (
        <EmptyState
          title="Consistent-Basket Personal Inflation (Phase 11)"
          description="Personal household inflation requires at least two confirmed receipt cycles for the same core basket so changes reflect real price movement rather than basket shifts."
        />
      )}

      {/* Tab 4: Household Spending */}
      {tab === 'spending' && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Household Spending Overview
          </h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl bg-[#F8FAFC] p-3.5">
              <p className="text-xs text-[#64748B]">Monthly Budget</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-[#0F172A]">
                {formatPKR(budgetCalc.totalBudgetPkr)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3.5">
              <p className="text-xs text-[#64748B]">Confirmed Expenditure</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-[#0F172A]">
                {formatPKR(budgetCalc.spentPkr)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3.5">
              <p className="text-xs text-[#64748B]">Remaining Budget</p>
              <p className="mt-1 text-lg font-bold tabular-nums text-[#14532D]">
                {formatPKR(budgetCalc.remainingPkr)}
              </p>
            </div>
          </div>
          <BudgetProgress
            percentUsed={budgetCalc.percentUsed}
            isOverspent={budgetCalc.isOverspent}
          />
          <p className="text-xs text-[#64748B]">
            Category breakdown and confirmed shopping history will populate automatically once receipt audits are persisted in Phases 8 and 11.
          </p>
        </section>
      )}

      <GovernmentPriceDetail
        record={detailRecord}
        onClose={() => setDetailRecord(null)}
      />
    </div>
  );
}
