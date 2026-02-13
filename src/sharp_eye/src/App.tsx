import { Refine } from "@refinedev/core";
import { ThemedLayoutV2, useNotificationProvider, ThemedHeaderV2 } from "@refinedev/antd";
import routerProvider from "@refinedev/react-router";
import { BrowserRouter, Routes, Route, Outlet } from "react-router-dom";
import { ConfigProvider, theme, App as AntdApp, Layout } from "antd";
import {
  DashboardOutlined,
  OrderedListOutlined,
  FileTextOutlined,
  ApartmentOutlined,
  ApiOutlined,
  BranchesOutlined,
} from "@ant-design/icons";

import "@refinedev/antd/dist/reset.css";

import { dataProvider } from "./providers/data-provider";
import { liveProvider } from "./providers/live-provider";

import { DashboardPage } from "./pages/dashboard";
import { GraphPage } from "./pages/graph";
import { ApiDocsPage } from "./pages/api-docs";
import { GitChangesPage } from "./pages/git-changes";
import { TaskList } from "./resources/tasks/list";
import { TaskCreate } from "./resources/tasks/create";
import { TaskShow } from "./resources/tasks/show";
import { SkillList } from "./resources/skills/list";
import { CustomSider } from "./components/CustomSider";

const { Content } = Layout;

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
          name: "skills",
          list: "/skills",
          meta: { icon: <FileTextOutlined /> },
        },
        {
          name: "graph",
          list: "/graph",
          meta: { icon: <ApartmentOutlined /> },
        },
        {
          name: "git-changes",
          list: "/git-changes",
          meta: { icon: <BranchesOutlined />, label: "Git Changes" },
        },
        {
          name: "api-docs",
          list: "/api-docs",
          meta: { icon: <ApiOutlined />, label: "API Docs" },
        },
      ]}
      options={{ syncWithLocation: true, disableTelemetry: true }}
    >
      <Routes>
        <Route
          element={
            <Layout style={{ minHeight: "100vh" }}>
              <CustomSider />
              <Layout>
                <ThemedHeaderV2 />
                <Content style={{ padding: "16px" }}>
                  <div style={{ maxWidth: 1400, margin: "0 auto" }}>
                    <Outlet />
                  </div>
                </Content>
              </Layout>
            </Layout>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="/tasks">
            <Route index element={<TaskList />} />
            <Route path="create" element={<TaskCreate />} />
            <Route path="show/:id" element={<TaskShow />} />
          </Route>
          <Route path="/skills" element={<SkillList />} />
          <Route path="/graph" element={<GraphPage />} />
          <Route path="/graph/:runId" element={<GraphPage />} />
          <Route path="/git-changes" element={<GitChangesPage />} />
          <Route path="/api-docs" element={<ApiDocsPage />} />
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
