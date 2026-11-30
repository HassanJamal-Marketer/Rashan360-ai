export type AppLanguage = 'en' | 'ur';

export type PriceSourceType =
  | 'pbs_surveyed_min'
  | 'pbs_surveyed_avg'
  | 'pbs_surveyed_max'
  | 'official_notified_max'
  | 'retailer_advertised'
  | 'user_reported_quotation'
  | 'user_confirmed_receipt'
  | 'synthetic_demo';

export type MeasurementUnit = 'kg' | 'g' | 'L' | 'ml' | 'pack' | 'dozen' | 'pcs';

export const MEASUREMENT_UNITS: MeasurementUnit[] = [
  'kg',
  'g',
  'L',
  'ml',
  'pack',
  'dozen',
  'pcs',
];

export interface ProvisionalCity {
  id: string;
  nameEn: string;
  nameUr: string;
  province: string;
  pilotStatus: 'supermarket_pilot_planned' | 'provisional';
}

export const PROVISIONAL_CITIES: ProvisionalCity[] = [
  { id: 'lahore', nameEn: 'Lahore', nameUr: 'لاہور', province: 'Punjab', pilotStatus: 'supermarket_pilot_planned' },
  { id: 'karachi', nameEn: 'Karachi', nameUr: 'کراچی', province: 'Sindh', pilotStatus: 'provisional' },
  { id: 'islamabad', nameEn: 'Islamabad', nameUr: 'اسلام آباد', province: 'ICT', pilotStatus: 'provisional' },
  { id: 'rawalpindi', nameEn: 'Rawalpindi', nameUr: 'راولپنڈی', province: 'Punjab', pilotStatus: 'provisional' },
  { id: 'faisalabad', nameEn: 'Faisalabad', nameUr: 'فیصل آباد', province: 'Punjab', pilotStatus: 'provisional' },
  { id: 'multan', nameEn: 'Multan', nameUr: 'ملتان', province: 'Punjab', pilotStatus: 'provisional' },
  { id: 'peshawar', nameEn: 'Peshawar', nameUr: 'پشاور', province: 'KPK', pilotStatus: 'provisional' },
  { id: 'quetta', nameEn: 'Quetta', nameUr: 'کوئٹہ', province: 'Balochistan', pilotStatus: 'provisional' },
];

export interface HouseholdPreferences {
  onboardingCompleted: boolean;
  cityId: string;
  language: AppLanguage;
  householdSize: number;
  monthlyBudgetPkr: number;
  confirmedSpentPkr: number;
  budgetResetDate: string; // YYYY-MM-DD or ''
}

export interface PantryItem {
  id: string;
  product: string;
  quantity: number;
  unit: MeasurementUnit;
  notes: string;
}

export interface GroceryRequirement {
  id: string;
  productName: string;
  requiredQuantity: number;
  unit: MeasurementUnit;
  priority: 'unset' | 'essential' | 'optional';
  preferredBrand: string;
  allowSubstitution: boolean;
}

export interface ShoppingPreferences {
  maxStores: number;
  preferSingleStore: boolean;
  travelCostPkr: number;
  deliveryCostPkr: number;
  retailerTypes: ('supermarket' | 'kiryana' | 'wholesale')[];
  substitutionNote: string;
}

export interface RescueDraft {
  cityId: string;
  householdSize: number;
  totalBudgetPkr: number;
  alreadySpentPkr: number;
  budgetResetDate: string;
  shoppingDurationDays: number;
  pantry: PantryItem[];
  requirements: GroceryRequirement[];
  shoppingPreferences: ShoppingPreferences;
  updatedAt: string;
}

export interface ManualReceiptRow {
  id: string;
  productName: string;
  brand: string;
  quantity: number;
  unit: MeasurementUnit;
  unitPricePkr: number;
  lineTotalPkr: number;
  discountPkr: number;
  taxPkr: number;
}

export interface ManualReceiptDraft {
  storeName: string;
  cityId: string;
  receiptDate: string;
  declaredGrandTotalPkr: number;
  rows: ManualReceiptRow[];
}

export interface EvidenceFileMeta {
  id: string;
  kind: 'receipt' | 'shelf' | 'promo';
  fileName: string;
  fileType: string;
  sizeBytes: number;
  previewUrl: string | null;
}

export interface KiryanaQuotationRow {
  id: string;
  productName: string;
  brand: string;
  quantity: number;
  unit: MeasurementUnit;
  quotedPricePkr: number;
  notes: string;
}

export interface KiryanaQuotationDraft {
  id: string;
  shopName: string;
  cityId: string;
  neighborhood: string;
  quotationDate: string;
  expiryDate: string;
  entryMode: 'price_board' | 'handwritten' | 'whatsapp' | 'manual';
  shareAnonymizedConsent: boolean;
  rows: KiryanaQuotationRow[];
  updatedAt: string;
}

export type AgentStatusKind =
  | 'no_active_plan'
  | 'plan_awaiting_review'
  | 'price_change_detected'
  | 'budget_shortfall_detected'
  | 'updated_plan_proposed'
  | 'plan_up_to_date';

export type AgentStepStatus =
  | 'pending'
  | 'running'
  | 'completed'
  | 'failed'
  | 'requires_approval';

export interface AgentActivityStep {
  id: string;
  label: string;
  detail: string;
  status: AgentStepStatus;
  simulated?: boolean;
}

export interface ProposedPlanChange {
  id: string;
  itemName: string;
  currentPlan: string;
  proposedChange: string;
  deltaPkr: number;
  reason: string;
}

export interface DemoProductOffer {
  id: string;
  productName: string;
  brand: string;
  category: string;
  packageQuantity: number;
  unit: MeasurementUnit;
  advertisedPricePkr: number;
  normalizedUnitPriceLabel: string;
  retailerName: string;
  cityId: string;
  availability: 'in_stock' | 'limited' | 'unknown';
  observationDate: string;
  sourceType: PriceSourceType;
  sourceLabel: string;
}

export interface DemoBasketOption {
  id: string;
  label: string;
  mode: 'single_store' | 'multi_store';
  stores: string[];
  subtotalPkr: number;
  deliveryChargePkr: number | null;
  travelCostPkr: number | null;
  totalEstimatedPkr: number | null;
  matchedItems: number;
  missingItems: number;
  potentialSavingsPkr: number | null;
  notes: string;
}

export interface DemoOfficialPrice {
  id: string;
  commodity: string;
  category: string;
  specification: string;
  cityId: string;
  publicationDate: string;
  minPkr: number;
  avgPkr: number;
  maxPkr: number;
  sourceType: PriceSourceType;
  sourceReference: string;
}

export interface DemoTrendPoint {
  week: string;
  commodity: string;
  avgPkr: number;
}
