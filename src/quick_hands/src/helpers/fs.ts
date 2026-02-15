import fs from 'fs';
import path from 'path';
import { CONFIG } from '../config.js';

export function readFile(relPath: string): string {
  const absPath = path.join(CONFIG.root, relPath);
  if (!fs.existsSync(absPath)) {
    throw new Error(`FILE_NOT_FOUND: ${relPath}`);
  }
  return fs.readFileSync(absPath, 'utf-8');
}

export function readFileAbs(absPath: string): string {
  const normalized = path.resolve(absPath);
  if (!normalized.startsWith(CONFIG.root)) {
    throw new Error(`Access denied: ${absPath} is outside workspace`);
  }
  if (!fs.existsSync(absPath)) {
    throw new Error(`FILE_NOT_FOUND: ${absPath}`);
  }
  return fs.readFileSync(absPath, 'utf-8');
}

export function globFiles(dir: string, ext?: string): string[] {
  const absDir = path.join(CONFIG.root, dir); // ← Было ROOT, стало CONFIG.root
  const results: string[] = [];

  if (!fs.existsSync(absDir)) return results;

  function walk(d: string): void {
    for (const entry of fs.readdirSync(d, { withFileTypes: true })) {
      const full = path.join(d, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (!ext || entry.name.endsWith(ext)) {
        results.push(full);
      }
    }
  }

  walk(absDir);
  return results;
}

export function rel(absPath: string): string {
  return path.relative(CONFIG.root, absPath);
}
