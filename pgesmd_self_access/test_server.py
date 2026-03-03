"""Tests for pgesmd.server - PgePostHandler and SelfAccessServer."""

import unittest
import os
import io
import ssl
from unittest.mock import patch, MagicMock, PropertyMock
from http.server import BaseHTTPRequestHandler, HTTPServer
from xml.etree import cElementTree as ET

from .server import PgePostHandler, SelfAccessServer


class TestPgePostHandlerTestPath(unittest.TestCase):
    """Test PgePostHandler POST to /test path."""

    def _make_handler(self, path, body=b"", content_length=None):
        """Create a mock PgePostHandler for testing."""
        handler = PgePostHandler.__new__(PgePostHandler)
        handler.path = path
        handler.headers = {
            "Content-Length": str(content_length if content_length is not None else len(body))
        }
        handler.rfile = io.BytesIO(body)
        handler.wfile = io.BytesIO()
        handler.requestline = "POST / HTTP/1.1"
        handler.request_version = "HTTP/1.1"
        handler.client_address = ("127.0.0.1", 12345)
        # Mock the response methods
        handler.send_response = MagicMock()
        handler.send_header = MagicMock()
        handler.end_headers = MagicMock()
        handler.log_request = MagicMock()
        handler.address_string = MagicMock(return_value="127.0.0.1")
        return handler

    def test_post_to_test_path(self):
        """Test that POST to /test returns 200."""
        handler = self._make_handler("/test")
        handler.do_POST()
        handler.send_response.assert_called_with(200)
        handler.end_headers.assert_called()

    def test_post_to_unknown_path(self):
        """Test that POST to unknown path does nothing."""
        handler = self._make_handler("/unknown")
        handler.do_POST()
        handler.send_response.assert_not_called()

    def test_post_to_pgesmd_with_valid_xml(self):
        """Test POST to /pgesmd with valid XML notification."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"
        mock_api.get_espi_data.return_value = "<xml>espi data</xml>"

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = None
        PgePostHandler.to_db = None

        xml_body = (
            b'<ns0:BatchList xmlns:ns0="http://naesb.org/espi">'
            b'<ns0:resource>https://api.pge.com/resource/123</ns0:resource>'
            b'</ns0:BatchList>'
        )
        handler = self._make_handler("/pgesmd", body=xml_body)
        handler.do_POST()

        handler.send_response.assert_called_with(200)
        mock_api.get_espi_data.assert_called_once_with(
            "https://api.pge.com/resource/123"
        )

    def test_post_to_pgesmd_with_save_file(self):
        """Test POST to /pgesmd triggers save_file callback."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"
        mock_api.get_espi_data.return_value = "<xml>espi data</xml>"

        mock_save = MagicMock(return_value="/path/to/saved.xml")

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = mock_save
        PgePostHandler.filename = "test_file"
        PgePostHandler.to_db = None

        xml_body = (
            b'<ns0:BatchList xmlns:ns0="http://naesb.org/espi">'
            b'<ns0:resource>https://api.pge.com/resource/123</ns0:resource>'
            b'</ns0:BatchList>'
        )
        handler = self._make_handler("/pgesmd", body=xml_body)
        handler.do_POST()

        mock_save.assert_called_once_with("<xml>espi data</xml>", filename="test_file")

    def test_post_to_pgesmd_with_save_file_returns_none(self):
        """Test POST to /pgesmd when save_file returns None (error)."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"
        mock_api.get_espi_data.return_value = "<xml>data</xml>"

        mock_save = MagicMock(return_value=None)

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = mock_save
        PgePostHandler.filename = None
        PgePostHandler.to_db = None

        xml_body = (
            b'<ns0:BatchList xmlns:ns0="http://naesb.org/espi">'
            b'<ns0:resource>https://api.pge.com/resource/123</ns0:resource>'
            b'</ns0:BatchList>'
        )
        handler = self._make_handler("/pgesmd", body=xml_body)
        handler.do_POST()

        mock_save.assert_called_once()

    def test_post_to_pgesmd_with_invalid_xml(self):
        """Test POST to /pgesmd with unparseable XML body."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = None
        PgePostHandler.to_db = None

        handler = self._make_handler("/pgesmd", body=b"not xml at all <><>")
        handler.do_POST()

        # Should not call get_espi_data since XML parsing failed
        mock_api.get_espi_data.assert_not_called()

    def test_post_to_pgesmd_with_wrong_uri(self):
        """Test POST to /pgesmd with resource URI not matching utility_uri."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = None
        PgePostHandler.to_db = None

        xml_body = (
            b'<ns0:BatchList xmlns:ns0="http://naesb.org/espi">'
            b'<ns0:resource>https://evil.com/resource/123</ns0:resource>'
            b'</ns0:BatchList>'
        )
        handler = self._make_handler("/pgesmd", body=xml_body)
        handler.do_POST()

        # Should not call get_espi_data since URI doesn't match
        mock_api.get_espi_data.assert_not_called()

    def test_post_to_pgesmd_with_to_db_set(self):
        """Test POST to /pgesmd with to_db flag set (not implemented)."""
        mock_api = MagicMock()
        mock_api.utility_uri = "https://api.pge.com"
        mock_api.get_espi_data.return_value = "<xml>data</xml>"

        PgePostHandler.api = mock_api
        PgePostHandler.save_file = None
        PgePostHandler.to_db = True

        xml_body = (
            b'<ns0:BatchList xmlns:ns0="http://naesb.org/espi">'
            b'<ns0:resource>https://api.pge.com/resource/123</ns0:resource>'
            b'</ns0:BatchList>'
        )
        handler = self._make_handler("/pgesmd", body=xml_body)
        # Should not raise even though db is not implemented
        handler.do_POST()

    def test_class_attributes_default_none(self):
        """Test that PgePostHandler class attributes are None by default."""
        # Reset class attributes
        PgePostHandler.api = None
        PgePostHandler.save_file = None
        PgePostHandler.filename = None
        PgePostHandler.to_db = None

        self.assertIsNone(PgePostHandler.api)
        self.assertIsNone(PgePostHandler.save_file)
        self.assertIsNone(PgePostHandler.filename)
        self.assertIsNone(PgePostHandler.to_db)


class TestSelfAccessServerInit(unittest.TestCase):
    """Test SelfAccessServer initialization."""

    @patch("pgesmd_self_access.server.ssl")
    @patch("pgesmd_self_access.server.HTTPServer")
    def test_server_init_sets_handler_attributes(self, mock_server_cls, mock_ssl):
        """Test that server init sets PgePostHandler class attributes."""
        mock_api = MagicMock()
        mock_api.cert = ("cert.crt", "key.key")
        mock_save = MagicMock()

        mock_server = MagicMock()
        mock_server_cls.return_value = mock_server

        SelfAccessServer(
            mock_api,
            save_file=mock_save,
            filename="test",
            to_db=True,
            close_after=True,
        )

        self.assertEqual(PgePostHandler.api, mock_api)
        self.assertEqual(PgePostHandler.save_file, mock_save)
        self.assertEqual(PgePostHandler.filename, "test")
        self.assertTrue(PgePostHandler.to_db)

    @patch("pgesmd_self_access.server.ssl")
    @patch("pgesmd_self_access.server.HTTPServer")
    def test_server_close_after_true(self, mock_server_cls, mock_ssl):
        """Test server with close_after=True calls handle_request."""
        mock_api = MagicMock()
        mock_api.cert = ("cert.crt", "key.key")
        mock_server = MagicMock()
        mock_server_cls.return_value = mock_server

        SelfAccessServer(mock_api, close_after=True)

        mock_server.handle_request.assert_called_once()
        mock_server.serve_forever.assert_not_called()

    @patch("pgesmd_self_access.server.ssl")
    @patch("pgesmd_self_access.server.HTTPServer")
    def test_server_close_after_false(self, mock_server_cls, mock_ssl):
        """Test server with close_after=False calls serve_forever."""
        mock_api = MagicMock()
        mock_api.cert = ("cert.crt", "key.key")
        mock_server = MagicMock()
        mock_server_cls.return_value = mock_server

        SelfAccessServer(mock_api, close_after=False)

        mock_server.serve_forever.assert_called_once()
        mock_server.handle_request.assert_not_called()

    @patch("pgesmd_self_access.server.ssl")
    @patch("pgesmd_self_access.server.HTTPServer")
    def test_server_binds_to_port_7999(self, mock_server_cls, mock_ssl):
        """Test server binds to port 7999."""
        mock_api = MagicMock()
        mock_api.cert = ("cert.crt", "key.key")
        mock_server = MagicMock()
        mock_server_cls.return_value = mock_server

        SelfAccessServer(mock_api, close_after=True)

        mock_server_cls.assert_called_once_with(("", 7999), PgePostHandler)

    @patch("pgesmd_self_access.server.ssl")
    @patch("pgesmd_self_access.server.HTTPServer")
    def test_server_wraps_socket_with_ssl(self, mock_server_cls, mock_ssl):
        """Test server wraps socket with SSL using API cert."""
        mock_api = MagicMock()
        mock_api.cert = ("/path/cert.crt", "/path/key.key")
        mock_server = MagicMock()
        original_socket = mock_server.socket
        mock_server_cls.return_value = mock_server

        SelfAccessServer(mock_api, close_after=True)

        mock_ssl.wrap_socket.assert_called_once_with(
            original_socket,
            certfile="/path/cert.crt",
            keyfile="/path/key.key",
            server_side=True,
        )


if __name__ == "__main__":
    unittest.main()
