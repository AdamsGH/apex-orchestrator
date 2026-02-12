# Frontend Patterns

## Structure
```
frontend/src/
├── features/{feature}/
│   ├── pages/
│   │   ├── {Feature}Page.tsx     # Page component
│   │   ├── use{Feature}.ts       # Data hook
│   │   └── index.ts              # Re-exports
│   ├── components/               # Feature-specific components
│   │   └── modals/               # Modal dialogs
│   ├── api/                      # API functions (if feature-specific)
│   └── index.ts                  # Public exports
├── shared/
│   ├── api/
│   │   ├── client.ts             # Axios instance
│   │   └── client-utils.ts       # apiCall, apiCallFormData helpers
│   ├── components/
│   │   ├── ui/                   # Reusable UI (card, chart, etc.)
│   │   └── forms/                # Form components (FileUploader)
│   └── lib/
│       ├── cache.ts              # getCached/setCache/invalidateCache
│       └── debug.ts              # Debug utilities
├── types/
│   ├── index.ts                  # AppState, PageType, Telegram types
│   └── state.ts                  # State types
└── i18n/
    └── locales/
        ├── en/                   # English (common, errors, navigation, pages)
        └── ru/                   # Russian (same namespaces)
```

## API Calls
```typescript
import { apiCall, apiCallFormData } from "@shared/api/client-utils";

// GET
const { data } = await apiCall<Tag[]>("/api/tags");

// POST with JSON
await apiCall("/api/tags", { method: "POST", body: { name: "funny" } });

// POST with file
await apiCallFormData("/api/memes", formData);
```

## Feature Hook Pattern
```typescript
export function useTags() {
  const [tags, setTags] = useState<Tag[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchTags = useCallback(async () => {
    const { data } = await apiCall<Tag[]>("/api/tags");
    setTags(data);
    setLoading(false);
  }, []);

  useEffect(() => { fetchTags(); }, [fetchTags]);

  return { tags, loading, refetch: fetchTags };
}
```

## Custom Events
```typescript
// Dispatch
window.dispatchEvent(new CustomEvent("meme-updated"));
window.dispatchEvent(new CustomEvent("meme-deleted", { detail: { id: 123 } }));

// Listen
useEffect(() => {
  const handler = () => refetch();
  window.addEventListener("meme-updated", handler);
  return () => window.removeEventListener("meme-updated", handler);
}, [refetch]);
```

## Caching
```typescript
import { getCached, setCache, invalidateCache } from "@shared/lib/cache";

const cached = getCached<Tag[]>("tags");
if (cached) return cached;
// ... fetch ...
setCache("tags", data, 60_000); // TTL 60s
```

## Translations
Always update BOTH locale files:
```json
// en/pages.json
{ "tags": { "title": "Tags", "empty": "No tags found" } }

// ru/pages.json
{ "tags": { "title": "Теги", "empty": "Теги не найдены" } }
```

Usage: `const { t } = useTranslation(); t("pages.tags.title")`

## Key Rules
- No `any` — use proper types or `unknown`
- No `@ts-ignore` or `@ts-nocheck`
- All strings via `t()` (react-i18next)
- Both en/ and ru/ updated together
- Use `apiCall`/`apiCallFormData` from shared
- Named exports for components, default for pages
