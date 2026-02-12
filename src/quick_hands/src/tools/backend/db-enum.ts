import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';

const schema = z.object({
  name: z.string().describe('Enum name: MediaType, UserRole, Platform, etc.'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_db_enum',
    {
      description:
        'Extract SQLAlchemy Enum definition from models.py. Returns enum class with all possible values.',
      inputSchema: schema,
    },
    async ({ name }) => {
      const content = readFile(CONFIG.paths.backend.models);
      const lines = content.split('\n');

      // Strategy 1: Python Enum class (class MediaType(str, Enum):)
      const enumClassIdx = lines.findIndex((l) => new RegExp(`^class ${name}\\b.*Enum\\b`).test(l));

      if (enumClassIdx !== -1) {
        const baseIndent = lines[enumClassIdx].search(/\S/);
        let end = enumClassIdx + 1;

        for (let i = enumClassIdx + 1; i < lines.length; i++) {
          const line = lines[i];
          if (!line.trim()) {
            end = i + 1;
            continue;
          }

          const indent = line.search(/\S/);
          if (indent <= baseIndent && /^(class |def |@)/.test(line.trim())) {
            break;
          }
          end = i + 1;
        }

        const block = lines.slice(enumClassIdx, end);

        // Extract enum values for quick reference
        const values = block
          .filter((l) => /^\s+\w+\s*=/.test(l))
          .map((l) => l.trim().split('=')[0].trim());

        const valuesNote = values.length > 0 ? `\n# Values: ${values.join(', ')}` : '';

        return successResult(
          `# ${CONFIG.paths.backend.models}:${enumClassIdx + 1}\n` + block.join('\n') + valuesNote
        );
      }

      // Strategy 2: sa.Enum(...) column definition
      const enumColIdx = lines.findIndex((l) => l.includes(name) && /sa\.Enum\(/.test(l));

      if (enumColIdx !== -1) {
        const start = Math.max(0, enumColIdx - 2);
        const end = Math.min(lines.length, enumColIdx + 5);
        const snippet = lines.slice(start, end);

        // Try to extract enum values from sa.Enum('val1', 'val2', ...)
        const enumMatch = content.match(new RegExp(`sa\\.Enum\\([^)]+\\)`, 'g'));

        let valuesNote = '';
        if (enumMatch) {
          const relevantEnum = enumMatch.find((e) => lines[enumColIdx].includes(e));
          if (relevantEnum) {
            const values = relevantEnum.match(/'([^']+)'/g)?.map((v) => v.replace(/'/g, ''));
            if (values) {
              valuesNote = `\n# Values: ${values.join(', ')}`;
            }
          }
        }

        return successResult(
          `# ${CONFIG.paths.backend.models}:${enumColIdx + 1}\n` + snippet.join('\n') + valuesNote
        );
      }

      // Strategy 3: List all available enums as suggestion
      const allEnums = lines
        .map((l, i) => ({ line: l, idx: i }))
        .filter(({ line }) => /^class \w+.*Enum/.test(line) || /sa\.Enum\(/.test(line))
        .map(({ line }) => {
          const match = line.match(/class (\w+)/);
          return match ? match[1] : null;
        })
        .filter((n): n is string => Boolean(n));

      return notFoundResult(`Enum "${name}"`, allEnums);
    }
  );
}
