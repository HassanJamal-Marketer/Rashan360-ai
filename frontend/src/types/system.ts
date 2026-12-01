export interface DatabaseHealth {
  status: 'connected' | 'disconnected';
  dialect: string;
}

export interface HealthResponse {
  status: 'ok' | 'degraded';
  service: string;
  database: DatabaseHealth;
  timestamp: string;
}

export interface VersionResponse {
  app_name: string;
  version: string;
  environment: string;
  public_buildathon_demo?: boolean;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
  };
}

export interface BackendDataStatus {
  cities_count: number;
  verified_pbs_cities_count: number;
  categories_count: number;
  products_count: number;
  mapped_commodities_count: number;
  aliases_count: number;
  official_price_observations_count: number;
  retailer_price_observations_count: number;
  notified_rules_count: number;
  latest_observation_date: string | null;
  freshness_status: string;
  official_feeds_status: string;
  notified_feeds_status: string;
  retailer_feeds_status: string;
}

export interface LatestOfficialPrice {
  canonical_product_id: string;
  product_name: string;
  category_id: string;
  city_id: string;
  city_name: string;
  original_package_quantity: string;
  original_package_unit: string;
  normalized_unit: string;
  min_pkr: string | null;
  avg_pkr: string | null;
  max_pkr: string | null;
  normalized_avg_unit_price: string | null;
  observation_date: string;
  publication_date: string | null;
  source_url: string | null;
  source_reference: string | null;
  verification_status: string;
  freshness_status: string;
}

export interface OfficialHistoryPoint {
  observation_date: string;
  canonical_product_id: string;
  product_name: string;
  city_id: string;
  price_kind: string;
  amount_minor: number;
  amount_pkr: string;
  normalized_unit_price: string;
  normalized_unit: string;
  source_url: string | null;
}

export interface BackendCity {
  id: string;
  canonical_name: string;
  name_urdu: string | null;
  province: string;
  country: string;
  timezone: string;
  pbs_city_code: string | null;
  verification_status: string;
}

export interface BackendHousehold {
  id: string;
  household_label: string;
  city_id: string | null;
  household_size: number;
  preferred_language: 'en' | 'ur';
  preferred_currency: string;
  maximum_stores: number;
  allow_substitutions: boolean;
  estimated_travel_cost_minor: number | null;
  estimated_delivery_cost_minor: number | null;
  shopping_frequency: string;
}

export interface BackendBudget {
  id: string;
  cycle_start_date: string;
  reset_date: string;
  allocated_budget_minor: number;
  opening_spending_minor: number;
  confirmed_adjustments_minor: number;
  confirmed_purchases_minor: number;
  remaining_budget_minor: number;
  remaining_budget_pkr: string;
  days_remaining: number;
  daily_allowance_minor: number | null;
  daily_allowance_pkr: string | null;
  is_overspent: boolean;
  currency: string;
  status: string;
}

export interface BackendReceiptOut {
  id: string;
  store_label: string;
  city_id: string;
  receipt_date: string;
  grand_total_minor: number;
  computed_grand_total_minor: number;
  discrepancy_minor: number;
}

export interface BackendPurchaseOut {
  id: string;
  budget_cycle_id: string;
  confirmed_total_minor: number;
  confirmed_total_pkr: string;
  idempotency_key: string;
  duplicate_prevented: boolean;
}

export interface BackendQuotationOut {
  id: string;
  shop_label: string;
  city_id: string;
  quotation_date: string;
  items: {
    id: string;
    original_product_name: string;
    quantity: string;
    unit: string;
    quoted_price_minor: number;
    quoted_price_pkr: string;
    normalized_unit_price: string | null;
    match_classification: string;
  }[];
}
