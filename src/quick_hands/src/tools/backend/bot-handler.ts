import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs } from '../../helpers/fs.js';
import { extractPythonBlock } from '../../helpers/extractors.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import fs from 'fs';
import path from 'path';

const schema = z.object({
  handler: z.string().describe('Handler name (e.g., "start", "add_meme", "random")'),
  type: z.enum(['command', 'callback', 'any']).optional().describe('Handler type'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'find_bot_handler',
    {
      description: 'Find Telegram bot handler by command/callback name.',
      inputSchema: schema,
    },
    async ({ handler, type }) => {
      const handlerFiles = globFiles(CONFIG.paths.backend.botHandlers, '.py');
      const webhookFile = path.join(CONFIG.root, CONFIG.paths.backend.botWebhook);
      const mainFile = path.join(CONFIG.root, CONFIG.paths.backend.botMain);

      const allFiles = [...handlerFiles];
      if (fs.existsSync(webhookFile)) allFiles.push(webhookFile);
      if (fs.existsSync(mainFile)) allFiles.push(mainFile);

      const results: string[] = [];
      const seen = new Set<string>();

      const variants = [handler];
      if (!handler.startsWith('cmd_')) variants.push(`cmd_${handler}`);
      if (!handler.startsWith('handle_')) variants.push(`handle_${handler}`);

      // Strategy 1: Find function definitions
      for (const file of handlerFiles) {
        const lines = readFileAbs(file).split('\n');

        for (const v of variants) {
          const re = new RegExp(`^(async )?def ${v}\\b`);
          const idx = lines.findIndex((l) => re.test(l));
          if (idx === -1) continue;

          const key = `${rel(file)}:${idx}`;
          if (seen.has(key)) continue;
          seen.add(key);

          const block = extractPythonBlock(lines, idx);
          results.push(formatCodeBlock({
            path: rel(file),
            lineNumber: idx,
            content: block,
            language: 'python',
          }));
        }
      }

      // Strategy 2: Find handler registration
      for (const file of allFiles) {
        const lines = readFileAbs(file).split('\n');

        for (let i = 0; i < lines.length; i++) {
          const line = lines[i];
          let match = false;

          if (type === 'command') {
            match = line.includes('CommandHandler') && variants.some((v) => line.includes(v));
          } else if (type === 'callback') {
            match = line.includes('CallbackQueryHandler') && variants.some((v) => line.includes(v));
          } else {
            match = /Handler\(/.test(line) && variants.some((v) => line.includes(v));
          }

          if (!match) continue;

          const funcRef = line.match(/Handler\([^,]+,\s*(\w+)/);
          if (funcRef) {
            const funcName = funcRef[1];
            for (const hf of handlerFiles) {
              const hlines = readFileAbs(hf).split('\n');
              const defRe = new RegExp(`^(async )?def ${funcName}\\b`);
              const defIdx = hlines.findIndex((l) => defRe.test(l));
              if (defIdx === -1) continue;

              const key = `${rel(hf)}:${defIdx}`;
              if (seen.has(key)) continue;
              seen.add(key);

              const block = extractPythonBlock(hlines, defIdx);
              results.push(formatCodeBlock({
                path: rel(hf),
                lineNumber: defIdx,
                content: block,
                language: 'python',
              }));
            }
          }

          const regKey = `reg:${rel(file)}:${i}`;
          if (!seen.has(regKey)) {
            seen.add(regKey);
            const ctx = lines.slice(Math.max(0, i - 1), Math.min(lines.length, i + 2));
            const formatted = formatCodeBlock({
              path: rel(file),
              lineNumber: i,
              content: ctx,
              language: 'python',
            });
            results.push(formatted.replace(/^# (.+)$/, '# $1 (registration)'));
          }
        }
      }

      return results.length
        ? successResult(results.join('\n\n---\n\n'))
        : notFoundResult(`Handler "${handler}"`);
    }
  );
}
