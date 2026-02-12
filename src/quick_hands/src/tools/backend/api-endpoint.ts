import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { globFiles, rel, readFileAbs, readFile } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import path from 'path';
import fs from 'fs';

const schema = z.object({
  path: z.string().optional().describe('Endpoint path (e.g., "/memes", "/tags/{id}")'),
  method: z.enum(['get', 'post', 'put', 'patch', 'delete']).optional().describe('HTTP method'),
  router: z.string().optional().describe('Router file name (e.g., "memes", "tags")'),
});

/**
 * Resolve router prefix from include_router() calls in main.py
 */
function getRouterPrefix(routerName: string): string | null {
  try {
    const mainPath = path.join(CONFIG.root, CONFIG.paths.backend.apiMain);
    if (!fs.existsSync(mainPath)) return null;

    const content = readFileAbs(mainPath);
    const lines = content.split('\n');

    // Look for: app.include_router(memes_router, prefix="/memes")
    const includeRe = new RegExp(
      `include_router\\(\\s*${routerName}[_\\w]*\\s*,\\s*prefix=["']([^"']+)["']`
    );

    for (const line of lines) {
      const match = line.match(includeRe);
      if (match) {
        return match[1];
      }
    }
  } catch {
    // Fallback to convention
  }

  // Convention: router "memes" → prefix "/memes"
  return `/${routerName}`;
}

export function register(server: Server): void {
  registerTool(
    server,
    'find_api_endpoint',
    {
      description:
        'Find FastAPI endpoint in routers. Automatically resolves router prefixes from main.py.',
      inputSchema: schema,
    },
    async ({ path: ep, method, router }) => {
      const files = router
        ? [path.join(CONFIG.root, CONFIG.paths.backend.apiRouters, `${router}.py`)]
        : globFiles(CONFIG.paths.backend.apiRouters, '.py');

      // Normalize path with router prefix
      const epVariants: string[] = [];

      if (ep) {
        epVariants.push(ep);

        // If router specified, resolve its prefix and strip it
        if (router) {
          const prefix = getRouterPrefix(router);
          if (prefix) {
            // "/memes/search" → "/search" (strip /memes prefix)
            const withoutPrefix = ep.replace(new RegExp(`^${prefix}`), '');
            if (withoutPrefix !== ep) {
              epVariants.push(withoutPrefix);
            }

            // Also try as root: "/search" → ""
            if (withoutPrefix === `/${ep.split('/').filter(Boolean).pop()}`) {
              epVariants.push('', '""', "''", '/');
            }
          }
        }

        // Strip /api prefix: "/api/memes/search" → "/memes/search"
        const noApiPrefix = ep.replace(/^\/api/, '');
        if (noApiPrefix !== ep) {
          epVariants.push(noApiPrefix);
        }

        // Root endpoint normalization: "/memes" → "/"
        if (/^\/\w+$/.test(ep)) {
          epVariants.push('/', '""', "''");
        }

        // Last segment: "/memes/search" → "search"
        const segments = ep.split('/').filter(Boolean);
        if (segments.length > 0) {
          epVariants.push(segments[segments.length - 1]);
        }
      }

      const results: string[] = [];

      for (const file of files) {
        if (!fs.existsSync(file)) continue;

        const lines = readFileAbs(file).split('\n');
        const routerBaseName = path.basename(file, '.py');

        for (let i = 0; i < lines.length; i++) {
          const line = lines[i];

          // Match any route decorator: @router.get, @app.get, @xxx_router.get, etc.
          if (!/^\s*@\w+\.(get|post|put|patch|delete)\b/i.test(line)) continue;

          // Filter by HTTP method
          if (method && !new RegExp(`\\.${method}\\b`, 'i').test(line)) continue;

          // Filter by path
          if (ep) {
            let pathMatch = false;

            // Check all variants
            for (const variant of epVariants) {
              if (line.includes(variant)) {
                pathMatch = true;
                break;
              }
            }

            // Special case: empty path decorator (root of router)
            // @router.get("") or @router.get() or @router.get("/")
            const hasEmptyPath = /\(["']?["']?\)/.test(line) || /\(["']\/"?["']\)/.test(line);
            if (
              !pathMatch &&
              hasEmptyPath &&
              epVariants.some((v) => ['', '/', '""', "''"].includes(v))
            ) {
              pathMatch = true;
            }

            if (!pathMatch) continue;
          }

          // Get decorator + function signature (up to 5 lines for multi-line decorators)
          const snippet = lines.slice(i, Math.min(i + 5, lines.length));

          // Add context about router prefix
          const prefix = getRouterPrefix(routerBaseName);
          const prefixNote = prefix ? ` (prefix: ${prefix})` : '';

          const formatted = formatCodeBlock({
            path: rel(file),
            lineNumber: i,
            content: snippet,
            language: 'python',
          });
          
          results.push(prefixNote ? formatted.replace(/^# (.+)$/, `# $1${prefixNote}`) : formatted);
        }
      }

      if (results.length) {
        return successResult(results.join('\n\n'));
      }

      return notFoundResult(`Endpoint ${method || 'any'} ${ep || '*'}`);
    }
  );
}
