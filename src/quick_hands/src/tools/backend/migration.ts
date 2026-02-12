import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import fs from 'fs';

const schema = z.object({
  name: z.string().describe('Migration name, revision hash, or "latest"'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_alembic_migration',
    {
      description: 'Get Alembic migration by name, revision, or "latest". Lists all if not found.',
      inputSchema: schema,
    },
    async ({ name }) => {
      const files = globFiles(CONFIG.paths.backend.migrations, '.py');

      if (!files.length) {
        return notFoundResult('No migrations found');
      }

      const query = name.toLowerCase();

      // If "latest", return most recent
      if (['latest', 'last', 'recent'].includes(query)) {
        const sorted = files
          .map((f) => ({ f, mtime: fs.statSync(f).mtimeMs }))
          .sort((a, b) => b.mtime - a.mtime);
        const latest = sorted[0].f;
        const content = readFileAbs(latest).split('\n');
        return successResult(formatCodeBlock({
          path: rel(latest),
          lineNumber: 0,
          content,
          language: 'python',
        }));
      }

      // Search by filename
      for (const file of files) {
        const basename = rel(file).toLowerCase();
        if (basename.includes(query)) {
          const content = readFileAbs(file).split('\n');
          return successResult(formatCodeBlock({
            path: rel(file),
            lineNumber: 0,
            content,
            language: 'python',
          }));
        }
      }

      // Search inside file content
      for (const file of files) {
        const content = readFileAbs(file);
        if (content.toLowerCase().includes(query)) {
          const lines = content.split('\n');
          return successResult(formatCodeBlock({
            path: rel(file),
            lineNumber: 0,
            content: lines,
            language: 'python',
          }));
        }
      }

      // List all as fallback
      const list = files.map((f) => rel(f)).join('\n');
      return notFoundResult(
        `Migration "${name}"`,
        files.map((f) => rel(f))
      );
    }
  );
}
