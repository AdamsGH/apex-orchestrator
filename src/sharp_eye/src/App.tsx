import { Refine } from "@refinedev/core";
import { ThemedLayoutV2, useNotificationProvider } from "@refinedev/antd";
import routerProvider from "@refinedev/react-router";
import { BrowserRouter, Routes, Route, Outlet } from "react-router-dom";
import { ConfigProvider, theme, App as AntdApp } from "antd";
import {
  DashboardOutlined,
  OrderedListOutlined,
  ThunderboltOutlined,
  FileTextOutlined,
  ApartmentOutlined,
} from "@ant-design/icons";

import "@refinedev/antd/dist/reset.css";

import { dataProvider } from "./providers/data-provider";
import { liveProvider } from "./providers/live-provider";

import { DashboardPage } from "./pages/dashboard";
import { GraphPage } from "./pages/graph";
import { TaskList } from "./resources/tasks/list";
import { TaskCreate } from "./resources/tasks/create";
import { TaskShow } from "./resources/tasks/show";
import { RunList } from "./resources/runs/list";
import { RunShow } from "./resources/runs/show";
import { SkillList } from "./resources/skills/list";

function AppContent() {
  return (
    <Refine
      routerProvider={routerProvider}
      dataProvider={dataProvider}
      liveProvider={liveProvider}
      notificationProvider={useNotificationProvider()}
      resources={[
        {
          name: "dashboard",
          list: "/",
          meta: { icon: <DashboardOutlined />, label: "Dashboard" },
        },
        {
          name: "tasks",
          list: "/tasks",
          show: "/tasks/show/:id",
          create: "/tasks/create",
          meta: { icon: <OrderedListOutlined /> },
        },
        {
          name: "runs",
          list: "/runs",
          show: "/runs/show/:id",
          meta: { icon: <ThunderboltOutlined /> },
        },
        {
          name: "skills",
          list: "/skills",
          meta: { icon: <FileTextOutlined /> },
        },
        {
          name: "graph",
          list: "/graph",
          meta: { icon: <ApartmentOutlined /> },
        },
      ]}
      options={{ syncWithLocation: true, disableTelemetry: true }}
    >
      <Routes>
        <Route
          element={
            <ThemedLayoutV2>
              <Outlet />
            </ThemedLayoutV2>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="/tasks">
            <Route index element={<TaskList />} />
            <Route path="create" element={<TaskCreate />} />
            <Route path="show/:id" element={<TaskShow />} />
          </Route>
          <Route path="/runs">
            <Route index element={<RunList />} />
            <Route path="show/:id" element={<RunShow />} />
          </Route>
          <Route path="/skills" element={<SkillList />} />
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/graph/:runId" element={<GraphPage />} />
        </Route>
      </Routes>
    </Refine>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ConfigProvider
        theme={{
          algorithm: theme.darkAlgorithm,
        }}
      >
        <AntdApp>
          <AppContent />
        </AntdApp>
      </ConfigProvider>
    </BrowserRouter>
  );
}
