import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { formatCodeBlock, successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import { extractServiceBlock, parseAllServices } from './docker-shared.js';

const serviceSchema = z.object({
  service: z.string().describe('Service name (e.g., "bot", "api", "postgres", "frontend")'),
  show_profiles: z.boolean().optional().describe('Include profile information'),
  show_depends: z.boolean().optional().describe('Show service dependencies'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'get_docker_service',
    {
      description:
        'Extract Docker Compose service config with optional profile and dependency info.',
      inputSchema: serviceSchema,
    },
    async ({ service, show_profiles, show_depends }) => {
      const composePath = CONFIG.paths.docker;
      const content = readFile(composePath);
      const lines = content.split('\n');

      const extracted = extractServiceBlock(lines, service);

      if (!extracted) {
        const allServices = parseAllServices(content);
        const suggestions = allServices.map((s) => s.name);
        return notFoundResult(`Service "${service}"`, suggestions);
      }

      let output = formatCodeBlock({
        path: composePath,
        lineNumber: extracted.startIdx,
        content: extracted.block,
        language: 'yaml',
      });

      // Add profile info
      if (show_profiles && extracted.profiles.length > 0) {
        output += `\n\n# Profiles: ${extracted.profiles.join(', ')}`;
      } else if (show_profiles) {
        output += `\n\n# Profiles: (none - always runs)`;
      }

      // Add dependencies
      if (show_depends && extracted.dependsOn.length > 0) {
        output += `\n# Depends on: ${extracted.dependsOn.join(', ')}`;
      }

      return successResult(output);
    }
  );
}
