import { Suspense, lazy } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/shared/ErrorBoundary';
import { SplashScreen } from './components/shared/SplashScreen';
import { LoadingSkeleton } from './components/shared/StatusComponents';
import { AppStateProvider } from './context/AppStateContext';
import { AppShell } from './layouts/AppShell';

const HomePage = lazy(() => import('./pages/HomePage').then((m) => ({ default: m.HomePage })));
const RescuePage = lazy(() => import('./pages/RescuePage').then((m) => ({ default: m.RescuePage })));
const HaqCheckPage = lazy(() => import('./pages/HaqCheckPage').then((m) => ({ default: m.HaqCheckPage })));
const KiryanaPage = lazy(() => import('./pages/KiryanaPage').then((m) => ({ default: m.KiryanaPage })));
const ComparePage = lazy(() => import('./pages/ComparePage').then((m) => ({ default: m.ComparePage })));
const PricesPage = lazy(() => import('./pages/PricesPage').then((m) => ({ default: m.PricesPage })));
const AssistantPage = lazy(() => import('./pages/AssistantPage').then((m) => ({ default: m.AssistantPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));

export function AppRoutes() {
  return (
    <Suspense fallback={<div className="p-6"><LoadingSkeleton lines={5} /></div>}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/rescue" element={<RescuePage />} />
          <Route path="/haqcheck" element={<HaqCheckPage />} />
          <Route path="/kiryana" element={<KiryanaPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/prices" element={<PricesPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <AppStateProvider>
        <SplashScreen />
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AppStateProvider>
    </ErrorBoundary>
  );
}

export default App;
