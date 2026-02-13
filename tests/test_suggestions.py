"""Tests for AI suggestions endpoint."""
import pytest
from httpx import AsyncClient
from big_brain.graph.state import TaskStatus, SubTaskStatus


@pytest.mark.asyncio
async def test_get_suggestions_fix_deps(client: AsyncClient, test_task_reviewing):
    """Test fix_deps suggestion generation."""
    run_id = test_task_reviewing
    
    # Call suggestions endpoint
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["fix_deps"]}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert "suggestions" in data
    assert "current_score" in data
    assert "optimized_score" in data
    assert isinstance(data["suggestions"], list)
    assert 0.0 <= data["current_score"] <= 1.0
    assert 0.0 <= data["optimized_score"] <= 1.0


@pytest.mark.asyncio
async def test_get_suggestions_optimize_waves(client: AsyncClient, test_task_reviewing):
    """Test optimize_waves suggestion."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["optimize_waves"]}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Check if optimization suggestion was generated
    suggestions = data["suggestions"]
    if len(suggestions) > 0:
        suggestion = suggestions[0]
        assert suggestion["type"] == "optimize_waves"
        assert "confidence" in suggestion
        assert 0.0 <= suggestion["confidence"] <= 1.0
        assert "changes" in suggestion
        assert "new_waves" in suggestion["changes"]


@pytest.mark.asyncio
async def test_get_suggestions_split_subtask(client: AsyncClient, test_task_reviewing):
    """Test split_subtask suggestion."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["split_subtask"]}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Verify response structure
    assert "suggestions" in data
    suggestions = data["suggestions"]
    
    if len(suggestions) > 0:
        suggestion = suggestions[0]
        assert suggestion["type"] == "split_subtask"
        assert "description" in suggestion
        assert "confidence" in suggestion
        assert "changes" in suggestion
        
        changes = suggestion["changes"]
        assert "delete_subtask_ids" in changes
        assert "new_subtasks" in changes


@pytest.mark.asyncio
async def test_get_suggestions_merge_subtasks(client: AsyncClient, test_task_reviewing):
    """Test merge_subtasks suggestion."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["merge_subtasks"]}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert "suggestions" in data
    suggestions = data["suggestions"]
    
    if len(suggestions) > 0:
        suggestion = suggestions[0]
        assert suggestion["type"] == "merge_subtasks"
        assert "changes" in suggestion
        
        changes = suggestion["changes"]
        assert "delete_subtask_ids" in changes
        assert "new_subtasks" in changes


@pytest.mark.asyncio
async def test_get_suggestions_all_types(client: AsyncClient, test_task_reviewing):
    """Test generating all suggestion types at once."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={
            "types": ["fix_deps", "optimize_waves", "split_subtask", "merge_subtasks"]
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert "suggestions" in data
    assert "current_score" in data
    assert "optimized_score" in data
    
    # Verify all suggestions have required fields
    for suggestion in data["suggestions"]:
        assert "type" in suggestion
        assert suggestion["type"] in ["fix_deps", "optimize_waves", "split_subtask", "merge_subtasks"]
        assert "description" in suggestion
        assert "confidence" in suggestion
        assert 0.0 <= suggestion["confidence"] <= 1.0
        assert "changes" in suggestion


@pytest.mark.asyncio
async def test_get_suggestions_requires_reviewing_status(client: AsyncClient, test_task_executing):
    """Test that suggestions only work in REVIEWING status."""
    run_id = test_task_executing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["fix_deps"]}
    )
    
    assert response.status_code == 400
    assert "REVIEWING" in response.json()["detail"]


@pytest.mark.asyncio
async def test_get_suggestions_task_not_found(client: AsyncClient):
    """Test suggestions endpoint with non-existent task."""
    response = await client.post(
        "/tasks/nonexistent-task-id/suggestions",
        json={"types": ["fix_deps"]}
    )
    
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_suggestions_parallelism_score(client: AsyncClient, test_task_reviewing):
    """Test parallelism score calculation."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": ["optimize_waves"]}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    current_score = data["current_score"]
    optimized_score = data["optimized_score"]
    
    # Scores should be valid percentages
    assert 0.0 <= current_score <= 1.0
    assert 0.0 <= optimized_score <= 1.0
    
    # If there are optimization suggestions, optimized score should be >= current
    if len(data["suggestions"]) > 0:
        has_wave_optimization = any(
            s["type"] == "optimize_waves" for s in data["suggestions"]
        )
        if has_wave_optimization:
            assert optimized_score >= current_score


@pytest.mark.asyncio
async def test_get_suggestions_empty_types(client: AsyncClient, test_task_reviewing):
    """Test suggestions with empty types list."""
    run_id = test_task_reviewing
    
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={"types": []}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Should return empty suggestions list
    assert data["suggestions"] == []


@pytest.mark.asyncio
async def test_get_suggestions_default_types(client: AsyncClient, test_task_reviewing):
    """Test suggestions with default types (all types)."""
    run_id = test_task_reviewing
    
    # Don't specify types - should default to all
    response = await client.post(
        f"/tasks/{run_id}/suggestions",
        json={}
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert "suggestions" in data
    # Should attempt to generate all types by default
