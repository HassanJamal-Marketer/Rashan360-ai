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
