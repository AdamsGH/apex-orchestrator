"""AI suggestion generators for plan optimization."""
from __future__ import annotations

import json
from typing import Any
from litellm import acompletion

from big_brain.config import config
from big_brain.graph.state import SubTask
from big_brain.api.models import (
    Suggestion,
    SuggestionType,
    SuggestedChanges,
    SubTaskUpdateRequest,
    SubTaskCreateRequest,
)


async def generate_fix_deps_suggestion(
    subtasks: list[SubTask],
    waves: list[list[int]]
) -> Suggestion | None:
    """Identify and fix circular/missing dependencies using LLM."""
    
    # Build dependency graph representation
    dep_graph = {}
    for st in subtasks:
        dep_graph[st.id] = {
            "description": st.description,
            "depends_on": st.depends_on,
            "files": st.files
        }
    
    prompt = f"""Analyze this task dependency graph and identify issues:

Dependency Graph:
{json.dumps(dep_graph, indent=2)}

Current Waves:
{json.dumps(waves, indent=2)}

Identify:
1. Circular dependencies (A depends on B, B depends on A)
2. Missing dependencies (tasks that should depend on each other based on file modifications)
3. Unnecessary dependencies (tasks that don't actually need to wait for each other)

Return a JSON object with:
{{
    "has_issues": true/false,
    "description": "Brief description of issues found",
    "confidence": 0.0-1.0,
    "fixes": [
        {{
            "subtask_id": int,
            "new_depends_on": [list of dependency IDs],
            "reason": "why this change is needed"
        }}
    ]
}}

If no issues found, return {{"has_issues": false}}"""

    try:
        response = await acompletion(
            model=config.suggestion.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=config.suggestion.temperature,
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        
        if not result.get("has_issues", False):
            return None
        
        # Build suggested changes
        subtask_updates = []
        for fix in result.get("fixes", []):
            subtask_updates.append(SubTaskUpdateRequest(
                depends_on=fix["new_depends_on"]
            ))
        
        return Suggestion(
            type=SuggestionType.FIX_DEPS,
            description=result.get("description", "Fix dependency issues"),
            confidence=result.get("confidence", 0.7),
            changes=SuggestedChanges(
                subtask_updates=subtask_updates
            )
        )
    except Exception as e:
        print(f"Error generating fix_deps suggestion: {e}")
        return None


async def generate_optimize_waves_suggestion(
    subtasks: list[SubTask],
    waves: list[list[int]]
) -> Suggestion | None:
    """Suggest wave reorganization for better parallelism using topological sort."""
    
    # Build dependency graph
    dep_graph: dict[int, set[int]] = {st.id: set(st.depends_on) for st in subtasks}
    
    # Topological sort with wave assignment
    in_degree = {st.id: len(st.depends_on) for st in subtasks}
    new_waves: list[list[int]] = []
    processed = set()
    
    while len(processed) < len(subtasks):
        # Find all tasks with no unprocessed dependencies
        current_wave = [
            st_id for st_id in dep_graph.keys()
            if st_id not in processed and all(dep in processed for dep in dep_graph[st_id])
        ]
        
        if not current_wave:
            # Circular dependency detected, can't optimize
            return None
        
        new_waves.append(current_wave)
        processed.update(current_wave)
    
    # Check if new waves are different and better
    if new_waves == waves:
        return None
    
    old_score = calculate_parallelism_score(subtasks, waves)
    new_score = calculate_parallelism_score(subtasks, new_waves)
    
    if new_score <= old_score:
        return None
    
    improvement = (new_score - old_score) / old_score * 100
    
    return Suggestion(
        type=SuggestionType.OPTIMIZE_WAVES,
        description=f"Reorganize waves to improve parallelism by {improvement:.1f}%",
        confidence=0.95,  # High confidence for algorithmic optimization
        changes=SuggestedChanges(
            new_waves=new_waves
        )
    )


async def generate_split_subtask_suggestion(
    subtasks: list[SubTask]
) -> list[Suggestion]:
    """Suggest splitting large/complex subtasks using LLM."""
    
    suggestions = []
    
    # Identify candidates for splitting (long descriptions, many files)
    candidates = [
        st for st in subtasks
        if len(st.description) > 200 or len(st.files) > 5
    ]
    
    for subtask in candidates[:3]:  # Limit to top 3 candidates
        prompt = f"""Analyze this subtask and determine if it should be split into smaller tasks:

Subtask ID: {subtask.id}
Description: {subtask.description}
Files to modify: {', '.join(subtask.files)}
Dependencies: {subtask.depends_on}

Should this be split? If yes, suggest 2-3 smaller subtasks.

Return JSON:
{{
    "should_split": true/false,
    "confidence": 0.0-1.0,
    "reason": "why split is beneficial",
    "new_subtasks": [
        {{
            "description": "subtask description",
            "files": ["file1.py", "file2.py"],
            "depends_on": [list of IDs]
        }}
    ]
}}"""

        try:
            response = await acompletion(
                model=config.suggestion.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=config.suggestion.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            
            if result.get("should_split", False):
                new_subtasks = [
                    SubTaskCreateRequest(
                        description=st["description"],
                        files=st.get("files", []),
                        depends_on=st.get("depends_on", []),
                        model="haiku"
                    )
                    for st in result.get("new_subtasks", [])
                ]
                
                suggestions.append(Suggestion(
                    type=SuggestionType.SPLIT_SUBTASK,
                    description=f"Split subtask #{subtask.id}: {result.get('reason', 'Too complex')}",
                    confidence=result.get("confidence", 0.6),
                    changes=SuggestedChanges(
                        delete_subtask_ids=[subtask.id],
                        new_subtasks=new_subtasks
                    )
                ))
        except Exception as e:
            print(f"Error generating split suggestion for subtask {subtask.id}: {e}")
            continue
    
    return suggestions


async def generate_merge_subtasks_suggestion(
    subtasks: list[SubTask]
) -> list[Suggestion]:
    """Suggest merging related subtasks using LLM."""
    
    if len(subtasks) < 3:
        return []  # Not enough subtasks to merge
    
    # Build subtask summary for LLM
    subtask_summary = [
        {
            "id": st.id,
            "description": st.description,
            "files": st.files,
            "depends_on": st.depends_on
        }
        for st in subtasks
    ]
    
    prompt = f"""Analyze these subtasks and identify groups that could be merged:

Subtasks:
{json.dumps(subtask_summary, indent=2)}

Look for:
1. Subtasks modifying the same files
2. Subtasks with very similar descriptions
3. Subtasks that are too small/trivial to be separate

Return JSON:
{{
    "merge_groups": [
        {{
            "subtask_ids": [list of IDs to merge],
            "merged_description": "combined description",
            "merged_files": ["combined file list"],
            "merged_depends_on": [combined dependencies],
            "reason": "why merge is beneficial",
            "confidence": 0.0-1.0
        }}
    ]
}}

Only suggest merges with confidence > 0.6"""

    try:
        response = await acompletion(
            model=config.suggestion.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=config.suggestion.temperature,
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        
        suggestions = []
        for group in result.get("merge_groups", []):
            if group.get("confidence", 0) > 0.6:
                suggestions.append(Suggestion(
                    type=SuggestionType.MERGE_SUBTASKS,
                    description=f"Merge subtasks {group['subtask_ids']}: {group.get('reason', 'Related tasks')}",
                    confidence=group.get("confidence", 0.7),
                    changes=SuggestedChanges(
                        delete_subtask_ids=group["subtask_ids"],
                        new_subtasks=[SubTaskCreateRequest(
                            description=group["merged_description"],
                            files=group.get("merged_files", []),
                            depends_on=group.get("merged_depends_on", []),
                            model="haiku"
                        )]
                    )
                ))
        
        return suggestions
    except Exception as e:
        print(f"Error generating merge suggestions: {e}")
        return []


def calculate_parallelism_score(
    subtasks: list[SubTask],
    waves: list[list[int]]
) -> float:
    """Calculate parallelism score (0-1).
    
    Score = average wave size / total subtasks
    Higher score = more parallelism
    """
    if not subtasks or not waves:
        return 0.0
    
    total_subtasks = len(subtasks)
    avg_wave_size = sum(len(wave) for wave in waves) / len(waves)
    
    # Normalize: perfect parallelism (all in one wave) = 1.0
    # No parallelism (one per wave) = 1/total_subtasks
    score = avg_wave_size / total_subtasks
    
    return min(1.0, max(0.0, score))
