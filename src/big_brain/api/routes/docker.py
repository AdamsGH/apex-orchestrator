"""Docker Compose API endpoints."""

import os
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/docker", tags=["docker"])


class ServiceInfo(BaseModel):
    """Docker service information."""

    name: str
    image: str
    ports: List[str]
    environment: Dict[str, str]
    profile: str


class DockerComposeResponse(BaseModel):
    """Docker compose parse response."""

    success: bool
    project_name: str
    profile: str
    services: Dict[str, ServiceInfo]
    profiles: List[str]
    error: Optional[str] = None


@router.post("/compose", response_model=DockerComposeResponse)
async def get_docker_compose(
    project_name: str,
    docker_compose_path: str,
    profile: Optional[str] = None,
) -> DockerComposeResponse:
    """
    Parse docker-compose.yml and return services grouped by profile.

    Args:
        project_name: Name of the project (e.g., 'memes-bot')
        docker_compose_path: Relative path to docker-compose.yml
        profile: Optional profile filter ('shared', 'dev', 'prod')

    Returns:
        Dictionary with services and metadata
    """
    # For memes-bot, workspace is parent directory of apex
    workspace = Path("/workspace")
    if not workspace.exists():
        # Fallback for local development
        workspace = Path(__file__).parent.parent.parent.parent.parent

    compose_file = workspace / docker_compose_path

    if not compose_file.exists():
        return DockerComposeResponse(
            success=False,
            project_name=project_name,
            profile=profile or "all",
            services={},
            profiles=[],
            error=f"docker-compose.yml not found at {compose_file}",
        )

    try:
        with open(compose_file, "r") as f:
            compose = yaml.safe_load(f)

        services_dict: Dict[str, ServiceInfo] = {}
        all_profiles = set()

        for service_name, service_config in compose.get("services", {}).items():
            # Extract profile
            profiles_list = service_config.get("profiles", ["shared"])
            if isinstance(profiles_list, list):
                service_profile = profiles_list[0] if profiles_list else "shared"
            else:
                service_profile = "shared"

            all_profiles.add(service_profile)

            # Filter by profile if specified
            if profile and service_profile != profile:
                continue

            # Extract environment variables (skip template variables)
            environment = service_config.get("environment", {})
            if isinstance(environment, dict):
                env_filtered = {
                    k: v
                    for k, v in environment.items()
                    if isinstance(v, str) and not v.startswith("$")
                }
            else:
                env_filtered = {}

            # Extract ports
            ports_raw = service_config.get("ports", [])
            if isinstance(ports_raw, list):
                ports = [str(p) for p in ports_raw]
            else:
                ports = []

            services_dict[service_name] = ServiceInfo(
                name=service_name,
                image=service_config.get("image", "N/A"),
                ports=ports,
                environment=env_filtered,
                profile=service_profile,
            )

        return DockerComposeResponse(
            success=True,
            project_name=project_name,
            profile=profile or "all",
            services=services_dict,
            profiles=sorted(list(all_profiles)),
        )

    except yaml.YAMLError as e:
        return DockerComposeResponse(
            success=False,
            project_name=project_name,
            profile=profile or "all",
            services={},
            profiles=[],
            error=f"Error parsing YAML: {str(e)}",
        )
    except Exception as e:
        return DockerComposeResponse(
            success=False,
            project_name=project_name,
            profile=profile or "all",
            services={},
            profiles=[],
            error=f"Error reading docker-compose.yml: {str(e)}",
        )
