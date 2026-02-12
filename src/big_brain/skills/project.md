# Project: memes-bot

## Overview
Telegram Mini App for managing meme collections. Users upload, tag, and search memes through a Telegram bot and web interface.

## Architecture
```
memes-bot/
├── src/                    # Python backend
│   ├── api/                # FastAPI REST API
│   │   ├── routers/        # Route handlers (13 routers)
│   │   └── models.py       # Pydantic request/response schemas
│   ├── database/           # SQLAlchemy ORM
│   │   ├── models.py       # DB models with mixins
│   │   └── services/       # Business logic layer
│   └── bot/                # python-telegram-bot handlers
│       └── handlers/       # Command and message handlers
├── frontend/               # React + TypeScript + Vite
│   └── src/
│       ├── features/       # Feature-based structure
│       │   ├── dashboard/
│       │   ├── memes/
│       │   ├── tags/
│       │   ├── persons/
│       │   ├── users/
│       │   ├── settings/
│       │   ├── stats/
│       │   └── analytics/
│       ├── shared/         # Shared components, API client, utils
│       ├── types/          # TypeScript type definitions
│       └── i18n/           # Translations (en, ru)
├── migrations/             # Alembic migrations
└── apex/                   # APEX orchestrator (this system)
```

## Services
| Service | Port | Description |
|---------|------|-------------|
| Bot | — | Telegram bot (long-polling) |
| API | 8000 | FastAPI REST backend |
| Frontend | 5173 | Vite dev server |
| PostgreSQL | 5432 | Primary database |
| APEX API | 8585 (7352) | Orchestrator backend |
| Qdrant | 6333 (7350) | Vector DB for RAG |

## Database Models
- Meme, Tag, Person, User, Alias, Platform, Setting
- Mixins: SoftDeleteMixin (deleted_at), AuditMixin (created_at, updated_at)

## API Routers
aliases, analytics, auth, export_import, internal, memes, persons, platforms, settings, stats, tags, thumbnails, users

## Auth
- Token-based via Telegram WebApp initData
- Roles: viewer, contributor, admin
- FastAPI dependency: `token=Depends(verify_token)`

## i18n
- react-i18next with namespace-based locale files
- Namespaces: common, errors, navigation, pages
- Languages: en, ru
