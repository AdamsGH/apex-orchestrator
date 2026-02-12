import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  key: z.string().describe('Translation key (e.g., "memes.title", "common.save")'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_translation_key',
    {
      description: 'Find i18n translation key across all languages (en/ru).',
      inputSchema: schema,
    },
    async ({ key }) => {
      const files = [
        ...globFiles(CONFIG.paths.frontend.i18n, '.json'),
        ...globFiles(CONFIG.paths.backend.botI18n, '.json'),
      ];

      if (!files.length) {
        return notFoundResult('No i18n files found');
      }

      const results: string[] = [];

      for (const file of files) {
        const content = readFileAbs(file);
        if (!content.includes(key)) continue;

        const lines = content.split('\n');
        const matches: string[] = [];

        for (let i = 0; i < lines.length; i++) {
          if (lines[i].includes(key)) {
            const start = Math.max(0, i - 1);
            const end = Math.min(lines.length, i + 2);
            const snippet = lines.slice(start, end);
            matches.push(formatCodeBlock({
              path: rel(file),
              lineNumber: start,
              content: snippet,
              language: 'json',
            }));
          }
        }

        if (matches.length) {
          results.push(matches.join('\n...\n'));
        }
      }

      return results.length
        ? successResult(results.join('\n\n'))
        : notFoundResult(`Translation key "${key}"`);
    }
  );
}
