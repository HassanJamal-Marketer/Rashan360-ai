/**
 * Fixed-precision integer-paisa financial & date calculations for Rashan360 AI.
 * Never rely on floating-point drift or LLM arithmetic for financial totals.
 */

import type { ManualReceiptDraft, MeasurementUnit } from '../types/domain';

export function toPaisa(pkr: number): number {
  if (!Number.isFinite(pkr)) return 0;
  return Math.round(pkr * 100);
}

export function fromPaisa(paisa: number): number {
  return paisa / 100;
}

export function formatPKR(
  amountPkr: number,
  options: { decimals?: number } = {}
): string {
  const safe = Number.isFinite(amountPkr) ? amountPkr : 0;
  const decimals = options.decimals ?? (Number.isInteger(safe) ? 0 : 2);
  const formatted = new Intl.NumberFormat('en-PK', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(safe);
  return `PKR ${formatted}`;
}

export interface BudgetCalculation {
  isValid: boolean;
  validationError: string | null;
  totalBudgetPkr: number;
  spentPkr: number;
  remainingPkr: number;
  percentUsed: number;
  isOverspent: boolean;
}

export function calculateBudgetSummary(
  totalBudgetPkr: number,
  spentPkr: number
): BudgetCalculation {
  if (!Number.isFinite(totalBudgetPkr) || totalBudgetPkr < 0) {
    return {
      isValid: false,
      validationError: 'Monthly budget must be zero or a positive amount.',
      totalBudgetPkr: 0,
      spentPkr: 0,
      remainingPkr: 0,
      percentUsed: 0,
      isOverspent: false,
    };
  }
  if (!Number.isFinite(spentPkr) || spentPkr < 0) {
    return {
      isValid: false,
      validationError: 'Spent amount cannot be negative.',
      totalBudgetPkr,
      spentPkr: 0,
      remainingPkr: totalBudgetPkr,
      percentUsed: 0,
      isOverspent: false,
    };
  }

  const totalPaisa = toPaisa(totalBudgetPkr);
  const spentPaisa = toPaisa(spentPkr);
  const remainingPaisa = totalPaisa - spentPaisa;
  const percentUsed =
    totalPaisa > 0 ? Math.min(100, Math.round((spentPaisa / totalPaisa) * 100)) : 0;

  return {
    isValid: true,
    validationError: null,
    totalBudgetPkr: fromPaisa(totalPaisa),
    spentPkr: fromPaisa(spentPaisa),
    remainingPkr: fromPaisa(remainingPaisa),
    percentUsed,
    isOverspent: remainingPaisa < 0,
  };
}

export interface ResetDateInfo {
  hasDate: boolean;
  isPast: boolean;
  daysRemaining: number;
  warning: string | null;
}

export function calculateDaysUntilReset(
  resetDateIso: string,
  referenceDate: Date = new Date()
): ResetDateInfo {
  if (!resetDateIso || !/^\d{4}-\d{2}-\d{2}$/.test(resetDateIso)) {
    return {
      hasDate: false,
      isPast: false,
      daysRemaining: 0,
      warning: null,
    };
  }

  const [year, month, day] = resetDateIso.split('-').map(Number);
  const targetUtc = Date.UTC(year, month - 1, day);
  const refUtc = Date.UTC(
    referenceDate.getFullYear(),
    referenceDate.getMonth(),
    referenceDate.getDate()
  );

  const diffDays = Math.round((targetUtc - refUtc) / (1000 * 60 * 60 * 24));
  if (diffDays < 0) {
    return {
      hasDate: true,
      isPast: true,
      daysRemaining: 0,
      warning: 'Budget-reset date is in the past. Update your next salary date.',
    };
  }
  if (diffDays === 0) {
    return {
      hasDate: true,
      isPast: false,
      daysRemaining: 0,
      warning: 'Budget resets today (0 days remaining).',
    };
  }

  return {
    hasDate: true,
    isPast: false,
    daysRemaining: diffDays,
    warning: null,
  };
}

export function calculateDailyAllowance(
  remainingPkr: number,
  daysRemaining: number
): number | null {
  if (!Number.isFinite(remainingPkr) || !Number.isFinite(daysRemaining)) {
    return null;
  }
  if (daysRemaining <= 0) {
    return null;
  }
  const remainingPaisa = toPaisa(remainingPkr);
  if (remainingPaisa <= 0) {
    return 0;
  }
  const dailyPaisa = Math.round(remainingPaisa / daysRemaining);
  return fromPaisa(dailyPaisa);
}

export function convertCompatibleUnits(
  quantity: number,
  fromUnit: MeasurementUnit,
  toUnit: MeasurementUnit
): number | null {
  if (fromUnit === toUnit) return quantity;
  if (fromUnit === 'g' && toUnit === 'kg') return quantity / 1000;
  if (fromUnit === 'kg' && toUnit === 'g') return quantity * 1000;
  if (fromUnit === 'ml' && toUnit === 'L') return quantity / 1000;
  if (fromUnit === 'L' && toUnit === 'ml') return quantity * 1000;
  return null;
}

export interface ReceiptRowAudit {
  rowId: string;
  productName: string;
  expectedLineTotalPkr: number;
  enteredLineTotalPkr: number;
  lineDiscrepancyPkr: number;
  hasLineMismatch: boolean;
}

export interface ReceiptArithmeticPreview {
  rowAudits: ReceiptRowAudit[];
  computedSubtotalPkr: number;
  totalDiscountPkr: number;
  totalTaxPkr: number;
  computedGrandTotalPkr: number;
  declaredGrandTotalPkr: number;
  grandTotalDiscrepancyPkr: number;
  hasGrandTotalMismatch: boolean;
  repeatedProductNames: string[];
}

export function calculateReceiptArithmetic(
  draft: ManualReceiptDraft
): ReceiptArithmeticPreview {
  let subtotalPaisa = 0;
  let discountPaisa = 0;
  let taxPaisa = 0;
  const seenCounts = new Map<string, number>();

  const rowAudits: ReceiptRowAudit[] = draft.rows.map((row) => {
    const qty = Number.isFinite(row.quantity) && row.quantity > 0 ? row.quantity : 0;
    const unitPaisa = toPaisa(Math.max(0, row.unitPricePkr));
    const expectedLinePaisa = Math.round(qty * unitPaisa);
    const enteredLinePaisa = toPaisa(Math.max(0, row.lineTotalPkr));
    const rowDiscountPaisa = toPaisa(Math.max(0, row.discountPkr));
    const rowTaxPaisa = toPaisa(Math.max(0, row.taxPkr));

    subtotalPaisa += enteredLinePaisa;
    discountPaisa += rowDiscountPaisa;
    taxPaisa += rowTaxPaisa;

    const normalizedName = row.productName.trim().toLowerCase();
    if (normalizedName) {
      seenCounts.set(normalizedName, (seenCounts.get(normalizedName) ?? 0) + 1);
    }

    const diffPaisa = enteredLinePaisa - expectedLinePaisa;
    return {
      rowId: row.id,
      productName: row.productName || 'Unnamed item',
      expectedLineTotalPkr: fromPaisa(expectedLinePaisa),
      enteredLineTotalPkr: fromPaisa(enteredLinePaisa),
      lineDiscrepancyPkr: fromPaisa(diffPaisa),
      hasLineMismatch: Math.abs(diffPaisa) >= 1,
    };
  });

  const computedGrandPaisa = subtotalPaisa - discountPaisa + taxPaisa;
  const declaredGrandPaisa = toPaisa(Math.max(0, draft.declaredGrandTotalPkr));
  const grandDiffPaisa = declaredGrandPaisa - computedGrandPaisa;

  const repeatedProductNames = Array.from(seenCounts.entries())
    .filter(([, count]) => count > 1)
    .map(([name]) => name);

  return {
    rowAudits,
    computedSubtotalPkr: fromPaisa(subtotalPaisa),
    totalDiscountPkr: fromPaisa(discountPaisa),
    totalTaxPkr: fromPaisa(taxPaisa),
    computedGrandTotalPkr: fromPaisa(computedGrandPaisa),
    declaredGrandTotalPkr: fromPaisa(declaredGrandPaisa),
    grandTotalDiscrepancyPkr: fromPaisa(grandDiffPaisa),
    hasGrandTotalMismatch: Math.abs(grandDiffPaisa) >= 1,
    repeatedProductNames,
  };
}

export const ALLOWED_EVIDENCE_TYPES = [
  'image/jpeg',
  'image/png',
  'image/webp',
  'application/pdf',
] as const;

export const MAX_EVIDENCE_BYTES = 5 * 1024 * 1024; // 5 MB

export function validateEvidenceFile(file: {
  name: string;
  type: string;
  size: number;
}): { valid: boolean; error: string | null } {
  const allowed: readonly string[] = ALLOWED_EVIDENCE_TYPES;
  if (!allowed.includes(file.type)) {
    return {
      valid: false,
      error: `Unsupported file type (${file.type || 'unknown'}). Allowed: JPG, PNG, WebP, or PDF.`,
    };
  }
  if (file.size <= 0) {
    return {
      valid: false,
      error: 'Selected file is empty.',
    };
  }
  if (file.size > MAX_EVIDENCE_BYTES) {
    return {
      valid: false,
      error: 'File exceeds the 5 MB safety limit. Please upload a smaller image or PDF.',
    };
  }
  return { valid: true, error: null };
}
