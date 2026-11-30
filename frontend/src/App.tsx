import { Route, Routes } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import DashboardPage from "./pages/DashboardPage";
import LoginPage from "./pages/LoginPage";
import PlaceholderPage from "./pages/PlaceholderPage";
import { NAV_ITEMS } from "./lib/navigation";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        {NAV_ITEMS.filter((i) => i.path !== "/").map((i) => (
          <Route
            key={i.path}
            path={i.path}
            element={<PlaceholderPage title={i.label} stage={i.stage} />}
          />
        ))}
        <Route path="*" element={<PlaceholderPage title="Page not found" />} />
      </Route>
    </Routes>
  );
}
