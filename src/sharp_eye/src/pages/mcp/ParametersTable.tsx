import React from 'react';
import { Table, Tag } from 'antd';

export const ParametersTable: React.FC<{ properties: Record<string, any>; required?: string[] }> = ({
  properties,
  required = [],
}) => {
  const columns = [
    {
      title: 'Parameter',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => (
        <div style={{ fontFamily: 'monospace', fontSize: 12 }}>
          {text}
          {required.includes(text) && (
            <Tag color="volcano" style={{ marginLeft: 8 }}>
              required
            </Tag>
          )}
        </div>
      ),
    },
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      render: (text: string) => (
        <Tag color="cyan" style={{ fontFamily: 'monospace', fontSize: 11 }}>
          {text}
        </Tag>
      ),
    },
    {
      title: 'Description',
      dataIndex: 'description',
      key: 'description',
      render: (text: string) => <span style={{ color: 'rgba(255, 255, 255, 0.7)', fontSize: 12 }}>{text || '—'}</span>,
    },
  ];

  const data = Object.entries(properties).map(([name, schema]: [string, any]) => ({
    key: name,
    name,
    type: schema.type || 'any',
    description: schema.description || '',
  }));

  return (
    <Table
      columns={columns}
      dataSource={data}
      pagination={false}
      size="small"
      style={{ fontSize: 12 }}
      rowClassName={() => 'ant-table-row'}
    />
  );
};
