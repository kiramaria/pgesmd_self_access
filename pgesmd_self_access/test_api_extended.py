"""Extended tests for SelfAccessApi and PgeRegister classes in pgesmd.api."""

import unittest
import os
import json
import time
import xml.etree.ElementTree as ET
from unittest.mock import patch, MagicMock, PropertyMock

from .api import SelfAccessApi, PgeRegister
from .helpers import get_auth_file

PROJECT_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSelfAccessApiInit(unittest.TestCase):
    """Test SelfAccessApi initialization."""

    def test_default_uris(self):
        """Test that default URIs are set correctly."""
        api = SelfAccessApi("123", "cid", "csecret", "cert.crt", "key.key")
        self.assertEqual(api.token_uri, "https://api.pge.com/datacustodian/oauth/v2/token")
        self.assertEqual(api.utility_uri, "https://api.pge.com")
        self.assertEqual(api.api_uri, "/GreenButtonConnect/espi")
        self.assertEqual(
            api.service_status_uri,
            "https://api.pge.com/GreenButtonConnect/espi/1_1/resource/ReadServiceStatus",
        )

    def test_custom_uris(self):
        """Test that custom URIs override defaults."""
        api = SelfAccessApi(
            "123",
            "cid",
            "csecret",
            "cert.crt",
            "key.key",
            token_uri="http://custom/token",
            utility_uri="http://custom",
            api_uri="/custom/api",
            service_status_uri="http://custom/status",
        )
        self.assertEqual(api.token_uri, "http://custom/token")
        self.assertEqual(api.utility_uri, "http://custom")
        self.assertEqual(api.api_uri, "/custom/api")
        self.assertEqual(api.service_status_uri, "http://custom/status")

    def test_bulk_resource_uri_construction(self):
        """Test that bulk_resource_uri is constructed correctly."""
        api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        expected = "https://api.pge.com/GreenButtonConnect/espi/1_1/resource/Batch/Bulk/55555"
        self.assertEqual(api.bulk_resource_uri, expected)

    def test_auth_header_construction(self):
        """Test that auth header is Base64 encoded correctly."""
        api = SelfAccessApi("123", "client_id", "client_secret", "cert.crt", "key.key")
        self.assertEqual(api.auth_header, "Basic Y2xpZW50X2lkOmNsaWVudF9zZWNyZXQ=")

    def test_initial_token_state(self):
        """Test that access_token is None and token_exp is 0 initially."""
        api = SelfAccessApi("123", "cid", "csecret", "cert.crt", "key.key")
        self.assertIsNone(api.access_token)
        self.assertEqual(api.access_token_exp, 0)

    def test_cert_tuple(self):
        """Test that cert is stored as a tuple of (crt_path, key_path)."""
        api = SelfAccessApi("123", "cid", "csecret", "/path/cert.crt", "/path/key.key")
        self.assertEqual(api.cert, ("/path/cert.crt", "/path/key.key"))

    def test_attributes_stored(self):
        """Test that all attributes are stored correctly."""
        api = SelfAccessApi("55555", "my_client", "my_secret", "c.crt", "k.key")
        self.assertEqual(api.third_party_id, "55555")
        self.assertEqual(api.client_id, "my_client")
        self.assertEqual(api.client_secret, "my_secret")


class TestSelfAccessApiNeedToken(unittest.TestCase):
    """Test SelfAccessApi.need_token()."""

    def setUp(self):
        self.api = SelfAccessApi("123", "cid", "csecret", "cert.crt", "key.key")

    def test_need_token_when_expired(self):
        """Test that need_token returns True when token has expired."""
        self.api.access_token_exp = time.time() - 100
        self.assertTrue(self.api.need_token())

    def test_need_token_when_about_to_expire(self):
        """Test that need_token returns True within 5 second buffer."""
        self.api.access_token_exp = time.time() + 3
        self.assertTrue(self.api.need_token())

    def test_no_need_token_when_valid(self):
        """Test that need_token returns False when token is still valid."""
        self.api.access_token_exp = time.time() + 3600
        self.assertFalse(self.api.need_token())

    def test_need_token_at_zero(self):
        """Test that need_token returns True when token_exp is 0 (initial state)."""
        self.assertTrue(self.api.need_token())


class TestSelfAccessApiGetToken(unittest.TestCase):
    """Test SelfAccessApi.get_token()."""

    def setUp(self):
        self.api = SelfAccessApi(
            "55555", "cid", "csecret", "cert.crt", "key.key",
            token_uri="http://localhost:8999/token",
        )

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_success(self, mock_post):
        """Test successful token retrieval."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = json.dumps({
            "client_access_token": "test-token-123",
            "expires_in": "3600",
        })
        mock_post.return_value = mock_response

        token = self.api.get_token()
        self.assertEqual(token, "test-token-123")
        self.assertEqual(self.api.access_token, "test-token-123")
        self.assertAlmostEqual(self.api.access_token_exp, time.time() + 3600, delta=5)

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_failure_status(self, mock_post):
        """Test token retrieval with non-200 status."""
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_post.return_value = mock_response

        token = self.api.get_token()
        self.assertIsNone(token)

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_missing_key(self, mock_post):
        """Test token retrieval when response missing expected key."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = json.dumps({"some_other_key": "value"})
        mock_post.return_value = mock_response

        token = self.api.get_token()
        self.assertIsNone(token)

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_sends_correct_params(self, mock_post):
        """Test that get_token sends correct request parameters."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = json.dumps({
            "client_access_token": "token",
            "expires_in": "3600",
        })
        mock_post.return_value = mock_response

        self.api.get_token()

        mock_post.assert_called_once_with(
            "http://localhost:8999/token",
            data={"grant_type": "client_credentials"},
            headers={"Authorization": self.api.auth_header},
            cert=self.api.cert,
        )


class TestSelfAccessApiRequestLatestData(unittest.TestCase):
    """Test SelfAccessApi.request_latest_data()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_latest_data_success(self, mock_get):
        """Test successful request for latest data."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_latest_data()
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_latest_data_failure(self, mock_get):
        """Test failed request for latest data."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Server Error"
        mock_get.return_value = mock_response

        result = self.api.request_latest_data()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    @patch("pgesmd_self_access.api.requests.post")
    def test_request_latest_data_refreshes_token(self, mock_post, mock_get):
        """Test that request_latest_data refreshes expired token."""
        self.api.access_token_exp = 0  # expired

        mock_post_response = MagicMock()
        mock_post_response.status_code = 200
        mock_post_response.text = json.dumps({
            "client_access_token": "new-token",
            "expires_in": "3600",
        })
        mock_post.return_value = mock_post_response

        mock_get_response = MagicMock()
        mock_get_response.status_code = 202
        mock_get.return_value = mock_get_response

        result = self.api.request_latest_data()
        self.assertTrue(result)
        mock_post.assert_called_once()  # token was refreshed


class TestSelfAccessApiRequestSequentialData(unittest.TestCase):
    """Test SelfAccessApi.request_sequential_data()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_sequential_data_success(self, mock_get):
        """Test successful sequential data request."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_sequential_data(1570000000)
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_sequential_data_with_end_date(self, mock_get):
        """Test sequential data request with explicit end date."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_sequential_data(1570000000, end_date=1571000000)
        self.assertTrue(result)

        call_args = mock_get.call_args
        params = call_args[1]["params"]
        self.assertEqual(params["published-min"], 1570000000)
        self.assertEqual(params["published-max"], 1571000000)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_sequential_data_failure(self, mock_get):
        """Test failed sequential data request."""
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.text = "Forbidden"
        mock_get.return_value = mock_response

        result = self.api.request_sequential_data(1570000000)
        self.assertFalse(result)


class TestSelfAccessApiRequestDateData(unittest.TestCase):
    """Test SelfAccessApi.request_date_data()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_date_data_success(self, mock_get):
        """Test successful date data request."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_date_data("2019-10-03")
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_date_data_sends_correct_params(self, mock_get):
        """Test that date data request sends correct date range params."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        self.api.request_date_data("2019-10-03")

        call_args = mock_get.call_args
        params = call_args[1]["params"]
        # published-min should be an epoch timestamp
        self.assertIn("published-min", params)
        self.assertIn("published-max", params)
        # End date should be start + 82800 (23 hours)
        self.assertEqual(params["published-max"], params["published-min"] + 82800)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_date_data_failure(self, mock_get):
        """Test failed date data request."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Error"
        mock_get.return_value = mock_response

        result = self.api.request_date_data("2019-10-03")
        self.assertFalse(result)


class TestSelfAccessApiRequestHistoricalData(unittest.TestCase):
    """Test SelfAccessApi.request_historical_data()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_historical_data_default(self, mock_get):
        """Test historical data request with default 730 days."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_historical_data()
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_historical_data_custom_days(self, mock_get):
        """Test historical data request with custom days."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        result = self.api.request_historical_data(days=30)
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_historical_data_with_end_date(self, mock_get):
        """Test historical data request with explicit end date."""
        mock_response = MagicMock()
        mock_response.status_code = 202
        mock_get.return_value = mock_response

        end = 1571000000
        result = self.api.request_historical_data(days=30, end_date=end)
        self.assertTrue(result)

        call_args = mock_get.call_args
        params = call_args[1]["params"]
        self.assertEqual(params["published-max"], end)
        self.assertEqual(params["published-min"], end - 86400 * 30)

    @patch("pgesmd_self_access.api.requests.get")
    def test_request_historical_data_failure(self, mock_get):
        """Test failed historical data request."""
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.text = "Forbidden"
        mock_get.return_value = mock_response

        result = self.api.request_historical_data()
        self.assertFalse(result)


class TestSelfAccessApiGetEspiData(unittest.TestCase):
    """Test SelfAccessApi.get_espi_data()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_espi_data_success(self, mock_get):
        """Test successful ESPI data retrieval."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<xml>espi data</xml>"
        mock_get.return_value = mock_response

        result = self.api.get_espi_data("http://api.pge.com/resource/123")
        self.assertEqual(result, "<xml>espi data</xml>")

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_espi_data_403_retry_succeeds(self, mock_get):
        """Test 403 error triggers token refresh and retry."""
        # First call: 403
        mock_response_403 = MagicMock()
        mock_response_403.status_code = 403
        mock_response_403.text = "Forbidden"

        # Second call (after token refresh): 200
        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        mock_response_200.text = "<xml>data</xml>"

        mock_get.side_effect = [mock_response_403, mock_response_200]

        with patch.object(self.api, "get_token", return_value="new-token"):
            self.api.get_espi_data("http://api.pge.com/resource/123")
            # Should have called get twice (original + retry)
            self.assertEqual(mock_get.call_count, 2)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_espi_data_403_retry_fails(self, mock_get):
        """Test 403 error after retry returns None."""
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.text = "Forbidden"
        mock_get.return_value = mock_response

        with patch.object(self.api, "get_token", return_value=None):
            result = self.api.get_espi_data("http://api.pge.com/resource/123")
            # get_token returns None, so retry should not happen
            self.assertIsNone(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_espi_data_other_error(self, mock_get):
        """Test non-200/403 error returns None."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Server Error"
        mock_get.return_value = mock_response

        result = self.api.get_espi_data("http://api.pge.com/resource/123")
        self.assertIsNone(result)


class TestSelfAccessApiGetServiceStatus(unittest.TestCase):
    """Test SelfAccessApi.get_service_status()."""

    def setUp(self):
        self.api = SelfAccessApi("55555", "cid", "csecret", "cert.crt", "key.key")
        self.api.access_token = "valid-token"
        self.api.access_token_exp = time.time() + 3600

    @patch("pgesmd_self_access.api.requests.get")
    def test_service_status_online(self, mock_get):
        """Test service status returns True when online."""
        xml_response = '<ServiceStatus xmlns="http://naesb.org/espi"><currentStatus>1</currentStatus></ServiceStatus>'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = xml_response
        mock_get.return_value = mock_response

        result = self.api.get_service_status()
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_service_status_offline(self, mock_get):
        """Test service status returns False when offline."""
        xml_response = '<ServiceStatus xmlns="http://naesb.org/espi"><currentStatus>0</currentStatus></ServiceStatus>'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = xml_response
        mock_get.return_value = mock_response

        result = self.api.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_service_status_no_response(self, mock_get):
        """Test service status returns False when no response."""
        mock_response = MagicMock()
        mock_response.__bool__ = lambda self: False
        mock_get.return_value = mock_response

        result = self.api.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_service_status_non_200(self, mock_get):
        """Test service status returns False for non-200 status."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.__bool__ = lambda self: True
        mock_response.text = "Error"
        mock_get.return_value = mock_response

        result = self.api.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_service_status_parse_error(self, mock_get):
        """Test service status returns False on XML parse error."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = "not valid xml <><>"
        mock_get.return_value = mock_response

        result = self.api.get_service_status()
        self.assertFalse(result)


class TestSelfAccessApiAuth(unittest.TestCase):
    """Test SelfAccessApi.auth() classmethod."""

    @patch("pgesmd_self_access.api.get_auth_file")
    def test_auth_with_default_path(self, mock_get_auth):
        """Test auth classmethod with default path."""
        mock_get_auth.return_value = (
            "55555", "client_id", "client_secret", "cert.crt", "key.key",
        )
        api = SelfAccessApi.auth()
        self.assertIsInstance(api, SelfAccessApi)
        self.assertEqual(api.third_party_id, "55555")
        mock_get_auth.assert_called_once()

    @patch("pgesmd_self_access.api.get_auth_file")
    def test_auth_with_custom_path(self, mock_get_auth):
        """Test auth classmethod with custom path."""
        mock_get_auth.return_value = (
            "12345", "cid", "cs", "c.crt", "k.key",
        )
        api = SelfAccessApi.auth(path="/custom/auth.json")
        self.assertIsInstance(api, SelfAccessApi)
        self.assertEqual(api.third_party_id, "12345")
        mock_get_auth.assert_called_once_with("/custom/auth.json")


class TestPgeRegisterInit(unittest.TestCase):
    """Test PgeRegister initialization."""

    def test_init_with_valid_auth(self):
        """Test PgeRegister init with valid auth method."""
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        register = PgeRegister(method=mock_auth)
        self.assertIsNotNone(register._api)
        self.assertIsNone(register.access_token)
        self.assertFalse(register.testing_completed)

    def test_init_with_invalid_auth_falls_back(self):
        """Test PgeRegister init falls back to CLI when auth returns None."""
        mock_auth = MagicMock(return_value=None)
        with patch.object(PgeRegister, "get_credentials", return_value=(
            "", "cli_id", "cli_secret", "cli_cert", "cli_key",
        )):
            register = PgeRegister(method=mock_auth)
            self.assertIsNotNone(register._api)

    def test_init_with_short_auth_tuple_falls_back(self):
        """Test PgeRegister init falls back when auth tuple is too short."""
        mock_auth = MagicMock(return_value=("only", "three", "values"))
        with patch.object(PgeRegister, "get_credentials", return_value=(
            "", "cli_id", "cli_secret", "cli_cert", "cli_key",
        )):
            register = PgeRegister(method=mock_auth)
            self.assertIsNotNone(register._api)


class TestPgeRegisterGetToken(unittest.TestCase):
    """Test PgeRegister.get_token()."""

    def setUp(self):
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        self.register = PgeRegister(method=mock_auth)

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_success(self, mock_post):
        """Test successful token retrieval in PgeRegister."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = json.dumps({
            "client_access_token": "test-token",
            "expires_in": "3600",
        })
        mock_post.return_value = mock_response

        self.register.get_token()
        self.assertEqual(self.register.access_token, "test-token")
        # Verify test URI is used
        self.assertEqual(
            self.register._api.token_uri,
            "https://api.pge.com/datacustodian/test/oauth/v2/token",
        )

    @patch("pgesmd_self_access.api.requests.post")
    def test_get_token_failure(self, mock_post):
        """Test failed token retrieval in PgeRegister."""
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_post.return_value = mock_response

        self.register.get_token()
        self.assertIsNone(self.register.access_token)


class TestPgeRegisterGetServiceStatus(unittest.TestCase):
    """Test PgeRegister.get_service_status()."""

    def setUp(self):
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        self.register = PgeRegister(method=mock_auth)
        self.register.access_token = "test-token"

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_service_status_online(self, mock_get):
        """Test service status online."""
        xml = '<ServiceStatus xmlns="http://naesb.org/espi"><currentStatus>1</currentStatus></ServiceStatus>'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = xml
        mock_get.return_value = mock_response

        result = self.register.get_service_status()
        self.assertTrue(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_service_status_offline(self, mock_get):
        """Test service status offline."""
        xml = '<ServiceStatus xmlns="http://naesb.org/espi"><currentStatus>0</currentStatus></ServiceStatus>'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = xml
        mock_get.return_value = mock_response

        result = self.register.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_service_status_no_response(self, mock_get):
        """Test service status with no response."""
        mock_response = MagicMock()
        mock_response.__bool__ = lambda self: False
        mock_get.return_value = mock_response

        result = self.register.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_service_status_error_status(self, mock_get):
        """Test service status with error HTTP status."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.__bool__ = lambda self: True
        mock_response.text = "Server Error"
        mock_get.return_value = mock_response

        result = self.register.get_service_status()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_service_status_parse_error(self, mock_get):
        """Test service status with XML parse error."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = "not xml"
        mock_get.return_value = mock_response

        result = self.register.get_service_status()
        self.assertFalse(result)


class TestPgeRegisterGetSampleData(unittest.TestCase):
    """Test PgeRegister.get_sample_data()."""

    def setUp(self):
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        self.register = PgeRegister(method=mock_auth)
        self.register.access_token = "test-token"

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_sample_data_no_response(self, mock_get):
        """Test sample data with no response."""
        mock_response = MagicMock()
        mock_response.__bool__ = lambda self: False
        mock_get.return_value = mock_response

        result = self.register.get_sample_data()
        self.assertFalse(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_sample_data_error_status(self, mock_get):
        """Test sample data with error status."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.__bool__ = lambda self: True
        mock_response.text = "Error"
        mock_get.return_value = mock_response

        result = self.register.get_sample_data()
        self.assertFalse(result)
        self.assertFalse(self.register.testing_completed)


class TestPgeRegisterGetThirdPartyId(unittest.TestCase):
    """Test PgeRegister.get_third_party_id()."""

    def setUp(self):
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        self.register = PgeRegister(method=mock_auth)
        self.register.access_token = "test-token"

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_third_party_id_success(self, mock_get):
        """Test successful third party ID retrieval."""
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<feed xmlns="http://www.w3.org/2005/Atom" '
            'xmlns:espi="http://naesb.org/espi">'
            '<entry><content>'
            '<espi:Authorization>'
            '<espi:resourceURI>'
            'https://api.pge.com/GreenButtonConnect/espi/1_1/resource/Batch/Bulk/99999'
            '</espi:resourceURI>'
            '</espi:Authorization>'
            '</content></entry></feed>'
        )
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.__bool__ = lambda self: True
        mock_response.text = xml
        mock_get.return_value = mock_response

        result = self.register.get_third_party_id()
        self.assertEqual(result, "99999")

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_third_party_id_no_response(self, mock_get):
        """Test third party ID with no response."""
        mock_response = MagicMock()
        mock_response.__bool__ = lambda self: False
        mock_response.status_code = 0
        mock_response.text = ""
        mock_get.return_value = mock_response

        result = self.register.get_third_party_id()
        self.assertIsNone(result)

    @patch("pgesmd_self_access.api.requests.get")
    def test_get_third_party_id_error_status(self, mock_get):
        """Test third party ID with error status."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.__bool__ = lambda self: True
        mock_response.text = "Error"
        mock_get.return_value = mock_response

        result = self.register.get_third_party_id()
        self.assertIsNone(result)


class TestPgeRegisterCompleteTesting(unittest.TestCase):
    """Test PgeRegister.complete_testing()."""

    def setUp(self):
        mock_auth = MagicMock(
            return_value=("55555", "cid", "csecret", "cert.crt", "key.key")
        )
        self.register = PgeRegister(method=mock_auth)

    def test_complete_testing_stops_if_no_token(self):
        """Test complete_testing stops if token retrieval fails."""
        with patch.object(self.register, "get_token") as mock_get_token:
            mock_get_token.side_effect = lambda: setattr(self.register, "access_token", None)
            self.register.complete_testing()
            # Should not proceed past token step
            self.assertIsNone(self.register.access_token)

    def test_complete_testing_stops_if_service_offline(self):
        """Test complete_testing stops if service status is offline."""
        with patch.object(self.register, "get_token") as mock_get_token:
            mock_get_token.side_effect = lambda: setattr(self.register, "access_token", "token")
            with patch.object(self.register, "get_service_status", return_value=False):
                self.register.complete_testing()

    def test_complete_testing_stops_if_sample_data_fails(self):
        """Test complete_testing stops if sample data request fails."""
        with patch.object(self.register, "get_token") as mock_get_token:
            mock_get_token.side_effect = lambda: setattr(self.register, "access_token", "token")
            with patch.object(self.register, "get_service_status", return_value=True):
                with patch.object(self.register, "get_sample_data", return_value=False):
                    self.register.complete_testing()

    def test_complete_testing_full_success(self):
        """Test complete_testing full success flow."""
        with patch.object(self.register, "get_token") as mock_get_token:
            mock_get_token.side_effect = lambda: setattr(self.register, "access_token", "token")
            with patch.object(self.register, "get_service_status", return_value=True):
                with patch.object(self.register, "get_sample_data", return_value=True):
                    with patch.object(self.register, "get_third_party_id", return_value="12345"):
                        self.register.complete_testing()


if __name__ == "__main__":
    unittest.main()
