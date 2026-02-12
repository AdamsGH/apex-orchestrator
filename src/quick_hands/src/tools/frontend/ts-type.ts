import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { extractTsBlock } from '../../helpers/extractors.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  name: z.string().describe('Type name (e.g., "Meme", "Tag", "MediaType")'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_ts_type',
    {
      description: 'Extract TypeScript interface/type definition from shared types.',
      inputSchema: schema,
    },
    async ({ name }) => {
      const files = [
        ...globFiles(CONFIG.paths.frontend.types[0], '.ts'),
        ...globFiles(CONFIG.paths.frontend.types[1], '.ts'),
      ];

      for (const file of files) {
        const lines = readFileAbs(file).split('\n');
        const re = new RegExp(`^export (interface|type) ${name}\\b`);
        const idx = lines.findIndex((l) => re.test(l));

        if (idx !== -1) {
          const block = extractTsBlock(lines, idx);
          return successResult(formatCodeBlock({
            path: rel(file),
            lineNumber: idx,
            content: block,
            language: 'typescript',
          }));
        }
      }

      return notFoundResult(`TypeScript type "${name}"`);
    }
  );
}
