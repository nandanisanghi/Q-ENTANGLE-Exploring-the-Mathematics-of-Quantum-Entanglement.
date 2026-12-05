import { Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import DashboardPage from "@/features/dashboard/DashboardPage";
import StateLabPage from "@/features/state-laboratory/StateLabPage";
import ExplorerPage from "@/features/entanglement-explorer/ExplorerPage";
import DiscoveryPage from "@/features/discovery-studio/DiscoveryPage";
import ClassificationPage from "@/features/classification/ClassificationPage";
import ExperimentsPage from "@/features/experiments/ExperimentsPage";
import NoisePage from "@/features/noise-laboratory/NoisePage";
import VerificationPage from "@/features/verification/VerificationPage";
import RepositoryPage from "@/features/repository/RepositoryPage";
import BenchmarksPage from "@/features/repository/BenchmarksPage";
import SettingsPage from "@/features/settings/SettingsPage";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<DashboardPage />} />
        <Route path="states" element={<StateLabPage />} />
        <Route path="explorer" element={<ExplorerPage />} />
        <Route path="discovery" element={<DiscoveryPage />} />
        <Route path="classification" element={<ClassificationPage />} />
        <Route path="experiments" element={<ExperimentsPage />} />
        <Route path="noise" element={<NoisePage />} />
        <Route path="verification" element={<VerificationPage />} />
        <Route path="repository" element={<RepositoryPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<div className="text-sm text-muted">Page not found.</div>} />
      </Route>
    </Routes>
  );
}
