"""APEX API: environment configuration management."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/config", tags=["config"])


class EnvVariable(BaseModel):
    """Environment variable."""

    name: str = Field(description="Variable name")
    value: str = Field(description="Variable value")


def get_env_file_path() -> Path:
    """Get path to .env file.

    Priority:
    1. PROJECT_ENV_PATH env var if set
    2. Same directory as docker-compose.yml (from PROJECT_DOCKER_COMPOSE_PATH)
    3. Fallback: /workspace/docker/.env
    """
    # Check if explicit env path is set
    env_path_override = os.getenv("PROJECT_ENV_PATH")
    if env_path_override:
        return Path(env_path_override)

    # Get directory from docker-compose path
    compose_path = os.getenv("PROJECT_DOCKER_COMPOSE_PATH", "/workspace/docker/docker-compose.yml")
    compose_dir = Path(compose_path).parent
    env_path = compose_dir / ".env"

    return env_path


def load_env_from_file() -> Dict[str, str]:
    """Load environment variables from .env file."""
    env_path = get_env_file_path()

    if not env_path.exists():
        return {}

    env_vars = {}
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                # Skip empty lines and comments
                if not line or line.startswith("#"):
                    continue

                # Parse key=value
                if "=" in line:
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip()

                    # Remove quotes if present
                    if value.startswith('"') and value.endswith('"'):
                        value = value[1:-1]
                    elif value.startswith("'") and value.endswith("'"):
                        value = value[1:-1]

                    env_vars[key] = value
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read .env file: {str(e)}")

    return env_vars


def save_env_to_file(env_vars: Dict[str, str]) -> None:
    """Save environment variables to .env file."""
    env_path = get_env_file_path()

    try:
        # Sort by key for consistency
        sorted_vars = sorted(env_vars.items())
        lines = [f"{key}={value}" for key, value in sorted_vars]

        with open(env_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            f.write("\n")  # Add final newline
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to write .env file: {str(e)}")


@router.get("/env/info")
async def get_env_file_info() -> Dict[str, Any]:
    """Get information about .env file location."""
    try:
        env_path = get_env_file_path()
        return {
            "path": str(env_path),
            "exists": env_path.exists(),
            "is_readable": env_path.is_file() and os.access(env_path, os.R_OK),
            "is_writable": env_path.parent.is_dir() and os.access(env_path.parent, os.W_OK),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get env file info: {str(e)}")


@router.get("/env")
async def get_env_variables() -> Dict[str, str]:
    """Get all environment variables from .env file."""
    try:
        return load_env_from_file()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load environment variables: {str(e)}")


@router.post("/env")
async def set_env_variable(variable: EnvVariable) -> Dict[str, str]:
    """Set or update an environment variable in .env file."""
    if not variable.name:
        raise HTTPException(status_code=400, detail="Variable name cannot be empty")

    try:
        env_vars = load_env_from_file()
        env_vars[variable.name] = variable.value
        save_env_to_file(env_vars)
        return env_vars
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to set environment variable: {str(e)}")


@router.delete("/env/{name}")
async def delete_env_variable(name: str) -> Dict[str, str]:
    """Delete an environment variable from .env file."""
    if not name:
        raise HTTPException(status_code=400, detail="Variable name cannot be empty")

    try:
        env_vars = load_env_from_file()
        if name not in env_vars:
            raise HTTPException(status_code=404, detail=f"Variable {name} not found")

        del env_vars[name]
        save_env_to_file(env_vars)
        return env_vars
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete environment variable: {str(e)}")
