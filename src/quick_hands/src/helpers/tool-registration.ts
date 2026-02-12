import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import type { z } from 'zod';
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
  type CallToolRequest,
  type Tool,
} from '@modelcontextprotocol/sdk/types.js';
import { zodToJsonSchema } from 'zod-to-json-schema';
import { log } from './logger.js';

interface ToolDefinition {
  name: string;
  description: string;
  inputSchema: any; // JSON Schema
}

type ToolHandler<T = any> = (args: T) => Promise<string> | string;

// Storage
const tools: ToolDefinition[] = [];
const handlers = new Map<string, ToolHandler>();

/**
 * Register a tool (mimics old server.tool() API)
 */
export function registerTool<T extends z.ZodTypeAny>(
  server: Server,
  name: string,
  options: {
    description: string;
    inputSchema: T;
  },
  handler: ToolHandler<z.infer<T>>
): void {
  // Skip if already registered (module-level arrays persist across createServer calls)
  if (!handlers.has(name)) {
    tools.push({
      name,
      description: options.description,
      inputSchema: zodToJsonSchema(options.inputSchema),
    });
  }

  handlers.set(name, handler);
}

/**
 * Setup MCP handlers (call once after all tools registered)
 */
export function finalizeToolRegistration(server: Server): void {
  // List tools handler
  server.setRequestHandler(ListToolsRequestSchema, async () => ({
    tools: tools as Tool[],
  }));

  // Call tool handler with logging
  server.setRequestHandler(CallToolRequestSchema, async (request: CallToolRequest) => {
    const { name, arguments: args } = request.params;
    const handler = handlers.get(name);

    if (!handler) {
      return {
        content: [{ type: 'text' as const, text: `Unknown tool: ${name}` }],
        isError: true,
      };
    }

    // Start timer
    const startTime = Date.now();

    try {
      const result = await handler(args || {});
      const duration = Date.now() - startTime;

      // Log success
      log(name, args || {}, 'ok', duration, result.length);

      return {
        content: [{ type: 'text' as const, text: result }],
      };
    } catch (error: any) {
      const duration = Date.now() - startTime;
      const errorMsg = error.message || String(error);

      // Log error
      log(name, args || {}, 'error', duration, 0, errorMsg);

      return {
        content: [{ type: 'text' as const, text: `Error: ${errorMsg}` }],
        isError: true,
      };
    }
  });
}
