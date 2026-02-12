import fs from 'fs';
import { CONFIG } from '../config.js';

const LOG_FILE = CONFIG.log.file;

/**
 * Clear log file on server start
 */
export function clearLog(): void {
  try {
    fs.writeFileSync(LOG_FILE, '', 'utf-8');
  } catch (error) {
    // Ignore errors on log clear
  }
}

/**
 * Log tool execution to JSON file
 */
export function log(
  tool: string,
  params: Record<string, any>,
  status: 'ok' | 'error',
  ms: number,
  len: number,
  error?: string
): void {
  const entry: Record<string, any> = {
    ts: new Date().toISOString(),
    tool,
    params,
    status,
    ms,
    len,
  };

  if (error) {
    entry.error = error;
  }

  try {
    fs.appendFileSync(LOG_FILE, JSON.stringify(entry) + '\n', 'utf-8');
  } catch (err) {
    // Ignore logging errors
  }
}
