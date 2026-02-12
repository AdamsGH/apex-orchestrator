import { useMenu, useRefineContext, useLink, useRouterContext } from "@refinedev/core";
import { Layout, Menu, theme, Grid } from "antd";
import type { MenuProps } from "antd";
import { UnorderedListOutlined } from "@ant-design/icons";

const { Sider } = Layout;
const { useToken } = theme;

export const CustomSider: React.FC = () => {
  const { token } = useToken();
  const { menuItems, selectedKey } = useMenu();
  const Link = useLink();
  const { hasDashboard } = useRefineContext();
  const routerContext = useRouterContext();
  const breakpoint = Grid.useBreakpoint();
  const isMobile = !breakpoint.lg;

  const renderTreeView = (tree: typeof menuItems): MenuProps["items"] => {
    return tree.map((item) => {
      const { label, route, name, icon, children } = item;

      if (children && children.length > 0) {
        return {
          key: route ?? name,
          icon: icon ?? <UnorderedListOutlined />,
          label,
          children: renderTreeView(children),
        };
      }

      return {
        key: route ?? name,
        icon: icon ?? <UnorderedListOutlined />,
        label: (
          <Link to={route ?? ""}>
            {label}
          </Link>
        ),
      };
    });
  };

  const items = renderTreeView(menuItems);

  return (
    <Sider
      collapsible={!isMobile}
      collapsed={false}
      breakpoint="lg"
      style={{
        backgroundColor: token.colorBgContainer,
        borderRight: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <div
        style={{
          padding: "16px",
          fontSize: "18px",
          fontWeight: 700,
          textAlign: "center",
          color: token.colorPrimary,
        }}
      >
        APEX
      </div>
      <Menu
        selectedKeys={[selectedKey]}
        mode="inline"
        items={items}
        style={{
          border: "none",
        }}
      />
    </Sider>
  );
};
