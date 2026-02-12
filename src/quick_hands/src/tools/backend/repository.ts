import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { extractPythonBlock } from '../../helpers/extractors.js';
import { successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import path from 'path';

const schema = z.object({
  repository: z.string().describe('Repository name (e.g., "memes", "tags")'),
  method: z.string().describe('Method name (e.g., "search", "create")'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_repository_method',
    {
      description: 'Extract method from a repository file.',
      inputSchema: schema,
    },
    async ({ repository, method }) => {
      const relPath = path.join(CONFIG.paths.backend.repositories, `${repository}.py`);
      let lines: string[];

      try {
        lines = readFile(relPath).split('\n');
      } catch {
        return notFoundResult(`Repository file "${repository}.py"`);
      }

      const re = new RegExp(`^\\s+(?:async )?def ${method}\\b`);
      const idx = lines.findIndex((l) => re.test(l));

      if (idx !== -1) {
        const block = extractPythonBlock(lines, idx);
        return successResult(`# ${relPath}:${idx + 1}\n${block.join('\n')}`);
      }

      // Method not found - list available
      const methods = lines
        .filter((l) => /^\s+(?:async )?def /.test(l) && !l.includes('def __'))
        .map((l) => l.trim().match(/def (\w+)/)?.[1])
        .filter((m): m is string => Boolean(m));

      return notFoundResult(`Method "${method}" in ${repository}`, methods);
    }
  );
}
