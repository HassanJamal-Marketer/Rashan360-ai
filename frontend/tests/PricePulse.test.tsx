import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppStateProvider } from '../src/context/AppStateContext';
import { PricesPage } from '../src/pages/PricesPage';

describe('Phase 11 PricePulse Analytics Page', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders Market Trends, City Comparison, Personal Inflation with coverage warning, and My Spending tabs', async () => {
    const user = userEvent.setup();

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/api/v1/analytics/market/trends')) {
        return new Response(
          JSON.stringify({
            city_id: 'lahore',
            city_name: 'Lahore',
            product_id: 'white_sugar',
            product_name: 'White Sugar',
            specification: 'Refined',
            price_kind: 'PBS_AVERAGE',
            normalized_unit: 'kg',
            observation_count: 2,
            available_dates: ['2026-11-12', '2026-11-26'],
            series: [
              {
                observation_date: '2026-11-12',
                publication_date: '2026-11-12',
                retrieved_at: null,
                normalized_unit: 'kg',
                pbs_minimum_pkr: '138.00',
                pbs_average_pkr: '142.00',
                pbs_maximum_pkr: '148.00',
                selected_price_pkr: '142.00',
                source_reference: 'PBS SPI W1',
              },
              {
                observation_date: '2026-11-26',
                publication_date: '2026-11-26',
                retrieved_at: null,
                normalized_unit: 'kg',
                pbs_minimum_pkr: '140.00',
                pbs_average_pkr: '144.03',
                pbs_maximum_pkr: '150.00',
                selected_price_pkr: '144.03',
                source_reference: 'PBS SPI W3',
              },
            ],
            period_change: {
              from_date: '2026-11-12',
              to_date: '2026-11-26',
              available: true,
              absolute_change_pkr: '2.03',
              percentage_change_display: '1.43',
              direction: 'increased',
            },
            latest_change: {
              from_date: '2026-11-12',
              to_date: '2026-11-26',
              available: true,
              absolute_change_pkr: '2.03',
              percentage_change_display: '1.43',
              direction: 'increased',
            },
            methodology_note: 'Exact stored PBS observations.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/analytics/market/movers')) {
        return new Response(
          JSON.stringify({
            city_id: 'lahore',
            city_name: 'Lahore',
            price_kind: 'PBS_AVERAGE',
            available_dates: ['2026-11-19', '2026-11-26'],
            baseline_date: '2026-11-19',
            current_date: '2026-11-26',
            comparable_count: 1,
            increases: [
              {
                product_id: 'white_sugar',
                product_name: 'White Sugar',
                city_id: 'lahore',
                city_name: 'Lahore',
                normalized_unit: 'kg',
                price_kind: 'PBS_AVERAGE',
                baseline_date: '2026-11-19',
                current_date: '2026-11-26',
                previous_price_pkr: '142.00',
                current_price_pkr: '144.03',
                absolute_change_pkr: '2.03',
                percentage_change_display: '1.43',
                direction: 'increased',
                source_reference: 'PBS SPI',
              },
            ],
            decreases: [],
            unchanged: [],
            note: 'City-level PBS changes.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/analytics/market/cities')) {
        return new Response(
          JSON.stringify({
            product_id: 'white_sugar',
            product_name: 'White Sugar',
            specification: 'Refined',
            price_kind: 'PBS_AVERAGE',
            normalized_unit: 'kg',
            observation_date: '2026-11-26',
            date_fallback_disclosed: false,
            available_dates: ['2026-11-26'],
            reference_city_id: 'lahore',
            reference_city_name: 'Lahore',
            reference_price_pkr: '144.03',
            city_count: 2,
            cities: [
              {
                city_id: 'sargodha',
                city_name: 'Sargodha',
                province: 'Punjab',
                observed_price_pkr: '140.00',
                normalized_unit: 'kg',
                observation_date: '2026-11-26',
                source_reference: 'PBS SPI',
                is_reference_city: false,
                difference_from_reference_pkr: '-4.03',
                difference_from_reference_pct: '-2.80',
              },
              {
                city_id: 'lahore',
                city_name: 'Lahore',
                province: 'Punjab',
                observed_price_pkr: '144.03',
                normalized_unit: 'kg',
                observation_date: '2026-11-26',
                source_reference: 'PBS SPI',
                is_reference_city: true,
                difference_from_reference_pkr: '0.00',
                difference_from_reference_pct: '0.00',
              },
            ],
            note: 'Cross-city PBS comparison.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.endsWith('/api/v1/analytics/baskets')) {
        return new Response(
          JSON.stringify([
            {
              id: 'b-1',
              name: 'My Monthly Staples Basket',
              city_id: 'lahore',
              city_name: 'Lahore',
              price_source_type: 'pbs_spi',
              price_kind: 'PBS_AVERAGE',
              active_version_id: 'bv-1',
              active_version: { version_number: 1, baseline_date: '2026-11-12', items: [] },
            },
          ]),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/analytics/baskets/b-1/index')) {
        return new Response(
          JSON.stringify({
            basket_id: 'b-1',
            basket_name: 'My Monthly Staples Basket',
            version_id: 'bv-1',
            version_number: 1,
            city_id: 'lahore',
            city_name: 'Lahore',
            price_kind: 'PBS_AVERAGE',
            baseline_date: '2026-11-12',
            current_date: '2026-11-26',
            available_dates: ['2026-11-12', '2026-11-26'],
            coverage: {
              matched_item_count: 2,
              total_item_count: 3,
              coverage_pct: '66.67',
              is_complete_coverage: false,
              missing_baseline_items: [],
              missing_current_items: ['cooking_oil'],
              incompatible_items: [],
            },
            full_basket: { available: false, label: 'Unavailable' },
            matched_subset: {
              available: true,
              label: 'Matched-subset indicator',
              matched_item_count: 2,
              total_item_count: 3,
              coverage_pct: '66.67',
              baseline_matched_pkr: '2700.00',
              current_matched_pkr: '2950.00',
              additional_funds_required_pkr: '250.00',
              matched_subset_inflation_display: '9.26',
              purchasing_power: { available: true, purchasing_power_display: '91.53', purchasing_power_loss_display: '8.47', note: '' },
            },
            contributions: [],
            methodology_disclaimer: 'NOT official Pakistan CPI.',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/analytics/spending')) {
        return new Response(
          JSON.stringify({
            has_active_cycle: true,
            budget_cycle_id: 'cyc-1',
            spending: {
              opening_confirmed_spending_pkr: '18500.00',
              recorded_confirmed_purchases_pkr: '1550.00',
              total_accounted_spending_pkr: '20050.00',
              confirmed_purchase_count: 2,
              unallocated_historical_spending_pkr: '18500.00',
              opening_spending_disclosure: 'Opening spending is separate.',
            },
            categories: [
              { category_id: 'flour', category_name: 'Flour and grains', amount_minor: 125000, amount_pkr: '1250.00', share_of_recorded_purchases_pct: '80.65' },
            ],
            stores: [],
            daily_series: [],
            budget_utilization: {
              original_allocation_pkr: '25000.00',
              confirmed_adjustments_pkr: '0.00',
              adjusted_allocation_pkr: '25000.00',
              total_accounted_spending_pkr: '20050.00',
              actual_remaining_budget_pkr: '4950.00',
              protected_reserve_pkr: '500.00',
              available_planning_pkr: '4450.00',
              utilization_pct: '80.20',
              is_overspent: false,
            },
            spending_pace: null,
            future_projection: null,
            savings_intelligence: { estimated_plan_revision_savings_pkr: null, realized_verified_savings_pkr: null, note: '' },
            receipt_intelligence: {
              confirmed_receipt_count: 1,
              audited_receipt_count: 1,
              receipts_with_findings_count: 0,
              arithmetic_discrepancy_pkr: '0.00',
              shelf_price_discrepancy_pkr: '0.00',
              verified_notified_price_findings_count: 0,
              note: 'Layers kept separate.',
            },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/analytics/insights')) {
        return new Response(
          JSON.stringify({ source: 'deterministic_rules', city_id: 'lahore', insight_count: 0, insights: [] }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(
      <MemoryRouter>
        <AppStateProvider>
          <PricesPage />
        </AppStateProvider>
      </MemoryRouter>
    );

    // Tab 1: Market Trends
    await waitFor(() => {
      expect(screen.getByText(/PKR 144\.03/)).toBeInTheDocument();
    });

    // Tab 2: City Comparison
    await user.click(screen.getByRole('button', { name: 'City Comparison' }));
    await waitFor(() => {
      expect(screen.getByText(/Sargodha/i)).toBeInTheDocument();
      expect(screen.getByText(/PKR 140\.00\/kg/)).toBeInTheDocument();
    });

    // Tab 3: Personal Inflation (coverage warning)
    await user.click(screen.getByRole('button', { name: 'Personal Inflation' }));
    await waitFor(() => {
      expect(screen.getByText(/Incomplete Comparable Coverage/i)).toBeInTheDocument();
      expect(screen.getByText(/9\.26%/)).toBeInTheDocument();
    });

    // Tab 4: My Spending
    await user.click(screen.getByRole('button', { name: 'My Spending' }));
    await waitFor(() => {
      expect(screen.getByText(/PKR 20050\.00/)).toBeInTheDocument();
      expect(screen.getByText(/80\.20%/)).toBeInTheDocument();
    });
  });
});
