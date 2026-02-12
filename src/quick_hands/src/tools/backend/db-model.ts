import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { extractPythonBlock } from '../../helpers/extractors.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  model: z.string().describe('Class name: Meme, Tag, Person, User, etc.'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_db_model',
    {
      description: 'Get SQLAlchemy model class from models.py',
      inputSchema: schema,
    },
    async ({ model }) => {
      const lines = readFile(CONFIG.paths.backend.models).split('\n');
      const idx = lines.findIndex((l) => l.startsWith(`class ${model}`));

      if (idx === -1) {
        return notFoundResult(`Model "${model}"`);
      }

      const block = extractPythonBlock(lines, idx);
      return successResult(
        formatCodeBlock({
          path: CONFIG.paths.backend.models,
          lineNumber: idx,
          content: block,
          language: 'python',
        })
      );
    }
  );
}
