#!/usr/bin/env python3
"""
Test script to inspect OpenHands Conversation object after run().
This captures the logging output from _run_conversation() to understand
what APIs are available for extracting file changes.
"""

import sys
import logging
from unittest.mock import MagicMock, patch
from io import StringIO

# Setup logging to capture all output
log_stream = StringIO()
logging.basicConfig(
    stream=log_stream,
    level=logging.DEBUG,
    format='%(name)s - %(levelname)s - %(message)s'
)

# Add the src directory to path
sys.path.insert(0, '/home/adams/projects/memes-bot/apex/src')

from big_brain.workers.openhands_worker import _run_conversation

def test_conversation_inspection():
    """Test the conversation object inspection logging."""
    
    # Create a mock conversation object with various attributes
    # to simulate what OpenHands SDK might provide
    mock_conversation = MagicMock()
    
    # Add common attributes that might exist
    mock_conversation.workspace = "/tmp/workspace"
    mock_conversation.history = [
        MagicMock(content="User message", usage=MagicMock(prompt_tokens=100, completion_tokens=50)),
        MagicMock(content="Assistant response", usage=MagicMock(prompt_tokens=50, completion_tokens=200)),
    ]
    mock_conversation.status = "completed"
    mock_conversation.success = True
    
    # Add some file-related attributes
    mock_conversation.file_changes = ["file1.py", "file2.py"]
    mock_conversation.modified_files = ["file1.py"]
    mock_conversation.created_files = ["file2.py"]
    
    # Add a mock sandbox
    mock_sandbox = MagicMock()
    mock_sandbox.workspace = "/tmp/workspace"
    mock_conversation.sandbox = mock_sandbox
    
    # Add mock methods
    mock_conversation.get_file_changes = MagicMock(return_value=["file1.py", "file2.py"])
    mock_conversation.export = MagicMock(return_value={"files": ["file1.py", "file2.py"]})
    
    # Run the conversation inspection
    print("\n" + "="*80)
    print("RUNNING CONVERSATION INSPECTION TEST")
    print("="*80 + "\n")
    
    _run_conversation(mock_conversation, "Test prompt")
    
    # Get the captured logs
    logs = log_stream.getvalue()
    
    print("\n" + "="*80)
    print("CAPTURED LOGS")
    print("="*80)
    print(logs)
    print("="*80 + "\n")
    
    # Analyze the logs
    print("\n" + "="*80)
    print("ANALYSIS")
    print("="*80)
    
    if "CONVERSATION OBJECT INSPECTION" in logs:
        print("✓ Inspection logging is working")
    else:
        print("✗ Inspection logging not found")
    
    if "file_changes" in logs:
        print("✓ Found file_changes attribute")
    
    if "get_file_changes" in logs:
        print("✓ Found get_file_changes method")
    
    if "export" in logs:
        print("✓ Found export method")
    
    if "sandbox" in logs:
        print("✓ Found sandbox attribute")
    
    print("\n" + "="*80 + "\n")

if __name__ == "__main__":
    test_conversation_inspection()
