import type { CodeBlock } from '../types.js';

export function extractPythonBlock(lines: string[], startIdx: number): string[] {
  const baseIndent = lines[startIdx].search(/\S/);
  let end = startIdx + 1;

  for (let i = startIdx + 1; i < lines.length; i++) {
    const line = lines[i];
    if (!line.trim()) {
      end = i + 1;
      continue;
    }

    const indent = line.search(/\S/);
    if (indent <= baseIndent && /^(class |def |async def )/.test(line.trim())) break;
    end = i + 1;
  }

  return lines.slice(startIdx, end);
}

export function extractTsBlock(lines: string[], startIdx: number): string[] {
  let braces = 0;
  let started = false;

  for (let i = startIdx; i < lines.length; i++) {
    for (const ch of lines[i]) {
      if (ch === '{') {
        braces++;
        started = true;
      } else if (ch === '}') braces--;
    }

    if (started && braces === 0) return lines.slice(startIdx, i + 1);
  }

  return lines.slice(startIdx);
}

export function createCodeBlock(
  path: string,
  lineNumber: number,
  content: string[],
  language?: string
): CodeBlock {
  return { path, lineNumber, content, language };
}
