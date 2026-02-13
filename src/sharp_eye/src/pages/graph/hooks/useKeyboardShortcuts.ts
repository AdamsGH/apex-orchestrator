import { useEffect, useCallback, useRef } from 'react';

export interface ShortcutConfig {
  key: string; // 'Cmd+E', 'Ctrl+S', 'Escape', etc.
  action: () => void;
  description: string;
  context?: 'modal' | 'global'; // where shortcut applies
}

interface UseKeyboardShortcutsProps {
  enabled: boolean;
  shortcuts: ShortcutConfig[];
}

const isMac = typeof navigator !== 'undefined' && /Mac|iPod|iPhone|iPad/.test(navigator.platform);

const parseShortcut = (shortcut: string): { key: string; ctrl: boolean; shift: boolean; alt: boolean; meta: boolean } => {
  const parts = shortcut.split('+').map((p) => p.trim());
  const key = parts[parts.length - 1].toLowerCase();
  
  return {
    key,
    ctrl: parts.some((p) => p.toLowerCase() === 'ctrl'),
    shift: parts.some((p) => p.toLowerCase() === 'shift'),
    alt: parts.some((p) => p.toLowerCase() === 'alt'),
    meta: parts.some((p) => p.toLowerCase() === 'cmd' || p.toLowerCase() === 'meta'),
  };
};

const normalizeShortcut = (shortcut: string): string => {
  // Replace Cmd with Ctrl on non-Mac platforms
  if (!isMac) {
    return shortcut.replace(/Cmd/gi, 'Ctrl');
  }
  return shortcut;
};

const matchesShortcut = (
  event: KeyboardEvent,
  shortcut: { key: string; ctrl: boolean; shift: boolean; alt: boolean; meta: boolean }
): boolean => {
  const eventKey = event.key.toLowerCase();
  const keyMatches = eventKey === shortcut.key || eventKey === shortcut.key.toLowerCase();
  
  const ctrlMatches = shortcut.ctrl ? event.ctrlKey : !event.ctrlKey;
  const shiftMatches = shortcut.shift ? event.shiftKey : !event.shiftKey;
  const altMatches = shortcut.alt ? event.altKey : !event.altKey;
  const metaMatches = shortcut.meta ? event.metaKey : !event.metaKey;
  
  // On Mac, Cmd is used instead of Ctrl
  if (isMac && shortcut.meta) {
    return keyMatches && metaMatches && shiftMatches && altMatches && !event.ctrlKey;
  }
  
  // On non-Mac, Ctrl is used
  if (!isMac && shortcut.ctrl) {
    return keyMatches && ctrlMatches && shiftMatches && altMatches && !event.metaKey;
  }
  
  return keyMatches && ctrlMatches && shiftMatches && altMatches && metaMatches;
};

const isInputElement = (element: Element | null): boolean => {
  if (!element) return false;
  const tagName = element.tagName.toLowerCase();
  return (
    tagName === 'input' ||
    tagName === 'textarea' ||
    tagName === 'select' ||
    element.getAttribute('contenteditable') === 'true'
  );
};

export const useKeyboardShortcuts = ({ enabled, shortcuts }: UseKeyboardShortcutsProps) => {
  const shortcutsRef = useRef<ShortcutConfig[]>(shortcuts);
  
  // Update ref when shortcuts change
  useEffect(() => {
    shortcutsRef.current = shortcuts;
  }, [shortcuts]);

  const handleKeyDown = useCallback((event: KeyboardEvent) => {
    if (!enabled) return;
    
    // Skip if input/textarea is focused (unless it's Escape)
    if (event.key !== 'Escape' && isInputElement(event.target as Element)) {
      return;
    }

    for (const shortcut of shortcutsRef.current) {
      const normalizedKey = normalizeShortcut(shortcut.key);
      const parsed = parseShortcut(normalizedKey);
      
      if (matchesShortcut(event, parsed)) {
        event.preventDefault();
        event.stopPropagation();
        shortcut.action();
        break;
      }
    }
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return;

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [enabled, handleKeyDown]);

  const registerShortcut = useCallback((shortcut: ShortcutConfig) => {
    shortcutsRef.current = [...shortcutsRef.current, shortcut];
  }, []);

  const unregisterShortcut = useCallback((key: string) => {
    shortcutsRef.current = shortcutsRef.current.filter((s) => s.key !== key);
  }, []);

  return {
    registerShortcut,
    unregisterShortcut,
  };
};
