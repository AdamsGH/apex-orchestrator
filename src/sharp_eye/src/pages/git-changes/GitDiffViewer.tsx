import { useCustom } from "@refinedev/core";
import { Spin, Alert } from "antd";
import ReactDiffViewer from "react-diff-viewer-continued";

interface Props {
  filePath: string;
}

interface GitDiff {
  file_path: string;
  diff: string;
  additions: number;
  deletions: number;
}

export const GitDiffViewer: React.FC<Props> = ({ filePath }) => {
  const { data, isLoading, isError } = useCustom<GitDiff>({
    url: `/api/git/diff/${encodeURIComponent(filePath)}`,
    method: "get",
  });

  if (isLoading) {
    return (
      <div style={{ textAlign: "center", padding: "40px" }}>
        <Spin size="large">
          <div style={{ padding: "50px" }}>Loading diff...</div>
        </Spin>
      </div>
    );
  }

  if (isError || !data?.data) {
    return <Alert type="error" message="Failed to load diff" showIcon />;
  }

  const diff = data.data;

  // Parse unified diff into old/new content
  const { oldContent, newContent } = parseDiff(diff.diff);

  return (
    <ReactDiffViewer
      oldValue={oldContent}
      newValue={newContent}
      splitView={true}
      useDarkTheme={true}
      showDiffOnly={false}
      styles={{
        diffContainer: {
          fontSize: "12px",
          fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        },
      }}
    />
  );
};

// Helper to parse unified diff
function parseDiff(unifiedDiff: string): { oldContent: string; newContent: string } {
  const lines = unifiedDiff.split("\n");
  const oldLines: string[] = [];
  const newLines: string[] = [];

  for (const line of lines) {
    // Skip diff headers
    if (line.startsWith("---") || line.startsWith("+++") || line.startsWith("@@")) {
      continue;
    }

    if (line.startsWith("-")) {
      oldLines.push(line.slice(1));
    } else if (line.startsWith("+")) {
      newLines.push(line.slice(1));
    } else {
      // Context line (no change)
      const content = line.startsWith(" ") ? line.slice(1) : line;
      oldLines.push(content);
      newLines.push(content);
    }
  }

  return {
    oldContent: oldLines.join("\n"),
    newContent: newLines.join("\n"),
  };
}
