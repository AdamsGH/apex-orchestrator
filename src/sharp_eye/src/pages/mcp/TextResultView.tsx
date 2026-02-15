import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { Button, message } from 'antd';
import { CopyOutlined } from '@ant-design/icons';
// @ts-ignore - rehype-highlight will be available after npm install
import rehypeHighlight from 'rehype-highlight';
import 'highlight.js/styles/atom-one-dark.css';

interface TextResultViewProps {
  text: string;
}

export const TextResultView: React.FC<TextResultViewProps> = ({ text }) => {
  const [error, setError] = useState<string | null>(null);
  const [messageApi, contextHolder] = message.useMessage();

  const handleCopy = () => {
    navigator.clipboard.writeText(text);
    messageApi.success('Скопировано в буфер обмена');
  };

  if (!text) {
    return <div style={{ color: 'rgba(255, 255, 255, 0.5)' }}>No text content</div>;
  }

  return (
    <div
      style={{
        fontSize: 13,
        lineHeight: 1.6,
        color: '#abb2bf',
      }}
    >
      {contextHolder}
      {error && (
        <div
          style={{
            background: 'rgba(255, 77, 79, 0.1)',
            border: '1px solid #ff4d4f',
            borderRadius: 4,
            padding: 12,
            marginBottom: 16,
            color: '#ff7875',
          }}
        >
          Failed to parse markdown: {error}
        </div>
      )}
      <div
        style={{
          background: 'rgba(0, 0, 0, 0.2)',
          borderRadius: 4,
          padding: 16,
          maxHeight: 500,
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
            top: 12,
            right: 12,
            color: 'rgba(255, 255, 255, 0.6)',
            border: 'none',
            padding: '4px 8px',
            zIndex: 10,
          }}
          title="Copy text"
        />
        <ReactMarkdown
          rehypePlugins={[[rehypeHighlight, { detect: true }]]}
          components={{
            h1: ({ node, ...props }) => (
              <h2 style={{ fontSize: 18, marginTop: 16, marginBottom: 8, color: '#61afef' }} {...props} />
            ),
            h2: ({ node, ...props }) => (
              <h3 style={{ fontSize: 16, marginTop: 14, marginBottom: 8, color: '#61afef' }} {...props} />
            ),
            h3: ({ node, ...props }) => (
              <h4 style={{ fontSize: 14, marginTop: 12, marginBottom: 6, color: '#61afef' }} {...props} />
            ),
            code: ({ node, inline, children, ...props }) => {
              if (inline) {
                return (
                  <code
                    style={{
                      background: 'rgba(0, 0, 0, 0.3)',
                      padding: '2px 6px',
                      borderRadius: 3,
                      color: '#98c379',
                      fontFamily: 'monospace',
                    }}
                    {...props}
                  >
                    {children}
                  </code>
                );
              }
              return <code {...props}>{children}</code>;
            },
            pre: ({ node, ...props }) => (
              <pre
                style={{
                  background: 'rgba(0, 0, 0, 0.5)',
                  borderRadius: 4,
                  padding: 12,
                  overflow: 'auto',
                  marginTop: 8,
                  marginBottom: 8,
                }}
                {...props}
              />
            ),
            ul: ({ node, ...props }) => (
              <ul style={{ marginLeft: 20, marginTop: 8, marginBottom: 8 }} {...props} />
            ),
            ol: ({ node, ...props }) => (
              <ol style={{ marginLeft: 20, marginTop: 8, marginBottom: 8 }} {...props} />
            ),
            li: ({ node, ...props }) => (
              <li style={{ marginBottom: 4 }} {...props} />
            ),
          }}
        >
          {text}
        </ReactMarkdown>
      </div>
    </div>
  );
};
