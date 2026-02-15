# MCP Server Tools Reference

Complete guide to using APEX's 16 MCP (Model Context Protocol) tools for intelligent codebase navigation.

---

## Overview

The MCP server (`quick_hands`) provides domain-specific tools that help the orchestrator understand the codebase structure without reading every file. Tools are organized into three categories:

- **Backend** (9 tools): FastAPI, SQLAlchemy, Pydantic, Docker, Alembic
- **Frontend** (5 tools): React, TypeScript, i18n, API client
- **Operations** (2 tools): Just recipes, Docker services

---

## Architecture

```
Orchestrator (big_brain)
  └─ ContextEngine.get_context_for_task()
     └─ MCPClient.call_tool(name, **kwargs)
        └─ HTTP POST /mcp (JSON-RPC 2.0)
           └─ MCP Server (quick_hands :3000)
              └─ 16 registered tools
```

**Access**: Tools are called automatically during the `analyze` phase of task execution.

---

## Backend Tools

### 1. find_api_endpoint

**Purpose**: Find a FastAPI endpoint with auto-resolve of router prefixes.

**Parameters**:
```typescript
{
  path: string;      // Endpoint path (e.g., "/memes", "/tags")
  method: string;    // HTTP method (get, post, put, delete)
  router?: string;   // Optional router name to narrow search
}
```

**Example**:
```python
result = await mcp.call_tool(
    "find_api_endpoint",
    path="/memes",
    method="get",
    router="memes"
)
```

**Returns**:
```python
{
  "text": """
  # src/api/routers/memes.py:45
  @router.get("/")
  async def get_memes(
      session: Session = Depends(get_session),
      skip: int = 0,
      limit: int = 10
  ) -> List[MemeResponse]:
      '''Get all memes with pagination.'''
      # ... full function body ...
  """
}
```

**Smart Features**:
- Resolves `router.get("/")` to `/memes` using router prefix
- Handles path parameters (`/memes/{id}`)
- Returns decorator + full function signature + docstring

---

### 2. find_bot_handler

**Purpose**: Find Telegram bot command or callback handler.

**Parameters**:
```typescript
{
  type: "command" | "callback";  // Handler type
  name: string;                   // Command name or callback data pattern
}
```

**Example**:
```python
# Find /start command
result = await mcp.call_tool("find_bot_handler", type="command", name="start")

# Find callback handler
result = await mcp.call_tool("find_bot_handler", type="callback", name="tag:")
```

**Returns**:
```python
{
  "text": """
  # src/bot/handlers/commands.py:12
  @dp.message(Command("start"))
  async def cmd_start(message: types.Message):
      '''Send welcome message.'''
      # ... function body ...
  """
}
```

---

### 3. get_config_value

**Purpose**: Get configuration value from `config.py` with context.

**Parameters**:
```typescript
{
  key: string;  // Config key name (e.g., "DATABASE_URL")
}
```

**Example**:
```python
result = await mcp.call_tool("get_config_value", key="DATABASE_URL")
```

**Returns**:
```python
{
  "text": """
  # src/config.py:15
  DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./memes.db")

  # Context (adjacent lines):
  # 13: DEBUG: bool = os.getenv("DEBUG", "False") == "True"
  # 14:
  # 15: DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./memes.db")
  # 16: REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379")
  """
}
```

---

### 4. get_db_model

**Purpose**: Get full SQLAlchemy model definition.

**Parameters**:
```typescript
{
  model: string;  // Model class name (e.g., "Tag", "Meme")
}
```

**Example**:
```python
result = await mcp.call_tool("get_db_model", model="Tag")
```

**Returns**:
```python
{
  "text": """
  # src/database/models.py:42
  class Tag(Base):
      __tablename__ = "tags"

      id = Column(Integer, primary_key=True, index=True)
      name = Column(String, unique=True, nullable=False)
      created_at = Column(DateTime, default=datetime.utcnow)

      # Relationships
      memes = relationship("Meme", secondary=meme_tags, back_populates="tags")
  """
}
```

---

### 5. get_db_enum

**Purpose**: Get SQLAlchemy Enum definition.

**Parameters**:
```typescript
{
  enum: string;  // Enum class name
}
```

**Example**:
```python
result = await mcp.call_tool("get_db_enum", enum="MemeStatus")
```

**Returns**:
```python
{
  "text": """
  # src/database/models.py:12
  class MemeStatus(str, Enum):
      PENDING = "pending"
      APPROVED = "approved"
      REJECTED = "rejected"
  """
}
```

---

### 6. get_docker_service

**Purpose**: Get Docker Compose service configuration.

**Parameters**:
```typescript
{
  service: string;  // Service name (e.g., "postgres", "redis")
}
```

**Example**:
```python
result = await mcp.call_tool("get_docker_service", service="postgres")
```

**Returns**:
```yaml
# docker-compose.yaml:5
postgres:
  image: postgres:15-alpine
  environment:
    POSTGRES_USER: memes
    POSTGRES_PASSWORD: memes
    POSTGRES_DB: memes_db
  ports:
    - "5432:5432"
  volumes:
    - postgres_data:/var/lib/postgresql/data
```

---

### 7. get_alembic_migration

**Purpose**: Get Alembic migration file content.

**Parameters**:
```typescript
{
  revision: string | "latest";  // Revision ID or "latest"
}
```

**Example**:
```python
# Get latest migration
result = await mcp.call_tool("get_alembic_migration", revision="latest")

# Get specific revision
result = await mcp.call_tool("get_alembic_migration", revision="abc123def456")
```

**Returns**:
```python
{
  "text": """
  # migrations/versions/20240213_add_tags_table.py
  revision = 'abc123def456'
  down_revision = 'xyz789'

  def upgrade():
      op.create_table('tags',
          sa.Column('id', sa.Integer(), nullable=False),
          sa.Column('name', sa.String(), nullable=False),
          sa.PrimaryKeyConstraint('id')
      )

  def downgrade():
      op.drop_table('tags')
  """
}
```

---

### 8. get_pydantic_model

**Purpose**: Get Pydantic model (request/response schema).

**Parameters**:
```typescript
{
  model: string;  // Model class name (e.g., "TagResponse")
}
```

**Example**:
```python
result = await mcp.call_tool("get_pydantic_model", model="TagResponse")
```

**Returns**:
```python
{
  "text": """
  # src/api/schemas.py:15
  class TagResponse(BaseModel):
      id: int
      name: str
      created_at: datetime
      meme_count: int = 0

      model_config = ConfigDict(from_attributes=True)
  """
}
```

---

### 9. get_repository_method

**Purpose**: Get repository method implementation.

**Parameters**:
```typescript
{
  repository: string;  // Repository class name
  method: string;      // Method name
}
```

**Example**:
```python
result = await mcp.call_tool(
    "get_repository_method",
    repository="TagRepository",
    method="get_by_name"
)
```

**Returns**:
```python
{
  "text": """
  # src/repositories/tag_repository.py:25
  def get_by_name(self, name: str) -> Optional[Tag]:
      '''Get tag by exact name match.'''
      return self.session.query(Tag).filter(Tag.name == name).first()
  """
}
```

---

## Frontend Tools

### 10. get_api_client_method

**Purpose**: Get frontend API client method.

**Parameters**:
```typescript
{
  method: string;  // Method name (e.g., "getTags", "createMeme")
}
```

**Example**:
```python
result = await mcp.call_tool("get_api_client_method", method="getTags")
```

**Returns**:
```typescript
{
  "text": """
  // src/api/tags.ts:12
  export async function getTags(): Promise<TagResponse[]> {
    const response = await apiCall('/tags', { method: 'GET' });
    return response.json();
  }
  """
}
```

---

### 11. find_react_component

**Purpose**: Find React component or hook by name.

**Parameters**:
```typescript
{
  name: string;  // Component/hook name (e.g., "MemeCard", "useTags")
}
```

**Example**:
```python
# Find component
result = await mcp.call_tool("find_react_component", name="MemeCard")

# Find hook
result = await mcp.call_tool("find_react_component", name="useTags")
```

**Returns**:
```typescript
{
  "text": """
  // src/components/MemeCard.tsx:8
  export const MemeCard: React.FC<MemeCardProps> = ({ meme }) => {
    return (
      <Card cover={<img src={meme.url} alt={meme.title} />}>
        <Card.Meta title={meme.title} description={meme.description} />
      </Card>
    );
  };
  """
}
```

---

### 12. get_route_config

**Purpose**: Get frontend route configuration.

**Parameters**:
```typescript
{
  path: string;  // Route path (e.g., "/memes", "/tags/:id")
}
```

**Example**:
```python
result = await mcp.call_tool("get_route_config", path="/memes")
```

**Returns**:
```typescript
{
  "text": """
  // src/App.tsx:25
  <Route path="/memes" element={<MemesPage />} />

  // src/pages/MemesPage.tsx:1
  export const MemesPage: React.FC = () => {
    // ... component implementation
  };
  """
}
```

---

### 13. get_translation_key

**Purpose**: Get i18n translation key for en/ru locales.

**Parameters**:
```typescript
{
  key: string;     // Translation key (e.g., "memes.title")
  locale?: string; // Locale (en, ru) - defaults to both
}
```

**Example**:
```python
result = await mcp.call_tool("get_translation_key", key="memes.title")
```

**Returns**:
```json
{
  "text": """
  // en.json
  {
    "memes": {
      "title": "Memes"
    }
  }

  // ru.json
  {
    "memes": {
      "title": "Мемы"
    }
  }
  """
}
```

---

### 14. get_ts_type

**Purpose**: Get TypeScript interface or type definition.

**Parameters**:
```typescript
{
  name: string;  // Type/interface name (e.g., "Meme", "TagResponse")
}
```

**Example**:
```python
result = await mcp.call_tool("get_ts_type", name="Meme")
```

**Returns**:
```typescript
{
  "text": """
  // src/types/meme.ts:5
  export interface Meme {
    id: number;
    title: string;
    url: string;
    tags: Tag[];
    created_at: string;
  }
  """
}
```

---

## Operations Tools

### 15. get_just_recipe

**Purpose**: Get just command definition from justfile.

**Parameters**:
```typescript
{
  recipe: string;  // Recipe name (e.g., "run", "test", "deploy")
}
```

**Example**:
```python
result = await mcp.call_tool("get_just_recipe", recipe="run")
```

**Returns**:
```makefile
{
  "text": """
  # justfile:12
  run:
    docker compose up -d
    uvicorn src.main:app --reload --port 8000
  """
}
```

---

### 16. docker-list

**Purpose**: List Docker services from docker-compose.yaml.

**Note**: This tool is implemented but **not currently registered** in the MCP server.

**Parameters**: None

**Example**:
```python
result = await mcp.call_tool("docker-list")
```

**Returns**:
```yaml
{
  "text": """
  services:
    - postgres
    - redis
    - api
    - frontend
  """
}
```

---

## Usage Patterns

### Direct Usage

```python
from big_brain.context.mcp_client import MCPClient

mcp = MCPClient(url="http://localhost:3000")
result = await mcp.call_tool("get_db_model", model="Tag")
print(result["text"])
```

### Automatic via ContextEngine

The orchestrator calls MCP tools automatically during `analyze`:

```python
from big_brain.context.engine import ContextEngine

engine = ContextEngine(config)
await engine.initialize()
context = await engine.get_context_for_task("Add description field to Tag model")

# Automatically calls:
# - get_db_model(model="Tag")
# - get_pydantic_model(model="TagResponse")
# - get_ts_type(name="Tag")
```

### JSON-RPC Direct Call

```bash
curl -X POST http://localhost:3000/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "id": 1,
    "params": {
      "name": "get_db_model",
      "arguments": {"model": "Tag"}
    }
  }'
```

---

## Error Handling

### Retry Logic

The MCP client implements automatic retry with exponential backoff:

```python
# config in mcp_client.py
max_retries = 3
backoff_times = [1s, 2s, 4s]
```

### Graceful Degradation

If MCP fails, the orchestrator falls back to RAG:

```python
try:
    mcp_result = await mcp.call_tool(...)
except Exception:
    # Fall back to RAG search
    rag_result = await rag.search_code(query)
```

### Session Management

MCP client automatically reconnects on session expiration:

```python
if error.code == -32000:  # Session expired
    await mcp.reconnect()
    result = await mcp.call_tool(...)  # Retry
```

---

## Configuration

### Environment Variables

```yaml
# docker-compose.yaml
environment:
  - MCP_TIMEOUT=30.0        # Request timeout (seconds)
  - MCP_MAX_RETRIES=3       # Max retry attempts
  - MCP_SERVER_URL=http://mcp-server:3000
```

### Logging

All MCP operations are logged to `mcp-server.log`:

```bash
# View MCP logs
docker logs orchestrator-hands

# Tail live logs
docker logs -f orchestrator-hands | grep -i error
```

---

## Troubleshooting

### Tool Not Found

```
Error: Tool "get_db_model" not found
```

**Solution**: Check tool is registered in `src/quick_hands/src/index.ts`:

```typescript
server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const toolHandlers = {
    get_db_model: backend.getDbModel,
    // ... other tools
  };

  const handler = toolHandlers[request.params.name];
  if (!handler) {
    throw new Error(`Tool "${request.params.name}" not found`);
  }

  return handler(request.params.arguments);
});
```

### MCP Server Unreachable

```
Error: connect ECONNREFUSED localhost:3000
```

**Solution**: Ensure MCP server is running:

```bash
docker compose ps mcp-server
# Should show "Up" status

# Restart if needed
docker compose restart mcp-server
```

### Timeout Errors

```
Error: MCP request timeout after 30s
```

**Solution**: Increase timeout for large files:

```yaml
# docker-compose.yaml
environment:
  - MCP_TIMEOUT=60.0  # Increase to 60s
```

---

## Adding New Tools

1. **Define tool handler** in appropriate file:

```typescript
// src/quick_hands/src/tools/backend.ts
export async function getMyNewTool(args: { param: string }): Promise<ToolResult> {
  const content = // ... implement logic
  return { content: [{ type: "text", text: content }] };
}
```

2. **Register in server**:

```typescript
// src/quick_hands/src/index.ts
const toolHandlers = {
  // ... existing tools
  get_my_new_tool: backend.getMyNewTool,
};
```

3. **Add to tools list**:

```typescript
// src/quick_hands/src/index.ts
server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      // ... existing tools
      {
        name: "get_my_new_tool",
        description: "Get my new tool data",
        inputSchema: {
          type: "object",
          properties: {
            param: { type: "string", description: "Parameter description" }
          },
          required: ["param"]
        }
      }
    ]
  };
});
```

4. **Test**:

```bash
curl -X POST http://localhost:3000/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "tools/call",
    "id": 1,
    "params": {
      "name": "get_my_new_tool",
      "arguments": {"param": "test"}
    }
  }'
```
