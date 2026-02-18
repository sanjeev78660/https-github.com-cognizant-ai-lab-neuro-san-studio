import asyncio
from unittest import TestCase
from unittest.mock import MagicMock
from unittest.mock import patch

from coded_tools.basic.accountant import Accountant
from coded_tools.basic.advanced_calculator.calculator_tool import CalculatorCodedTool
from coded_tools.basic.coffee_finder_advanced.order_api import OrderAPI
from coded_tools.basic.coffee_finder_advanced.time_tool import TimeTool
from coded_tools.tools.agentforce.agentforce_adapter import AgentforceAdapter
from coded_tools.tools.agentforce.agentforce_api import AgentforceAPI
from coded_tools.tools.base_rag import BaseRag
from coded_tools.tools.brave_search import BraveSearch


class TestOrderAPIErrorBranches(TestCase):

    def setUp(self):
        self.order_api = OrderAPI()

    def test_missing_order_details(self):
        args = {"customer_name": "Alice", "shop_name": OrderAPI.SHOP_1}
        result = self.order_api.invoke(args=args, sly_data={})
        self.assertEqual(result, "Error: Please provide the description of what to order.")

    def test_empty_order_details(self):
        args = {"customer_name": "Alice", "shop_name": OrderAPI.SHOP_1, "order_details": ""}
        result = self.order_api.invoke(args=args, sly_data={})
        self.assertEqual(result, "Error: Please provide the description of what to order.")

    def test_empty_args(self):
        result = self.order_api.invoke(args={}, sly_data={})
        self.assertEqual(result, "Error: Please provide a valid customer name for the order.")

    def test_missing_customer_and_sly_data(self):
        args = {"shop_name": OrderAPI.SHOP_1, "order_details": "Latte"}
        result = self.order_api.invoke(args=args, sly_data={})
        self.assertEqual(result, "Error: Please provide a valid customer name for the order.")

    def test_async_invoke(self):
        args = {"customer_name": "Alice", "shop_name": OrderAPI.SHOP_1, "order_details": "Espresso"}
        result = asyncio.get_event_loop().run_until_complete(self.order_api.async_invoke(args=args, sly_data={}))
        self.assertIn("Order", result)
        self.assertIn("Alice", result)


class TestTimeToolErrorBranches(TestCase):

    def test_async_invoke(self):
        tool = TimeTool()
        result = asyncio.get_event_loop().run_until_complete(tool.async_invoke(args={}, sly_data={"time": "3:00 PM"}))
        self.assertEqual(result, "3:00 PM")


class TestAccountantErrorBranches(TestCase):

    def test_async_invoke(self):
        accountant = Accountant()
        result = asyncio.get_event_loop().run_until_complete(
            accountant.async_invoke(args={"running_cost": 5.0}, sly_data={})
        )
        self.assertEqual(result, {"running_cost": 8.0})


class TestCalculatorErrorBranches(TestCase):

    def setUp(self):
        self.calc = CalculatorCodedTool()

    def test_missing_operation(self):
        result = self.calc.invoke(args={}, sly_data={})
        self.assertIn("Missing operation", result)

    def test_unsupported_operation(self):
        result = self.calc.invoke(args={"operation": "unknown_op", "operands": [1, 2]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_division_by_zero(self):
        result = self.calc.invoke(args={"operation": "divide", "operands": [10, 0]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_factorial_negative(self):
        result = self.calc.invoke(args={"operation": "factorial", "operands": [-5]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_squareroot_negative(self):
        result = self.calc.invoke(args={"operation": "squareroot", "operands": [-4]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_log_nonpositive(self):
        result = self.calc.invoke(args={"operation": "log", "operands": [0]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_unsupported_single_operation(self):
        result = self.calc.invoke(args={"operation": "nonexistent", "operands": [1]}, sly_data={})
        self.assertIn("Unsupported operation", str(result.get("result", "")))

    def test_composite_unsupported_sub_operation(self):
        result = self.calc.invoke(args={"operation": "add_nonexistent", "operands": [1, 2]}, sly_data={})
        self.assertIn("Unsupported operation", str(result.get("result", "")))

    def test_composite_math_error(self):
        result = self.calc.invoke(args={"operation": "squareroot_subtract", "operands": [5, 10]}, sly_data={})
        self.assertIn("Error", str(result.get("result", "")))

    def test_extra_operands(self):
        result = self.calc.invoke(args={"operation": "add", "operands": [1, 2, 3]}, sly_data={})
        self.assertIn("result", result)

    def test_composite_extra_operands(self):
        result = self.calc.invoke(args={"operation": "add_multiply", "operands": [2, 3, 4, 5]}, sly_data={})
        self.assertIn("result", result)


class TestAgentforceAdapterErrorBranches(TestCase):

    def test_unconfigured_adapter(self):
        adapter = AgentforceAdapter()
        self.assertFalse(adapter.is_configured)

    def test_explicit_params_configured(self):
        adapter = AgentforceAdapter(
            my_domain_url="https://example.com",
            agent_id="test-agent",
            client_id="test-client",
            client_secret="test-secret",
        )
        self.assertTrue(adapter.is_configured)
        self.assertEqual(adapter.my_domain_url, "https://example.com")
        self.assertEqual(adapter.agent_id, "test-agent")

    def test_partial_params_unconfigured(self):
        adapter = AgentforceAdapter(my_domain_url="https://example.com")
        self.assertFalse(adapter.is_configured)

    @patch.dict("os.environ", {"AGENTFORCE_MY_DOMAIN_URL": "https://env.example.com"})
    def test_env_var_fallback(self):
        adapter = AgentforceAdapter(agent_id="a", client_id="b", client_secret="c")
        self.assertTrue(adapter.is_configured)
        self.assertEqual(adapter.my_domain_url, "https://env.example.com")

    @patch.dict(
        "os.environ",
        {
            "AGENTFORCE_MY_DOMAIN_URL": "https://env.example.com",
            "AGENTFORCE_AGENT_ID": "env-agent",
            "AGENTFORCE_CLIENT_ID": "env-client",
            "AGENTFORCE_CLIENT_SECRET": "env-secret",
        },
    )
    def test_all_env_vars_configured(self):
        adapter = AgentforceAdapter()
        self.assertTrue(adapter.is_configured)


class TestAgentforceAPIErrorBranches(TestCase):

    def test_mock_followup_with_session(self):
        api = AgentforceAPI()
        sly_data = {"session_id": "existing-session", "access_token": "existing-token"}
        result = api.invoke(args={"inquiry": "follow up question"}, sly_data=sly_data)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_async_invoke(self):
        api = AgentforceAPI()
        sly_data = {}
        result = asyncio.get_event_loop().run_until_complete(
            api.async_invoke(args={"inquiry": "test"}, sly_data=sly_data)
        )
        self.assertIsInstance(result, str)


class TestBraveSearchErrorBranches(TestCase):

    def test_missing_search_terms(self):
        with patch.dict("os.environ", {}, clear=False):
            search = BraveSearch()
            result = search.invoke(args={}, sly_data={})
            self.assertEqual(result, "Error: No 'search terms' or 'q' provided.")

    def test_empty_search_terms(self):
        search = BraveSearch()
        result = search.invoke(args={"search_terms": ""}, sly_data={})
        self.assertEqual(result, "Error: No 'search terms' or 'q' provided.")

    def test_empty_q_param(self):
        search = BraveSearch()
        result = search.invoke(args={"q": ""}, sly_data={})
        self.assertEqual(result, "Error: No 'search terms' or 'q' provided.")

    @patch("coded_tools.tools.brave_search.requests.get")
    def test_http_error(self, mock_get):
        from requests import HTTPError

        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = HTTPError("404 Not Found")
        mock_response.status_code = 404
        mock_get.return_value = mock_response
        search = BraveSearch()
        search.brave_api_key = "fake-key"
        result = search.brave_search({"q": "test"})
        self.assertEqual(result, {})

    @patch("coded_tools.tools.brave_search.requests.get")
    def test_request_exception(self, mock_get):
        from requests import RequestException

        mock_get.side_effect = RequestException("Connection failed")
        search = BraveSearch()
        search.brave_api_key = "fake-key"
        result = search.brave_search({"q": "test"})
        self.assertEqual(result, {})

    @patch("coded_tools.tools.brave_search.requests.get")
    def test_empty_results(self, mock_get):
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {}
        mock_get.return_value = mock_response
        search = BraveSearch()
        search.brave_api_key = "fake-key"
        result = search.invoke(args={"search_terms": "test query"}, sly_data={})
        self.assertEqual(result, [])


class TestBaseRagErrorBranches(TestCase):

    def _make_concrete_rag(self):
        class ConcreteRag(BaseRag):
            async def load_documents(self, loader_args):
                return []

        with patch("coded_tools.tools.base_rag.OpenAIEmbeddings"):
            return ConcreteRag()

    def test_configure_vector_store_path_none(self):
        rag = self._make_concrete_rag()
        rag.configure_vector_store_path(None)
        self.assertIsNone(rag.abs_vector_store_path)

    def test_configure_vector_store_path_empty(self):
        rag = self._make_concrete_rag()
        rag.configure_vector_store_path("")
        self.assertIsNone(rag.abs_vector_store_path)

    def test_configure_vector_store_path_invalid_chars(self):
        rag = self._make_concrete_rag()
        with self.assertRaises(ValueError) as ctx:
            rag.configure_vector_store_path("invalid<path>.json")
        self.assertIn("Invalid vector_store_path", str(ctx.exception))

    def test_configure_vector_store_path_wrong_extension(self):
        rag = self._make_concrete_rag()
        with self.assertRaises(ValueError) as ctx:
            rag.configure_vector_store_path("store.txt")
        self.assertIn(".json", str(ctx.exception))

    def test_configure_vector_store_path_relative(self):
        rag = self._make_concrete_rag()
        rag.configure_vector_store_path("store.json")
        self.assertIsNotNone(rag.abs_vector_store_path)
        self.assertTrue(rag.abs_vector_store_path.endswith("store.json"))

    def test_configure_vector_store_path_absolute(self):
        rag = self._make_concrete_rag()
        rag.configure_vector_store_path("/tmp/store.json")
        self.assertEqual(rag.abs_vector_store_path, "/tmp/store.json")

    def test_generate_vector_store_postgres_missing_config(self):
        rag = self._make_concrete_rag()
        with self.assertRaises(ValueError) as ctx:
            asyncio.get_event_loop().run_until_complete(
                rag.generate_vector_store(loader_args=None, vector_store_type="postgres", postgres_config=None)
            )
        self.assertIn("postgres_config is required", str(ctx.exception))

    def test_query_vectorstore_attribute_error(self):
        rag = self._make_concrete_rag()
        result = asyncio.get_event_loop().run_until_complete(rag.query_vectorstore(None, "test"))
        self.assertIn("Failed to create vector store", result)


class TestCommandParser(TestCase):

    def test_parse_network_name_only(self):
        from apps.slack.command_parser import CommandParser

        logger = MagicMock()
        cmd = CommandParser.parse("my_network", logger)
        self.assertEqual(cmd.network_name, "my_network")
        self.assertIsNone(cmd.input_prompt)
        self.assertIsNone(cmd.sly_data)

    def test_parse_network_with_prompt(self):
        from apps.slack.command_parser import CommandParser

        logger = MagicMock()
        cmd = CommandParser.parse("my_network hello world", logger)
        self.assertEqual(cmd.network_name, "my_network")
        self.assertEqual(cmd.input_prompt, "hello world")

    def test_parse_with_sly_data(self):
        from apps.slack.command_parser import CommandParser

        logger = MagicMock()
        cmd = CommandParser.parse('my_network --sly_data {"key": "value"}', logger)
        self.assertEqual(cmd.network_name, "my_network")
        self.assertEqual(cmd.sly_data, {"key": "value"})

    def test_parse_with_invalid_sly_data_json(self):
        from apps.slack.command_parser import CommandParser

        logger = MagicMock()
        cmd = CommandParser.parse("my_network --sly_data {invalid json}", logger)
        self.assertEqual(cmd.network_name, "my_network")
        self.assertIsNone(cmd.sly_data)
        logger.warning.assert_called_once()

    def test_parse_empty_text(self):
        from apps.slack.command_parser import CommandParser

        logger = MagicMock()
        cmd = CommandParser.parse("", logger)
        self.assertEqual(cmd.network_name, "")

    def test_strip_bot_mention(self):
        from apps.slack.command_parser import CommandParser

        result = CommandParser.strip_bot_mention("<@U12345> hello world")
        self.assertEqual(result, "hello world")

    def test_strip_bot_mention_no_mention(self):
        from apps.slack.command_parser import CommandParser

        result = CommandParser.strip_bot_mention("hello world")
        self.assertEqual(result, "hello world")

    def test_strip_urls(self):
        from apps.slack.command_parser import CommandParser

        result = CommandParser.strip_urls("<https://example.com>")
        self.assertEqual(result, "https://example.com")


class TestConversationManager(TestCase):

    def test_get_set_network(self):
        from apps.slack.conversation_manager import ConversationManager

        mgr = ConversationManager()
        self.assertIsNone(mgr.get_network("thread1"))
        mgr.set_network("thread1", "my_network")
        self.assertEqual(mgr.get_network("thread1"), "my_network")

    def test_get_set_sly_data(self):
        from apps.slack.conversation_manager import ConversationManager

        mgr = ConversationManager()
        self.assertIsNone(mgr.get_sly_data("thread1"))
        mgr.set_sly_data("thread1", {"key": "val"})
        self.assertEqual(mgr.get_sly_data("thread1"), {"key": "val"})

    def test_get_set_context(self):
        from apps.slack.conversation_manager import ConversationManager

        mgr = ConversationManager()
        self.assertEqual(mgr.get_context("conv1"), {})
        mgr.set_context("conv1", {"data": 1})
        self.assertEqual(mgr.get_context("conv1"), {"data": 1})

    def test_clear_old_contexts(self):
        from apps.slack.conversation_manager import ConversationManager
        from apps.slack.dataclass.thread_context import ThreadContext

        mgr = ConversationManager()
        mgr.set_context("chan1:thread1:net_a", {"a": 1})
        mgr.set_context("chan1:thread1:net_b", {"b": 2})
        mgr.set_context("chan2:thread2:net_a", {"c": 3})
        thread_ctx = ThreadContext(channel_id="chan1", thread_ts="thread1", message_ts="msg1")
        logger = MagicMock()
        mgr.clear_old_contexts(thread_ctx, "net_a", logger)
        self.assertIn("chan1:thread1:net_a", mgr.contexts)
        self.assertNotIn("chan1:thread1:net_b", mgr.contexts)
        self.assertIn("chan2:thread2:net_a", mgr.contexts)
