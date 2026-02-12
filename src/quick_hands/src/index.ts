#!/usr/bin/env node
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { createMcpExpressApp } from '@modelcontextprotocol/sdk/server/express.js';
import { randomUUID } from 'node:crypto';
import type { Request, Response } from 'express';
import { registerAllTools } from './tools/index.js';
import { finalizeToolRegistration } from './helpers/tool-registration.js';
import { clearLog, log } from './helpers/logger.js';

const PORT = process.env.PORT ? parseInt(process.env.PORT) : 3000;
const HOST = process.env.HOST || '0.0.0.0';

// Create Express app
const app = createMcpExpressApp({ 
  host: HOST,
  allowedHosts: ['localhost', '127.0.0.1', 'mcp-server', 'orchestrator-hands']
});

// Store transports by session ID
const transports: Record<string, StreamableHTTPServerTransport> = {};

// Create server factory
const createServer = () => {
  const server = new Server(
    {
      name: 'memes-bot-tools',
      version: '3.0.0',
    },
    {
      capabilities: {
        tools: {},
      },
    }
  );

  // Register all tools
  registerAllTools(server);
  
  // Finalize tool registration (setup handlers)
  finalizeToolRegistration(server);

  return server;
};

// Clear log file on startup
clearLog();

// Health check endpoint
app.get('/health', (_req: Request, res: Response) => {
  res.status(200).json({ status: 'ok', service: 'memes-bot-mcp-server' });
});

// MCP POST endpoint
app.post('/mcp', async (req: Request, res: Response) => {
  const sessionId = req.headers['mcp-session-id'] as string | undefined;
  
  let transport: StreamableHTTPServerTransport;
  
  if (sessionId && transports[sessionId]) {
    // Use existing transport
    transport = transports[sessionId];
  } else {
    // Create new transport and server
    const newSessionId = randomUUID();
    transport = new StreamableHTTPServerTransport({
      sessionIdGenerator: () => newSessionId,
    });
    
    const server = createServer();
    await server.connect(transport);
    
    transports[newSessionId] = transport;
    
    // Clean up on close
    transport.onclose = () => {
      delete transports[newSessionId];
      console.log(`Transport closed: ${newSessionId}`);
    };
    
    console.log(`Transport created: ${newSessionId}`);
  }
  
  // Pass req.body so the transport doesn't re-read the consumed stream
  await transport.handleRequest(req, res, req.body);
});

// MCP GET endpoint (for SSE)
app.get('/mcp', async (req: Request, res: Response) => {
  const sessionId = req.headers['mcp-session-id'] as string | undefined;

  if (!sessionId || !transports[sessionId]) {
    res.status(400).send('Invalid or missing session ID');
    return;
  }

  const transport = transports[sessionId];
  await transport.handleRequest(req, res);
});

// MCP DELETE endpoint (session cleanup)
app.delete('/mcp', async (req: Request, res: Response) => {
  const sessionId = req.headers['mcp-session-id'] as string | undefined;

  if (!sessionId || !transports[sessionId]) {
    res.status(400).send('Invalid or missing session ID');
    return;
  }

  const transport = transports[sessionId];
  await transport.handleRequest(req, res, req.body);

  // Close and remove transport
  await transport.close();
  delete transports[sessionId];
});

// Start server
app.listen(PORT, HOST, () => {
  console.log(`MCP Server listening on http://${HOST}:${PORT}`);
  log('server', { host: HOST, port: PORT }, 'ok', 0, 0);
});

// Handle shutdown
process.on('SIGINT', async () => {
  console.log('Shutting down server...');
  
  // Close all transports
  for (const sessionId in transports) {
    try {
      await transports[sessionId].close();
      delete transports[sessionId];
    } catch (error) {
      console.error(`Error closing transport ${sessionId}:`, error);
    }
  }
  
  console.log('Server shutdown complete');
  process.exit(0);
});

process.on('SIGTERM', async () => {
  console.log('Received SIGTERM, shutting down...');
  
  // Close all transports
  for (const sessionId in transports) {
    try {
      await transports[sessionId].close();
      delete transports[sessionId];
    } catch (error) {
      console.error(`Error closing transport ${sessionId}:`, error);
    }
  }
  
  process.exit(0);
});
