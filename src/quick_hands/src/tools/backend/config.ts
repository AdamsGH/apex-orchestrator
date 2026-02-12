import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { registerTool } from '../../helpers/tool-registration.js';
import { CONFIG } from '../../config.js';

const schema = z.object({
  key: z.string().describe('Config key (e.g., "DATABASE_URL", "REDIS_HOST")'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_config_value',
    {
      description: 'Find config key in config.py with surrounding context.',
      inputSchema: schema,
    },
    async ({ key }) => {
      const relPath = CONFIG.paths.backend.config;
      const lines = readFile(relPath).split('\n');
      const idx = lines.findIndex((l) => l.includes(key));

      if (idx === -1) {
        return notFoundResult(`Config key "${key}"`);
      }

      const start = Math.max(0, idx - 2);
      const end = Math.min(lines.length, idx + 6);
      const snippet = lines.slice(start, end).map((l, i) => {
        const marker = start + i === idx ? '> ' : '  ';
        return `${marker}${l}`;
      });

      return successResult(formatCodeBlock({
        path: relPath,
        lineNumber: start,
        content: snippet,
        language: 'python',
      }));
    }
  );
}
