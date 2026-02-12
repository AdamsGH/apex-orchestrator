import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, readFile, rel } from '../../helpers/fs.js';
import { extractPythonBlock } from '../../helpers/extractors.js';
import { successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  model: z.string().describe('Model name (e.g., "MemeResponse", "TagCreate")'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_pydantic_model',
    {
      description: 'Extract Pydantic model (BaseModel subclass) from API layer.',
      inputSchema: schema,
    },
    async ({ model }) => {
      const files = [
        CONFIG.paths.backend.apiModels,
        ...globFiles(CONFIG.paths.backend.apiRouters, '.py').map((f) => rel(f)),
      ];

      for (const relPath of files) {
        let lines: string[];
        try {
          lines = readFile(relPath).split('\n');
        } catch {
          continue;
        }

        const idx = lines.findIndex((l) => new RegExp(`^class ${model}\\b.*BaseModel`).test(l));
        if (idx !== -1) {
          const block = extractPythonBlock(lines, idx);
          return successResult(`# ${relPath}:${idx + 1}\n${block.join('\n')}`);
        }
      }

      return notFoundResult(`Pydantic model "${model}"`);
    }
  );
}
