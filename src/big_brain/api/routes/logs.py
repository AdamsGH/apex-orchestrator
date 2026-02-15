"""API routes for Docker container logs via aiodocker."""
from __future__ import annotations

import logging
from typing import AsyncIterator

import aiodocker
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/logs", tags=["logs"])

# Map service names to container names
SERVICE_CONTAINERS = {
    "orchestrator": "orchestrator-brain",
    "mcp": "orchestrator-hands",
    "qdrant": "orchestrator-qdrant",
    "frontend": "orchestrator-eye",
}


@router.get("/services")
async def list_services():
    """List available services for log viewing.

    Returns:
        List of available service names with their container names
    """
    services = []

    try:
        async with aiodocker.Docker() as docker:
            for service_name, container_name in SERVICE_CONTAINERS.items():
                try:
                    # Try to get container info
                    container = await docker.containers.get(container_name)
                    info = await container.show()
                    is_running = info["State"]["Running"]
                except aiodocker.exceptions.DockerError:
                    is_running = False

                services.append({
                    "name": service_name,
                    "container": container_name,
                    "running": is_running,
                })
    except Exception as e:
        logger.error(f"Failed to connect to Docker: {e}")
        # Return empty list if Docker is not available
        services = [
            {"name": name, "container": container, "running": False}
            for name, container in SERVICE_CONTAINERS.items()
        ]

    return services


@router.get("/service/{service_name}")
async def get_service_logs(
    service_name: str,
    tail: int = Query(default=100, ge=1, le=10000, description="Number of lines to tail"),
    follow: bool = Query(default=False, description="Follow log output (streaming)"),
):
    """Get logs from a specific service.

    Args:
        service_name: Service name (orchestrator, mcp, qdrant, frontend)
        tail: Number of recent log lines to return
        follow: If true, streams logs in real-time

    Returns:
        Service logs as text or streaming response
    """
    if service_name not in SERVICE_CONTAINERS:
        raise HTTPException(404, f"Service not found: {service_name}")

    container_name = SERVICE_CONTAINERS[service_name]

    try:
        async with aiodocker.Docker() as docker:
            # Get container
            try:
                container = await docker.containers.get(container_name)
            except aiodocker.exceptions.DockerError as e:
                raise HTTPException(404, f"Container not found: {container_name}")

            # Check if running
            info = await container.show()
            if not info["State"]["Running"]:
                raise HTTPException(400, f"Container is not running: {container_name}")

            if follow:
                # Streaming response for follow mode
                async def stream_logs() -> AsyncIterator[bytes]:
                    try:
                        async for log_line in container.log(
                            stdout=True,
                            stderr=True,
                            follow=True,
                            tail=tail,
                        ):
                            yield log_line.encode() if isinstance(log_line, str) else log_line
                    except Exception as e:
                        logger.error(f"Error streaming logs from {container_name}: {e}")
                        raise

                return StreamingResponse(
                    stream_logs(),
                    media_type="text/plain",
                    headers={"Cache-Control": "no-cache"},
                )
            else:
                # Non-streaming response
                logs = await container.log(
                    stdout=True,
                    stderr=True,
                    tail=tail,
                )

                log_text = "".join(logs)
                return {
                    "service": service_name,
                    "container": container_name,
                    "logs": log_text,
                    "lines": tail,
                }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch logs from {container_name}: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to fetch logs: {str(e)}")


@router.get("/all")
async def get_all_logs(
    tail: int = Query(default=100, ge=1, le=1000, description="Number of lines per service"),
):
    """Get logs from all running services.

    Args:
        tail: Number of recent log lines per service

    Returns:
        Dict mapping service names to their logs
    """
    all_logs = {}

    try:
        async with aiodocker.Docker() as docker:
            for service_name, container_name in SERVICE_CONTAINERS.items():
                try:
                    # Get container
                    container = await docker.containers.get(container_name)
                    info = await container.show()

                    if not info["State"]["Running"]:
                        all_logs[service_name] = {
                            "container": container_name,
                            "running": False,
                            "logs": "Container is not running",
                        }
                        continue

                    # Fetch logs
                    logs = await container.log(
                        stdout=True,
                        stderr=True,
                        tail=tail,
                    )

                    log_text = "".join(logs)
                    all_logs[service_name] = {
                        "container": container_name,
                        "running": True,
                        "logs": log_text,
                    }

                except aiodocker.exceptions.DockerError:
                    all_logs[service_name] = {
                        "container": container_name,
                        "running": False,
                        "logs": "Container not found",
                    }
                except Exception as e:
                    logger.warning(f"Failed to fetch logs from {service_name}: {e}")
                    all_logs[service_name] = {
                        "container": container_name,
                        "running": False,
                        "logs": f"Error: {str(e)}",
                    }

    except Exception as e:
        logger.error(f"Failed to connect to Docker: {e}")
        # Return error for all services if Docker is not available
        all_logs = {
            name: {
                "container": container,
                "running": False,
                "logs": f"Docker unavailable: {str(e)}",
            }
            for name, container in SERVICE_CONTAINERS.items()
        }

    return all_logs


@router.get("/container/{container_name}")
async def get_container_logs(
    container_name: str,
    tail: int = Query(default=100, ge=1, le=10000, description="Number of lines to tail"),
    follow: bool = Query(default=False, description="Follow log output (streaming)"),
):
    """Get logs from any container by its name.

    Args:
        container_name: Container name (can be any Docker container)
        tail: Number of recent log lines to return
        follow: If true, streams logs in real-time

    Returns:
        Container logs as text or streaming response
    """
    try:
        async with aiodocker.Docker() as docker:
            # Get container
            try:
                container = await docker.containers.get(container_name)
            except aiodocker.exceptions.DockerError as e:
                raise HTTPException(404, f"Container not found: {container_name}")

            # Check if running
            info = await container.show()
            if not info["State"]["Running"]:
                raise HTTPException(400, f"Container is not running: {container_name}")

            if follow:
                # Streaming response for follow mode
                async def stream_logs() -> AsyncIterator[bytes]:
                    try:
                        async for log_line in container.log(
                            stdout=True,
                            stderr=True,
                            follow=True,
                            tail=tail,
                        ):
                            yield log_line.encode() if isinstance(log_line, str) else log_line
                    except Exception as e:
                        logger.error(f"Error streaming logs from {container_name}: {e}")
                        raise

                return StreamingResponse(
                    stream_logs(),
                    media_type="text/plain",
                    headers={"Cache-Control": "no-cache"},
                )
            else:
                # Non-streaming response
                logs = await container.log(
                    stdout=True,
                    stderr=True,
                    tail=tail,
                )

                log_text = "".join(logs)
                return {
                    "container": container_name,
                    "logs": log_text,
                    "lines": tail,
                }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch logs from {container_name}: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to fetch logs: {str(e)}")
