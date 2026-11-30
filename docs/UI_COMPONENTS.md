# Rashan360 AI — UI Component Architecture

## Layout & Navigation
- `AppShell` (`frontend/src/layouts/AppShell.tsx`): Responsive shell combining `DesktopSidebar` (collapsible), sticky top header (`CitySelector`, `LanguageSelector`, Settings, More menu), `DemoModeBanner`, `MobileBottomNav` (`Home`, `Budget`, `Scan` modal for HaqCheck/Kiryana, `Stores`, `Profile`), and `OnboardingModal`.

## Brand & Selectors
- `Brand` / `BrandMark` (`src/components/shared/Brand.tsx`)
- `CitySelector` / `LanguageSelector` (`src/components/shared/Selectors.tsx`)

## Financial & Agent Cards
- `BudgetSummary`, `BudgetProgress`, `DailyAllowanceCard`, `ModuleCard`, `AgentStatusCard` (`src/components/shared/BudgetCards.tsx`)
- `AgentActivityTimeline`, `HumanApprovalCard`, `ProposedPlanChangeCard`, `SourceReferenceList` (`src/components/shared/AgentComponents.tsx`)

## Status & Feedback
- `DataSourceBadge` (all 8 canonical price source types), `FreshnessIndicator`, `BackendStatus`, `DemoModeBanner`, `PageHeader`, `EmptyState`, `ErrorState`, `LoadingSkeleton` (`src/components/shared/StatusComponents.tsx`)
- `ErrorBoundary` (`src/components/shared/ErrorBoundary.tsx`)

## Modals & Form Controls
- `AccessibleModal`, `ConfirmationDialog` (`src/components/ui/AccessibleModal.tsx`)
- `FormField`, `CurrencyInput`, `QuantityInput`, `DateInput`, `FileUpload` (`src/components/ui/FormControls.tsx`)

## Feature-Specific Components (Integration-Ready for Phases 4–11)
- **Rashan Rescue**: `ShoppingPlanSummary`, `GroceryPlanTable`, `StoreAllocationCard`, `BudgetShortfallAlert`, `ProposedSubstitutionCard`, `PlanApprovalDialog` (`src/features/rescue/RescueResultComponents.tsx`)
- **HaqCheck 2.0**: `EvidencePreview`, `ReceiptItemTable`, `ArithmeticCheckCard`, `ShelfPriceComparison`, `OfficialPriceComparison`, `AuditSummary`, `ComplaintDraftPreview` (`src/features/haqcheck/HaqCheckComponents.tsx`)
- **Kiryana Connect**: `QuotationItemTable` (`src/features/kiryana/QuotationItemTable.tsx`)
- **MartCompare**: `ProductCard`, `PriceComparisonTable` (`src/features/compare/CompareComponents.tsx`)
