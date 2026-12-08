import { Route, Routes } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import AgentsPage from "./pages/AgentsPage";
import DashboardPage from "./pages/DashboardPage";
import LoginPage from "./pages/LoginPage";
import LogsPage from "./pages/LogsPage";
import McpServersPage from "./pages/McpServersPage";
import ModelsPage from "./pages/ModelsPage";
import PlaygroundPage from "./pages/PlaygroundPage";
import ProfilePage from "./pages/ProfilePage";
import ToolsPage from "./pages/ToolsPage";
import WorkflowPage from "./pages/WorkflowPage";
import PlaceholderPage from "./pages/PlaceholderPage";
import { NAV_ITEMS } from "./lib/navigation";

/* Screens that are already built. Every other sidebar item shows a placeholder. */
const BUILT = ["/", "/models", "/agents", "/tools", "/playground", "/mcp", "/logs", "/profile", "/workflow"];

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<AppShell />}>
        <Route index element={<DashboardPage />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/tools" element={<ToolsPage />} />
        <Route path="/playground" element={<PlaygroundPage />} />
        <Route path="/mcp" element={<McpServersPage />} />
        <Route path="/logs" element={<LogsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/workflow" element={<WorkflowPage />} />
        {NAV_ITEMS.filter((i) => !BUILT.includes(i.path)).map((i) => (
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
