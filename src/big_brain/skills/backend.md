# Backend Patterns

## SQLAlchemy Models
Location: `src/database/models.py`

```python
from src.database.base import Base

class Meme(SoftDeleteMixin, AuditMixin, Base):
    __tablename__ = "memes"
    id = Column(Integer, primary_key=True, autoincrement=True)
    file_id = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # photo, video, animation
    tags = relationship("Tag", secondary=meme_tags, back_populates="memes")
    persons = relationship("Person", secondary=meme_persons, back_populates="memes")
```

Mixins:
- `SoftDeleteMixin` — adds `deleted_at`, `deleted_by_id` columns
- `AuditMixin` — adds `created_at`, `updated_at`, `created_by_id` columns

## Database Access
```python
with db.get_session() as session:
    items = session.query(Model).filter_by(field=value).all()
    session.add(new_item)
    session.commit()
```

## Pydantic Schemas
Location: `src/api/models.py`

```python
class MemeBase(BaseModel):
    file_type: str
    tags: list[str] = []

class MemeResponse(MemeBase):
    id: int
    file_id: str
    model_config = ConfigDict(from_attributes=True)
```

## FastAPI Routers
Location: `src/api/routers/{name}.py`

```python
router = APIRouter(prefix="/{name}", tags=["{name}"])

@router.get("", response_model=list[ItemResponse])
async def get_items(token=Depends(verify_token)):
    with db.get_session() as session:
        return session.query(Item).all()

@router.post("", response_model=ItemResponse)
async def create_item(data: ItemCreate, token=Depends(verify_token)):
    with db.get_session() as session:
        item = Item(**data.model_dump())
        session.add(item)
        session.commit()
        session.refresh(item)
        return item
```

## Key Rules
- All endpoints require `token=Depends(verify_token)`
- `from __future__ import annotations` in every file
- Pydantic V2: use `model_config = ConfigDict(...)` not `class Config`
- Return Pydantic models from endpoints, not dicts
- Use `logging.getLogger(__name__)` for logging
- Soft delete: set `deleted_at` instead of actual DELETE
