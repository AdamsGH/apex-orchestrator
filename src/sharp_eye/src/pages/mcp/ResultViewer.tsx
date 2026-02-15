import React, { useState, useEffect } from 'react';
import { Tabs } from 'antd';
import { ExpandableJsonViewer } from './ExpandableJsonViewer';
import { TextResultView } from './TextResultView';
import { ParametersTable } from './ParametersTable';

interface ResultViewerProps {
  result: any;
}

type ViewMode = 'text' | 'table' | 'json';

export const ResultViewer: React.FC<ResultViewerProps> = ({ result }) => {
  const [viewMode, setViewMode] = useState<ViewMode>('json');

  if (!result) {
    return (
      <div style={{ color: 'rgba(255, 255, 255, 0.5)', padding: 16 }}>
        No result available
      </div>
    );
  }

  // Handle nested result structure (result.result)
  const actualResult = result?.result && typeof result.result === 'object' && result.result !== null ? result.result : result;

  // Detect available views
  const hasTextView = actualResult?.text !== undefined && typeof actualResult.text === 'string';
  const hasTableView =
    actualResult?.properties &&
    typeof actualResult.properties === 'object' &&
    Object.keys(actualResult.properties).length > 0;
  const hasJsonView = true; // always available

  // Determine default view
  const defaultView: ViewMode = hasTextView ? 'text' : hasTableView ? 'table' : 'json';

  // Update view mode on first render or if current view is unavailable
  useEffect(() => {
    if (viewMode === 'text' && !hasTextView) {
      setViewMode(hasTableView ? 'table' : 'json');
    } else if (viewMode === 'table' && !hasTableView) {
      setViewMode(hasTextView ? 'text' : 'json');
    } else if (!viewMode) {
      setViewMode(defaultView);
    }
  }, [actualResult, hasTextView, hasTableView, defaultView]);

  // Build tabs
  const tabs: Array<{ key: ViewMode; label: string; children: JSX.Element }> = [];

  if (hasTextView) {
    tabs.push({
      key: 'text',
      label: 'Text',
      children: <TextResultView text={actualResult.text} />,
    });
  }

  if (hasTableView) {
    tabs.push({
      key: 'table',
      label: 'Table',
      children: <ParametersTable properties={actualResult.properties} required={actualResult.required} />,
    });
  }

  tabs.push({
    key: 'json',
    label: 'JSON',
    children: <ExpandableJsonViewer data={result} />,
  });

  return (
    <Tabs
      activeKey={viewMode}
      onChange={(key) => setViewMode(key as ViewMode)}
      items={tabs}
      style={{ marginTop: 16 }}
    />
  );
};
