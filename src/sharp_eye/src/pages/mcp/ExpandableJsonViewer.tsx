import React, { useState } from 'react';
import { PlusOutlined, MinusOutlined, CopyOutlined } from '@ant-design/icons';
import { Button, message } from 'antd';

interface ExpandableJsonViewerProps {
  data: any;
  maxDepth?: number;
}

const getType = (value: any): string => {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  return typeof value;
};

const renderValue = (value: any, depth: number, maxDepth: number, isExpanded: boolean): JSX.Element => {
  const type = getType(value);

  // Primitives
  if (type === 'null') {
    return <span style={{ color: '#d19a66' }}>null</span>;
  }
  if (type === 'boolean') {
    return <span style={{ color: '#d19a66' }}>{value.toString()}</span>;
  }
  if (type === 'number') {
    return <span style={{ color: '#d19a66' }}>{value}</span>;
  }
  if (type === 'string') {
    return <span style={{ color: '#98c379' }}>"{value}"</span>;
  }

  // Objects and arrays
  if (type === 'array' && value.length === 0) {
    return <span style={{ color: '#abb2bf' }}>[]</span>;
  }
  if (type === 'object' && Object.keys(value).length === 0) {
    return <span style={{ color: '#abb2bf' }}>{'{ }'}</span>;
  }

  if (!isExpanded) {
    return (
      <span style={{ color: '#abb2bf' }}>
        {type === 'array' ? `[${value.length} items]` : `{${Object.keys(value).length} fields}`}
      </span>
    );
  }

  // Expanded array
  if (type === 'array') {
    return (
      <div>
        <span style={{ color: '#abb2bf' }}>{'['}</span>
        {value.map((item: any, i: number) => (
          <div key={i} style={{ paddingLeft: `${(depth + 1) * 16}px` }}>
            <JsonNode
              value={item}
              depth={depth + 1}
              maxDepth={maxDepth}
              defaultExpanded={depth < 0}
            />
            {i < value.length - 1 && <span style={{ color: '#abb2bf' }}>,</span>}
          </div>
        ))}
        <div style={{ paddingLeft: `${depth * 16}px` }}>
          <span style={{ color: '#abb2bf' }}>]</span>
        </div>
      </div>
    );
  }

  // Expanded object
  const keys = Object.keys(value);
  return (
    <div>
      <span style={{ color: '#abb2bf' }}>{'{'}</span>
      {keys.map((key, i) => (
        <div key={i} style={{ paddingLeft: `${(depth + 1) * 16}px` }}>
          <span style={{ color: '#61afef' }}>"{key}"</span>
          <span style={{ color: '#abb2bf' }}>: </span>
          <JsonNode
            value={value[key]}
            depth={depth + 1}
            maxDepth={maxDepth}
            defaultExpanded={depth < 0}
          />
          {i < keys.length - 1 && <span style={{ color: '#abb2bf' }}>,</span>}
        </div>
      ))}
      <div style={{ paddingLeft: `${depth * 16}px` }}>
        <span style={{ color: '#abb2bf' }}>{'}'}</span>
      </div>
    </div>
  );
};

const JsonNode: React.FC<{
  value: any;
  depth: number;
  maxDepth: number;
  defaultExpanded?: boolean;
}> = ({ value, depth, maxDepth, defaultExpanded = false }) => {
  const type = getType(value);
  const isExpandable = (type === 'array' || type === 'object') &&
    (type === 'array' ? value.length > 0 : Object.keys(value).length > 0);

  const shouldExpandByDefault = defaultExpanded || depth < 1;
  const [isExpanded, setIsExpanded] = useState(shouldExpandByDefault);

  if (!isExpandable) {
    return renderValue(value, depth, maxDepth, false);
  }

  return (
    <div style={{ display: 'inline' }}>
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        style={{
          background: 'none',
          border: 'none',
          padding: '0 4px',
          cursor: 'pointer',
          color: '#61afef',
        }}
        title={isExpanded ? 'Collapse' : 'Expand'}
      >
        {isExpanded ? <MinusOutlined /> : <PlusOutlined />}
      </button>
      {renderValue(value, depth, maxDepth, isExpanded)}
    </div>
  );
};

export const ExpandableJsonViewer: React.FC<ExpandableJsonViewerProps> = ({
  data,
  maxDepth = 10,
}) => {
  const [messageApi, contextHolder] = message.useMessage();

  const handleCopy = () => {
    try {
      const jsonString = JSON.stringify(data, null, 2);
      navigator.clipboard.writeText(jsonString);
      messageApi.success('Скопировано в буфер обмена');
    } catch (error) {
      messageApi.error('Ошибка при копировании');
    }
  };

  return (
    <div>
      {contextHolder}
      <div
        style={{
          fontFamily: 'monospace',
          fontSize: 12,
          lineHeight: 1.6,
          color: '#abb2bf',
          background: 'rgba(0, 0, 0, 0.3)',
          borderRadius: 4,
          padding: 12,
          maxHeight: 400,
          overflow: 'auto',
          position: 'relative',
        }}
      >
        <Button
          icon={<CopyOutlined />}
          size="small"
          onClick={handleCopy}
          type="text"
          style={{
            position: 'absolute',
            top: 8,
            right: 8,
            color: 'rgba(255, 255, 255, 0.6)',
            border: 'none',
            padding: '4px 8px',
            zIndex: 10,
          }}
          title="Copy JSON"
        />
        <JsonNode value={data} depth={0} maxDepth={maxDepth} defaultExpanded={true} />
      </div>
    </div>
  );
};
