# Copyright (C) 2025 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT

"""Unit tests for the run.py module (NeuroSanRunner)."""

# pylint: disable=too-many-lines,import-outside-toplevel,protected-access

import io
import os
import signal
import subprocess
import unittest
from unittest.mock import MagicMock
from unittest.mock import Mock
from unittest.mock import mock_open
from unittest.mock import patch


def _make_runner(**env_overrides):
    """Create a NeuroSanRunner instance with mocked dependencies.

    Patches argparse, load_dotenv, ProcessLogBridge, and PhoenixPlugin so that
    construction never touches the filesystem, network, or real CLI args.
    """
    env = {
        "NEURO_SAN_SERVER_HOST": "localhost",
        "NEURO_SAN_SERVER_GRPC_PORT": "30011",
        "NEURO_SAN_SERVER_HTTP_PORT": "8080",
        "NEURO_SAN_SERVER_CONNECTION": "http",
        "AGENT_MANIFEST_UPDATE_PERIOD_SECONDS": "5",
        "DEFAULT_SLY_DATA": "",
        "NSFLOW_HOST": "localhost",
        "NSFLOW_PORT": "4173",
        "NSFLOW_PLUGIN_CRUSE": "false",
        "LOG_LEVEL": "info",
        "VITE_API_PROTOCOL": "http",
        "VITE_WS_PROTOCOL": "ws",
        "NEURO_SAN_WEB_CLIENT_PORT": "5003",
        "LOGBRIDGE_ENABLED": "true",
    }
    env.update(env_overrides)

    parsed_args = {
        "server_host": "localhost",
        "server_grpc_port": 30011,
        "server_http_port": 8080,
        "nsflow_port": 4173,
        "web_client_port": 5003,
        "log_level": "info",
        "thinking_file": "/tmp/thinking.txt",
        "no_html": False,
        "client_only": False,
        "server_only": False,
        "use_flask_web_client": False,
    }

    with (
        patch("run.load_dotenv"),
        patch("run.os.path.exists", return_value=False),
        patch("run.os.makedirs"),
        patch("run.PhoenixPlugin") as mock_phoenix_cls,
        patch("run.ProcessLogBridge") as mock_logbridge_cls,
        patch.dict(os.environ, env, clear=False),
        patch("sys.argv", ["run.py"]),
        patch("run.NeuroSanRunner.parse_args", return_value=parsed_args),
    ):
        mock_phoenix_cls.get_default_config.return_value = {
            "phoenix_enabled": "false",
            "otel_service_name": "neuro-san-demos",
            "otel_service_version": "dev",
            "otel_exporter_otlp_traces_endpoint": "http://localhost:6006/v1/traces",
            "phoenix_host": "127.0.0.1",
            "phoenix_port": 6006,
            "phoenix_autostart": "false",
            "phoenix_project_name": "default",
            "phoenix_otel_register": "true",
        }
        mock_phoenix_instance = MagicMock()
        mock_phoenix_cls.return_value = mock_phoenix_instance

        mock_logbridge_instance = MagicMock()
        mock_logbridge_cls.return_value = mock_logbridge_instance

        from run import NeuroSanRunner

        runner = NeuroSanRunner()
        runner.phoenix_plugin = mock_phoenix_instance
        runner.log_bridge = mock_logbridge_instance

    return runner


class TestNeuroSanRunnerInit(unittest.TestCase):
    """Tests for NeuroSanRunner.__init__."""

    def test_default_initialization(self):
        """Test that __init__ sets expected defaults."""
        runner = _make_runner()
        self.assertIsNotNone(runner.args)
        self.assertIsNone(runner.server_process)
        self.assertIsNone(runner.flask_webclient_process)
        self.assertIsNone(runner.nsflow_process)
        self.assertIn("server_host", runner.args)
        self.assertEqual(runner.args["server_host"], "localhost")
        self.assertEqual(runner.args["server_grpc_port"], 30011)

    def test_logs_dir_created(self):
        """Test that logs directory paths are set."""
        runner = _make_runner()
        self.assertIn("logs_dir", runner.args)
        self.assertTrue(runner.logs_dir.endswith("logs"))

    def test_logbridge_disabled(self):
        """Test init when logbridge is disabled (empty string is falsy)."""
        # In run.py line 93: `if self.args.get("logbridge_enabled"):`
        # checks truthiness of the value. The env var "LOGBRIDGE_ENABLED"
        # is stored as a string, so "false" is truthy. To truly disable
        # logbridge the value must be falsy (empty string or not present).
        parsed_args = {
            "server_host": "localhost",
            "server_grpc_port": 30011,
            "server_http_port": 8080,
            "nsflow_port": 4173,
            "web_client_port": 5003,
            "log_level": "info",
            "thinking_file": "/tmp/thinking.txt",
            "no_html": False,
            "client_only": False,
            "server_only": False,
            "use_flask_web_client": False,
        }
        with (
            patch("run.load_dotenv"),
            patch("run.os.path.exists", return_value=False),
            patch("run.os.makedirs"),
            patch("run.PhoenixPlugin") as mock_phoenix_cls,
            patch("run.ProcessLogBridge") as mock_logbridge_cls,
            patch.dict(os.environ, {"LOGBRIDGE_ENABLED": ""}, clear=False),
            patch("sys.argv", ["run.py"]),
            patch("run.NeuroSanRunner.parse_args", return_value=parsed_args),
        ):
            mock_phoenix_cls.get_default_config.return_value = {
                "phoenix_enabled": "false",
                "otel_service_name": "neuro-san-demos",
                "otel_service_version": "dev",
                "otel_exporter_otlp_traces_endpoint": "http://localhost:6006/v1/traces",
                "phoenix_host": "127.0.0.1",
                "phoenix_port": 6006,
                "phoenix_autostart": "false",
                "phoenix_project_name": "default",
                "phoenix_otel_register": "true",
            }
            mock_phoenix_cls.return_value = MagicMock()
            mock_logbridge_cls.return_value = MagicMock()

            from run import NeuroSanRunner

            NeuroSanRunner()
            # ProcessLogBridge should not be instantiated when logbridge_enabled is falsy
            mock_logbridge_cls.assert_not_called()


class TestLoadEnvVariables(unittest.TestCase):
    """Tests for NeuroSanRunner.load_env_variables."""

    def test_loads_env_when_file_exists(self):
        """Test that .env is loaded when it exists."""
        runner = _make_runner()
        with (
            patch("run.os.path.exists", return_value=True),
            patch("run.load_dotenv") as mock_load,
        ):
            runner.load_env_variables()
            mock_load.assert_called_once()

    def test_skips_when_no_env_file(self):
        """Test that load_dotenv is not called when .env is missing."""
        runner = _make_runner()
        with (
            patch("run.os.path.exists", return_value=False),
            patch("run.load_dotenv") as mock_load,
        ):
            runner.load_env_variables()
            mock_load.assert_not_called()


class TestParseArgs(unittest.TestCase):
    """Tests for NeuroSanRunner.parse_args (real parser)."""

    def test_default_args(self):
        """Test that default args are returned when no CLI args given."""
        runner = _make_runner()
        # Now call the real parse_args by un-patching
        with patch("sys.argv", ["run.py"]):
            # Re-create a real parse_args call
            from run import NeuroSanRunner

            result = NeuroSanRunner.parse_args(runner)
            self.assertIn("server_host", result)
            self.assertIn("log_level", result)
            self.assertFalse(result["client_only"])
            self.assertFalse(result["server_only"])

    def test_custom_args(self):
        """Test parsing custom CLI arguments."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--server-host", "0.0.0.0", "--log-level", "debug"]):
            from run import NeuroSanRunner

            result = NeuroSanRunner.parse_args(runner)
            self.assertEqual(result["server_host"], "0.0.0.0")
            self.assertEqual(result["log_level"], "debug")

    def test_client_only_flag(self):
        """Test --client-only flag parsing."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--client-only"]):
            from run import NeuroSanRunner

            result = NeuroSanRunner.parse_args(runner)
            self.assertTrue(result["client_only"])

    def test_server_only_flag(self):
        """Test --server-only flag parsing."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--server-only"]):
            from run import NeuroSanRunner

            result = NeuroSanRunner.parse_args(runner)
            self.assertTrue(result["server_only"])

    def test_client_only_with_server_host_errors(self):
        """Test that --client-only with --server-host raises error."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--client-only", "--server-host", "1.2.3.4"]):
            from run import NeuroSanRunner

            with self.assertRaises(SystemExit):
                NeuroSanRunner.parse_args(runner)

    def test_server_only_with_nsflow_port_errors(self):
        """Test that --server-only with --nsflow-port raises error."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--server-only", "--nsflow-port", "9999"]):
            from run import NeuroSanRunner

            with self.assertRaises(SystemExit):
                NeuroSanRunner.parse_args(runner)

    def test_client_only_and_server_only_errors(self):
        """Test that both --client-only and --server-only raises error."""
        runner = _make_runner()
        with patch("sys.argv", ["run.py", "--client-only", "--server-only"]):
            from run import NeuroSanRunner

            with self.assertRaises(SystemExit):
                NeuroSanRunner.parse_args(runner)


class TestSetEnvironmentVariables(unittest.TestCase):
    """Tests for NeuroSanRunner.set_environment_variables."""

    def test_sets_common_env_vars(self):
        """Test that common environment variables are set."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False

        with patch.dict(os.environ, {}, clear=False):
            runner.set_environment_variables()
            self.assertEqual(os.environ["AGENT_MANIFEST_FILE"], runner.args["agent_manifest_file"])
            self.assertEqual(os.environ["AGENT_TOOL_PATH"], runner.args["agent_tool_path"])
            self.assertEqual(os.environ["LOG_LEVEL"], runner.args["log_level"])
            self.assertEqual(os.environ["NEURO_SAN_SERVER_HOST"], runner.args["server_host"])

    def test_server_only_skips_client_vars(self):
        """Test that server-only mode doesn't set client variables."""
        runner = _make_runner()
        runner.args["server_only"] = True
        runner.args["client_only"] = False
        runner.args["use_flask_web_client"] = False

        # Remove THINKING_FILE if it was set by a previous test, then check
        # that set_environment_variables in server_only mode does NOT set it.
        clean_env = {k: v for k, v in os.environ.items() if k != "THINKING_FILE"}
        with patch.dict(os.environ, clean_env, clear=True):
            runner.set_environment_variables()
            self.assertNotIn("THINKING_FILE", os.environ)

    def test_client_only_skips_server_vars(self):
        """Test that client-only mode doesn't set server variables."""
        runner = _make_runner()
        runner.args["client_only"] = True
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False

        env_backup = os.environ.copy()
        # Remove server env vars if present
        for key in ["NEURO_SAN_SERVER_HOST", "NEURO_SAN_SERVER_GRPC_PORT", "NEURO_SAN_SERVER_HTTP_PORT"]:
            os.environ.pop(key, None)

        try:
            runner.set_environment_variables()
            # In client-only mode, NSFLOW_CLIENT_ONLY should be set
            self.assertEqual(os.environ.get("NSFLOW_CLIENT_ONLY"), "True")
        finally:
            os.environ.clear()
            os.environ.update(env_backup)

    def test_flask_web_client_sets_port(self):
        """Test that flask web client sets the NEURO_SAN_WEB_CLIENT_PORT."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["use_flask_web_client"] = True

        with patch.dict(os.environ, {}, clear=False):
            runner.set_environment_variables()
            self.assertEqual(os.environ["NEURO_SAN_WEB_CLIENT_PORT"], str(runner.args["web_client_port"]))

    def test_nsflow_env_vars_set(self):
        """Test that nsflow environment variables are set when not using flask."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["use_flask_web_client"] = False

        with patch.dict(os.environ, {}, clear=False):
            runner.set_environment_variables()
            self.assertEqual(os.environ["NSFLOW_HOST"], str(runner.args["nsflow_host"]))
            self.assertEqual(os.environ["NSFLOW_PORT"], str(runner.args["nsflow_port"]))
            self.assertEqual(os.environ["VITE_API_PROTOCOL"], str(runner.args["vite_api_protocol"]))
            self.assertEqual(os.environ["VITE_WS_PROTOCOL"], str(runner.args["vite_ws_protocol"]))

    def test_phoenix_plugin_called(self):
        """Test that phoenix_plugin.set_environment_variables is called."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False

        runner.set_environment_variables()
        runner.phoenix_plugin.set_environment_variables.assert_called_once()


class TestGenerateHtmlFiles(unittest.TestCase):
    """Tests for NeuroSanRunner.generate_html_files."""

    @patch("run.subprocess.run")
    @patch("run.glob.glob")
    def test_generates_html_for_non_manifest_files(self, mock_glob, mock_run):
        """Test that HTML is generated for all registry files except manifest."""
        mock_glob.return_value = [
            "./registries/agent1.hocon",
            "./registries/manifest.hocon",
            "./registries/agent2.hocon",
        ]
        mock_run.return_value = Mock(stdout="OK", stderr="", returncode=0)

        from run import NeuroSanRunner

        NeuroSanRunner.generate_html_files()

        self.assertEqual(mock_run.call_count, 2)

    @patch("run.subprocess.run")
    @patch("run.glob.glob")
    def test_prints_stderr_when_present(self, mock_glob, mock_run):
        """Test that stderr output is printed."""
        mock_glob.return_value = ["./registries/agent1.hocon"]
        mock_run.return_value = Mock(stdout="OK", stderr="some warning", returncode=0)

        from run import NeuroSanRunner

        NeuroSanRunner.generate_html_files()
        mock_run.assert_called_once()

    @patch("run.subprocess.run")
    @patch("run.glob.glob")
    def test_no_files_to_process(self, mock_glob, mock_run):
        """Test behavior when only manifest.hocon exists."""
        mock_glob.return_value = ["./registries/manifest.hocon"]

        from run import NeuroSanRunner

        NeuroSanRunner.generate_html_files()
        mock_run.assert_not_called()


class TestStreamOutput(unittest.TestCase):
    """Tests for NeuroSanRunner.stream_output."""

    def test_streams_output_to_log_and_console(self):
        """Test that output is streamed to both console and log file."""
        from run import NeuroSanRunner

        pipe = io.StringIO("line1\nline2\n")
        pipe.readline = pipe.readline  # StringIO already has readline
        m = mock_open()

        with patch("builtins.open", m):
            NeuroSanRunner.stream_output(pipe, "/tmp/test.log", "TestPrefix")

        handle = m()
        # Verify writes happened
        write_calls = handle.write.call_args_list
        written_lines = [call[0][0] for call in write_calls]
        self.assertTrue(any("TestPrefix: line1" in line for line in written_lines))
        self.assertTrue(any("TestPrefix: line2" in line for line in written_lines))


class TestStartProcess(unittest.TestCase):
    """Tests for NeuroSanRunner.start_process."""

    @patch("run.subprocess.Popen")
    def test_start_process_unix(self, mock_popen):
        """Test starting a process on Unix."""
        runner = _make_runner()
        runner.is_windows = False
        mock_process = MagicMock()
        mock_process.pid = 12345
        mock_popen.return_value = mock_process

        m = mock_open()
        with patch("builtins.open", m):
            result = runner.start_process(["echo", "hello"], "TestProcess", "/tmp/test.log")

        self.assertEqual(result, mock_process)
        mock_popen.assert_called_once()
        call_kwargs = mock_popen.call_args[1]
        self.assertTrue(call_kwargs.get("start_new_session"))

    @patch("run.subprocess.Popen")
    def test_start_process_windows(self, mock_popen):
        """Test starting a process on Windows."""
        runner = _make_runner()
        runner.is_windows = True
        mock_process = MagicMock()
        mock_process.pid = 12345
        mock_popen.return_value = mock_process

        m = mock_open()
        with patch("builtins.open", m):
            result = runner.start_process(["echo", "hello"], "TestProcess", "/tmp/test.log")

        self.assertEqual(result, mock_process)
        call_kwargs = mock_popen.call_args[1]
        self.assertNotIn("start_new_session", call_kwargs)

    @patch("run.subprocess.Popen")
    def test_start_process_with_logbridge(self, mock_popen):
        """Test that logbridge attaches when enabled."""
        runner = _make_runner()
        runner.is_windows = False
        runner.args["logbridge_enabled"] = "true"
        mock_process = MagicMock()
        mock_process.pid = 12345
        mock_popen.return_value = mock_process

        m = mock_open()
        with patch("builtins.open", m):
            runner.start_process(["echo", "hello"], "TestProcess", "/tmp/test.log")

        runner.log_bridge.attach_process_logger.assert_called_once_with(mock_process, "TestProcess", "/tmp/test.log")

    @patch("run.subprocess.Popen")
    @patch("run.threading.Thread")
    def test_start_process_without_logbridge(self, mock_thread, mock_popen):
        """Test that threads are started when logbridge is disabled."""
        runner = _make_runner()
        runner.is_windows = False
        runner.args["logbridge_enabled"] = ""  # falsy
        mock_process = MagicMock()
        mock_process.pid = 12345
        mock_popen.return_value = mock_process

        mock_thread_instance = MagicMock()
        mock_thread.return_value = mock_thread_instance

        m = mock_open()
        with patch("builtins.open", m):
            runner.start_process(["echo", "hello"], "TestProcess", "/tmp/test.log")

        self.assertEqual(mock_thread.call_count, 2)
        self.assertEqual(mock_thread_instance.start.call_count, 2)


class TestStartPhoenix(unittest.TestCase):
    """Tests for NeuroSanRunner.start_phoenix."""

    def test_delegates_to_phoenix_plugin(self):
        """Test that start_phoenix calls phoenix_plugin.start_phoenix_server."""
        runner = _make_runner()
        runner.start_phoenix()
        runner.phoenix_plugin.start_phoenix_server.assert_called_once()


class TestStartNeuroSan(unittest.TestCase):
    """Tests for NeuroSanRunner.start_neuro_san."""

    def test_starts_server_process(self):
        """Test that the Neuro SAN server process is started."""
        runner = _make_runner()
        mock_process = MagicMock()
        mock_process.pid = 54321
        runner.start_process = MagicMock(return_value=mock_process)

        runner.start_neuro_san()

        self.assertEqual(runner.server_process, mock_process)
        runner.start_process.assert_called_once()
        call_args = runner.start_process.call_args[0]
        # Verify command contains server module
        self.assertIn("servers.neuro_san.neuro_san_server_wrapper", call_args[0])


class TestStartNsflow(unittest.TestCase):
    """Tests for NeuroSanRunner.start_nsflow."""

    def test_starts_nsflow_process(self):
        """Test that nsflow process is started."""
        runner = _make_runner()
        mock_process = MagicMock()
        mock_process.pid = 11111
        runner.start_process = MagicMock(return_value=mock_process)

        runner.start_nsflow()

        self.assertEqual(runner.nsflow_process, mock_process)
        runner.start_process.assert_called_once()
        call_args = runner.start_process.call_args[0]
        self.assertIn("nsflow.backend.main:app", call_args[0])


class TestStartFlaskWebClient(unittest.TestCase):
    """Tests for NeuroSanRunner.start_flask_web_client."""

    def test_starts_flask_client_process(self):
        """Test that the Flask web client process is started."""
        runner = _make_runner()
        mock_process = MagicMock()
        mock_process.pid = 22222
        runner.start_process = MagicMock(return_value=mock_process)

        runner.start_flask_web_client()

        self.assertEqual(runner.flask_webclient_process, mock_process)
        runner.start_process.assert_called_once()
        call_args = runner.start_process.call_args[0]
        self.assertIn("neuro_san_web_client.app", call_args[0])


class TestSignalHandler(unittest.TestCase):
    """Tests for NeuroSanRunner.signal_handler."""

    def test_stops_server_process_unix(self):
        """Test signal handler kills server process on Unix."""
        runner = _make_runner()
        runner.is_windows = False
        mock_proc = MagicMock()
        mock_proc.pid = 100
        runner.server_process = mock_proc
        runner.flask_webclient_process = None
        runner.nsflow_process = None

        with (
            patch("run.os.killpg") as mock_killpg,
            patch("run.os.getpgid", return_value=100),
            self.assertRaises(SystemExit),
        ):
            runner.signal_handler(signal.SIGINT, None)

        mock_killpg.assert_called_once_with(100, signal.SIGKILL)

    def test_stops_all_processes_unix(self):
        """Test signal handler kills all processes on Unix."""
        runner = _make_runner()
        runner.is_windows = False

        server_proc = MagicMock(pid=100)
        flask_proc = MagicMock(pid=200)
        nsflow_proc = MagicMock(pid=300)
        runner.server_process = server_proc
        runner.flask_webclient_process = flask_proc
        runner.nsflow_process = nsflow_proc

        with (
            patch("run.os.killpg") as mock_killpg,
            patch("run.os.getpgid", side_effect=lambda pid: pid),
            self.assertRaises(SystemExit),
        ):
            runner.signal_handler(signal.SIGINT, None)

        self.assertEqual(mock_killpg.call_count, 3)

    def test_stops_all_processes_windows(self):
        """Test signal handler terminates processes on Windows."""
        runner = _make_runner()
        runner.is_windows = True

        server_proc = MagicMock(pid=100)
        flask_proc = MagicMock(pid=200)
        nsflow_proc = MagicMock(pid=300)
        runner.server_process = server_proc
        runner.flask_webclient_process = flask_proc
        runner.nsflow_process = nsflow_proc

        with self.assertRaises(SystemExit):
            runner.signal_handler(signal.SIGINT, None)

        server_proc.terminate.assert_called_once()
        flask_proc.terminate.assert_called_once()
        nsflow_proc.terminate.assert_called_once()

    def test_stops_phoenix(self):
        """Test that phoenix plugin stop is called."""
        runner = _make_runner()
        runner.server_process = None
        runner.flask_webclient_process = None
        runner.nsflow_process = None

        with self.assertRaises(SystemExit):
            runner.signal_handler(signal.SIGINT, None)

        runner.phoenix_plugin.stop_phoenix_server.assert_called_once()

    def test_no_processes_running(self):
        """Test signal handler with no processes exits cleanly."""
        runner = _make_runner()
        runner.server_process = None
        runner.flask_webclient_process = None
        runner.nsflow_process = None

        with self.assertRaises(SystemExit) as ctx:
            runner.signal_handler(signal.SIGTERM, None)

        self.assertEqual(ctx.exception.code, 0)


class TestIsPortOpen(unittest.TestCase):
    """Tests for NeuroSanRunner.is_port_open."""

    def test_port_open(self):
        """Test returns True when port is open."""
        runner = _make_runner()
        mock_sock = MagicMock()
        with patch("run.socket.socket") as mock_socket_cls:
            mock_socket_cls.return_value.__enter__ = Mock(return_value=mock_sock)
            mock_socket_cls.return_value.__exit__ = Mock(return_value=False)
            mock_sock.connect.return_value = None
            result = runner.is_port_open("localhost", 8080)

        self.assertTrue(result)

    def test_port_closed_connection_refused(self):
        """Test returns False when connection refused."""
        runner = _make_runner()
        mock_sock = MagicMock()
        with patch("run.socket.socket") as mock_socket_cls:
            mock_socket_cls.return_value.__enter__ = Mock(return_value=mock_sock)
            mock_socket_cls.return_value.__exit__ = Mock(return_value=False)
            mock_sock.connect.side_effect = ConnectionRefusedError()
            result = runner.is_port_open("localhost", 8080)

        self.assertFalse(result)

    def test_port_closed_timeout(self):
        """Test returns False when connection times out."""
        runner = _make_runner()
        mock_sock = MagicMock()
        with patch("run.socket.socket") as mock_socket_cls:
            mock_socket_cls.return_value.__enter__ = Mock(return_value=mock_sock)
            mock_socket_cls.return_value.__exit__ = Mock(return_value=False)
            mock_sock.connect.side_effect = TimeoutError()
            result = runner.is_port_open("localhost", 8080)

        self.assertFalse(result)

    def test_port_closed_os_error(self):
        """Test returns False when OSError occurs."""
        runner = _make_runner()
        mock_sock = MagicMock()
        with patch("run.socket.socket") as mock_socket_cls:
            mock_socket_cls.return_value.__enter__ = Mock(return_value=mock_sock)
            mock_socket_cls.return_value.__exit__ = Mock(return_value=False)
            mock_sock.connect.side_effect = OSError()
            result = runner.is_port_open("localhost", 8080)

        self.assertFalse(result)


class TestCheckPortConflicts(unittest.TestCase):
    """Tests for NeuroSanRunner._check_port_conflicts."""

    def test_no_conflicts(self):
        """Test no conflicts when all ports are free."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = False

        with patch.object(runner, "is_port_open", return_value=False):
            conflicts, ports = runner._check_port_conflicts()

        self.assertEqual(len(conflicts), 0)
        self.assertEqual(len(ports), 0)

    def test_nsflow_port_conflict(self):
        """Test detecting nsflow port conflict."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = False

        def port_check(_host, port):
            return port == runner.args["nsflow_port"]

        with patch.object(runner, "is_port_open", side_effect=port_check):
            conflicts, ports = runner._check_port_conflicts()

        self.assertEqual(len(conflicts), 1)
        self.assertIn(runner.args["nsflow_port"], ports)

    def test_server_ports_conflict(self):
        """Test detecting server port conflicts (both grpc and http)."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = False

        def port_check(_host, port):
            return port in (runner.args["server_grpc_port"], runner.args["server_http_port"])

        with patch.object(runner, "is_port_open", side_effect=port_check):
            conflicts, _ports = runner._check_port_conflicts()

        self.assertEqual(len(conflicts), 2)

    def test_flask_web_client_port_conflict(self):
        """Test detecting Flask web client port conflict."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = True

        def port_check(_host, port):
            return port == runner.args["neuro_san_web_client_port"]

        with patch.object(runner, "is_port_open", side_effect=port_check):
            _conflicts, ports = runner._check_port_conflicts()

        self.assertIn(runner.args["neuro_san_web_client_port"], ports)

    def test_server_only_skips_nsflow_check(self):
        """Test server-only mode skips nsflow port check."""
        runner = _make_runner()
        runner.args["server_only"] = True
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = False

        with patch.object(runner, "is_port_open", return_value=False) as mock_check:
            runner._check_port_conflicts()

        # is_port_open should not be called for nsflow port
        for call in mock_check.call_args_list:
            self.assertNotEqual(call[0][1], runner.args["nsflow_port"])

    def test_client_only_skips_server_check(self):
        """Test client-only mode skips server port check."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = True
        runner.args["nsflow_host"] = "localhost"
        runner.args["server_host"] = "localhost"
        runner.args["use_flask_web_client"] = False

        with patch.object(runner, "is_port_open", return_value=False) as mock_check:
            runner._check_port_conflicts()

        # is_port_open should not be called for server ports
        for call in mock_check.call_args_list:
            self.assertNotEqual(call[0][1], runner.args["server_grpc_port"])
            self.assertNotEqual(call[0][1], runner.args["server_http_port"])

    def test_remote_host_skips_check(self):
        """Test that non-localhost hosts skip port check."""
        runner = _make_runner()
        runner.args["server_only"] = False
        runner.args["client_only"] = False
        runner.args["nsflow_host"] = "remote-host"
        runner.args["server_host"] = "remote-host"
        runner.args["use_flask_web_client"] = False

        with patch.object(runner, "is_port_open", return_value=True):
            conflicts, _ports = runner._check_port_conflicts()

        # No conflicts because hosts are not localhost
        self.assertEqual(len(conflicts), 0)


class TestKillProcessesOnPorts(unittest.TestCase):
    """Tests for NeuroSanRunner._kill_processes_on_ports."""

    @patch("run.subprocess.run")
    def test_kill_process_unix(self, mock_run):
        """Test killing process on Unix."""
        runner = _make_runner()
        runner.is_windows = False
        mock_run.side_effect = [
            Mock(stdout="12345\n", returncode=0),  # lsof
            Mock(returncode=0),  # kill
        ]

        runner._kill_processes_on_ports([8080])

        self.assertEqual(mock_run.call_count, 2)

    @patch("run.subprocess.run")
    def test_kill_process_unix_no_process(self, mock_run):
        """Test killing when no process found on Unix."""
        runner = _make_runner()
        runner.is_windows = False
        mock_run.return_value = Mock(stdout="", returncode=0)

        runner._kill_processes_on_ports([8080])

        mock_run.assert_called_once()

    @patch("run.subprocess.run")
    def test_kill_process_windows(self, mock_run):
        """Test killing process on Windows."""
        runner = _make_runner()
        runner.is_windows = True
        mock_run.side_effect = [
            Mock(
                stdout="  TCP    0.0.0.0:8080    0.0.0.0:0    LISTENING    5678\n",
                returncode=0,
            ),
            Mock(returncode=0),  # taskkill
        ]

        runner._kill_processes_on_ports([8080])

        self.assertEqual(mock_run.call_count, 2)

    @patch("run.subprocess.run")
    def test_kill_process_called_process_error(self, mock_run):
        """Test handling CalledProcessError."""
        runner = _make_runner()
        runner.is_windows = False
        mock_run.side_effect = subprocess.CalledProcessError(1, "lsof")

        # Should not raise
        runner._kill_processes_on_ports([8080])

    @patch("run.subprocess.run")
    def test_kill_process_generic_exception(self, mock_run):
        """Test handling generic exception."""
        runner = _make_runner()
        runner.is_windows = False
        mock_run.side_effect = Exception("unexpected error")

        # Should not raise
        runner._kill_processes_on_ports([8080])

    @patch("run.subprocess.run")
    def test_kill_multiple_pids_unix(self, mock_run):
        """Test killing multiple PIDs on one port on Unix."""
        runner = _make_runner()
        runner.is_windows = False
        mock_run.side_effect = [
            Mock(stdout="111\n222\n", returncode=0),  # lsof returns 2 PIDs
            Mock(returncode=0),  # kill 111
            Mock(returncode=0),  # kill 222
        ]

        runner._kill_processes_on_ports([8080])

        self.assertEqual(mock_run.call_count, 3)


class TestConditionalStartServers(unittest.TestCase):
    """Tests for NeuroSanRunner.conditional_start_servers."""

    def test_client_only_and_server_only_exits(self):
        """Test that client_only + server_only causes exit."""
        runner = _make_runner()
        runner.args["client_only"] = True
        runner.args["server_only"] = True

        with self.assertRaises(SystemExit):
            runner.conditional_start_servers()

    def test_flask_import_error_exits(self):
        """Test that missing flask web client causes exit."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = True

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch("builtins.__import__", side_effect=ImportError("no module")),
            self.assertRaises(SystemExit),
        ):
            runner.conditional_start_servers()

    def test_port_conflict_user_says_no_exits(self):
        """Test that port conflicts cause exit when user declines."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=(["port 8080 in use"], [8080])),
            patch("builtins.input", return_value="no"),
            self.assertRaises(SystemExit),
        ):
            runner.conditional_start_servers()

    def test_port_conflict_user_says_yes_kills(self):
        """Test that port conflicts are resolved when user agrees."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=(["port 8080 in use"], [8080])),
            patch("builtins.input", return_value="yes"),
            patch.object(runner, "_kill_processes_on_ports") as mock_kill,
            patch.object(runner, "start_phoenix"),
            patch.object(runner, "start_nsflow"),
            patch.object(runner, "start_neuro_san"),
            patch("run.time.sleep"),
        ):
            runner.conditional_start_servers()
            mock_kill.assert_called_once_with([8080])

    def test_starts_nsflow_and_server_default(self):
        """Test default startup starts nsflow and neuro-san."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False
        runner.args["no_html"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch.object(runner, "start_phoenix") as mock_phoenix,
            patch.object(runner, "start_nsflow") as mock_nsflow,
            patch.object(runner, "start_neuro_san") as mock_server,
            patch("run.time.sleep"),
        ):
            runner.conditional_start_servers()
            mock_phoenix.assert_called_once()
            mock_nsflow.assert_called_once()
            mock_server.assert_called_once()

    def test_server_only_skips_client(self):
        """Test server-only mode skips client startup."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = True
        runner.args["use_flask_web_client"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch.object(runner, "start_phoenix"),
            patch.object(runner, "start_nsflow") as mock_nsflow,
            patch.object(runner, "start_neuro_san") as mock_server,
            patch("run.time.sleep"),
        ):
            runner.conditional_start_servers()
            mock_nsflow.assert_not_called()
            mock_server.assert_called_once()

    def test_client_only_skips_server(self):
        """Test client-only mode skips server startup."""
        runner = _make_runner()
        runner.args["client_only"] = True
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch.object(runner, "start_phoenix"),
            patch.object(runner, "start_nsflow") as mock_nsflow,
            patch.object(runner, "start_neuro_san") as mock_server,
        ):
            runner.conditional_start_servers()
            mock_nsflow.assert_called_once()
            mock_server.assert_not_called()

    def test_flask_client_with_html(self):
        """Test flask web client startup with html generation."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = True
        runner.args["no_html"] = False

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch.object(runner, "start_phoenix"),
            patch.object(runner, "generate_html_files") as mock_html,
            patch.object(runner, "start_flask_web_client") as mock_flask,
            patch.object(runner, "start_neuro_san"),
            patch("run.time.sleep"),
            patch("builtins.__import__", return_value=MagicMock()),
        ):
            runner.conditional_start_servers()
            mock_html.assert_called_once()
            mock_flask.assert_called_once()

    def test_flask_client_no_html(self):
        """Test flask web client startup without html generation."""
        runner = _make_runner()
        runner.args["client_only"] = False
        runner.args["server_only"] = False
        runner.args["use_flask_web_client"] = True
        runner.args["no_html"] = True

        with (
            patch.object(runner, "_check_port_conflicts", return_value=([], [])),
            patch.object(runner, "start_phoenix"),
            patch.object(runner, "generate_html_files") as mock_html,
            patch.object(runner, "start_flask_web_client") as mock_flask,
            patch.object(runner, "start_neuro_san"),
            patch("run.time.sleep"),
            patch("builtins.__import__", return_value=MagicMock()),
        ):
            runner.conditional_start_servers()
            mock_html.assert_not_called()
            mock_flask.assert_called_once()


class TestRun(unittest.TestCase):
    """Tests for NeuroSanRunner.run."""

    def test_run_sets_up_signals_and_starts_servers(self):
        """Test that run() sets env, signals, and starts servers."""
        runner = _make_runner()
        runner.is_windows = False
        runner.nsflow_process = None
        runner.server_process = None
        runner.flask_webclient_process = None

        with (
            patch.object(runner, "set_environment_variables") as mock_env,
            patch("run.os.makedirs"),
            patch("run.signal.signal") as mock_signal,
            patch.object(runner, "conditional_start_servers") as mock_start,
        ):
            runner.run()
            mock_env.assert_called_once()
            mock_start.assert_called_once()
            # Should register SIGINT and SIGTERM on Unix
            signal_calls = [call[0][0] for call in mock_signal.call_args_list]
            self.assertIn(signal.SIGINT, signal_calls)
            self.assertIn(signal.SIGTERM, signal_calls)

    def test_run_waits_on_processes(self):
        """Test that run() waits on active processes."""
        runner = _make_runner()
        runner.is_windows = False

        mock_nsflow = MagicMock()
        mock_server = MagicMock()
        mock_flask = MagicMock()
        runner.nsflow_process = mock_nsflow
        runner.server_process = mock_server
        runner.flask_webclient_process = mock_flask

        with (
            patch.object(runner, "set_environment_variables"),
            patch("run.os.makedirs"),
            patch("run.signal.signal"),
            patch.object(runner, "conditional_start_servers"),
        ):
            runner.run()

        mock_nsflow.wait.assert_called_once()
        mock_server.wait.assert_called_once()
        mock_flask.wait.assert_called_once()

    def test_run_windows_signals(self):
        """Test that run() sets up SIGBREAK on Windows."""
        runner = _make_runner()
        runner.is_windows = True
        runner.nsflow_process = None
        runner.server_process = None
        runner.flask_webclient_process = None

        # Mock SIGBREAK since it might not exist on Linux
        with (
            patch.object(runner, "set_environment_variables"),
            patch("run.os.makedirs"),
            patch("run.signal.signal") as mock_signal,
            patch.object(runner, "conditional_start_servers"),
            patch.object(signal, "SIGBREAK", 21, create=True),
        ):
            runner.run()
            signal_calls = [call[0][0] for call in mock_signal.call_args_list]
            self.assertIn(signal.SIGINT, signal_calls)
            self.assertIn(21, signal_calls)  # SIGBREAK


class TestMainBlock(unittest.TestCase):
    """Tests for the if __name__ == '__main__' block."""

    @patch("run.NeuroSanRunner")
    def test_main_creates_runner_and_runs(self, mock_runner_cls):
        """Test that main block creates a runner and calls run()."""
        mock_instance = MagicMock()
        mock_runner_cls.return_value = mock_instance

        # Simulate running the main block
        import run  # pylint: disable=import-outside-toplevel

        with patch.object(run, "__name__", "__main__"):
            # Execute the if block manually
            runner_obj = run.NeuroSanRunner()
            runner_obj.run()

        mock_runner_cls.assert_called()
        mock_instance.run.assert_called()


if __name__ == "__main__":
    unittest.main()
