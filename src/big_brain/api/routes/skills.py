"""APEX API: skills."""
from __future__ import annotations

import os
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import PlainTextResponse
from big_brain.api.models import SkillResponse

router = APIRouter(prefix="/skills", tags=["skills"])

SKILLS_DIR = Path(__file__).parent.parent.parent / "skills"


@router.get("", response_model=list[SkillResponse])
async def list_skills():
    """Get list of all available skill files (.md files).
    
    Returns:
        List of SkillResponse objects with file metadata
    """
    if not SKILLS_DIR.exists():
        return []
    
    skills = []
    for file_path in SKILLS_DIR.glob("*.md"):
        stat = file_path.stat()
        skills.append(SkillResponse(
            name=file_path.name,
            path=str(file_path),
            size=stat.st_size
        ))
    
    return sorted(skills, key=lambda s: s.name)


@router.post("", response_model=SkillResponse)
async def upload_skill(file: UploadFile = File(...)):
    """Upload a new skill file (.md).
    
    Args:
        file: Markdown file to upload
        
    Returns:
        SkillResponse with uploaded file metadata
        
    Raises:
        HTTPException: 400 if file is not .md or upload fails
    """
    if not file.filename or not file.filename.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md files are allowed")
    
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    
    file_path = SKILLS_DIR / file.filename
    
    try:
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        
        stat = file_path.stat()
        return SkillResponse(
            name=file.filename,
            path=str(file_path),
            size=stat.st_size
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to upload file: {str(e)}")


@router.get("/{name}", response_class=PlainTextResponse)
async def get_skill(name: str):
    """Get content of a specific skill file.

    Args:
        name: Name of the skill file to retrieve

    Returns:
        Plain text content of the skill file

    Raises:
        HTTPException: 404 if file not found, 400 if not .md file
    """
    if not name.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md files can be accessed")

    file_path = SKILLS_DIR / name

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Skill {name} not found")

    try:
        content = file_path.read_text(encoding="utf-8")
        return PlainTextResponse(content=content, media_type="text/plain; charset=utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")


@router.delete("/{name}")
async def delete_skill(name: str):
    """Delete a skill file.
    
    Args:
        name: Name of the skill file to delete
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 404 if file not found, 400 if not .md file
    """
    if not name.endswith(".md"):
        raise HTTPException(status_code=400, detail="Only .md files can be deleted")
    
    file_path = SKILLS_DIR / name
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Skill {name} not found")
    
    try:
        file_path.unlink()
        return {"message": f"Skill {name} deleted successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete file: {str(e)}")
