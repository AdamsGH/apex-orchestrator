import { useEffect, useRef, useState } from "react";
import { Card, Empty } from "antd";

const API_URL = "/api";

interface LogEntry {
  type: string;
  data: Record<string, unknown>;
  timestamp: number;
}

interface LiveLogStreamProps {
  runId?: string;
}

export const LiveLogStream: React.FC<LiveLogStreamProps> = ({ runId }) => {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!runId) return;

    const eventSource = new EventSource(`${API_URL}/stream/${runId}`);

    eventSource.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data);
        setLogs((prev) => [...prev, { ...parsed, timestamp: Date.now() }]);
      } catch {
        // ignore
      }
    };

    eventSource.onerror = () => {
      eventSource.close();
    };

    return () => eventSource.close();
  }, [runId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  if (!runId) return <Empty description="No run selected" />;

  return (
    <Card
      size="small"
      title="Live Logs"
      style={{ maxHeight: 400, overflow: "auto" }}
    >
      <pre
        style={{
          fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
          fontSize: 12,
          lineHeight: 1.6,
          margin: 0,
          whiteSpace: "pre-wrap",
        }}
      >
        {logs.length === 0 && "Waiting for events..."}
        {logs.map((log, i) => {
          const msg =
            log.type === "message"
              ? String(log.data.message ?? "")
              : `[${log.type}] ${JSON.stringify(log.data)}`;
          return (
            <div key={i} style={{ color: log.type === "error" ? "#ff4d4f" : undefined }}>
              {msg}
            </div>
          );
        })}
        <div ref={bottomRef} />
      </pre>
    </Card>
  );
};
