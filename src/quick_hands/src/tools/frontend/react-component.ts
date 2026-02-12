import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import path from 'path';

const schema = z.object({
  name: z.string().describe('Name (e.g., "MemesPage", "useMemes", "Button")'),
  type: z.enum(['page', 'component', 'hook', 'any']).optional().describe('Type to search'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'find_react_component',
    {
      description: 'Find React component/page/hook file by name.',
      inputSchema: schema,
    },
    async ({ name, type }) => {
      let dirs: string[];
      if (type === 'page') {
        dirs = [CONFIG.paths.frontend.features];
      } else if (type === 'hook') {
        dirs = [CONFIG.paths.frontend.features, CONFIG.paths.frontend.sharedHooks];
      } else if (type === 'component') {
        dirs = [CONFIG.paths.frontend.features, CONFIG.paths.frontend.sharedComponents];
      } else {
        dirs = [CONFIG.paths.frontend.src];
      }

      const files: string[] = [];
      for (const dir of dirs) {
        const found = globFiles(dir).filter((f) => {
          const base = path.basename(f).toLowerCase();
          return base.includes(name.toLowerCase()) && /\.(tsx?|jsx?)$/.test(base);
        });
        files.push(...found);
      }

      if (!files.length) {
        return notFoundResult(`${type || 'files'} matching "${name}"`);
      }

      const results = files.map((f) => {
        const content = readFileAbs(f);
        const exportLine = content
          .split('\n')
          .find((l) => l.includes('export') && l.includes(name));
        const info = exportLine ? ` — ${exportLine.trim()}` : '';
        return `${rel(f)}${info}`;
      });

      return successResult(results.join('\n'));
    }
  );
}
