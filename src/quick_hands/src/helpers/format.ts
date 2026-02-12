import type { CodeBlock } from '../types.js';

export function formatCodeBlock(block: CodeBlock): string {
  return `# ${block.path}:${block.lineNumber + 1}\n${block.content.join('\n')}`;
}

export function successResult(text: string): string {
  return text;
}

export function notFoundResult(entity: string, suggestions?: string[]): string {
  let result = `${entity} not found`;
  if (suggestions && suggestions.length > 0) {
    result += `\n\nAvailable:\n${suggestions.join('\n')}`;
  }
  return result;
}
