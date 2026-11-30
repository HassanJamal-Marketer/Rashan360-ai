/**
 * Coherent synthetic demonstration fixtures for Rashan360 AI.
 * Strictly isolated behind Demo Mode (default OFF).
 * Never invent official government URLs or claim live market retrieval.
 */

import type {
  AgentActivityStep,
  DemoBasketOption,
  DemoOfficialPrice,
  DemoProductOffer,
  DemoTrendPoint,
  GroceryRequirement,
  HouseholdPreferences,
  KiryanaQuotationDraft,
  ManualReceiptDraft,
  PantryItem,
  ProposedPlanChange,
} from '../types/domain';

function dateOffsetIso(daysFromNow: number): string {
  const d = new Date();
  d.setDate(d.getDate() + daysFromNow);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export const DEMO_HOUSEHOLD: HouseholdPreferences = {
  onboardingCompleted: true,
  cityId: 'lahore',
  language: 'en',
  householdSize: 5,
  monthlyBudgetPkr: 25000,
  confirmedSpentPkr: 18500,
  budgetResetDate: dateOffsetIso(12),
};

export const DEMO_PANTRY: PantryItem[] = [
  { id: 'demo-p1', product: 'Chakki Atta (Wheat Flour)', quantity: 4, unit: 'kg', notes: 'Synthetic demo pantry stock' },
  { id: 'demo-p2', product: 'Super Kernel Basmati Rice', quantity: 1.5, unit: 'kg', notes: 'Synthetic demo pantry stock' },
  { id: 'demo-p3', product: 'Cooking Oil', quantity: 1, unit: 'L', notes: 'Synthetic demo pantry stock' },
];

export const DEMO_REQUIREMENTS: GroceryRequirement[] = [
  { id: 'demo-r1', productName: 'Chakki Atta (Wheat Flour)', requiredQuantity: 10, unit: 'kg', priority: 'essential', preferredBrand: 'Local Mill', allowSubstitution: true },
  { id: 'demo-r2', productName: 'Cooking Oil', requiredQuantity: 3, unit: 'L', priority: 'essential', preferredBrand: 'Dalda / Mezan', allowSubstitution: true },
  { id: 'demo-r3', productName: 'Daal Masoor', requiredQuantity: 2, unit: 'kg', priority: 'essential', preferredBrand: '', allowSubstitution: true },
  { id: 'demo-r4', productName: 'Sugar (White)', requiredQuantity: 3, unit: 'kg', priority: 'optional', preferredBrand: '', allowSubstitution: true },
  { id: 'demo-r5', productName: 'Black Tea', requiredQuantity: 1, unit: 'pack', priority: 'optional', preferredBrand: 'Tapal Danedar 430g', allowSubstitution: true },
];

export const DEMO_RECEIPT: ManualReceiptDraft = {
  storeName: 'Sample Lahore Mart (Synthetic Demo)',
  cityId: 'lahore',
  receiptDate: dateOffsetIso(-1),
  declaredGrandTotalPkr: 3690,
  rows: [
    { id: 'demo-rec-1', productName: 'Cooking Oil 1L Pouch', brand: 'Demo Oil', quantity: 2, unit: 'L', unitPricePkr: 540, lineTotalPkr: 1080, discountPkr: 0, taxPkr: 0 },
    { id: 'demo-rec-2', productName: 'Chakki Atta 10kg Bag', brand: 'Demo Flour', quantity: 1, unit: 'pack', unitPricePkr: 1380, lineTotalPkr: 1450, discountPkr: 0, taxPkr: 0 },
    { id: 'demo-rec-3', productName: 'Daal Masoor 1kg', brand: 'Demo Pulses', quantity: 2, unit: 'kg', unitPricePkr: 340, lineTotalPkr: 680, discountPkr: 30, taxPkr: 0 },
    { id: 'demo-rec-4', productName: 'Black Tea 430g', brand: 'Demo Tea', quantity: 1, unit: 'pack', unitPricePkr: 510, lineTotalPkr: 510, discountPkr: 0, taxPkr: 0 },
  ],
};

export const DEMO_SHELF_EVIDENCE = [
  {
    id: 'demo-shelf-1',
    productName: 'Chakki Atta 10kg Bag',
    shelfPricePkr: 1380,
    receiptPricePkr: 1450,
    promoNote: 'Synthetic demo shelf tag valid this week',
  },
];

export const DEMO_KIRYANA_QUOTATION: KiryanaQuotationDraft = {
  id: 'demo-kiryana-1',
  shopName: 'Madina General & Kiryana Store (Synthetic Demo)',
  cityId: 'lahore',
  neighborhood: 'Johar Town Block G',
  quotationDate: dateOffsetIso(0),
  expiryDate: dateOffsetIso(5),
  entryMode: 'whatsapp',
  shareAnonymizedConsent: false,
  updatedAt: new Date().toISOString(),
  rows: [
    { id: 'demo-k1', productName: 'Chakki Atta', brand: 'Mill Fresh', quantity: 10, unit: 'kg', quotedPricePkr: 1350, notes: 'Synthetic demo quote' },
    { id: 'demo-k2', productName: 'Daal Masoor', brand: 'Grade A', quantity: 1, unit: 'kg', quotedPricePkr: 320, notes: 'Synthetic demo quote' },
    { id: 'demo-k3', productName: 'Sugar (White)', brand: 'Loose', quantity: 1, unit: 'kg', quotedPricePkr: 152, notes: 'Synthetic demo quote' },
  ],
};

export const DEMO_MART_OFFERS: DemoProductOffer[] = [
  {
    id: 'demo-m1',
    productName: 'Chakki Atta 10kg',
    brand: 'Demo Mill',
    category: 'Flour & Grains',
    packageQuantity: 10,
    unit: 'kg',
    advertisedPricePkr: 1380,
    normalizedUnitPriceLabel: 'PKR 138.00 / kg',
    retailerName: 'Sample Supermarket A (Demo)',
    cityId: 'lahore',
    availability: 'in_stock',
    observationDate: dateOffsetIso(0),
    sourceType: 'synthetic_demo',
    sourceLabel: 'Synthetic Demo Fixture (not live retailer data)',
  },
  {
    id: 'demo-m2',
    productName: 'Chakki Atta 10kg',
    brand: 'Mill Fresh',
    category: 'Flour & Grains',
    packageQuantity: 10,
    unit: 'kg',
    advertisedPricePkr: 1350,
    normalizedUnitPriceLabel: 'PKR 135.00 / kg',
    retailerName: 'Madina Kiryana (Demo Quote)',
    cityId: 'lahore',
    availability: 'in_stock',
    observationDate: dateOffsetIso(0),
    sourceType: 'synthetic_demo',
    sourceLabel: 'Synthetic Demo Fixture (user quotation format)',
  },
  {
    id: 'demo-m3',
    productName: 'Cooking Oil 1L Pouch',
    brand: 'Demo Oil',
    category: 'Cooking Oil',
    packageQuantity: 1,
    unit: 'L',
    advertisedPricePkr: 535,
    normalizedUnitPriceLabel: 'PKR 535.00 / L',
    retailerName: 'Sample Supermarket B (Demo)',
    cityId: 'lahore',
    availability: 'limited',
    observationDate: dateOffsetIso(0),
    sourceType: 'synthetic_demo',
    sourceLabel: 'Synthetic Demo Fixture (not live retailer data)',
  },
];

export const DEMO_BASKET_OPTIONS: DemoBasketOption[] = [
  {
    id: 'demo-b1',
    label: 'Single-Store Option (Sample Supermarket A — Demo)',
    mode: 'single_store',
    stores: ['Sample Supermarket A (Demo)'],
    subtotalPkr: 6180,
    deliveryChargePkr: 150,
    travelCostPkr: 0,
    totalEstimatedPkr: 6330,
    matchedItems: 5,
    missingItems: 0,
    potentialSavingsPkr: 0,
    notes: 'Synthetic demo comparison. Delivery fee included.',
  },
  {
    id: 'demo-b2',
    label: 'Split Basket (Supermarket B + Local Kiryana — Demo)',
    mode: 'multi_store',
    stores: ['Sample Supermarket B (Demo)', 'Madina Kiryana (Demo)'],
    subtotalPkr: 5890,
    deliveryChargePkr: 0,
    travelCostPkr: 120,
    totalEstimatedPkr: 6010,
    matchedItems: 5,
    missingItems: 0,
    potentialSavingsPkr: 320,
    notes: 'Synthetic demo comparison including estimated travel cost.',
  },
];

export const DEMO_OFFICIAL_PRICES: DemoOfficialPrice[] = [
  {
    id: 'demo-op1',
    commodity: 'Wheat Flour Bag (10 kg)',
    category: 'Flour & Grains',
    specification: '10 kg standard bag (Synthetic Demo)',
    cityId: 'lahore',
    publicationDate: dateOffsetIso(-2),
    minPkr: 1320,
    avgPkr: 1365,
    maxPkr: 1420,
    sourceType: 'synthetic_demo',
    sourceReference: 'Synthetic Demo Fixture (Official PBS integration in Phase 4)',
  },
  {
    id: 'demo-op2',
    commodity: 'Sugar (White)',
    category: 'Sweeteners',
    specification: '1 kg retail (Synthetic Demo)',
    cityId: 'lahore',
    publicationDate: dateOffsetIso(-2),
    minPkr: 148,
    avgPkr: 154,
    maxPkr: 162,
    sourceType: 'synthetic_demo',
    sourceReference: 'Synthetic Demo Fixture (Official PBS integration in Phase 4)',
  },
  {
    id: 'demo-op3',
    commodity: 'Daal Masoor (Washed)',
    category: 'Pulses',
    specification: '1 kg retail (Synthetic Demo)',
    cityId: 'lahore',
    publicationDate: dateOffsetIso(-2),
    minPkr: 310,
    avgPkr: 332,
    maxPkr: 360,
    sourceType: 'synthetic_demo',
    sourceReference: 'Synthetic Demo Fixture (Official PBS integration in Phase 4)',
  },
];

export const DEMO_TREND_POINTS: DemoTrendPoint[] = [
  { week: 'W1', commodity: 'Wheat Flour Bag (10 kg)', avgPkr: 1310 },
  { week: 'W2', commodity: 'Wheat Flour Bag (10 kg)', avgPkr: 1335 },
  { week: 'W3', commodity: 'Wheat Flour Bag (10 kg)', avgPkr: 1350 },
  { week: 'W4', commodity: 'Wheat Flour Bag (10 kg)', avgPkr: 1365 },
  { week: 'W1', commodity: 'Sugar (White)', avgPkr: 146 },
  { week: 'W2', commodity: 'Sugar (White)', avgPkr: 149 },
  { week: 'W3', commodity: 'Sugar (White)', avgPkr: 152 },
  { week: 'W4', commodity: 'Sugar (White)', avgPkr: 154 },
];

export const DEMO_AGENT_TIMELINE: AgentActivityStep[] = [
  {
    id: 'sim-1',
    label: 'Read Household Budget Context (Simulation)',
    detail: 'Lahore · 5 members · PKR 6,500 remaining for 12 days (PKR 541.67/day).',
    status: 'completed',
    simulated: true,
  },
  {
    id: 'sim-2',
    label: 'Detect Synthetic Price Change (Simulation)',
    detail: 'Cooking oil pack increased by PKR 35/L in demo fixture.',
    status: 'completed',
    simulated: true,
  },
  {
    id: 'sim-3',
    label: 'Propose Replanned Basket (Simulation)',
    detail: 'Switching 10kg Atta to local kiryana quote saves PKR 30 and keeps basket within PKR 6,500.',
    status: 'requires_approval',
    simulated: true,
  },
];

export const DEMO_PROPOSED_CHANGES: ProposedPlanChange[] = [
  {
    id: 'demo-chg-1',
    itemName: 'Chakki Atta (10 kg)',
    currentPlan: 'Sample Supermarket A — PKR 1,380',
    proposedChange: 'Madina Kiryana (Demo Quote) — PKR 1,350',
    deltaPkr: -30,
    reason: 'Offsets synthetic cooking oil price increase while keeping remaining budget intact.',
  },
  {
    id: 'demo-chg-2',
    itemName: 'Black Tea (430g)',
    currentPlan: 'Premium Brand — PKR 540',
    proposedChange: 'Economy Refill Pack — PKR 470',
    deltaPkr: -70,
    reason: 'Optional item substitution suggested to preserve PKR 100 buffer.',
  },
];
