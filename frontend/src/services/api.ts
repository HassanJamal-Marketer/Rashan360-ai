import type {
  ApiErrorEnvelope,
  BackendBudget,
  BackendCity,
  BackendDataStatus,
  BackendHousehold,
  BackendPurchaseOut,
  BackendReceiptOut,
  HealthResponse,
  LatestOfficialPrice,
  OfficialHistoryPoint,
  VersionResponse,
} from '../types/system';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = 'api_error') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';

function readCsrfCookie(): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie
    .split(';')
    .map((c) => c.trim())
    .find((c) => c.startsWith('rashan360_csrf='));
  return match ? decodeURIComponent(match.slice('rashan360_csrf='.length)) : null;
}

async function requestJson<T>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
    body?: unknown;
    signal?: AbortSignal;
  } = {}
): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };

  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  if (method !== 'GET') {
    const csrf = readCsrfCookie();
    if (csrf) {
      headers['X-CSRF-Token'] = csrf;
    }
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    credentials: 'include',
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = 'http_error';
    try {
      const data = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (data.error?.message) {
        message = data.error.message;
      }
      if (data.error?.code) {
        code = data.error.code;
      }
    } catch {
      // Fallback to default HTTP error message when response body is not JSON.
    }
    throw new ApiError(message, response.status, code);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function requestMultipart<T>(
  path: string,
  formData: FormData,
  signal?: AbortSignal
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  const csrf = readCsrfCookie();
  if (csrf) {
    headers['X-CSRF-Token'] = csrf;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers,
    credentials: 'include',
    body: formData,
    signal,
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = 'http_error';
    try {
      const data = (await response.json()) as Partial<ApiErrorEnvelope> & { detail?: string };
      if (data.error?.message) {
        message = data.error.message;
      } else if (typeof data.detail === 'string') {
        message = data.detail;
      }
      if (data.error?.code) {
        code = data.error.code;
      }
    } catch {
      // Fallback
    }
    throw new ApiError(message, response.status, code);
  }
  return (await response.json()) as T;
}

export const systemApi = {
  getHealth: (signal?: AbortSignal) =>
    requestJson<HealthResponse>('/api/v1/health', { signal }),
  getVersion: (signal?: AbortSignal) =>
    requestJson<VersionResponse>('/api/v1/version', { signal }),
};

export const catalogApi = {
  listCities: (signal?: AbortSignal) =>
    requestJson<BackendCity[]>('/api/v1/cities', { signal }),
  getDataStatus: (signal?: AbortSignal) =>
    requestJson<BackendDataStatus>('/api/v1/data-status', { signal }),
};

export const pricesApi = {
  getLatest: (
    params: { city_id?: string; category_id?: string; q?: string },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams();
    if (params.city_id) qs.set('city_id', params.city_id);
    if (params.category_id && params.category_id !== 'all') {
      qs.set('category_id', params.category_id);
    }
    if (params.q && params.q.trim()) qs.set('q', params.q.trim());
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return requestJson<LatestOfficialPrice[]>(`/api/v1/prices/latest${suffix}`, {
      signal,
    });
  },
  getHistory: (
    params: { city_id: string; product_id: string; price_kind?: string },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams({
      city_id: params.city_id,
      product_id: params.product_id,
      price_kind: params.price_kind ?? 'PBS_AVERAGE',
    });
    return requestJson<OfficialHistoryPoint[]>(
      `/api/v1/prices/history?${qs.toString()}`,
      { signal }
    );
  },
};

export const householdApi = {
  getHousehold: (signal?: AbortSignal) =>
    requestJson<BackendHousehold>('/api/v1/household', { signal }),
  updateHousehold: (payload: Partial<BackendHousehold>) =>
    requestJson<BackendHousehold>('/api/v1/household', {
      method: 'PUT',
      body: payload,
    }),
  getBudget: (signal?: AbortSignal) =>
    requestJson<BackendBudget | null>('/api/v1/budget', { signal }),
  createBudget: (payload: {
    reset_date: string;
    allocated_budget_minor: number;
    opening_spending_minor: number;
  }) =>
    requestJson<BackendBudget>('/api/v1/budget', {
      method: 'POST',
      body: payload,
    }),
  createPantryItem: (payload: {
    original_product_name: string;
    available_quantity: number;
    unit: string;
    notes?: string;
  }) =>
    requestJson('/api/v1/pantry', {
      method: 'POST',
      body: payload,
    }),
  createRequirement: (payload: {
    original_product_name: string;
    required_quantity: number;
    unit: string;
    priority: 'essential' | 'optional';
    substitution_allowed: boolean;
  }) =>
    requestJson('/api/v1/requirements', {
      method: 'POST',
      body: payload,
    }),
  createQuotation: (payload: {
    shop_label: string;
    neighborhood?: string;
    city_id: string;
    quotation_date: string;
    source_type: string;
    sharing_consent_status: 'private' | 'opted_in_anonymized';
    items: {
      original_product_name: string;
      quantity: number;
      unit: string;
      quoted_price_minor: number;
    }[];
  }) =>
    requestJson<BackendQuotationOut>('/api/v1/quotations', {
      method: 'POST',
      body: payload,
    }),
  createReceipt: (payload: {
    store_label: string;
    city_id: string;
    receipt_date: string;
    grand_total_minor: number;
    items: {
      original_product_name: string;
      quantity: number;
      unit: string;
      unit_price_minor: number;
      line_total_minor: number;
      discount_minor: number;
      tax_minor: number;
    }[];
  }) =>
    requestJson<BackendReceiptOut>('/api/v1/receipts', {
      method: 'POST',
      body: payload,
    }),
  confirmPurchase: (payload: {
    optional_receipt_id?: string;
    confirmed_total_minor: number;
    idempotency_key: string;
  }) =>
    requestJson<BackendPurchaseOut>('/api/v1/purchases', {
      method: 'POST',
      body: payload,
    }),
  deleteHouseholdData: () =>
    requestJson<{ status: string; message: string }>('/api/v1/household/data', {
      method: 'DELETE',
    }),
};

export const api = {
  // --- Phase 5: Retailers & Retail Prices (Public) ---
  fetchRetailers: (cityId?: string) =>
    requestJson<BackendRetailerOut[]>(
      cityId ? `/api/v1/retailers?city_id=${encodeURIComponent(cityId)}` : '/api/v1/retailers'
    ),
  fetchStores: (params?: { city_id?: string; retailer_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.city_id) qs.set('city_id', params.city_id);
    if (params?.retailer_id) qs.set('retailer_id', params.retailer_id);
    const q = qs.toString();
    return requestJson<BackendStoreOut[]>(`/api/v1/stores${q ? `?${q}` : ''}`);
  },
  fetchRetailPrices: (params?: {
    city_id?: string;
    retailer_id?: string;
    category_id?: string;
    brand?: string;
    search?: string;
    package_size?: string;
    location_scope?: string;
    availability?: string;
    active_only?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.city_id) qs.set('city_id', params.city_id);
    if (params?.retailer_id) qs.set('retailer_id', params.retailer_id);
    if (params?.category_id) qs.set('category_id', params.category_id);
    if (params?.brand) qs.set('brand', params.brand);
    if (params?.search) qs.set('search', params.search);
    if (params?.package_size) qs.set('package_size', params.package_size);
    if (params?.location_scope) qs.set('location_scope', params.location_scope);
    if (params?.availability) qs.set('availability', params.availability);
    if (params?.active_only) qs.set('active_only', 'true');
    const q = qs.toString();
    return requestJson<BackendRetailPriceOut[]>(`/api/v1/retail-prices${q ? `?${q}` : ''}`);
  },
  fetchRetailerStatus: () => requestJson<BackendRetailStatusOut>('/api/v1/retailer-status'),

  // --- Phase 5: Kiryana Connect Quotations (Private Session-Scoped) ---
  fetchQuotations: (reviewStatus?: string) =>
    requestJson<BackendQuotationOut[]>(
      reviewStatus
        ? `/api/v1/quotations?review_status=${encodeURIComponent(reviewStatus)}`
        : '/api/v1/quotations'
    ),
  parseQuotationText: (text: string) =>
    requestJson<BackendParsedQuotationCandidate[]>('/api/v1/quotations/parse-text', {
      method: 'POST',
      body: { text },
    }),
  createQuotation: (payload: BackendQuotationCreateIn) =>
    requestJson<BackendQuotationOut>('/api/v1/quotations', {
      method: 'POST',
      body: payload,
    }),
  updateQuotation: (id: string, payload: Partial<BackendQuotationCreateIn>) =>
    requestJson<BackendQuotationOut>(`/api/v1/quotations/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: payload,
    }),
  confirmQuotation: (id: string) =>
    requestJson<BackendQuotationOut>(`/api/v1/quotations/${encodeURIComponent(id)}/confirm`, {
      method: 'POST',
    }),
  archiveQuotation: (id: string) =>
    requestJson<BackendQuotationOut>(`/api/v1/quotations/${encodeURIComponent(id)}/archive`, {
      method: 'POST',
    }),
  deleteQuotation: (id: string) =>
    requestJson<void>(`/api/v1/quotations/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),
  fetchQuotationPrices: (id: string) =>
    requestJson<BackendQuotationPriceOut[]>(`/api/v1/quotations/${encodeURIComponent(id)}/prices`),

  // --- Phase 6: MartCompare Basket Optimization ---
  fetchRequirements: () =>
    requestJson<
      {
        id: string;
        original_product_name: string;
        canonical_product_id: string | null;
        required_quantity: string;
        unit: string;
      }[]
    >('/api/v1/requirements'),
  compareBaskets: (payload: BackendBasketComparisonRequest) =>
    requestJson<BackendBasketComparisonResponse>('/api/v1/compare/baskets', {
      method: 'POST',
      body: payload,
    }),
  fetchComparisonHistory: () =>
    requestJson<BackendComparisonHistoryItem[]>('/api/v1/compare/history'),
  fetchComparison: (comparisonId: string) =>
    requestJson<BackendBasketComparisonResponse>(
      `/api/v1/compare/${encodeURIComponent(comparisonId)}`
    ),
  refreshComparison: (comparisonId: string) =>
    requestJson<BackendBasketComparisonResponse>(
      `/api/v1/compare/${encodeURIComponent(comparisonId)}/refresh`,
      { method: 'POST' }
    ),
  generateShoppingList: (
    comparisonId: string,
    strategy: 'single_store' | 'multi_store' | 'balanced'
  ) =>
    requestJson<BackendShoppingListOut>(
      `/api/v1/compare/${encodeURIComponent(comparisonId)}/shopping-list`,
      { method: 'POST', body: { strategy } }
    ),

  // --- Phase 7: Rashan Rescue Planner ---
  fetchPlannerState: () => requestJson<BackendPlannerStateOut>('/api/v1/planner/state'),
  optimizeRescuePlan: (payload: BackendRescueOptimizeRequest) =>
    requestJson<BackendRescuePlanResponse>('/api/v1/planner/optimize', {
      method: 'POST',
      body: payload,
    }),
  fetchActivePlan: () => requestJson<BackendRescuePlanResponse | null>('/api/v1/planner/active'),
  fetchPlanHistory: () => requestJson<BackendPlanHistoryItem[]>('/api/v1/planner/history'),
  confirmRescuePlan: (planId: string, expectedVersionId?: string) =>
    requestJson<BackendRescuePlanResponse>(
      `/api/v1/planner/${encodeURIComponent(planId)}/confirm`,
      { method: 'POST', body: { expected_version_id: expectedVersionId ?? null } }
    ),
  cancelRescuePlan: (planId: string) =>
    requestJson<BackendRescuePlanResponse>(
      `/api/v1/planner/${encodeURIComponent(planId)}/cancel`,
      { method: 'POST' }
    ),
  generatePlanShoppingList: (planId: string) =>
    requestJson<BackendShoppingListOut>(
      `/api/v1/planner/${encodeURIComponent(planId)}/shopping-list`,
      { method: 'POST' }
    ),
};

export interface BackendRetailerOut {
  id: string;
  name: string;
  retailer_type: string;
  website_url: string | null;
  access_policy_status: string;
  verification_status: string;
  store_count: number;
  observation_count: number;
}

export interface BackendStoreOut {
  id: string;
  retailer_id: string;
  retailer_name: string;
  city_id: string;
  city_name: string;
  branch_name: string;
  public_address: string | null;
  delivery_coverage: string | null;
  official_branch_reference: string | null;
  delivery_fee_minor: number | null;
  minimum_order_minor: number | null;
  free_delivery_threshold_minor: number | null;
  location_verification_status: string;
  last_verified_at: string | null;
}

export interface BackendRetailPriceOut {
  id: string;
  retailer_id: string | null;
  retailer_name: string;
  store_id: string | null;
  store_name: string | null;
  retailer_product_id: string | null;
  original_product_name: string;
  canonical_product_id: string;
  canonical_product_name: string;
  category_id: string;
  brand_name: string | null;
  city_id: string;
  city_name: string;
  location_scope: string;
  price_kind: string;
  amount_minor: number;
  amount_pkr: string;
  regular_amount_minor: number | null;
  regular_amount_pkr: string | null;
  promo_amount_minor: number | null;
  promo_amount_pkr: string | null;
  currency: string;
  original_package_quantity: string;
  original_package_unit: string;
  package_count: number;
  normalized_quantity: string;
  normalized_unit: string;
  normalized_unit_price: string;
  availability_status: string;
  observation_date: string;
  validity_start: string | null;
  validity_end: string | null;
  offer_conditions: string | null;
  is_promotional: boolean;
  is_offer_active: boolean;
  is_offer_expired: boolean;
  is_offer_conditional: boolean;
  discount_percentage: string | null;
  eligibility_note: string;
  product_url: string | null;
  source_reference: string | null;
  verification_status: string;
  freshness_status: string;
  delivery_fee_minor: number | null;
  free_delivery_threshold_minor: number | null;
}

export interface BackendRetailStatusOut {
  connected_retailers: number;
  total_directory_retailers: number;
  verified_stores: number;
  total_retail_observations: number;
  covered_cities: string[];
  latest_observation_date: string | null;
  last_successful_import_at: string | null;
  last_run_status: string | null;
  freshness_status: string;
}

export interface BackendParsedQuotationCandidate {
  original_line: string;
  product_name: string;
  quantity: string | null;
  unit: string | null;
  quoted_price_pkr: string | null;
  price_basis: 'TOTAL_FOR_QUANTITY' | 'PRICE_PER_UNIT' | 'UNKNOWN';
  canonical_product_id: string | null;
  canonical_product_name: string | null;
  match_classification: string;
  normalized_quantity: string | null;
  normalized_unit: string | null;
  normalized_unit_price: string | null;
  missing_fields: string[];
  needs_clarification: boolean;
  clarification_reason: string | null;
}

export interface BackendQuotationItemIn {
  original_product_name: string;
  brand_name?: string | null;
  canonical_product_id?: string | null;
  quantity: number;
  unit: string;
  quoted_price_minor: number;
  price_basis: 'TOTAL_FOR_QUANTITY' | 'PRICE_PER_UNIT' | 'UNKNOWN';
  notes?: string | null;
}

export interface BackendQuotationCreateIn {
  shop_label: string;
  city_id: string;
  neighborhood?: string | null;
  quotation_date: string;
  validity_end?: string | null;
  source_type:
  | 'manual_entry'
  | 'shop_price_board'
  | 'handwritten_quotation'
  | 'whatsapp_quotation'
  | 'other';
  sharing_consent_status: 'private' | 'opted_in_anonymized';
  notes?: string | null;
  items: BackendQuotationItemIn[];
}

export interface BackendQuotationItemOut {
  id: string;
  original_product_name: string;
  brand_name: string | null;
  canonical_product_id: string | null;
  canonical_product_name: string | null;
  quantity: string;
  unit: string;
  quoted_price_minor: number;
  quoted_price_pkr: string;
  price_basis: 'TOTAL_FOR_QUANTITY' | 'PRICE_PER_UNIT' | 'UNKNOWN';
  line_total_minor: number;
  line_total_pkr: string;
  normalized_quantity: string | null;
  normalized_unit: string | null;
  normalized_unit_price: string | null;
  match_classification: string;
  needs_clarification: boolean;
  clarification_reason: string | null;
  confirmation_status: string;
  notes: string | null;
}

export interface BackendQuotationOut {
  id: string;
  shop_label: string;
  neighborhood: string | null;
  city_id: string;
  quotation_date: string;
  validity_end: string | null;
  validity_status: string;
  validity_label: string;
  validity_note: string;
  source_type: string;
  review_status: string;
  sharing_consent_status: string;
  confirmed_at: string | null;
  total_minor: number;
  total_pkr: string;
  needs_clarification_count: number;
  notes: string | null;
  items: BackendQuotationItemOut[];
}

export interface BackendQuotationPriceOut {
  id: string;
  canonical_product_id: string;
  canonical_product_name: string;
  original_product_name: string | null;
  shop_label: string;
  city_id: string;
  price_kind: string;
  amount_minor: number;
  amount_pkr: string;
  original_package_quantity: string;
  original_package_unit: string;
  normalized_quantity: string;
  normalized_unit: string;
  normalized_unit_price: string;
  observation_date: string;
  validity_end: string | null;
  verification_status: string;
}

export interface BackendBasketItemRequest {
  product_id: string;
  quantity: number;
  unit: string;
  preferred_brand?: string | null;
  allow_substitution?: boolean;
}

export interface BackendBasketComparisonRequest {
  city_id: string;
  items: BackendBasketItemRequest[];
  maximum_stores: number;
  shopping_method: 'IN_STORE' | 'DELIVERY' | 'MIXED';
  convenience_tolerance_minor: number;
  default_travel_cost_minor?: number | null;
  default_delivery_fee_minor?: number | null;
  allow_unknown_stock?: boolean;
  allow_conditional_offers?: boolean;
  max_data_age_days?: number;
}

export interface BackendPackageAllocation {
  observation_id: string;
  store_key: string;
  store_name: string;
  retailer_name: string;
  canonical_product_id: string;
  original_product_name: string;
  brand_name: string | null;
  source_type: string;
  source_reference: string | null;
  product_url: string | null;
  observation_date: string;
  location_scope: string;
  availability_status: string;
  offer_conditions: string | null;
  is_conditional: boolean;
  package_quantity: string;
  package_unit: string;
  package_count: number;
  purchased_quantity: string;
  package_price_minor: number;
  total_cost_minor: number;
  normalized_unit_price: string;
  normalized_unit: string;
}

export interface BackendStoreCostBreakdown {
  store_key: string;
  store_name: string;
  retailer_name: string;
  product_subtotal_minor: number;
  travel_cost_minor: number | null;
  delivery_fee_minor: number | null;
  free_delivery_applied: boolean;
  minimum_order_minor: number | null;
  minimum_order_met: boolean;
  additional_costs_minor: number | null;
  unknown_cost_fields: string[];
  estimated_store_total_minor: number | null;
  allocations: BackendPackageAllocation[];
}

export interface BackendStrategyResult {
  strategy: 'single_store' | 'multi_store' | 'balanced';
  solver_status: string;
  cost_completeness: string;
  coverage: {
    requested_line_count: number;
    fulfilled_line_count: number;
    missing_line_count: number;
    line_coverage_percentage: string;
    is_complete_basket: boolean;
  };
  store_count: number;
  stores: BackendStoreCostBreakdown[];
  product_subtotal_minor: number;
  additional_costs_minor: number | null;
  estimated_total_minor: number | null;
  total_excess_units_by_dim: Record<string, string>;
  missing_products: {
    product_id: string;
    required_quantity: string;
    required_unit: string;
    reason: string;
    reason_codes: string[];
  }[];
  conditional_offer_count: number;
  unknown_cost_fields: string[];
  warnings: string[];
  savings_vs_baseline: {
    baseline_label: string;
    estimated_savings_minor: number;
    estimated_savings_pkr: string;
    savings_percentage: string | null;
    is_comparable: boolean;
    note: string;
  } | null;
  explanation: string;
}

export interface BackendBasketComparisonResponse {
  comparison_id: string;
  created_at: string;
  city_id: string;
  data_freshness: string;
  request_snapshot: BackendBasketComparisonRequest;
  price_observation_ids: string[];
  single_store: BackendStrategyResult;
  single_store_alternatives: BackendStrategyResult[];
  multi_store: BackendStrategyResult;
  balanced: BackendStrategyResult;
  pbs_reference_basket: {
    label: string;
    disclaimer: string;
    city_id: string;
    covered_line_count: number;
    requested_line_count: number;
    estimated_reference_total_minor: number | null;
  } | null;
  excluded_offer_summary: Record<string, number>;
  recommended_strategy: 'single_store' | 'multi_store' | 'balanced' | null;
}

export interface BackendComparisonHistoryItem {
  comparison_id: string;
  city_id: string;
  selected_strategy: string | null;
  data_freshness: string;
  item_count: number;
  estimated_total_minor: number | null;
  created_at: string;
}

export interface BackendShoppingListOut {
  comparison_id: string;
  strategy: string;
  city_id: string;
  generated_at: string;
  store_groups: {
    store_key: string;
    store_name: string;
    retailer_name: string;
    location_note: string;
    items: BackendPackageAllocation[];
    product_subtotal_minor: number;
    additional_costs_minor: number | null;
    estimated_store_total_minor: number | null;
    unknown_cost_fields: string[];
  }[];
  product_subtotal_minor: number;
  additional_costs_minor: number | null;
  estimated_total_minor: number | null;
  missing_products: {
    product_id: string;
    required_quantity: string;
    required_unit: string;
    reason: string;
  }[];
  warnings: string[];
  copyable_text: string;
}

export interface BackendRescueOptimizeRequest {
  city_id: string;
  household_size: number;
  budget: {
    allocated_budget_minor: number;
    opening_spending_minor: number;
    confirmed_adjustments_minor?: number;
    confirmed_purchases_minor?: number;
    reset_date?: string | null;
    custom_planning_days?: number | null;
    reserve: {
      mode: 'none' | 'fixed_pkr' | 'percentage';
      fixed_minor: number;
      percentage: number;
    };
  };
  pantry: {
    product_id: string;
    available_quantity: number;
    unit: string;
    expiry_date?: string | null;
    usability_confirmed?: boolean;
  }[];
  requirements: {
    product_id: string;
    target_quantity: number;
    min_quantity?: number | null;
    unit: string;
    priority: 'ESSENTIAL' | 'IMPORTANT' | 'OPTIONAL';
    priority_order?: number;
    preferred_brand?: string | null;
    allow_substitution?: boolean;
  }[];
  maximum_stores: number;
  shopping_method: 'IN_STORE' | 'DELIVERY' | 'MIXED';
  default_travel_cost_minor?: number | null;
  default_delivery_fee_minor?: number | null;
}

export interface BackendRescuePlanResponse {
  plan_id: string;
  plan_version_id: string;
  version_number: number;
  plan_status: string;
  approval_status: string;
  needs_review: boolean;
  created_at: string;
  city_id: string;
  budget_snapshot: {
    remaining_budget_minor: number;
    remaining_budget_pkr: string;
    protected_reserve_minor: number;
    protected_reserve_pkr: string;
    available_planning_minor: number;
    available_planning_pkr: string;
    days_remaining: number;
    daily_allowance_pkr: string | null;
    daily_spendable_pkr: string | null;
    is_overspent: boolean;
    warnings: string[];
  };
  affordability_status: string;
  completeness_status: string;
  solver_status: string;
  essential_coverage_pct: string;
  target_coverage_pct: string;
  selected_strategy: string | null;
  recommended_basket: BackendStrategyResult | null;
  deferred_requirements: string[];
  missing_products: {
    product_id: string;
    required_quantity: string;
    required_unit: string;
    reason: string;
  }[];
  cash_flow: {
    actual_remaining_budget_pkr: string;
    protected_reserve_pkr: string;
    available_planning_budget_pkr: string;
    proposed_shopping_cost_pkr: string | null;
    projected_remaining_budget_pkr: string | null;
    projected_unallocated_balance_pkr: string | null;
    note: string;
  };
  shortfall: {
    has_shortfall: boolean;
    shortfall_type: string;
    estimated_shortfall_pkr: string;
    shortfall_after_reserve_release_pkr: string;
    causes: string[];
    explanation: string;
  };
  scenarios: {
    scenario_id: string;
    title: string;
    description: string;
    estimated_total_pkr: string | null;
    essential_coverage_pct: string;
    uses_reserve_release: boolean;
    uses_substitutions: boolean;
    required_approvals: string[];
  }[];
  explanation: string;
}

export interface BackendPlanHistoryItem {
  plan_id: string;
  plan_version_id: string;
  version_number: number;
  plan_status: string;
  approval_status: string;
  affordability_status: string;
  completeness_status: string;
  estimated_total_minor: number;
  protected_reserve_minor: number;
  shortfall_minor: number;
  needs_review: boolean;
  created_at: string;
}

export interface BackendPlannerStateOut {
  household_id: string;
  city_id: string | null;
  household_size: number;
  budget: BackendRescuePlanResponse['budget_snapshot'] | null;
  pantry_count: number;
  requirement_count: number;
  active_plan: BackendRescuePlanResponse | null;
  pending_review_requests: number;
}

// --- Phase 8: HaqCheck 2.0 & Gemini Multimodal AI ---

export interface BackendAIStatus {
  enabled: boolean;
  configured: boolean;
  provider: 'google-genai';
  model: string;
  fallback_model: string;
  sdk_version: string;
  multimodal_available: boolean;
  availability:
    | 'NOT_CONFIGURED'
    | 'DISABLED'
    | 'CONFIGURED_NOT_VERIFIED'
    | 'AVAILABLE'
    | 'QUOTA_EXCEEDED'
    | 'TEMPORARILY_UNAVAILABLE'
    | 'MODEL_UNAVAILABLE';
  last_successful_test_at: string | null;
  manual_fallback_available: boolean;
}

export interface BackendExtractedReceiptItem {
  line_number: number;
  original_product_text: string;
  product_name_candidate: string | null;
  brand_candidate: string | null;
  package_quantity: string | null;
  package_unit: string | null;
  purchase_quantity: string | null;
  purchase_unit: string | null;
  unit_price: string | null;
  printed_line_total: string | null;
  line_discount: string | null;
  line_tax: string | null;
  price_basis: string;
  unreadable_fields: string[];
  review_required: boolean;
}

export interface BackendReceiptExtractionResponse {
  lifecycle_status: string;
  review_required: boolean;
  extracted: {
    document_type: string;
    merchant_name: string | null;
    merchant_branch: string | null;
    city: string | null;
    receipt_date: string | null;
    receipt_reference: string | null;
    currency: string | null;
    items: BackendExtractedReceiptItem[];
    printed_subtotal: string | null;
    printed_discount: string | null;
    printed_tax: string | null;
    printed_additional_charges: string | null;
    printed_grand_total: string | null;
    unreadable_fields: string[];
    extraction_warnings: string[];
  };
  product_matches: {
    line_number: number;
    original_product_text: string;
    canonical_product_id: string | null;
    canonical_product_name: string | null;
    match_classification: string;
    requires_confirmation: boolean;
    candidate_product_ids: string[];
  }[];
  warnings: string[];
  model_used: string;
  prompt_version: string;
  duration_ms: number;
  image_metadata: {
    mime_type: string;
    width: number;
    height: number;
    original_size_bytes: number;
    metadata_stripped: boolean;
    raw_image_persisted: boolean;
  };
}

export interface BackendHaqReceiptItem {
  id: string;
  line_number: number;
  original_product_name: string;
  brand_name: string | null;
  canonical_product_id: string | null;
  package_quantity: string | null;
  package_unit: string | null;
  quantity: string;
  unit: string;
  unit_price_minor: number;
  unit_price_pkr: string;
  line_total_minor: number;
  line_total_pkr: string;
  discount_minor: number;
  tax_minor: number;
  price_basis: string;
  is_grocery: boolean;
  review_required: boolean;
  unreadable_fields: string[];
  match_classification: string;
  confirmation_status: string;
}

export interface BackendHaqReceipt {
  id: string;
  store_label: string;
  merchant_branch: string | null;
  receipt_reference: string | null;
  city_id: string;
  receipt_date: string;
  currency: string;
  subtotal_minor: number;
  subtotal_pkr: string;
  discount_total_minor: number;
  discount_total_pkr: string;
  tax_total_minor: number;
  tax_total_pkr: string;
  additional_charges_minor: number;
  additional_charges_pkr: string;
  grand_total_minor: number;
  grand_total_pkr: string;
  document_type: string;
  tax_basis: 'exclusive' | 'inclusive' | 'unknown';
  extraction_status: string;
  confirmation_status: string;
  lifecycle_status: string;
  unreadable_fields: string[];
  extraction_warnings: string[];
  confirmed_at: string | null;
  linked_purchase_id: string | null;
  created_at: string;
  has_audit_report: boolean;
  latest_audit_version: number | null;
  shelf_evidence_count: number;
  items: BackendHaqReceiptItem[];
}

export interface BackendEvidenceReportBundle {
  audit_id: string;
  audit_version: number;
  receipt_id: string;
  report: {
    report_version: string;
    receipt_summary: Record<string, unknown>;
    confirmed_items: Record<string, unknown>[];
    layer_1_arithmetic: {
      status: string;
      expected_subtotal_pkr: string;
      printed_subtotal_pkr: string | null;
      confirmed_discount_pkr: string;
      confirmed_tax_pkr: string;
      confirmed_additional_charges_pkr: string;
      expected_grand_total_pkr: string | null;
      printed_grand_total_pkr: string;
      grand_total_difference_pkr: string | null;
      tax_basis: string;
      rounding_rule: string;
      findings: {
        finding_type: string;
        affected_line_numbers: number[];
        printed_amount_pkr: string | null;
        calculated_amount_pkr: string | null;
        difference_pkr: string | null;
        explanation: string;
        review_required: boolean;
      }[];
      aggregation_note: string;
    };
    layer_2_shelf_price: {
      outcome: string;
      applicable_shelf_price_pkr: string | null;
      checkout_unit_price_pkr: string;
      unit_difference_pkr: string | null;
      eligible_quantity: string;
      potential_total_difference_pkr: string | null;
      blocking_reasons: string[];
      explanation: string;
    }[];
    layer_3_notified_price: {
      outcome: string;
      product_name: string;
      jurisdiction: string | null;
      receipt_normalized_unit_price_pkr: string | null;
      applicable_maximum_unit_price_pkr: string | null;
      comparison_unit: string | null;
      estimated_difference_pkr: string | null;
      source_document: string | null;
      explanation: string;
    }[];
    separate_pbs_benchmark: {
      label: string;
      legal_status: string;
      items: {
        classification: string;
        product_name: string;
        city_id: string;
        observation_date: string | null;
        comparison_unit: string | null;
        receipt_normalized_price_pkr: string | null;
        pbs_min_pkr: string | null;
        pbs_avg_pkr: string | null;
        pbs_max_pkr: string | null;
        difference_from_average_pkr: string | null;
        disclaimer: string;
        explanation: string;
      }[];
    };
    aggregation_policy: string;
    unresolved_uncertainties: string[];
    recommended_next_steps: string[];
    printable_text: string;
  };
}

export interface BackendComplaintDraft {
  id: string;
  receipt_id: string;
  draft_title: string;
  draft_body: string;
  language: 'en' | 'ur';
  submission_status: 'draft_only';
  auto_submitted: boolean;
  disclaimer: string;
}

export interface BackendPurchasePreview {
  receipt_id: string;
  already_linked_purchase_id: string | null;
  receipt_grand_total_minor: number;
  receipt_grand_total_pkr: string;
  confirmed_grocery_spending_minor: number;
  confirmed_grocery_spending_pkr: string;
  excluded_non_grocery_minor: number;
  excluded_non_grocery_pkr: string;
  excluded_item_count: number;
  included_grocery_item_count: number;
  additional_charges_pkr: string;
  current_remaining_budget_pkr: string | null;
  projected_remaining_budget_pkr: string | null;
  duplicate_candidates: {
    purchase_id: string;
    purchase_date: string;
    confirmed_total_pkr: string;
    match_signals: string[];
    confidence_note: string;
  }[];
}

export interface BackendQuotationImageExtraction {
  source_classification: 'USER_REPORTED_QUOTATION';
  review_required: boolean;
  extracted: {
    source_kind: string;
    shop_name: string | null;
    city: string | null;
    quotation_date: string | null;
    validity_end: string | null;
    items: {
      line_number: number;
      original_product_text: string;
      product_name_candidate: string | null;
      brand_candidate: string | null;
      package_quantity: string | null;
      package_unit: string | null;
      quoted_price: string | null;
      price_basis: 'TOTAL_FOR_QUANTITY' | 'PRICE_PER_UNIT' | 'UNKNOWN';
      offer_conditions: string | null;
      unreadable_fields: string[];
      review_required: boolean;
    }[];
    extraction_warnings: string[];
  };
  product_matches: {
    line_number: number;
    canonical_product_id: string | null;
    match_classification: string;
    requires_confirmation: boolean;
  }[];
  warnings: string[];
  model_used: string;
  duration_ms: number;
}

export const haqcheckApi = {
  getAiStatus: (signal?: AbortSignal) =>
    requestJson<BackendAIStatus>('/api/v1/ai/status', { signal }),

  extractReceiptImage: (file: File, consentGranted: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('consent_granted', String(consentGranted));
    return requestMultipart<BackendReceiptExtractionResponse>('/api/v1/haqcheck/extract', fd);
  },

  extractShelfImage: (file: File, consentGranted: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('consent_granted', String(consentGranted));
    return requestMultipart<Record<string, unknown>>('/api/v1/haqcheck/shelf/extract', fd);
  },

  extractQuotationImage: (file: File, consentGranted: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('consent_granted', String(consentGranted));
    return requestMultipart<BackendQuotationImageExtraction>(
      '/api/v1/quotations/extract-image',
      fd
    );
  },

  listReceipts: () => requestJson<BackendHaqReceipt[]>('/api/v1/haqcheck/receipts'),

  getReceipt: (id: string) => requestJson<BackendHaqReceipt>(`/api/v1/haqcheck/receipts/${id}`),

  createReceipt: (payload: Record<string, unknown>) =>
    requestJson<BackendHaqReceipt>('/api/v1/haqcheck/receipts', {
      method: 'POST',
      body: payload,
    }),

  updateReceipt: (id: string, payload: Record<string, unknown>) =>
    requestJson<BackendHaqReceipt>(`/api/v1/haqcheck/receipts/${id}`, {
      method: 'PATCH',
      body: payload,
    }),

  confirmReceipt: (id: string) =>
    requestJson<BackendHaqReceipt>(`/api/v1/haqcheck/receipts/${id}/confirm`, {
      method: 'POST',
    }),

  auditReceipt: (id: string) =>
    requestJson<BackendEvidenceReportBundle>(`/api/v1/haqcheck/receipts/${id}/audit`, {
      method: 'POST',
    }),

  shelfCompare: (id: string, payload: Record<string, unknown>) =>
    requestJson<{ evidence_id: string; comparison: Record<string, unknown> }>(
      `/api/v1/haqcheck/receipts/${id}/shelf-compare`,
      { method: 'POST', body: payload }
    ),

  getReport: (id: string) =>
    requestJson<BackendEvidenceReportBundle>(`/api/v1/haqcheck/receipts/${id}/report`),

  createComplaintDraft: (id: string, language: 'en' | 'ur' = 'en', userNotes?: string) =>
    requestJson<BackendComplaintDraft>(`/api/v1/haqcheck/receipts/${id}/complaint-draft`, {
      method: 'POST',
      body: { language, user_notes: userNotes || null },
    }),

  getPurchasePreview: (id: string) =>
    requestJson<BackendPurchasePreview>(`/api/v1/haqcheck/receipts/${id}/purchase-preview`),

  recordPurchase: (
    id: string,
    payload: {
      idempotency_key: string;
      confirmed_grocery_total_minor?: number | null;
      excluded_item_ids?: string[];
      include_additional_charges?: boolean;
      acknowledge_potential_duplicates?: boolean;
    }
  ) =>
    requestJson<Record<string, unknown>>(`/api/v1/haqcheck/receipts/${id}/record-purchase`, {
      method: 'POST',
      body: payload,
    }),

  linkPurchase: (id: string, purchaseId: string) =>
    requestJson<Record<string, unknown>>(`/api/v1/haqcheck/receipts/${id}/link-purchase`, {
      method: 'POST',
      body: { purchase_id: purchaseId },
    }),
};

// --- Phase 9: Google ADK Assistant API ---

export interface BackendAssistantStatus {
  enabled: boolean;
  configured: boolean;
  available: boolean;
  adk_version: string;
  agent_name: string;
  instruction_version: string;
  model: string;
  max_tool_calls: number;
  max_turns: number;
  timeout_seconds: number;
  deterministic_fallback_available: boolean;
}

export interface BackendAssistantConversation {
  id: string;
  title: string;
  language: string;
  status: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface BackendAssistantToolEvent {
  id?: string;
  message_id?: string | null;
  tool_name: string;
  execution_id: string;
  started_at: string;
  completed_at: string;
  duration_ms: number;
  status: 'completed' | 'failed' | 'blocked';
  safe_summary: string;
  source_references: Record<string, unknown>[];
  error_code: string | null;
}

export interface BackendAssistantPendingAction {
  id: string;
  conversation_id: string;
  action_type: 'APPROVE_SHOPPING_PLAN' | 'RECORD_RECEIPT_PURCHASE' | 'RECORD_BUDGET_ADJUSTMENT';
  title: string;
  summary: string;
  canonical_payload: Record<string, unknown>;
  plan_version_id: string | null;
  status: 'pending' | 'confirmed' | 'cancelled' | 'expired' | 'failed';
  created_at: string;
  expires_at: string;
  resolved_at: string | null;
  execution_result: Record<string, unknown>;
}

export interface BackendAssistantMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  structured_cards: {
    card_type: string;
    title: string;
    data: Record<string, unknown>;
  }[];
  source_references: Record<string, unknown>[];
  model_used: string | null;
  latency_ms: number | null;
  usage: Record<string, number>;
  created_at: string;
}

export interface BackendConversationDetail {
  conversation: BackendAssistantConversation;
  messages: BackendAssistantMessage[];
  tool_events: BackendAssistantToolEvent[];
  pending_actions: BackendAssistantPendingAction[];
}

export interface BackendSendMessageResponse {
  conversation_id: string;
  user_message_id: string;
  assistant_message: BackendAssistantMessage;
  tool_events: BackendAssistantToolEvent[];
  pending_actions: Record<string, unknown>[];
}

export const assistantApi = {
  getStatus: (signal?: AbortSignal) =>
    requestJson<BackendAssistantStatus>('/api/v1/assistant/status', { signal }),

  listConversations: (signal?: AbortSignal) =>
    requestJson<BackendAssistantConversation[]>('/api/v1/assistant/conversations', { signal }),

  createConversation: (title?: string, language: 'en' | 'ur' | 'roman_ur' = 'en') =>
    requestJson<BackendAssistantConversation>('/api/v1/assistant/conversations', {
      method: 'POST',
      body: { title: title || null, language },
    }),

  getConversation: (id: string) =>
    requestJson<BackendConversationDetail>(`/api/v1/assistant/conversations/${id}`),

  deleteConversation: (id: string) =>
    requestJson<void>(`/api/v1/assistant/conversations/${id}`, { method: 'DELETE' }),

  sendMessage: (conversationId: string, content: string) =>
    requestJson<BackendSendMessageResponse>(
      `/api/v1/assistant/conversations/${conversationId}/messages`,
      { method: 'POST', body: { content } }
    ),

  confirmAction: (actionId: string, expectedPayload?: Record<string, unknown>) =>
    requestJson<BackendAssistantPendingAction>(`/api/v1/assistant/actions/${actionId}/confirm`, {
      method: 'POST',
      body: expectedPayload ? { expected_payload: expectedPayload } : {},
    }),

  cancelAction: (actionId: string) =>
    requestJson<BackendAssistantPendingAction>(`/api/v1/assistant/actions/${actionId}/cancel`, {
      method: 'POST',
    }),
};

// --- Phase 10: Event-Driven Adaptive Replanning & Notifications API ---

export interface BackendAdaptiveRevision {
  id: string;
  original_plan_id: string;
  original_plan_version_id: string;
  proposed_plan_version_id: string | null;
  triggering_event_ids: string[];
  household_state_hash: string;
  plan_evaluation_status: string;
  revision_status: string;
  impact_analysis: Record<string, unknown>;
  plan_diff: {
    canonical_product_id: string;
    change_type: string;
    previous_cost_pkr?: string;
    proposed_cost_pkr?: string;
    financial_impact_pkr?: string;
    reason: string;
    requires_approval: boolean;
  }[];
  financial_comparison: {
    original_approved_total_pkr: string;
    original_remaining_cost_pkr: string;
    updated_original_remaining_cost_pkr: string | null;
    revised_remaining_cost_pkr: string | null;
    actual_remaining_budget_pkr: string;
    protected_reserve_pkr: string;
    available_planning_pkr: string;
    projected_remaining_budget_pkr: string | null;
    projected_unallocated_pkr: string | null;
    original_updated_shortfall_pkr: string;
    remaining_shortfall_pkr: string;
    estimated_savings_pkr: string | null;
    note: string;
  };
  explanation_text: string;
  explanation_source: string;
  pending_action_id: string | null;
  created_at: string;
}

export interface BackendHouseholdNotification {
  id: string;
  event_id: string | null;
  revision_id: string | null;
  notification_type: string;
  severity: 'info' | 'warning' | 'action_required';
  title: string;
  message: string;
  status: 'unread' | 'read' | 'dismissed' | 'resolved';
  created_at: string;
}

export interface BackendAdaptiveStatus {
  processing_mode: string;
  scheduled_background_monitoring: boolean;
  pending_event_count: number;
  open_revision_count: number;
  unread_notification_count: number;
  latest_revision: BackendAdaptiveRevision | null;
}

export const adaptiveApi = {
  getStatus: (signal?: AbortSignal) =>
    requestJson<BackendAdaptiveStatus>('/api/v1/adaptive/status', { signal }),

  listReviews: (signal?: AbortSignal) =>
    requestJson<BackendAdaptiveRevision[]>('/api/v1/adaptive/reviews', { signal }),

  evaluate: () =>
    requestJson<{
      processed_events: number;
      plan_evaluation_status: string;
      revision: BackendAdaptiveRevision | null;
    }>('/api/v1/adaptive/evaluate', { method: 'POST' }),

  prepareApproval: (revisionId: string) =>
    requestJson<{
      action_id: string;
      revision_id: string;
      title: string;
      summary: string;
      canonical_payload: Record<string, unknown>;
      status: string;
    }>(`/api/v1/adaptive/revisions/${revisionId}/prepare-approval`, { method: 'POST' }),

  rejectRevision: (revisionId: string) =>
    requestJson<BackendAdaptiveRevision>(`/api/v1/adaptive/revisions/${revisionId}/reject`, {
      method: 'POST',
    }),

  listNotifications: (signal?: AbortSignal) =>
    requestJson<BackendHouseholdNotification[]>('/api/v1/notifications', { signal }),

  markRead: (id: string) =>
    requestJson<BackendHouseholdNotification>(`/api/v1/notifications/${id}/read`, {
      method: 'POST',
    }),

  dismissNotification: (id: string) =>
    requestJson<BackendHouseholdNotification>(`/api/v1/notifications/${id}/dismiss`, {
      method: 'POST',
    }),
};

// ============================================================================
// Phase 11 PricePulse, Personal Inflation & Spending Analytics API
// ============================================================================

export interface BackendMarketTrendPoint {
  observation_date: string;
  publication_date: string | null;
  retrieved_at: string | null;
  normalized_unit: string;
  pbs_minimum_pkr: string | null;
  pbs_average_pkr: string | null;
  pbs_maximum_pkr: string | null;
  selected_price_pkr: string | null;
  source_reference: string | null;
}

export interface BackendMarketTrendsResponse {
  city_id: string;
  city_name: string;
  product_id: string;
  product_name: string;
  specification: string | null;
  price_kind: string;
  normalized_unit: string;
  observation_count: number;
  available_dates: string[];
  series: BackendMarketTrendPoint[];
  period_change: {
    from_date: string | null;
    to_date: string | null;
    available: boolean;
    absolute_change_pkr: string | null;
    percentage_change_display: string | null;
    direction: string;
  };
  latest_change: {
    from_date: string | null;
    to_date: string | null;
    available: boolean;
    absolute_change_pkr: string | null;
    percentage_change_display: string | null;
    direction: string;
  };
  methodology_note: string;
}

export interface BackendMarketMoverItem {
  product_id: string;
  product_name: string;
  city_id: string;
  city_name: string;
  normalized_unit: string;
  price_kind: string;
  baseline_date: string;
  current_date: string;
  previous_price_pkr: string;
  current_price_pkr: string;
  absolute_change_pkr: string;
  percentage_change_display: string;
  direction: string;
  source_reference: string | null;
}

export interface BackendMarketMoversResponse {
  city_id: string;
  city_name: string;
  price_kind: string;
  available_dates: string[];
  baseline_date: string | null;
  current_date: string | null;
  comparable_count: number;
  increases: BackendMarketMoverItem[];
  decreases: BackendMarketMoverItem[];
  unchanged: BackendMarketMoverItem[];
  note: string;
}

export interface BackendCityComparisonResponse {
  product_id: string;
  product_name: string;
  specification: string | null;
  price_kind: string;
  normalized_unit: string;
  observation_date: string | null;
  date_fallback_disclosed: boolean;
  available_dates: string[];
  reference_city_id: string;
  reference_city_name: string;
  reference_price_pkr: string | null;
  city_count: number;
  cities: {
    city_id: string;
    city_name: string;
    province: string;
    observed_price_pkr: string;
    normalized_unit: string;
    observation_date: string;
    source_reference: string | null;
    is_reference_city: boolean;
    difference_from_reference_pkr: string | null;
    difference_from_reference_pct: string | null;
  }[];
  note: string;
}

export interface BackendPersonalBasketItem {
  id?: string;
  canonical_product_id: string;
  product_name?: string;
  specification?: string | null;
  fixed_quantity: string;
  normalized_unit: 'kg' | 'L' | 'unit';
}

export interface BackendPersonalBasketVersion {
  id: string;
  basket_id: string;
  version_number: number;
  baseline_date: string;
  city_id: string;
  price_source_type: string;
  price_kind: string;
  change_note: string | null;
  created_at: string;
  items: BackendPersonalBasketItem[];
}

export interface BackendPersonalBasket {
  id: string;
  name: string;
  city_id: string;
  city_name: string;
  price_source_type: string;
  price_kind: string;
  active_version_id: string | null;
  active_version: BackendPersonalBasketVersion | null;
  versions?: BackendPersonalBasketVersion[];
  created_at: string;
  updated_at: string;
}

export interface BackendPurchasingPower {
  available: boolean;
  baseline_basket_pkr?: string;
  current_basket_pkr?: string;
  additional_funds_required_pkr: string | null;
  basket_inflation_display: string | null;
  purchasing_power_display: string | null;
  purchasing_power_loss_display: string | null;
  note: string;
}

export interface BackendPersonalBasketIndexResponse {
  basket_id: string;
  basket_name: string;
  version_id: string;
  version_number: number;
  city_id: string;
  city_name: string;
  price_kind: string;
  baseline_date: string;
  current_date: string;
  available_dates: string[];
  coverage: {
    matched_item_count: number;
    total_item_count: number;
    coverage_pct: string;
    is_complete_coverage: boolean;
    missing_baseline_items: string[];
    missing_current_items: string[];
    incompatible_items: { product_id: string; reason: string }[];
  };
  full_basket: {
    available: boolean;
    label: string;
    baseline_basket_pkr: string | null;
    current_basket_pkr: string | null;
    additional_funds_required_pkr: string | null;
    basket_index_display: string | null;
    personal_inflation_display: string | null;
    purchasing_power: BackendPurchasingPower | null;
  };
  matched_subset: {
    available: boolean;
    label: string;
    matched_item_count: number;
    total_item_count: number;
    coverage_pct: string;
    baseline_matched_pkr: string;
    current_matched_pkr: string;
    additional_funds_required_pkr: string;
    matched_subset_inflation_display: string;
    purchasing_power: BackendPurchasingPower;
  } | null;
  contributions: {
    product_id: string;
    product_name: string;
    fixed_quantity: string;
    normalized_unit: string;
    baseline_unit_price_pkr: string;
    current_unit_price_pkr: string;
    baseline_cost_pkr: string;
    current_cost_pkr: string;
    cost_change_minor: number;
    cost_change_pkr: string;
    percentage_point_contribution_display: string | null;
    current_source_reference: string | null;
  }[];
  methodology_disclaimer: string;
}

export interface BackendSpendingSummaryResponse {
  has_active_cycle: boolean;
  budget_cycle_id: string | null;
  cycle_start_date?: string;
  reset_date?: string;
  is_expired?: boolean;
  spending: {
    opening_confirmed_spending_pkr: string;
    recorded_confirmed_purchases_pkr: string;
    total_accounted_spending_pkr: string;
    confirmed_purchase_count: number;
    unallocated_historical_spending_pkr: string;
    category_reconciled_total_pkr?: string;
    opening_spending_disclosure?: string;
  };
  categories: {
    category_id: string;
    category_name: string;
    amount_minor: number;
    amount_pkr: string;
    share_of_recorded_purchases_pct: string | null;
  }[];
  stores: {
    store_id: string;
    store_name: string;
    amount_minor: number;
    amount_pkr: string;
  }[];
  daily_series: {
    date: string;
    amount_minor: number;
    amount_pkr: string;
  }[];
  budget_utilization: {
    original_allocation_pkr: string;
    confirmed_adjustments_pkr: string;
    adjusted_allocation_pkr: string;
    total_accounted_spending_pkr: string;
    actual_remaining_budget_pkr: string;
    protected_reserve_pkr: string;
    available_planning_pkr: string;
    utilization_pct: string | null;
    is_overspent: boolean;
  } | null;
  spending_pace: {
    elapsed_days: number;
    remaining_days: number;
    is_cycle_expired: boolean;
    average_accounted_spending_per_day_pkr: string | null;
    average_recorded_purchases_per_day_pkr: string | null;
    remaining_daily_planning_allowance_pkr: string | null;
    note: string;
  } | null;
  future_projection: {
    status: string;
    actual_spending_to_date_pkr: string;
    estimated_remaining_shopping_cost_pkr: string | null;
    projected_end_of_cycle_balance_pkr: string;
    protected_reserve_pkr: string;
    expected_shortfall_pkr: string;
    note: string;
  } | null;
  savings_intelligence: {
    estimated_plan_revision_savings_pkr: string | null;
    realized_verified_savings_pkr: string | null;
    note: string;
  };
  receipt_intelligence: {
    confirmed_receipt_count: number;
    audited_receipt_count: number;
    receipts_with_findings_count: number;
    arithmetic_discrepancy_pkr: string;
    shelf_price_discrepancy_pkr: string;
    verified_notified_price_findings_count: number;
    note: string;
  };
}

export interface BackendInsightsResponse {
  source: string;
  city_id: string;
  insight_count: number;
  insights: {
    category: string;
    severity: string;
    message: string;
  }[];
}

export const analyticsApi = {
  getMarketTrends: (
    params: { city_id: string; product_id: string; price_kind?: string },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams({
      city_id: params.city_id,
      product_id: params.product_id,
      price_kind: params.price_kind || 'PBS_AVERAGE',
    });
    return requestJson<BackendMarketTrendsResponse>(`/api/v1/analytics/market/trends?${qs}`, {
      signal,
    });
  },

  getMarketMovers: (
    params: { city_id: string; price_kind?: string; limit?: number },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams({
      city_id: params.city_id,
      price_kind: params.price_kind || 'PBS_AVERAGE',
      limit: String(params.limit ?? 6),
    });
    return requestJson<BackendMarketMoversResponse>(`/api/v1/analytics/market/movers?${qs}`, {
      signal,
    });
  },

  compareCities: (
    params: { product_id: string; reference_city_id: string; price_kind?: string },
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams({
      product_id: params.product_id,
      reference_city_id: params.reference_city_id,
      price_kind: params.price_kind || 'PBS_AVERAGE',
    });
    return requestJson<BackendCityComparisonResponse>(`/api/v1/analytics/market/cities?${qs}`, {
      signal,
    });
  },

  listBaskets: (signal?: AbortSignal) =>
    requestJson<BackendPersonalBasket[]>('/api/v1/analytics/baskets', { signal }),

  createBasket: (body: {
    name: string;
    city_id: string;
    baseline_date: string;
    price_kind?: string;
    items: {
      canonical_product_id: string;
      fixed_quantity: string;
      normalized_unit: 'kg' | 'L' | 'unit';
    }[];
  }) =>
    requestJson<BackendPersonalBasket>('/api/v1/analytics/baskets', {
      method: 'POST',
      body,
    }),

  getBasketIndex: (basketId: string, signal?: AbortSignal) =>
    requestJson<BackendPersonalBasketIndexResponse>(
      `/api/v1/analytics/baskets/${basketId}/index`,
      { signal }
    ),

  getSpendingSummary: (signal?: AbortSignal) =>
    requestJson<BackendSpendingSummaryResponse>('/api/v1/analytics/spending', { signal }),

  getInsights: (signal?: AbortSignal) =>
    requestJson<BackendInsightsResponse>('/api/v1/analytics/insights', { signal }),
};
