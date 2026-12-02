import { useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Bot,
  ChevronLeft,
  ChevronRight,
  Home,
  Menu,
  ReceiptText,
  Scale,
  ScanLine,
  Settings,
  Store,
  TrendingUp,
  User,
  Wallet,
} from 'lucide-react';
import { Brand } from '../components/shared/Brand';
import { OfflineAndPwaBanner } from '../components/shared/OfflineAndPwaBanner';
import { OnboardingModal } from '../components/shared/OnboardingModal';
import { CitySelector, LanguageSelector } from '../components/shared/Selectors';
import { DemoModeBanner } from '../components/shared/StatusComponents';
import { AccessibleModal } from '../components/ui/AccessibleModal';
import { useAppState } from '../context/AppStateContext';

export function DesktopSidebar({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
}) {
  const { t } = useAppState();

  const items = [
    { to: '/', label: t.nav.home, icon: Home, end: true },
    { to: '/rescue', label: t.nav.rescue, icon: Wallet, end: false },
    { to: '/haqcheck', label: t.nav.haqcheck, icon: ReceiptText, end: false },
    { to: '/kiryana', label: t.nav.kiryana, icon: Store, end: false },
    { to: '/compare', label: t.nav.compare, icon: Scale, end: false },
    { to: '/prices', label: t.nav.prices, icon: TrendingUp, end: false },
    { to: '/assistant', label: t.nav.assistant, icon: Bot, end: false },
    { to: '/settings', label: t.nav.settings, icon: Settings, end: false },
  ] as const;

  return (
    <aside
      aria-label="Desktop sidebar navigation"
      className={`hidden shrink-0 border-e border-[#E2E8F0] bg-white lg:flex lg:flex-col ${
        collapsed ? 'w-20' : 'w-64'
      } transition-[width]`}
    >
      <div className="flex h-16 items-center justify-between border-b border-[#E2E8F0] px-4">
        <Link to="/" className="min-w-0 focus:outline-none">
          <Brand compact={collapsed} />
        </Link>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A]"
        >
          {collapsed ? (
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          ) : (
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 p-3">
        {items.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              `flex min-h-11 items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-[#14532D] text-white'
                  : 'text-[#64748B] hover:bg-[#DCFCE7]/50 hover:text-[#14532D]'
              } ${collapsed ? 'justify-center px-2' : ''}`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {!collapsed && (
        <div className="border-t border-[#E2E8F0] p-4 text-[11px] text-[#64748B]">
          <p className="font-semibold text-[#0F172A]">Team Agents of Change</p>
          <p className="mt-0.5">{t.brandTagline}</p>
        </div>
      )}
    </aside>
  );
}

export function MobileBottomNav({
  onOpenScanSheet,
}: {
  onOpenScanSheet: () => void;
}) {
  const { t } = useAppState();
  const location = useLocation();
  const isScanActive =
    location.pathname.startsWith('/haqcheck') ||
    location.pathname.startsWith('/kiryana');

  return (
    <nav
      aria-label="Mobile bottom navigation"
      className="safe-area-bottom fixed inset-x-0 bottom-0 z-30 border-t border-[#E2E8F0] bg-white lg:hidden"
    >
      <div className="mx-auto grid max-w-md grid-cols-5">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
              isActive ? 'text-[#14532D]' : 'text-[#64748B]'
            }`
          }
        >
          <Home className="h-5 w-5" aria-hidden="true" />
          <span>{t.nav.home}</span>
        </NavLink>

        <NavLink
          to="/rescue"
          className={({ isActive }) =>
            `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
              isActive ? 'text-[#14532D]' : 'text-[#64748B]'
            }`
          }
        >
          <Wallet className="h-5 w-5" aria-hidden="true" />
          <span>{t.nav.mobileBudget}</span>
        </NavLink>

        <button
          type="button"
          onClick={onOpenScanSheet}
          aria-label="Open Scan options (HaqCheck and Kiryana Connect)"
          className={`flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
            isScanActive ? 'text-[#14532D]' : 'text-[#64748B]'
          }`}
        >
          <ScanLine className="h-5 w-5" aria-hidden="true" />
          <span>{t.nav.mobileScan}</span>
        </button>

        <NavLink
          to="/compare"
          className={({ isActive }) =>
            `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
              isActive ? 'text-[#14532D]' : 'text-[#64748B]'
            }`
          }
        >
          <Scale className="h-5 w-5" aria-hidden="true" />
          <span>{t.nav.mobileStores}</span>
        </NavLink>

        <NavLink
          to="/settings"
          className={({ isActive }) =>
            `flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium ${
              isActive ? 'text-[#14532D]' : 'text-[#64748B]'
            }`
          }
        >
          <User className="h-5 w-5" aria-hidden="true" />
          <span>{t.nav.mobileProfile}</span>
        </NavLink>
      </div>
    </nav>
  );
}

export function AppShell() {
  const { t } = useAppState();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [scanSheetOpen, setScanSheetOpen] = useState(false);
  const [moreMenuOpen, setMoreMenuOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-[#0F172A]">
      <a href="#main-content" className="skip-link">
        {t.nav.home === 'ہوم' ? 'اصل مواد پر جائیں' : 'Skip to main content'}
      </a>
      <DesktopSidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((v) => !v)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <DemoModeBanner />
        <OfflineAndPwaBanner />

        <header className="sticky top-0 z-20 border-b border-[#E2E8F0] bg-white">
          <div className="mx-auto flex min-h-16 max-w-6xl flex-wrap items-center justify-between gap-1.5 px-2.5 py-1.5 sm:flex-nowrap sm:gap-2 sm:px-6 sm:py-0">
            <div className="flex min-w-0 items-center gap-1.5 lg:hidden">
              <Link to="/" aria-label="Rashan360 AI Home" className="shrink-0">
                <Brand compact />
              </Link>
            </div>

            <div className="hidden items-center gap-2 lg:flex">
              <p className="text-xs font-medium text-[#475569]">
                {t.brandTagline}
              </p>
            </div>

            <div className="flex min-w-0 items-center gap-1.5 sm:gap-2">
              <CitySelector id="header-city-selector" compact />
              <LanguageSelector compact />
              <Link
                to="/settings"
                aria-label={t.nav.settings}
                className="hidden min-h-11 min-w-11 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-slate-50 lg:inline-flex"
              >
                <Settings className="h-4 w-4" aria-hidden="true" />
              </Link>
              <button
                type="button"
                onClick={() => setMoreMenuOpen(true)}
                aria-label="Open navigation menu"
                className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg border border-[#E2E8F0] bg-white text-[#0F172A] hover:bg-slate-50 lg:hidden"
              >
                <Menu className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 pt-5 pb-24 sm:px-6 lg:pb-10">
          <Outlet />
        </main>
      </div>

      <MobileBottomNav onOpenScanSheet={() => setScanSheetOpen(true)} />

      <AccessibleModal
        open={scanSheetOpen}
        onClose={() => setScanSheetOpen(false)}
        title="Scan & Verify"
        description="Choose a receipt audit or local shop quotation workflow."
        maxWidthClass="max-w-sm"
      >
        <div className="space-y-2.5">
          <Link
            to="/haqcheck"
            onClick={() => setScanSheetOpen(false)}
            className="flex min-h-14 items-center gap-3 rounded-xl border border-[#E2E8F0] p-3.5 hover:border-[#16A34A]"
          >
            <ReceiptText className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
            <div>
              <p className="text-sm font-semibold text-[#0F172A]">{t.nav.haqcheck}</p>
              <p className="text-xs text-[#64748B]">Three-layer receipt & shelf price audit</p>
            </div>
          </Link>
          <Link
            to="/kiryana"
            onClick={() => setScanSheetOpen(false)}
            className="flex min-h-14 items-center gap-3 rounded-xl border border-[#E2E8F0] p-3.5 hover:border-[#16A34A]"
          >
            <Store className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
            <div>
              <p className="text-sm font-semibold text-[#0F172A]">{t.nav.kiryana}</p>
              <p className="text-xs text-[#64748B]">Digitize local shop & WhatsApp quotations</p>
            </div>
          </Link>
        </div>
      </AccessibleModal>

      <AccessibleModal
        open={moreMenuOpen}
        onClose={() => setMoreMenuOpen(false)}
        title="All Modules"
        maxWidthClass="max-w-sm"
      >
        <div className="space-y-1.5">
          {[
            { to: '/', label: t.nav.home, icon: Home },
            { to: '/rescue', label: t.nav.rescue, icon: Wallet },
            { to: '/haqcheck', label: t.nav.haqcheck, icon: ReceiptText },
            { to: '/kiryana', label: t.nav.kiryana, icon: Store },
            { to: '/compare', label: t.nav.compare, icon: Scale },
            { to: '/prices', label: t.nav.prices, icon: TrendingUp },
            { to: '/assistant', label: t.nav.assistant, icon: Bot },
            { to: '/settings', label: t.nav.settings, icon: Settings },
          ].map(({ to, label, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              onClick={() => setMoreMenuOpen(false)}
              className="flex min-h-11 items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-[#0F172A] hover:bg-[#DCFCE7]/50"
            >
              <Icon className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
              <span>{label}</span>
            </Link>
          ))}
        </div>
      </AccessibleModal>

      <OnboardingModal />
    </div>
  );
}
