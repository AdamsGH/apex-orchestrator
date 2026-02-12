import { Card, Space, Button, Statistic, Row, Col, Tag, Divider, Switch, Typography } from "antd";
import {
  ZoomInOutlined,
  ZoomOutOutlined,
  FullscreenOutlined,
  InfoCircleOutlined,
  EyeOutlined,
  EyeInvisibleOutlined,
} from "@ant-design/icons";
import { useReactFlow } from "@xyflow/react";
import { useState } from "react";

const { Text } = Typography;

interface GraphControlsProps {
  nodeCount: number;
  edgeCount: number;
  runId?: string;
  currentNode?: string;
}

export const GraphControls: React.FC<GraphControlsProps> = ({
  nodeCount,
  edgeCount,
  runId,
  currentNode,
}) => {
  const { zoomIn, zoomOut, fitView } = useReactFlow();
  const [showMinimap, setShowMinimap] = useState(true);
  const [showLegend, setShowLegend] = useState(true);

  return (
    <Card
      size="small"
      style={{
        position: "absolute",
        top: 16,
        right: 16,
        zIndex: 10,
        minWidth: 280,
        maxWidth: 350,
        boxShadow: "0 2px 8px rgba(0,0,0,0.3)",
      }}
    >
      <Space direction="vertical" style={{ width: "100%" }} size="small">
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <InfoCircleOutlined style={{ fontSize: 16, color: "#1677ff" }} />
          <Text strong>Graph Controls</Text>
        </div>

        <Divider style={{ margin: "8px 0" }} />

        {/* Stats */}
        <Row gutter={8}>
          <Col span={12}>
            <Statistic
              title="Nodes"
              value={nodeCount}
              valueStyle={{ fontSize: 20 }}
            />
          </Col>
          <Col span={12}>
            <Statistic
              title="Edges"
              value={edgeCount}
              valueStyle={{ fontSize: 20 }}
            />
          </Col>
        </Row>

        {runId && (
          <div style={{ marginTop: 8 }}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              Run ID: <Text copyable style={{ fontSize: 11 }}>{runId}</Text>
            </Text>
          </div>
        )}

        {currentNode && (
          <div>
            <Tag color="blue">Current: {currentNode}</Tag>
          </div>
        )}

        <Divider style={{ margin: "8px 0" }} />

        {/* Zoom Controls */}
        <Space.Compact style={{ width: "100%" }}>
          <Button
            icon={<ZoomInOutlined />}
            onClick={() => zoomIn()}
            style={{ flex: 1 }}
          >
            Zoom In
          </Button>
          <Button
            icon={<ZoomOutOutlined />}
            onClick={() => zoomOut()}
            style={{ flex: 1 }}
          >
            Zoom Out
          </Button>
        </Space.Compact>

        <Button
          icon={<FullscreenOutlined />}
          onClick={() => fitView({ padding: 0.2, duration: 300 })}
          block
        >
          Fit View
        </Button>

        <Divider style={{ margin: "8px 0" }} />

        {/* View Options */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <Text style={{ fontSize: 13 }}>
            <EyeOutlined /> Minimap
          </Text>
          <Switch
            size="small"
            checked={showMinimap}
            onChange={setShowMinimap}
          />
        </div>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <Text style={{ fontSize: 13 }}>
            <InfoCircleOutlined /> Legend
          </Text>
          <Switch
            size="small"
            checked={showLegend}
            onChange={setShowLegend}
          />
        </div>

        {/* Legend */}
        {showLegend && (
          <>
            <Divider style={{ margin: "8px 0" }} />
            <div>
              <Text strong style={{ fontSize: 12 }}>Status Legend:</Text>
              <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 4 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <div style={{
                    width: 12,
                    height: 12,
                    borderRadius: 2,
                    border: "2px solid #1677ff",
                    background: "#111d2c",
                  }} />
                  <Text style={{ fontSize: 11 }}>Current Node</Text>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <div style={{
                    width: 12,
                    height: 12,
                    borderRadius: 2,
                    border: "1px solid #333",
                    background: "#1a1a1a",
                  }} />
                  <Text style={{ fontSize: 11 }}>Normal Node</Text>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <div style={{
                    width: 16,
                    height: 2,
                    background: "#555",
                  }} />
                  <Text style={{ fontSize: 11 }}>Edge</Text>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <div style={{
                    width: 16,
                    height: 2,
                    background: "#555",
                    position: "relative",
                  }}>
                    <div style={{
                      position: "absolute",
                      width: "100%",
                      height: "100%",
                      background: "linear-gradient(90deg, transparent, #555, transparent)",
                      animation: "dash 1s linear infinite",
                    }} />
                  </div>
                  <Text style={{ fontSize: 11 }}>Active Edge</Text>
                </div>
              </div>
            </div>
          </>
        )}
      </Space>
    </Card>
  );
};
