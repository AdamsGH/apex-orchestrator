import { useCustom, useCustomMutation } from "@refinedev/core";
import { Card, Statistic, Row, Col, Button, Tag, App, Spin, Modal, Table, Space, Tabs } from "antd";
import { DatabaseOutlined, ReloadOutlined, CheckCircleOutlined, EyeOutlined } from "@ant-design/icons";
import { useState } from "react";

export const RAGStats: React.FC = () => {
  const { message } = App.useApp();
  const [detailsModalVisible, setDetailsModalVisible] = useState(false);

  const { data, isLoading, refetch } = useCustom({
    url: "/api/rag/stats",
    method: "get",
    queryOptions: {
      refetchInterval: 10000, // Refresh every 10s
    },
  });

  const { data: cacheData } = useCustom({
    url: "/api/cache/stats",
    method: "get",
    queryOptions: {
      refetchInterval: 10000,
    },
  });

  const { mutate: reindex, isLoading: isReindexing } = useCustomMutation();

  const stats = data?.data;
  const cacheStats = cacheData?.data;

  const handleReindex = () => {
    reindex(
      {
        url: "/api/rag/reindex",
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Reindexing started in background");
          setTimeout(() => refetch(), 5000);
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to start reindexing");
        },
      }
    );
  };

  if (isLoading) {
    return (
      <Card title="RAG Statistics">
        <div style={{ textAlign: "center", padding: 40 }}>
          <Spin />
        </div>
      </Card>
    );
  }

  const totalPoints = stats?.total_points || 0;
  const codePoints = stats?.collections?.code?.points_count || 0;
  const docsPoints = stats?.collections?.docs?.points_count || 0;

  // Health status
  const isHealthy =
    stats?.collections?.code?.status === "green" &&
    stats?.collections?.docs?.status === "green";

  // Distribution data
  const distribution = stats?.distribution || {};
  const codeDistribution = distribution.code || { python: 0, typescript: 0 };
  const docsDistribution = distribution.docs || { markdown: 0 };

  const pythonCount = codeDistribution.python || 0;
  const typescriptCount = codeDistribution.typescript || 0;
  const markdownCount = docsDistribution.markdown || 0;
  const totalCodeChunks = pythonCount + typescriptCount;

  // Indexing stats
  const indexingStats = stats?.indexing_stats || {};
  const codeIndexing = indexingStats.code || {};
  const docsIndexing = indexingStats.docs || {};

  // Search metrics
  const searchMetrics = stats?.search_metrics || {};
  const avgRelevanceScore = searchMetrics.avg_relevance_score || 0;
  const zeroResultsRate = searchMetrics.zero_results_rate || 0;
  const recentQueries = searchMetrics.recent_queries || [];

  // Embedding quality
  const embeddingQuality = stats?.embedding_quality || {};

  // Distribution table data
  const distributionTableData = [
    {
      key: "python",
      type: "Python",
      collection: "Code",
      count: pythonCount,
      percentage: totalCodeChunks > 0 ? ((pythonCount / totalCodeChunks) * 100).toFixed(1) : 0,
      color: "blue",
    },
    {
      key: "typescript",
      type: "TypeScript",
      collection: "Code",
      count: typescriptCount,
      percentage: totalCodeChunks > 0 ? ((typescriptCount / totalCodeChunks) * 100).toFixed(1) : 0,
      color: "cyan",
    },
    {
      key: "markdown",
      type: "Markdown",
      collection: "Docs",
      count: markdownCount,
      percentage: "100",
      color: "orange",
    },
  ];

  // Recent queries table data
  const recentQueriesTableData = recentQueries.map((q: any, idx: number) => ({
    key: idx,
    query: q.query,
    code_count: q.code_count,
    docs_count: q.docs_count,
    total_count: q.total_count,
    avg_score: (q.avg_score || 0).toFixed(2),
  }));

  return (
    <>
      <Card
        title={
          <span>
            <DatabaseOutlined style={{ marginRight: 8 }} />
            RAG Statistics
          </span>
        }
        extra={
          <Space>
            {isHealthy ? (
              <Tag color="green" icon={<CheckCircleOutlined />}>
                Healthy
              </Tag>
            ) : (
              <Tag color="red">Unhealthy</Tag>
            )}
            <Button
              icon={<EyeOutlined />}
              onClick={() => setDetailsModalVisible(true)}
              size="small"
            >
              View Details
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={handleReindex}
              loading={isReindexing}
              size="small"
            >
              Reindex
            </Button>
          </Space>
        }
        loading={isLoading}
      >
        <Row gutter={[16, 16]}>
          <Col xs={24} sm={4}>
            <Statistic
              title="Total Vectors"
              value={totalPoints}
              prefix={<DatabaseOutlined />}
              valueStyle={{ color: totalPoints > 0 ? "#52c41a" : "#ff4d4f" }}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={4}>
            <Statistic
              title="Code (Py + TS)"
              value={codePoints}
              suffix={<Tag color="blue">vectors</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={4}>
            <Statistic
              title="Documentation"
              value={docsPoints}
              suffix={<Tag color="orange">vectors</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={4}>
            <Statistic
              title="Avg Relevance"
              value={avgRelevanceScore}
              precision={2}
              suffix={<Tag color="green">score</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={4}>
            <Statistic
              title="Cache Hit Rate"
              value={cacheStats?.hit_rate ? (cacheStats.hit_rate * 100) : 0}
              precision={1}
              suffix="%"
              valueStyle={{ color: (cacheStats?.hit_rate || 0) > 0.3 ? "#52c41a" : "#faad14" }}
              style={{ textAlign: "center" }}
            />
          </Col>
        </Row>
      </Card>

      {/* Enhanced View Details Modal */}
      <Modal
        title="RAG Collection Details"
        open={detailsModalVisible}
        onCancel={() => setDetailsModalVisible(false)}
        footer={null}
        width={1000}
        className="dark"
      >
        <Tabs
          items={[
            {
              key: "distribution",
              label: "Distribution",
              children: (
                <div>
                  <h4 style={{ marginBottom: 16 }}>Chunks by Type</h4>
                  <Table
                    dataSource={distributionTableData}
                    rowKey="key"
                    pagination={false}
                    size="small"
                    columns={[
                      {
                        title: "Type",
                        dataIndex: "type",
                        width: 150,
                        render: (type: string, record) => (
                          <span>
                            <Tag color={record.color}>{type}</Tag>
                          </span>
                        ),
                      },
                      {
                        title: "Collection",
                        dataIndex: "collection",
                        width: 120,
                      },
                      {
                        title: "Count",
                        dataIndex: "count",
                        width: 100,
                        render: (count: number) => count.toLocaleString(),
                      },
                      {
                        title: "Percentage",
                        dataIndex: "percentage",
                        width: 100,
                        render: (pct: string) => `${pct}%`,
                      },
                    ]}
                  />
                </div>
              ),
            },
            {
              key: "indexing",
              label: "Indexing Stats",
              children: (
                <div>
                  <div style={{ marginBottom: 24 }}>
                    <h4>Code Collection</h4>
                    <table style={{ width: "100%", marginTop: 8 }}>
                      <tbody>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Total Characters:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {(codeIndexing.total_chars / 1000000).toFixed(2)} MB
                          </td>
                        </tr>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Avg Chunk Size:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {(codeIndexing.avg_chunk_size || 0).toLocaleString()} bytes
                          </td>
                        </tr>
                        <tr>
                          <td style={{ padding: "8px 0", color: "#999" }}>Last Reindexed:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {new Date(codeIndexing.last_reindexed || "").toLocaleString()}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  <div>
                    <h4>Docs Collection</h4>
                    <table style={{ width: "100%", marginTop: 8 }}>
                      <tbody>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Total Characters:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {(docsIndexing.total_chars / 1000000).toFixed(2)} MB
                          </td>
                        </tr>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Avg Chunk Size:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {(docsIndexing.avg_chunk_size || 0).toLocaleString()} bytes
                          </td>
                        </tr>
                        <tr>
                          <td style={{ padding: "8px 0", color: "#999" }}>Last Reindexed:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {new Date(docsIndexing.last_reindexed || "").toLocaleString()}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>
              ),
            },
            {
              key: "search",
              label: "Search Efficiency",
              children: (
                <div>
                  <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
                    <Col xs={24} sm={8}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>
                          Average Relevance
                        </div>
                        <div style={{ fontSize: 24, color: "#52c41a", fontWeight: "bold" }}>
                          {avgRelevanceScore.toFixed(2)}
                        </div>
                      </div>
                    </Col>
                    <Col xs={24} sm={8}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>
                          Zero Results Rate
                        </div>
                        <div
                          style={{
                            fontSize: 24,
                            color: zeroResultsRate > 0.1 ? "#faad14" : "#52c41a",
                            fontWeight: "bold",
                          }}
                        >
                          {(zeroResultsRate * 100).toFixed(1)}%
                        </div>
                      </div>
                    </Col>
                    <Col xs={24} sm={8}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>
                          Total Searches
                        </div>
                        <div style={{ fontSize: 24, color: "#1890ff", fontWeight: "bold" }}>
                          {(recentQueriesTableData.length) || 0}
                        </div>
                      </div>
                    </Col>
                  </Row>

                  <h4>Recent Queries (Last 5)</h4>
                  {recentQueriesTableData.length > 0 ? (
                    <Table
                      dataSource={recentQueriesTableData}
                      rowKey="key"
                      pagination={false}
                      size="small"
                      columns={[
                        {
                          title: "Query",
                          dataIndex: "query",
                          width: 200,
                          render: (query: string) => (
                            <span style={{ fontSize: 12, color: "#bfbfbf" }}>{query}</span>
                          ),
                        },
                        {
                          title: "Code",
                          dataIndex: "code_count",
                          width: 80,
                          render: (count: number) => (
                            <Tag color="blue">{count}</Tag>
                          ),
                        },
                        {
                          title: "Docs",
                          dataIndex: "docs_count",
                          width: 80,
                          render: (count: number) => (
                            <Tag color="orange">{count}</Tag>
                          ),
                        },
                        {
                          title: "Total",
                          dataIndex: "total_count",
                          width: 80,
                          render: (count: number) => (
                            <span style={{ color: count > 0 ? "#52c41a" : "#ff4d4f" }}>
                              {count}
                            </span>
                          ),
                        },
                        {
                          title: "Avg Score",
                          dataIndex: "avg_score",
                          width: 100,
                          render: (score: string) => (
                            <span style={{ color: parseFloat(score) > 0.7 ? "#52c41a" : "#ff4d4f" }}>
                              {score}
                            </span>
                          ),
                        },
                      ]}
                    />
                  ) : (
                    <div style={{ color: "#666", fontSize: 12 }}>No searches performed yet</div>
                  )}
                </div>
              ),
            },
            {
              key: "quality",
              label: "Embedding Quality",
              children: (
                <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                  <table style={{ width: "100%" }}>
                    <tbody>
                      <tr style={{ borderBottom: "1px solid #333" }}>
                        <td style={{ padding: "12px 0", color: "#999" }}>Successfully Embedded:</td>
                        <td style={{ padding: "12px 0", textAlign: "right", fontWeight: "bold" }}>
                          {(embeddingQuality.successfully_embedded || 0).toLocaleString()}
                        </td>
                      </tr>
                      <tr style={{ borderBottom: "1px solid #333" }}>
                        <td style={{ padding: "12px 0", color: "#999" }}>Skipped (No Vector):</td>
                        <td style={{ padding: "12px 0", textAlign: "right", fontWeight: "bold" }}>
                          {(embeddingQuality.skipped || 0).toLocaleString()}
                        </td>
                      </tr>
                      <tr style={{ borderBottom: "1px solid #333" }}>
                        <td style={{ padding: "12px 0", color: "#999" }}>Model:</td>
                        <td style={{ padding: "12px 0", textAlign: "right" }}>
                          <code style={{ fontSize: 11, color: "#aaa" }}>
                            {embeddingQuality.model || "N/A"}
                          </code>
                        </td>
                      </tr>
                      <tr style={{ borderBottom: "1px solid #333" }}>
                        <td style={{ padding: "12px 0", color: "#999" }}>Dimension:</td>
                        <td style={{ padding: "12px 0", textAlign: "right" }}>
                          {embeddingQuality.dimension || 0}d
                        </td>
                      </tr>
                      <tr>
                        <td style={{ padding: "12px 0", color: "#999" }}>Index Size:</td>
                        <td style={{ padding: "12px 0", textAlign: "right" }}>
                          {(embeddingQuality.index_size_mb || 0).toFixed(2)} MB
                        </td>
                      </tr>
                    </tbody>
                  </table>

                  <div
                    style={{
                      marginTop: 16,
                      padding: 12,
                      background: "#262626",
                      borderRadius: 4,
                      fontSize: 12,
                      color: "#999",
                    }}
                  >
                    <strong>Tip:</strong> Use "Reindex" to update vectors after code changes. Indexing runs in
                    background.
                  </div>
                </div>
              ),
            },
            {
              key: "cache",
              label: "LLM Cache",
              children: (
                <div>
                  <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
                    <Col xs={24} sm={6}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>Status</div>
                        <Tag color={cacheStats?.enabled ? "green" : "red"}>
                          {cacheStats?.enabled ? "Enabled" : "Disabled"}
                        </Tag>
                      </div>
                    </Col>
                    <Col xs={24} sm={6}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>Hit Rate</div>
                        <div style={{ fontSize: 24, color: "#52c41a", fontWeight: "bold" }}>
                          {((cacheStats?.hit_rate || 0) * 100).toFixed(1)}%
                        </div>
                      </div>
                    </Col>
                    <Col xs={24} sm={6}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>
                          Hits / Misses
                        </div>
                        <div style={{ fontSize: 24, fontWeight: "bold" }}>
                          <span style={{ color: "#52c41a" }}>{cacheStats?.hits || 0}</span>
                          {" / "}
                          <span style={{ color: "#ff4d4f" }}>{cacheStats?.misses || 0}</span>
                        </div>
                      </div>
                    </Col>
                    <Col xs={24} sm={6}>
                      <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4 }}>
                        <div style={{ fontSize: 12, color: "#999", marginBottom: 4 }}>
                          Cached Vectors
                        </div>
                        <div style={{ fontSize: 24, color: "#1890ff", fontWeight: "bold" }}>
                          {cacheStats?.total_vectors || 0}
                        </div>
                      </div>
                    </Col>
                  </Row>

                  <div style={{ background: "#1f1f1f", padding: 16, borderRadius: 4, marginBottom: 16 }}>
                    <table style={{ width: "100%" }}>
                      <tbody>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Similarity Threshold:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {cacheStats?.threshold || 0.85}
                          </td>
                        </tr>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>TTL:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            {cacheStats?.ttl || 3600}s
                          </td>
                        </tr>
                        <tr style={{ borderBottom: "1px solid #333" }}>
                          <td style={{ padding: "8px 0", color: "#999" }}>Collection:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            <code style={{ fontSize: 11, color: "#aaa" }}>
                              {cacheStats?.collection_name || "litellm_cache"}
                            </code>
                          </td>
                        </tr>
                        <tr>
                          <td style={{ padding: "8px 0", color: "#999" }}>Collection Status:</td>
                          <td style={{ padding: "8px 0", textAlign: "right" }}>
                            <Tag color={cacheStats?.collection_status === "green" ? "green" : "orange"}>
                              {cacheStats?.collection_status || "unknown"}
                            </Tag>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  <h4>Recent Cache Hits</h4>
                  {(cacheStats?.recent_hits || []).length > 0 ? (
                    <Table
                      dataSource={(cacheStats?.recent_hits || []).map((h: any, i: number) => ({ ...h, key: i }))}
                      rowKey="key"
                      pagination={false}
                      size="small"
                      columns={[
                        {
                          title: "Phase",
                          dataIndex: "phase",
                          width: 120,
                          render: (phase: string) => <Tag color="green">{phase}</Tag>,
                        },
                        {
                          title: "Model",
                          dataIndex: "model",
                          width: 200,
                          render: (model: string) => (
                            <span style={{ fontSize: 11, color: "#bfbfbf" }}>
                              {(model || "").split("/").pop()}
                            </span>
                          ),
                        },
                        {
                          title: "Tokens Saved",
                          dataIndex: "tokens_saved",
                          width: 120,
                          render: (tokens: number) => (
                            <span style={{ color: "#52c41a" }}>
                              {(tokens || 0).toLocaleString()}
                            </span>
                          ),
                        },
                        {
                          title: "Time",
                          dataIndex: "timestamp",
                          render: (ts: string) => (
                            <span style={{ fontSize: 11, color: "#999" }}>
                              {new Date(ts).toLocaleTimeString()}
                            </span>
                          ),
                        },
                      ]}
                    />
                  ) : (
                    <div style={{ color: "#666", fontSize: 12 }}>No cache hits recorded yet</div>
                  )}
                </div>
              ),
            },
          ]}
        />
      </Modal>
    </>
  );
};
