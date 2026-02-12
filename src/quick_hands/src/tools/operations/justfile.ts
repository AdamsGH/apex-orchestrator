import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { registerTool } from '../../helpers/tool-registration.js';
import { parseJustfile, findRecipe, type JustRecipe } from '../../helpers/justfile-parser.js';
import { CONFIG } from '../../config.js';

const schema = z.object({
  recipe: z
    .string()
    .describe('Recipe name or alias: dev, bot-prod, db-backup, migrate, diagnose, etc.'),
  show_aliases: z.boolean().optional().describe('Include all aliases for this recipe'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_just_recipe',
    {
      description:
        'Extract just command recipe from docker/justfile. Supports aliases and shows parameters with defaults.',
      inputSchema: schema,
    },
    async ({ recipe, show_aliases }) => {
      const justfilePath = CONFIG.paths.justfile;
      const content = readFile(justfilePath);
      const recipes = parseJustfile(content);
      const found = findRecipe(recipes, recipe);

      if (!found) {
        // Suggest similar recipes
        const suggestions = recipes
          .filter((r: JustRecipe) => r.name !== '_default')
          .map((r: JustRecipe) => r.name)
          .slice(0, 20);

        return notFoundResult(`Recipe "${recipe}"`, suggestions);
      }

      // Build content lines
      const contentLines: string[] = [];

      // Description
      if (found.description) {
        contentLines.push(`# ${found.description}`);
      }

      // Aliases (if multiple exist)
      if (show_aliases && found.aliases.length > 0) {
        contentLines.push(`# Aliases: ${found.aliases.join(', ')}`);
      }

      // Recipe signature
      const signature =
        found.name +
        (found.params.length > 0
          ? ' ' +
            found.params
              .map((p) => {
                if (p.isVariadic) {
                  return `*${p.name}${p.defaultValue !== undefined ? `="${p.defaultValue}"` : ''}`;
                }
                return p.defaultValue !== undefined ? `${p.name}="${p.defaultValue}"` : p.name;
              })
              .join(' ')
          : '') +
        ':';

      contentLines.push(signature);

      // Body
      if (found.body.length > 0) {
        contentLines.push(...found.body);
      }

      // Usage hint
      if (found.params.length > 0) {
        const requiredParams = found.params
          .filter((p) => p.defaultValue === undefined)
          .map((p) => `<${p.name}>`)
          .join(' ');

        const optionalParams = found.params
          .filter((p) => p.defaultValue !== undefined)
          .map((p) => `[${p.name}=${p.defaultValue}]`)
          .join(' ');

        const allParams = [requiredParams, optionalParams].filter(Boolean).join(' ');

        if (allParams) {
          contentLines.push('');
          contentLines.push(`# Usage: just ${found.name} ${allParams}`);
        }
      }

      const output = formatCodeBlock({
        path: justfilePath,
        lineNumber: found.lineNumber - 1,
        content: contentLines,
        language: 'just',
      });

      return successResult(output);
    }
  );
}
