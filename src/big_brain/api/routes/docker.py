"""Docker Compose API endpoints."""

from pathlib import Path
from typing import Dict, List, Optional
import logging

import yaml
import aiodocker
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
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


class ContainerStatus(BaseModel):
    """Container status information."""

    name: str
    container_name: str
    image: str
    state: str  # running, exited, paused, etc.
    running: bool
    uptime_seconds: Optional[int] = None
    memory_bytes: Optional[int] = None
    memory_percent: Optional[float] = None
    cpu_percent: Optional[float] = None
    ports: List[str]
    environment: Dict[str, str]


class ContainerAction(BaseModel):
    """Response from container action."""

    success: bool
    action: str
    container: str
    message: str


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


@router.get("/containers/status", response_model=Dict[str, ContainerStatus])
async def get_containers_status(docker_compose_path: str) -> Dict[str, ContainerStatus]:
    """Get status of all containers from docker-compose.

    Args:
        docker_compose_path: Relative path to docker-compose.yml

    Returns:
        Dictionary mapping container names to their status information
    """
    workspace = Path("/workspace")
    if not workspace.exists():
        workspace = Path(__file__).parent.parent.parent.parent.parent

    compose_file = workspace / docker_compose_path

    if not compose_file.exists():
        raise HTTPException(400, f"docker-compose.yml not found at {compose_file}")

    try:
        with open(compose_file, "r") as f:
            compose = yaml.safe_load(f)

        containers = {}

        try:
            async with aiodocker.Docker() as docker:
                for service_name, service_config in compose.get("services", {}).items():
                    image = service_config.get("image", "N/A")
                    ports_raw = service_config.get("ports", [])
                    ports = [str(p) for p in ports_raw] if isinstance(ports_raw, list) else []
                    environment = service_config.get("environment", {})
                    env_filtered = {
                        k: v
                        for k, v in environment.items()
                        if isinstance(v, str) and not v.startswith("$")
                    } if isinstance(environment, dict) else {}

                    # Use container_name from config if available, otherwise fall back to service_name
                    container_name = service_config.get("container_name", service_name)

                    try:
                        container = await docker.containers.get(container_name)
                        info = await container.show()
                        state = info["State"]

                        # Calculate uptime
                        uptime_seconds = None
                        if state.get("Running"):
                            import datetime
                            started = state.get("StartedAt")
                            if started:
                                started_dt = datetime.datetime.fromisoformat(started.replace("Z", "+00:00"))
                                now = datetime.datetime.now(datetime.timezone.utc)
                                uptime_seconds = int((now - started_dt).total_seconds())

                        # Try to get stats (this might fail if container is not running)
                        memory_bytes = None
                        memory_percent = None
                        cpu_percent = None

                        if state.get("Running"):
                            try:
                                # stats() returns an async iterator, get the first item
                                async for stats in container.stats():
                                    memory_bytes = stats.get("memory_stats", {}).get("usage")
                                    limit = stats.get("memory_stats", {}).get("limit")
                                    if memory_bytes and limit:
                                        memory_percent = (memory_bytes / limit) * 100
                                    cpu_stats = stats.get("cpu_stats", {})
                                    if cpu_stats:
                                        cpu_percent = (cpu_stats.get("cpu_usage", {}).get("total_usage", 0) /
                                                     cpu_stats.get("system_cpu_usage", 1)) * 100
                                    break  # Only need the first stat
                            except Exception as e:
                                logger.warning(f"Failed to get stats for {service_name}: {e}")

                        containers[service_name] = ContainerStatus(
                            name=service_name,
                            container_name=container_name,
                            image=image,
                            state=state.get("Status", "unknown"),
                            running=state.get("Running", False),
                            uptime_seconds=uptime_seconds,
                            memory_bytes=memory_bytes,
                            memory_percent=memory_percent,
                            cpu_percent=cpu_percent,
                            ports=ports,
                            environment=env_filtered,
                        )
                    except aiodocker.exceptions.DockerError:
                        containers[service_name] = ContainerStatus(
                            name=service_name,
                            container_name=container_name,
                            image=image,
                            state="not found",
                            running=False,
                            ports=ports,
                            environment=env_filtered,
                        )
                    except Exception as e:
                        logger.warning(f"Error getting status for {service_name}: {e}")
                        containers[service_name] = ContainerStatus(
                            name=service_name,
                            container_name=container_name,
                            image=image,
                            state="error",
                            running=False,
                            ports=ports,
                            environment=env_filtered,
                        )

        except Exception as e:
            logger.error(f"Failed to connect to Docker: {e}")
            # Return empty statuses for all services
            for service_name, service_config in compose.get("services", {}).items():
                container_name = service_config.get("container_name", service_name)
                containers[service_name] = ContainerStatus(
                    name=service_name,
                    container_name=container_name,
                    image=service_config.get("image", "N/A"),
                    state="docker unavailable",
                    running=False,
                    ports=[],
                    environment={},
                )

        return containers

    except yaml.YAMLError as e:
        raise HTTPException(400, f"Error parsing YAML: {str(e)}")
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        raise HTTPException(500, f"Error: {str(e)}")


@router.get("/containers/{container_name}/env")
async def get_container_env(container_name: str) -> Dict[str, str]:
    """Get environment variables from a running container.

    Args:
        container_name: Name of the container

    Returns:
        Dictionary of environment variables inside the container
    """
    try:
        async with aiodocker.Docker() as docker:
            try:
                container = await docker.containers.get(container_name)
            except aiodocker.exceptions.DockerError:
                raise HTTPException(404, f"Container not found: {container_name}")

            # Get container info
            info = await container.show()
            env_list = info.get("Config", {}).get("Env", [])

            # Convert list to dict
            env_dict = {}
            for env_var in env_list:
                if "=" in env_var:
                    key, value = env_var.split("=", 1)
                    env_dict[key] = value

            return env_dict

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get env from {container_name}: {e}")
        raise HTTPException(500, f"Failed to get container env: {str(e)}")


@router.post("/containers/{container_name}/{action}", response_model=ContainerAction)
async def manage_container(container_name: str, action: str) -> ContainerAction:
    """Manage a container (start, stop, restart, pause, unpause).

    Args:
        container_name: Name of the container
        action: Action to perform (start, stop, restart, pause, unpause)

    Returns:
        Result of the action
    """
    if action not in ["start", "stop", "restart", "pause", "unpause", "kill"]:
        raise HTTPException(400, f"Invalid action: {action}")

    try:
        async with aiodocker.Docker() as docker:
            try:
                container = await docker.containers.get(container_name)
            except aiodocker.exceptions.DockerError:
                raise HTTPException(404, f"Container not found: {container_name}")

            try:
                if action == "start":
                    await container.start()
                elif action == "stop":
                    await container.stop()
                elif action == "restart":
                    await container.restart()
                elif action == "pause":
                    await container.pause()
                elif action == "unpause":
                    await container.unpause()
                elif action == "kill":
                    await container.kill()

                return ContainerAction(
                    success=True,
                    action=action,
                    container=container_name,
                    message=f"Container {action}ed successfully",
                )
            except Exception as e:
                logger.error(f"Error {action}ing container {container_name}: {e}")
                return ContainerAction(
                    success=False,
                    action=action,
                    container=container_name,
                    message=f"Failed to {action} container: {str(e)}",
                )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Docker error: {e}")
        raise HTTPException(500, f"Docker error: {str(e)}")
