import { describe, expect, it } from 'vitest';
import {
  calculateBudgetSummary,
  calculateDailyAllowance,
  calculateDaysUntilReset,
  calculateReceiptArithmetic,
  validateEvidenceFile,
} from '../src/utils/finance';

describe('Fixed-precision financial, date, receipt, and upload utilities', () => {
  it('rejects invalid negative budget inputs and non-finite currency values', () => {
    const res = calculateBudgetSummary(-5000, 1000);
    expect(res.isValid).toBe(false);
    expect(res.validationError).toMatch(/positive/i);

    const negSpent = calculateBudgetSummary(25000, -100);
    expect(negSpent.isValid).toBe(false);

    expect(calculateBudgetSummary(Number.NaN, 0).isValid).toBe(false);
    expect(calculateBudgetSummary(Number.POSITIVE_INFINITY, 0).isValid).toBe(false);
  });

  it('handles spending exceeding budget cleanly without negative daily allowance', () => {
    const overspent = calculateBudgetSummary(25000, 28500);
    expect(overspent.isValid).toBe(true);
    expect(overspent.isOverspent).toBe(true);
    expect(overspent.remainingPkr).toBe(-3500);
    expect(overspent.percentUsed).toBe(100);
    expect(calculateDailyAllowance(overspent.remainingPkr, 12)).toBe(0);
  });

  it('calculates remaining budget and daily allowance accurately (Lahore demo case)', () => {
    const summary = calculateBudgetSummary(25000, 18500);
    expect(summary.isValid).toBe(true);
    expect(summary.remainingPkr).toBe(6500);
    expect(summary.percentUsed).toBe(74);
    expect(summary.isOverspent).toBe(false);

    const daily = calculateDailyAllowance(6500, 12);
    expect(daily).toBe(541.67);
  });

  it('handles past budget-reset dates and zero remaining days cleanly', () => {
    const ref = new Date('2026-11-30T10:00:00Z');

    const past = calculateDaysUntilReset('2026-11-25', ref);
    expect(past.isPast).toBe(true);
    expect(past.daysRemaining).toBe(0);
    expect(past.warning).toMatch(/past/i);

    const today = calculateDaysUntilReset('2026-11-30', ref);
    expect(today.isPast).toBe(false);
    expect(today.daysRemaining).toBe(0);
    expect(today.warning).toMatch(/0 days remaining/i);

    expect(calculateDailyAllowance(6500, 0)).toBeNull();
    expect(calculateDailyAllowance(6500, -2)).toBeNull();
  });

  it('computes manual receipt arithmetic, discrepancies, and repeated items', () => {
    const audit = calculateReceiptArithmetic({
      storeName: 'Test Mart',
      cityId: 'lahore',
      receiptDate: '2026-11-30',
      declaredGrandTotalPkr: 2000,
      rows: [
        {
          id: '1',
          productName: 'Cooking Oil',
          brand: 'A',
          quantity: 2,
          unit: 'L',
          unitPricePkr: 540,
          lineTotalPkr: 1080,
          discountPkr: 0,
          taxPkr: 0,
        },
        {
          id: '2',
          productName: 'Cooking Oil',
          brand: 'A',
          quantity: 1,
          unit: 'L',
          unitPricePkr: 540,
          lineTotalPkr: 600, // 60 PKR line mismatch
          discountPkr: 20,
          taxPkr: 10,
        },
      ],
    });

    expect(audit.computedSubtotalPkr).toBe(1680);
    expect(audit.totalDiscountPkr).toBe(20);
    expect(audit.totalTaxPkr).toBe(10);
    expect(audit.computedGrandTotalPkr).toBe(1670);
    expect(audit.hasGrandTotalMismatch).toBe(true);
    expect(audit.grandTotalDiscrepancyPkr).toBe(330);
    expect(audit.rowAudits[1].hasLineMismatch).toBe(true);
    expect(audit.rowAudits[1].lineDiscrepancyPkr).toBe(60);
    expect(audit.repeatedProductNames).toContain('cooking oil');
  });

  it('rejects invalid upload MIME types and oversized files', () => {
    const invalidType = validateEvidenceFile({
      name: 'malware.exe',
      type: 'application/x-msdownload',
      size: 1024,
    });
    expect(invalidType.valid).toBe(false);
    expect(invalidType.error).toMatch(/Unsupported file type/i);

    const oversized = validateEvidenceFile({
      name: 'huge.jpg',
      type: 'image/jpeg',
      size: 6 * 1024 * 1024,
    });
    expect(oversized.valid).toBe(false);
    expect(oversized.error).toMatch(/5 MB/i);

    const validPng = validateEvidenceFile({
      name: 'receipt.png',
      type: 'image/png',
      size: 250_000,
    });
    expect(validPng.valid).toBe(true);
  });
});
