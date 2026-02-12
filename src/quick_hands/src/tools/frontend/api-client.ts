import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { extractTsBlock } from '../../helpers/extractors.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import path from 'path';

const schema = z.object({
  module: z.string().describe('Feature module (e.g., "memes", "tags")'),
  method: z.string().describe('Method name (e.g., "getAll", "create", "getMemes")'),
});

/**
 * Find method in exported object (e.g., MemeAPI.getAll)
 */
function findMethodInObject(lines: string[], methodName: string): number | null {
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    if (new RegExp(`^\\s+${methodName}\\s*[:=]`).test(line)) {
      for (let j = i; j >= 0; j--) {
        if (/export const \w+API\s*=\s*{/.test(lines[j])) {
          return j;
        }
      }
      return i;
    }
  }

  return null;
}

export function register(server: Server): void {
  registerTool(
    server,
    'get_api_client_method',
    {
      description:
        'Extract frontend API client method. Supports both direct exports and methods within API objects.',
      inputSchema: schema,
    },
    async ({ module, method }) => {
      const apiDir = path.join(CONFIG.paths.frontend.features, module, 'api');
      const files = globFiles(apiDir, '.ts');
      const sharedFiles = globFiles(CONFIG.paths.frontend.sharedApi, '.ts');
      const allFiles = [...files, ...sharedFiles];

      if (!allFiles.length) {
        return notFoundResult(`API directory for module "${module}"`);
      }

      const patterns = [
        new RegExp(`^export .*(function |const )${method}\\b`),
        new RegExp(`^(async function |const )${method}\\b`),
        new RegExp(`^\\s+static\\s+(async\\s+)?${method}\\s*\\(`),
        new RegExp(`^\\s+(async\\s+)?${method}\\s*\\(`),
        new RegExp(`^\\s+${method}\\s*\\([^)]*\\)\\s*[:{]`),
        new RegExp(`^\\s+${method}\\s*:\\s*(async\\s*)?\\([^)]*\\)\\s*=>`),
      ];

      for (const file of allFiles) {
        const lines = readFileAbs(file).split('\n');

        for (const re of patterns) {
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

        const objIdx = findMethodInObject(lines, method);
        if (objIdx !== null) {
          const block = extractTsBlock(lines, objIdx);
          return successResult(formatCodeBlock({
            path: rel(file),
            lineNumber: objIdx,
            content: block,
            language: 'typescript',
          }));
        }
      }

      const availableMethods = new Set<string>();

      for (const file of allFiles) {
        const content = readFileAbs(file);
        const matches = content.matchAll(/(?:export\s+(?:const|function)\s+|^\s+)(\w+)\s*[:=(]/gm);
        for (const match of matches) {
          availableMethods.add(match[1]);
        }
      }

      return notFoundResult(
        `API method "${method}" in ${module}`,
        Array.from(availableMethods).slice(0, 15)
      );
    }
  );
}
