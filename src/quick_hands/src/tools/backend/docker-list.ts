import { z } from 'zod';
import type { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { readFile } from '../../helpers/fs.js';
import { successResult, notFoundResult } from '../../helpers/format.js';
import { CONFIG } from '../../config.js';
import { registerTool } from '../../helpers/tool-registration.js';
import { extractServiceBlock, parseAllServices } from './docker-shared.js';

const profileSchema = z.object({
  profile: z
    .string()
    .optional()
    .describe('Profile name (e.g., "dev", "prod", "monitoring"). Omit to list all profiles.'),
});

export function register(server: Server): void {
  registerTool(
    server,
    'list_docker_services',
    {
      description:
        'List all Docker Compose services, optionally filtered by profile. Shows which services belong to which profiles.',
      inputSchema: profileSchema,
    },
    async ({ profile }) => {
      const composePath = CONFIG.paths.docker;
      const content = readFile(composePath);
      const allServices = parseAllServices(content);

      if (allServices.length === 0) {
        return notFoundResult('No services found in docker-compose.yml');
      }

      // Filter by profile if specified
      const filtered = profile
        ? allServices.filter((s) => s.profiles.length === 0 || s.profiles.includes(profile))
        : allServices;

      if (filtered.length === 0) {
        const availableProfiles = Array.from(
          new Set(allServices.flatMap((s) => s.profiles))
        ).filter(Boolean);

        return notFoundResult(
          `No services in profile "${profile}"`,
          availableProfiles.length > 0
            ? [`Available profiles: ${availableProfiles.join(', ')}`]
            : undefined
        );
      }

      // Group by profile
      const byProfile = new Map<string, string[]>();
      const noProfile: string[] = [];

      for (const svc of filtered) {
        if (svc.profiles.length === 0) {
          noProfile.push(svc.name);
        } else {
          for (const p of svc.profiles) {
            if (!byProfile.has(p)) {
              byProfile.set(p, []);
            }
            byProfile.get(p)!.push(svc.name);
          }
        }
      }

      // Format output
      let output = `# ${composePath} - Services\n\n`;

      if (profile) {
        output += `## Profile: ${profile}\n`;
        output += filtered.map((s) => `- ${s.name}`).join('\n');
      } else {
        // Show all grouped by profile
        if (noProfile.length > 0) {
          output += `## Always Active (no profile)\n`;
          output += noProfile.map((s) => `- ${s}`).join('\n');
          output += '\n\n';
        }

        const profiles = Array.from(byProfile.keys()).sort();
        for (const p of profiles) {
          output += `## Profile: ${p}\n`;
          const services = byProfile.get(p)!;
          output += services.map((s) => `- ${s}`).join('\n');
          output += '\n\n';
        }
      }

      // Summary
      output += `\n# Total: ${filtered.length} service${filtered.length === 1 ? '' : 's'}`;

      if (!profile) {
        const totalProfiles = byProfile.size;
        if (totalProfiles > 0) {
          output += ` across ${totalProfiles} profile${totalProfiles === 1 ? '' : 's'}`;
        }
      }

      return successResult(output.trim());
    }
  );
}
