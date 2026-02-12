/**
 * Shared Docker Compose parsing utilities
 */

/**
 * Extract service block from docker-compose.yml
 */
export function extractServiceBlock(
  lines: string[],
  serviceName: string
): {
  block: string[];
  startIdx: number;
  profiles: string[];
  dependsOn: string[];
} | null {
  const serviceRe = new RegExp(`^  ${serviceName}:`);
  const idx = lines.findIndex((l) => serviceRe.test(l));

  if (idx === -1) return null;

  let end = idx + 1;
  const profiles: string[] = [];
  const dependsOn: string[] = [];

  for (let i = idx + 1; i < lines.length; i++) {
    const line = lines[i];

    // Next service starts (same indent as current service)
    if (/^  [a-zA-Z]/.test(line) && !line.startsWith('   ')) break;

    // Top-level key (volumes, networks, etc.)
    if (/^\S/.test(line)) break;

    // Extract profiles
    if (line.trim().startsWith('profiles:')) {
      let j = i + 1;
      while (j < lines.length && /^\s{6,}-/.test(lines[j])) {
        const profile = lines[j].trim().replace(/^-\s*/, '');
        profiles.push(profile);
        j++;
      }
    }

    // Extract depends_on
    if (line.trim().startsWith('depends_on:')) {
      let j = i + 1;
      while (j < lines.length && /^\s{6,}-/.test(lines[j])) {
        const dep = lines[j].trim().replace(/^-\s*/, '');
        dependsOn.push(dep);
        j++;
      }
    }

    end = i + 1;
  }

  const block = lines.slice(idx, end);
  return { block, startIdx: idx, profiles, dependsOn };
}

/**
 * Parse all services and their profiles
 */
export function parseAllServices(content: string): {
  name: string;
  profiles: string[];
  lineNumber: number;
}[] {
  const lines = content.split('\n');
  const services: { name: string; profiles: string[]; lineNumber: number }[] = [];

  // Find services: section
  const servicesIdx = lines.findIndex((l) => /^services:/.test(l));
  if (servicesIdx === -1) return services;

  for (let i = servicesIdx + 1; i < lines.length; i++) {
    const line = lines[i];

    // Service definition (2 space indent)
    if (/^  [a-zA-Z][\w-]*:/.test(line)) {
      const serviceName = line.match(/^  ([\w-]+):/)?.[1];
      if (!serviceName) continue;

      const extracted = extractServiceBlock(lines, serviceName);
      if (extracted) {
        services.push({
          name: serviceName,
          profiles: extracted.profiles,
          lineNumber: extracted.startIdx + 1,
        });
      }
    }

    // Stop at top-level keys (volumes, networks, etc.)
    if (/^\S/.test(line) && !line.startsWith('services:')) {
      break;
    }
  }

  return services;
}
