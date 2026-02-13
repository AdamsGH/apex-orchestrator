"""Pytest configuration and fixtures for APEX tests."""
import pytest
import pytest_asyncio
from httpx import AsyncClient
from big_brain.api.app import app
from big_brain.graph.state import TaskStatus, SubTaskStatus, SubTask


@pytest_asyncio.fixture
async def client():
    """Create async HTTP client for testing."""
    from httpx import ASGITransport
    
    # Use ASGITransport to test FastAPI app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def test_task_reviewing(client: AsyncClient):
    """Create a test task in REVIEWING status."""
    # Create a task
    response = await client.post(
        "/tasks/",
        json={
            "description": "Test task for suggestions",
            "require_review": True,
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    run_id = data["run_id"]
    
    # Wait for task to reach REVIEWING status
    # In real tests, you might need to mock the graph execution
    # For now, we'll assume the task is in REVIEWING status
    
    yield run_id


@pytest_asyncio.fixture
async def test_task_executing(client: AsyncClient):
    """Create a test task in EXECUTING status."""
    # Create a task
    response = await client.post(
        "/tasks/",
        json={
            "description": "Test task in execution",
            "require_review": False,
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    run_id = data["run_id"]
    
    # Task should auto-approve and move to EXECUTING
    
    yield run_id


@pytest.fixture
def sample_subtasks():
    """Sample subtasks for testing."""
    return [
        {
            "id": 1,
            "description": "Create API endpoint for user registration",
            "files": ["src/api/routes/auth.py"],
            "read_files": ["src/api/models.py"],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Add database model for users",
            "files": ["src/database/models.py"],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 3,
            "description": "Create user registration form in frontend",
            "files": ["frontend/src/pages/Register.tsx"],
            "read_files": ["frontend/src/api/auth.ts"],
            "depends_on": [1],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]


@pytest.fixture
def sample_waves():
    """Sample wave structure for testing."""
    return [
        [1, 2],  # Wave 0: parallel tasks
        [3],     # Wave 1: depends on task 1
    ]
