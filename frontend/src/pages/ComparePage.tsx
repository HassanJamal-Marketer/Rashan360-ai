import { useEffect, useMemo, useState } from 'react';
import {
  Building2,
  Download,
  History,
  Play,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { CitySelector } from '../components/shared/Selectors';
import {
  DataSourceBadge,
  EmptyState,
  PageHeader,
} from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import { DEMO_BASKET_OPTIONS, DEMO_MART_OFFERS } from '../data/demoFixtures';
import {
  PriceComparisonTable,
  ProductCard,
} from '../features/compare/CompareComponents';
import {
  PbsBenchmarkCard,
  ShoppingListPreview,
  StrategyComparisonCard,
} from '../features/compare/MartCompareBasketUI';
import {
  RetailerCard,
  RetailPriceCard,
  StoreCard,
} from '../features/compare/RetailCards';
import {
  api,
  type BackendBasketComparisonResponse,
  type BackendComparisonHistoryItem,
  type BackendQuotationOut,
  type BackendRetailerOut,
  type BackendRetailPriceOut,
  type BackendShoppingListOut,
  type BackendStoreOut,
} from '../services/api';

type CompareMode = 'basket' | 'individual' | 'directory' | 'single_store' | 'multi_store';

const CANONICAL_OPTIONS = [
  { id: 'white_sugar', label: 'White Sugar', defaultUnit: 'kg' },
  { id: 'wheat_flour', label: 'Wheat Flour', defaultUnit: 'kg' },
  { id: 'cooking_oil', label: 'Cooking Oil', defaultUnit: 'kg' },
  { id: 'vegetable_ghee', label: 'Vegetable Ghee', defaultUnit: 'kg' },
  { id: 'basmati_rice', label: 'Basmati Rice', defaultUnit: 'kg' },
  { id: 'eggs', label: 'Eggs', defaultUnit: 'unit' },
  { id: 'tea', label: 'Black Tea', defaultUnit: 'kg' },
  { id: 'packaged_milk', label: 'Packaged Milk', defaultUnit: 'L' },
  { id: 'fresh_milk', label: 'Fresh Milk', defaultUnit: 'L' },
  { id: 'lentils', label: 'Lentils', defaultUnit: 'kg' },
  { id: 'chickpeas', label: 'Chickpeas', defaultUnit: 'kg' },
];

interface BasketDraftRow {
  id: string;
  productId: string;
  quantity: string;
  unit: string;
  preferredBrand: string;
  allowSubstitution: boolean;
}

export function ComparePage() {
  const { effectivePrefs, demoMode, t } = useAppState();
  const [mode, setMode] = useState<CompareMode>('basket');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [brand, setBrand] = useState('');
  const [packageFilter, setPackageFilter] = useState('');
  const [retailerId, setRetailerId] = useState('all');
  const [sourceTypeFilter, setSourceTypeFilter] = useState<'all' | 'retailer' | 'kiryana'>('all');

  const [retailers, setRetailers] = useState<BackendRetailerOut[]>([]);
  const [stores, setStores] = useState<BackendStoreOut[]>([]);
  const [retailPrices, setRetailPrices] = useState<BackendRetailPriceOut[]>([]);
  const [privateQuotations, setPrivateQuotations] = useState<BackendQuotationOut[]>([]);

  // Phase 6 Basket Builder state
  const [basketRows, setBasketRows] = useState<BasketDraftRow[]>([
    { id: 'b-1', productId: 'white_sugar', quantity: '2', unit: 'kg', preferredBrand: '', allowSubstitution: false },
    { id: 'b-2', productId: 'cooking_oil', quantity: '2', unit: 'kg', preferredBrand: '', allowSubstitution: false },
    { id: 'b-3', productId: 'vegetable_ghee', quantity: '1', unit: 'kg', preferredBrand: '', allowSubstitution: false },
  ]);
  const [shoppingMethod, setShoppingMethod] = useState<'IN_STORE' | 'DELIVERY' | 'MIXED'>('DELIVERY');
  const [maxStores, setMaxStores] = useState(2);
  const [tolerancePkr, setTolerancePkr] = useState('100');
  const [travelCostPkr, setTravelCostPkr] = useState('');
  const [deliveryCostPkr, setDeliveryCostPkr] = useState('');
  const [allowUnknownStock, setAllowUnknownStock] = useState(true);
  const [allowConditional, setAllowConditional] = useState(false);

  const [comparison, setComparison] = useState<BackendBasketComparisonResponse | null>(null);
  const [history, setHistory] = useState<BackendComparisonHistoryItem[]>([]);
  const [shoppingList, setShoppingList] = useState<BackendShoppingListOut | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedCity = effectivePrefs.cityId || 'lahore';

  useEffect(() => {
    if (demoMode) return;
    let active = true;
    Promise.all([
      api.fetchRetailers().catch(() => [] as BackendRetailerOut[]),
      api.fetchStores({ city_id: selectedCity }).catch(() => [] as BackendStoreOut[]),
      api
        .fetchRetailPrices({
          city_id: selectedCity,
          retailer_id: retailerId !== 'all' ? retailerId : undefined,
          category_id: category !== 'all' ? category : undefined,
          brand: brand.trim() || undefined,
          search: search.trim() || undefined,
          package_size: packageFilter.trim() || undefined,
        })
        .catch(() => [] as BackendRetailPriceOut[]),
      api.fetchQuotations('confirmed').catch(() => [] as BackendQuotationOut[]),
      api.fetchComparisonHistory().catch(() => [] as BackendComparisonHistoryItem[]),
    ]).then(([rets, sts, prices, quotes, hist]) => {
      if (!active) return;
      setRetailers(rets);
      setStores(sts);
      setRetailPrices(prices);
      setPrivateQuotations(quotes.filter((q) => q.city_id === selectedCity));
      setHistory(hist);
    });
    return () => {
      active = false;
    };
  }, [demoMode, selectedCity, retailerId, category, brand, search, packageFilter]);

  const handleImportRequirements = async () => {
    setError(null);
    try {
      const reqs = await api.fetchRequirements();
      const mapped = reqs
        .filter((r) => r.canonical_product_id)
        .map((r, idx) => ({
          id: `imp-${Date.now()}-${idx}`,
          productId: r.canonical_product_id as string,
          quantity: String(r.required_quantity),
          unit: r.unit,
          preferredBrand: '',
          allowSubstitution: false,
        }));
      if (mapped.length === 0) {
        setError('No household requirements with canonical products found to import.');
        return;
      }
      setBasketRows(mapped);
    } catch {
      setError('Could not import household requirements.');
    }
  };

  const handleRunComparison = async () => {
    const items = basketRows
      .filter((r) => r.productId && Number(r.quantity) > 0)
      .map((r) => ({
        product_id: r.productId,
        quantity: Number(r.quantity),
        unit: r.unit,
        preferred_brand: r.preferredBrand.trim() || null,
        allow_substitution: r.allowSubstitution,
      }));
    if (items.length === 0) {
      setError('Add at least one valid grocery item before comparing.');
      return;
    }
    setError(null);
    setShoppingList(null);
    setBusy(true);
    try {
      const res = await api.compareBaskets({
        city_id: selectedCity,
        items,
        maximum_stores: maxStores,
        shopping_method: shoppingMethod,
        convenience_tolerance_minor: Math.round((Number(tolerancePkr) || 0) * 100),
        default_travel_cost_minor:
          travelCostPkr.trim() !== '' ? Math.round(Number(travelCostPkr) * 100) : null,
        default_delivery_fee_minor:
          deliveryCostPkr.trim() !== '' ? Math.round(Number(deliveryCostPkr) * 100) : null,
        allow_unknown_stock: allowUnknownStock,
        allow_conditional_offers: allowConditional,
      });
      setComparison(res);
      const hist = await api.fetchComparisonHistory().catch(() => history);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Basket comparison failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRefreshComparison = async (id: string) => {
    setError(null);
    setBusy(true);
    try {
      const refreshed = await api.refreshComparison(id);
      setComparison(refreshed);
      setShoppingList(null);
      const hist = await api.fetchComparisonHistory().catch(() => history);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Refresh failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateList = async (strategy: 'single_store' | 'multi_store' | 'balanced') => {
    if (!comparison) return;
    setError(null);
    try {
      const list = await api.generateShoppingList(comparison.comparison_id, strategy);
      setShoppingList(list);
      setCopied(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate shopping list.');
    }
  };

  const handleCopyList = async () => {
    if (!shoppingList) return;
    try {
      await navigator.clipboard.writeText(shoppingList.copyable_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 3000);
    } catch {
      setCopied(false);
    }
  };

  const filteredDemoOffers = useMemo(() => {
    if (!demoMode) return [];
    return DEMO_MART_OFFERS.filter((o) => {
      if (search && !o.productName.toLowerCase().includes(search.toLowerCase())) return false;
      if (category !== 'all' && o.category !== category) return false;
      if (brand && !o.brand.toLowerCase().includes(brand.toLowerCase())) return false;
      return true;
    });
  }, [demoMode, search, category, brand]);

  const filteredBaskets = useMemo(() => {
    if (!demoMode) return [];
    if (mode === 'single_store') return DEMO_BASKET_OPTIONS.filter((b) => b.mode === 'single_store');
    if (mode === 'multi_store') return DEMO_BASKET_OPTIONS.filter((b) => b.mode === 'multi_store');
    return DEMO_BASKET_OPTIONS;
  }, [demoMode, mode]);

  const confirmedPrivateItems = useMemo(() => {
    if (demoMode || sourceTypeFilter === 'retailer') return [];
    return privateQuotations.flatMap((q) =>
      q.items
        .filter((it) => it.normalized_unit_price != null)
        .map((it) => ({ quotation: q, item: it }))
    );
  }, [demoMode, privateQuotations, sourceTypeFilter]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.compareTitle}
        subtitle={t.pages.compareSubtitle}
        actions={<CitySelector id="compare-city-selector" compact />}
      />

      {/* Mode Tabs */}
      <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
        <div
          role="tablist"
          aria-label="Comparison modes"
          className="flex flex-wrap gap-1.5"
        >
          {(
            [
              { id: 'basket', label: 'Basket Optimizer' },
              { id: 'individual', label: 'Individual Offers' },
              { id: 'directory', label: 'Retailer Directory' },
              { id: 'single_store', label: 'Single-Store' },
              { id: 'multi_store', label: 'Multi-Store' },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={mode === tab.id}
              onClick={() => setMode(tab.id)}
              className={`min-h-10 rounded-lg px-3.5 py-1.5 text-xs font-semibold ${
                mode === tab.id
                  ? 'bg-[#14532D] text-white'
                  : 'border border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {mode === 'individual' && (
          <div className="grid gap-2.5 pt-2 sm:grid-cols-2 lg:grid-cols-6">
            <div className="relative">
              <Search
                className="pointer-events-none absolute start-3 top-3.5 h-4 w-4 text-[#64748B]"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search products"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search products..."
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] py-2 ps-9 pe-3 text-sm"
              />
            </div>
            <select
              aria-label="Category filter"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            >
              <option value="all">All categories</option>
              <option value="oil_ghee">Cooking Oil & Ghee</option>
              <option value="sugar_sweeteners">Sugar & Sweeteners</option>
              <option value="flour_grains">Flour & Grains</option>
              <option value="rice">Rice</option>
              <option value="eggs">Eggs</option>
              <option value="household_essentials">Tea & Essentials</option>
            </select>
            <input
              type="text"
              aria-label="Brand filter"
              value={brand}
              onChange={(e) => setBrand(e.target.value)}
              placeholder="Brand (e.g. Dalda)"
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            />
            <input
              type="text"
              aria-label="Package size filter"
              value={packageFilter}
              onChange={(e) => setPackageFilter(e.target.value)}
              placeholder="Package (e.g. 1kg)"
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            />
            <select
              aria-label="Retailer filter"
              value={retailerId}
              onChange={(e) => setRetailerId(e.target.value)}
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            >
              <option value="all">All retailers</option>
              {retailers.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Source type filter"
              value={sourceTypeFilter}
              onChange={(e) =>
                setSourceTypeFilter(e.target.value as 'all' | 'retailer' | 'kiryana')
              }
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            >
              <option value="all">All price sources</option>
              <option value="retailer">Retailer Advertised</option>
              <option value="kiryana">My Kiryana Quotations</option>
            </select>
          </div>
        )}
      </section>

      {demoMode ? (
        mode === 'individual' || mode === 'directory' ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {filteredDemoOffers.map((offer) => (
              <ProductCard key={offer.id} offer={offer} />
            ))}
          </div>
        ) : (
          <PriceComparisonTable baskets={filteredBaskets} />
        )
      ) : mode === 'directory' ? (
        <div className="space-y-5">
          <section className="space-y-3">
            <h2 className="flex items-center gap-2 text-base font-semibold text-[#0F172A]">
              <Building2 className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
              Audited Retailers Directory
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {retailers.map((r) => (
                <RetailerCard key={r.id} retailer={r} />
              ))}
            </div>
          </section>
          <section className="space-y-3">
            <h2 className="text-base font-semibold text-[#0F172A]">
              Verified Stores & Delivery Coverage ({selectedCity})
            </h2>
            {stores.length === 0 ? (
              <EmptyState
                title={`No verified retailer branches for ${selectedCity}`}
                description="Rashan360 never substitutes Lahore branch prices as verified prices for another city."
              />
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {stores.map((s) => (
                  <StoreCard key={s.id} store={s} />
                ))}
              </div>
            )}
          </section>
        </div>
      ) : mode === 'individual' ? (
        <div className="space-y-5">
          {sourceTypeFilter !== 'kiryana' && (
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[#0F172A]">
                  Retailer Advertised Offers ({selectedCity}) — {retailPrices.length}
                </h2>
                <DataSourceBadge sourceType="retailer_advertised" />
              </div>
              {retailPrices.length === 0 ? (
                <EmptyState
                  title={`No verified retailer offers loaded for ${selectedCity}`}
                  description="Switch to Lahore or add local shop rates in Kiryana Connect."
                />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {retailPrices.map((item) => (
                    <RetailPriceCard key={item.id} item={item} />
                  ))}
                </div>
              )}
            </section>
          )}
          {confirmedPrivateItems.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-base font-semibold text-[#0F172A]">
                Your Confirmed Private Kiryana Quotations ({selectedCity})
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {confirmedPrivateItems.map(({ quotation, item }) => (
                  <article
                    key={item.id}
                    className="rounded-2xl border border-amber-200 bg-white p-4 text-xs"
                  >
                    <DataSourceBadge sourceType="user_reported_quotation" />
                    <h3 className="mt-2 text-sm font-semibold text-[#0F172A]">
                      {item.original_product_name}
                    </h3>
                    <p className="text-[#64748B]">
                      {quotation.shop_label} · PKR {item.line_total_pkr} ({item.quantity}{' '}
                      {item.unit})
                    </p>
                  </article>
                ))}
              </div>
            </section>
          )}
        </div>
      ) : (
        /* PHASE 6 LIVE BASKET OPTIMIZER */
        <div className="space-y-6">
          <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#0F172A]">
                  Deterministic Basket Builder ({selectedCity})
                </h2>
                <p className="text-xs text-[#64748B]">
                  Compares verified retailer prices and your confirmed private Kiryana
                  quotations using exact whole-package optimization.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void handleImportRequirements()}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Import Household List
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setBasketRows((prev) => [
                      ...prev,
                      {
                        id: `b-${Date.now()}`,
                        productId: 'white_sugar',
                        quantity: '1',
                        unit: 'kg',
                        preferredBrand: '',
                        allowSubstitution: false,
                      },
                    ])
                  }
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  Add Product
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {basketRows.map((row) => (
                <div
                  key={row.id}
                  className="grid gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:grid-cols-2 lg:grid-cols-5"
                >
                  <select
                    aria-label="Basket product"
                    value={row.productId}
                    onChange={(e) => {
                      const opt = CANONICAL_OPTIONS.find((o) => o.id === e.target.value);
                      setBasketRows((prev) =>
                        prev.map((r) =>
                          r.id === row.id
                            ? {
                                ...r,
                                productId: e.target.value,
                                unit: opt?.defaultUnit ?? r.unit,
                              }
                            : r
                        )
                      );
                    }}
                    className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                  >
                    {CANONICAL_OPTIONS.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.label}
                      </option>
                    ))}
                  </select>

                  <input
                    type="number"
                    aria-label="Required quantity"
                    min="0.1"
                    step="any"
                    value={row.quantity}
                    onChange={(e) =>
                      setBasketRows((prev) =>
                        prev.map((r) => (r.id === row.id ? { ...r, quantity: e.target.value } : r))
                      )
                    }
                    className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                  />

                  <select
                    aria-label="Required unit"
                    value={row.unit}
                    onChange={(e) =>
                      setBasketRows((prev) =>
                        prev.map((r) => (r.id === row.id ? { ...r, unit: e.target.value } : r))
                      )
                    }
                    className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                  >
                    <option value="kg">kg</option>
                    <option value="g">g</option>
                    <option value="L">L</option>
                    <option value="mL">mL</option>
                    <option value="dozen">dozen</option>
                    <option value="unit">unit</option>
                  </select>

                  <input
                    type="text"
                    aria-label="Preferred brand"
                    value={row.preferredBrand}
                    onChange={(e) =>
                      setBasketRows((prev) =>
                        prev.map((r) =>
                          r.id === row.id ? { ...r, preferredBrand: e.target.value } : r
                        )
                      )
                    }
                    placeholder="Brand (optional)"
                    className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                  />

                  <button
                    type="button"
                    onClick={() => setBasketRows((prev) => prev.filter((r) => r.id !== row.id))}
                    className="inline-flex min-h-10 items-center justify-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 text-xs font-medium text-[#DC2626] hover:bg-red-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Remove
                  </button>
                </div>
              ))}
            </div>

            {/* Shopping Preferences & Additional Costs */}
            <div className="grid gap-3 border-t border-[#E2E8F0] pt-4 sm:grid-cols-2 lg:grid-cols-5">
              <label className="space-y-1 text-xs font-medium text-[#475569]">
                <span>Shopping Method</span>
                <select
                  value={shoppingMethod}
                  onChange={(e) =>
                    setShoppingMethod(e.target.value as 'IN_STORE' | 'DELIVERY' | 'MIXED')
                  }
                  className="min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs text-[#0F172A]"
                >
                  <option value="DELIVERY">Delivery</option>
                  <option value="IN_STORE">In-Store</option>
                  <option value="MIXED">Mixed</option>
                </select>
              </label>

              <label className="space-y-1 text-xs font-medium text-[#475569]">
                <span>Max Stores</span>
                <select
                  value={maxStores}
                  onChange={(e) => setMaxStores(Number(e.target.value))}
                  className="min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs text-[#0F172A]"
                >
                  {[1, 2, 3, 4].map((n) => (
                    <option key={n} value={n}>
                      Up to {n} store{n === 1 ? '' : 's'}
                    </option>
                  ))}
                </select>
              </label>

              <label className="space-y-1 text-xs font-medium text-[#475569]">
                <span>Convenience Tolerance (PKR)</span>
                <input
                  type="number"
                  min="0"
                  value={tolerancePkr}
                  onChange={(e) => setTolerancePkr(e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs text-[#0F172A]"
                />
              </label>

              <label className="space-y-1 text-xs font-medium text-[#475569]">
                <span>Travel Cost / Store (PKR, blank = unknown)</span>
                <input
                  type="number"
                  min="0"
                  placeholder="Unknown"
                  value={travelCostPkr}
                  onChange={(e) => setTravelCostPkr(e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs text-[#0F172A]"
                />
              </label>

              <label className="space-y-1 text-xs font-medium text-[#475569]">
                <span>Delivery Fee Fallback (PKR, blank = unknown)</span>
                <input
                  type="number"
                  min="0"
                  placeholder="Unknown"
                  value={deliveryCostPkr}
                  onChange={(e) => setDeliveryCostPkr(e.target.value)}
                  className="min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs text-[#0F172A]"
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <div className="flex flex-wrap gap-4 text-xs text-[#475569]">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={allowUnknownStock}
                    onChange={(e) => setAllowUnknownStock(e.target.checked)}
                    className="h-4 w-4 accent-[#14532D]"
                  />
                  Allow unknown stock (labeled)
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={allowConditional}
                    onChange={(e) => setAllowConditional(e.target.checked)}
                    className="h-4 w-4 accent-[#14532D]"
                  />
                  Include conditional offers
                </label>
              </div>

              <button
                type="button"
                disabled={busy}
                onClick={() => void handleRunComparison()}
                className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-5 py-2 text-sm font-semibold text-white hover:bg-[#166534] disabled:opacity-60"
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                {busy ? 'Optimizing Basket...' : 'Run Basket Comparison'}
              </button>
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#DC2626]"
              >
                {error}
              </p>
            )}
          </section>

          {/* Strategy Comparison Results */}
          {comparison && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-[#0F172A]">
                  Shopping Strategy Comparison ({comparison.city_id})
                </h2>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRefreshComparison(comparison.comparison_id)}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Refresh Snapshot
                </button>
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <StrategyComparisonCard
                  title="Single Store"
                  subtitle="One-shop convenience"
                  result={comparison.single_store}
                  isRecommended={comparison.recommended_strategy === 'single_store'}
                  onGenerateList={(s) => void handleGenerateList(s)}
                />
                <StrategyComparisonCard
                  title="Multi-Store"
                  subtitle="Lowest calculated cost within store limit"
                  result={comparison.multi_store}
                  isRecommended={comparison.recommended_strategy === 'multi_store'}
                  onGenerateList={(s) => void handleGenerateList(s)}
                />
                <StrategyComparisonCard
                  title="Balanced Strategy"
                  subtitle="Convenience-aware recommendation"
                  result={comparison.balanced}
                  isRecommended={comparison.recommended_strategy === 'balanced'}
                  onGenerateList={(s) => void handleGenerateList(s)}
                />
              </div>

              {comparison.pbs_reference_basket && (
                <PbsBenchmarkCard refBasket={comparison.pbs_reference_basket} />
              )}

              {shoppingList && (
                <ShoppingListPreview
                  list={shoppingList}
                  onCopy={() => void handleCopyList()}
                  copied={copied}
                />
              )}
            </div>
          )}

          {/* Saved Comparison History */}
          {history.length > 0 && (
            <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[#0F172A]">
                <History className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
                Saved Comparison Snapshots ({history.length})
              </h2>
              <div className="divide-y divide-[#E2E8F0]">
                {history.slice(0, 5).map((h) => (
                  <div
                    key={h.comparison_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div>
                      <p className="font-medium text-[#0F172A]">
                        {h.city_id} · {h.item_count} item(s) ·{' '}
                        {h.estimated_total_minor != null
                          ? `PKR ${(h.estimated_total_minor / 100).toFixed(2)}`
                          : 'Subtotal / Incomplete'}
                      </p>
                      <p className="text-[11px] text-[#64748B]">
                        Snapshot: {h.created_at.slice(0, 19).replace('T', ' ')} · Freshness:{' '}
                        {h.data_freshness}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        const loaded = await api.fetchComparison(h.comparison_id);
                        setComparison(loaded);
                        setShoppingList(null);
                      }}
                      className="rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-xs font-semibold text-[#14532D] hover:bg-[#DCFCE7]/40"
                    >
                      Open Snapshot
                    </button>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
