import unittest
import logging
from unittest.mock import patch, MagicMock
from io import StringIO

from apex.src.big_brain.__main__ import main


class TestDebugLogs(unittest.TestCase):
    """Test case for verifying DEBUG logs in the APEX orchestrator."""

    def setUp(self):
        """Set up test environment."""
        self.log_stream = StringIO()
        logging.basicConfig(stream=self.log_stream, level=logging.DEBUG)
        self.logger = logging.getLogger(__name__)

    def test_debug_logs_enabled_with_verbose_flag(self):
        """Test that DEBUG logs are enabled when --verbose flag is used."""
        with patch('apex.src.big_brain.__main__.argparse.ArgumentParser.parse_args') as mock_parse_args:
            mock_parse_args.return_value = MagicMock(
                task="Test task",
                dry_run=False,
                verbose=True
            )
            with patch('apex.src.big_brain.__main__.build_graph') as mock_build_graph:
                mock_build_graph.return_value = MagicMock()
                with patch('apex.src.big_brain.__main__.create_initial_state') as mock_create_state:
                    mock_create_state.return_value = {"status": "DONE"}
                    asyncio.run(main())

        logs = self.log_stream.getvalue()
        self.assertIn("Verbose logging enabled", logs)
        self.assertIn("Building LangGraph...", logs)
        self.assertIn("Graph built successfully", logs)

    def test_debug_logs_disabled_without_verbose_flag(self):
        """Test that DEBUG logs are not enabled without --verbose flag."""
        with patch('apex.src.big_brain.__main__.argparse.ArgumentParser.parse_args') as mock_parse_args:
            mock_parse_args.return_value = MagicMock(
                task="Test task",
                dry_run=False,
                verbose=False
            )
            with patch('apex.src.big_brain.__main__.build_graph') as mock_build_graph:
                mock_build_graph.return_value = MagicMock()
                with patch('apex.src.big_brain.__main__.create_initial_state') as mock_create_state:
                    mock_create_state.return_value = {"status": "DONE"}
                    asyncio.run(main())

        logs = self.log_stream.getvalue()
        self.assertNotIn("Verbose logging enabled", logs)
        self.assertNotIn("Building LangGraph...", logs)
        self.assertNotIn("Graph built successfully", logs)


if __name__ == "__main__":
    unittest.main()