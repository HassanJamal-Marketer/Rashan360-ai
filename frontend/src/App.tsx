import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/shared/ErrorBoundary';
import { AppStateProvider } from './context/AppStateContext';
import { AppShell } from './layouts/AppShell';
import { AssistantPage } from './pages/AssistantPage';
import { ComparePage } from './pages/ComparePage';
import { HaqCheckPage } from './pages/HaqCheckPage';
import { HomePage } from './pages/HomePage';
import { KiryanaPage } from './pages/KiryanaPage';
import { PricesPage } from './pages/PricesPage';
import { RescuePage } from './pages/RescuePage';
import { SettingsPage } from './pages/SettingsPage';

export function AppRoutes() {
  return (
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
  );
}

export function App() {
  return (
    <ErrorBoundary>
      <AppStateProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AppStateProvider>
    </ErrorBoundary>
  );
}

export default App;
