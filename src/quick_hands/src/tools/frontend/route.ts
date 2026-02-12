import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  route: z
    .string()
    .optional()
    .describe('Route path or name (e.g., "/memes", "dashboard"). Omit for full config.'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_route_config',
    {
      description: 'Get frontend route config. Returns full router if no route specified.',
      inputSchema: schema,
    },
    async ({ route }) => {
      const candidates = CONFIG.paths.frontend.routerCandidates;

      const normalized = route ? route.replace(/^[/#]+/, '') : null;

      for (const relPath of candidates) {
        let content: string;
        try {
          content = readFile(relPath);
        } catch {
          continue;
        }

        if (!normalized) {
          if (relPath.includes('router') || relPath.includes('routes')) {
            const lines = content.split('\n');
            return successResult(formatCodeBlock({
              path: relPath,
              lineNumber: 0,
              content: lines,
              language: 'typescript',
            }));
          }
          continue;
        }

        const lines = content.split('\n');
        const idx = lines.findIndex(
          (l) =>
            l.includes(`'${normalized}'`) ||
            l.includes(`"${normalized}"`) ||
            l.includes(`/${normalized}`) ||
            (route ? l.includes(route) : false)
        );

        if (idx === -1) continue;

        const start = Math.max(0, idx - 5);
        const end = Math.min(lines.length, idx + 15);
        const snippet = lines.slice(start, end);
        return successResult(formatCodeBlock({
          path: relPath,
          lineNumber: start,
          content: snippet,
          language: 'typescript',
        }));
      }

      return route ? notFoundResult(`Route "${route}"`) : notFoundResult('Router file');
    }
  );
}
