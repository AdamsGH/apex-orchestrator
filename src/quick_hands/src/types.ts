import type { Server } from '@modelcontextprotocol/sdk/server/index.js';

export type McpServer = Server;

export interface CodeBlock {
  path: string;
  lineNumber: number;
  content: string[];
  language?: string;
}

export interface ToolResult {
  content: Array<{ type: 'text'; text: string }>;
  isError?: boolean;
}
