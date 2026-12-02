import {
  Activity,
  Bot,
  Brain,
  Cog,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  MessageSquare,
  ScrollText,
  Server,
  User,
  Users,
  Workflow,
  Wrench,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  label: string;
  path: string;
  icon: LucideIcon;
  /** Plan stage that builds this screen, shown on the placeholder page. */
  stage: string;
};

/** hidden: the group has routes but is not listed in the sidebar. */
export type NavGroup = { title: string; items: NavItem[]; hidden?: boolean };

/**
 * One list drives the sidebar and the routes, so they never get out of sync.
 * Groups follow the Figma sidebar. Integrations is merged into Models & Resources
 * and Simulations into Evaluations, as decided in the completion plan.
 * The order was checked against Figma on 2 Dec. Profile opens from the user
 * card at the bottom of the sidebar, as in Figma, so its group is hidden.
 */
export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Build",
    items: [
      { label: "Dashboard", path: "/", icon: LayoutDashboard, stage: "Stage 1" },
      { label: "Agents", path: "/agents", icon: Bot, stage: "Stage 3" },
      { label: "Agent Groups", path: "/groups", icon: Users, stage: "Stage 6" },
      { label: "Tools", path: "/tools", icon: Wrench, stage: "Stage 3" },
      { label: "Workflow", path: "/workflow", icon: Workflow, stage: "Stage 6" },
      { label: "MCP Servers", path: "/mcp", icon: Server, stage: "Stage 4" },
      { label: "Models & Resources", path: "/models", icon: Cpu, stage: "Stage 3" },
      { label: "Agent Memory", path: "/memory", icon: Brain, stage: "Stage 7" },
      { label: "Physical Agents", path: "/physical", icon: Cog, stage: "Stage 10" },
    ],
  },
  {
    title: "Test",
    items: [
      { label: "Playground", path: "/playground", icon: MessageSquare, stage: "Stage 3" },
      { label: "Evaluations", path: "/evaluations", icon: FlaskConical, stage: "Stage 8" },
    ],
  },
  {
    title: "Observe",
    items: [
      { label: "Logs", path: "/logs", icon: ScrollText, stage: "Stage 8" },
      { label: "Monitoring & Analytics", path: "/monitoring", icon: Activity, stage: "Stage 8" },
    ],
  },
  {
    title: "Account",
    hidden: true,
    items: [{ label: "Profile", path: "/profile", icon: User, stage: "Stage 3" }],
  },
];

export const NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);
