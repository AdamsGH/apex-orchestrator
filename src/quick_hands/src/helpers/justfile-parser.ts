/**
 * Justfile parser utilities
 * Handles recipes, variables, aliases, and shebang blocks
 */

export interface JustRecipe {
  name: string;
  aliases: string[];
  params: JustParam[];
  description: string;
  body: string[];
  lineNumber: number;
}

export interface JustParam {
  name: string;
  defaultValue?: string;
  isVariadic: boolean; // *args
}

/**
 * Extract recipe signature and parse parameters
 */
function parseRecipeSignature(line: string): {
  name: string;
  params: JustParam[];
} {
  const sig = line.replace(/:$/, '').trim();
  const parts = sig.split(/\s+/);
  const name = parts[0];
  const params: JustParam[] = [];

  for (let i = 1; i < parts.length; i++) {
    const param = parts[i];

    if (param.startsWith('*')) {
      const match = param.match(/\*(\w+)(?:="([^"]*)")?/);
      if (match) {
        params.push({
          name: match[1],
          defaultValue: match[2] || undefined,
          isVariadic: true,
        });
      }
      continue;
    }

    const defaultMatch = param.match(/(\w+)="([^"]*)"/);
    if (defaultMatch) {
      params.push({
        name: defaultMatch[1],
        defaultValue: defaultMatch[2],
        isVariadic: false,
      });
      continue;
    }

    params.push({
      name: param,
      isVariadic: false,
    });
  }

  return { name, params };
}

/**
 * Extract recipe body (handles indentation and shebang blocks)
 */
function extractRecipeBody(lines: string[], startIdx: number): string[] {
  const body: string[] = [];
  const firstLine = lines[startIdx + 1];

  if (!firstLine || (!firstLine.startsWith(' ') && !firstLine.startsWith('\t'))) {
    return body;
  }

  for (let i = startIdx + 1; i < lines.length; i++) {
    const line = lines[i];

    if (!line.trim()) {
      body.push(line);
      continue;
    }

    if (!line.startsWith(' ') && !line.startsWith('\t')) {
      break;
    }

    body.push(line);
  }

  return body;
}

/**
 * Extract comment description above recipe
 */
function extractDescription(lines: string[], recipeIdx: number): string {
  const comments: string[] = [];

  for (let i = recipeIdx - 1; i >= 0; i--) {
    const line = lines[i].trim();

    if (!line) break;

    if (line.startsWith('#')) {
      comments.unshift(line.replace(/^#\s*/, ''));
    } else {
      break;
    }
  }

  return comments.join('\n');
}

/**
 * Resolve recipe aliases from justfile
 */
function resolveAliases(lines: string[], recipeName: string): string[] {
  const aliases: string[] = [];

  for (const line of lines) {
    // Format 1: alias-name: (recipe-name ...)
    const aliasRecipe = line.match(/^(\w[\w-]*):.*\((\w+)\s/);
    if (aliasRecipe) {
      const [, aliasName, targetName] = aliasRecipe;
      if (targetName === recipeName) {
        aliases.push(aliasName);
      }
      continue;
    }

    // Format 2: alias alias-name := recipe-name ...
    const aliasCommand = line.match(/^alias\s+([\w-]+)\s*:=\s*(\w+)/);
    if (aliasCommand) {
      const [, aliasName, targetName] = aliasCommand;
      if (targetName === recipeName) {
        aliases.push(aliasName);
      }
    }
  }

  return aliases;
}

/**
 * Main parser: extract all recipes from justfile
 */
export function parseJustfile(content: string): JustRecipe[] {
  const lines = content.split('\n');
  const recipes: JustRecipe[] = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    if (
      !line.trim() ||
      line.trim().startsWith('#') ||
      line.includes(':=') ||
      line.startsWith('set ')
    ) {
      continue;
    }

    if (/^\w[\w-]*.*:/.test(line) && !line.includes('://')) {
      const { name, params } = parseRecipeSignature(line);
      const description = extractDescription(lines, i);
      const body = extractRecipeBody(lines, i);
      const aliases = resolveAliases(lines, name);

      recipes.push({
        name,
        aliases,
        params,
        description,
        body,
        lineNumber: i + 1,
      });
    }
  }

  return recipes;
}

/**
 * Find recipe by name (supports partial match and aliases)
 */
export function findRecipe(recipes: JustRecipe[], query: string): JustRecipe | null {
  // Exact match
  const exact = recipes.find((r) => r.name === query);
  if (exact) return exact;

  // Alias match
  const byAlias = recipes.find((r) => r.aliases.includes(query));
  if (byAlias) return byAlias;

  // Partial match (prefix)
  const partial = recipes.find((r) => r.name.startsWith(query));
  if (partial) return partial;

  return null;
}
