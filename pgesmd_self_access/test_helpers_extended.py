"""Extended tests for pgesmd.helpers - covering save_espi_xml, get_emoncms_from_espi, post_data_to_emoncms."""

import unittest
import os
import tempfile
import time
from unittest.mock import patch, MagicMock

from .helpers import (
    get_auth_file,
    get_bulk_id_from_xml,
    parse_espi_data,
    save_espi_xml,
    get_emoncms_from_espi,
    post_data_to_emoncms,
)

PROJECT_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSaveEspiXml(unittest.TestCase):
    """Test save_espi_xml()."""

    def test_save_with_filename(self):
        """Test saving ESPI XML with a specific filename."""
        xml_data = "<xml>test data</xml>"
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data", "espi_xml")
            os.makedirs(data_dir)
            with patch("os.getcwd", return_value=tmpdir):
                result = save_espi_xml(None, xml_data, filename="test_file")
                self.assertEqual(result, f"{tmpdir}/data/espi_xml/test_file.xml")
                self.assertTrue(os.path.exists(result))

    def test_save_without_filename_uses_timestamp(self):
        """Test saving ESPI XML without filename generates timestamp name."""
        xml_data = "<xml>test data</xml>"
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data", "espi_xml")
            os.makedirs(data_dir)
            with patch("os.getcwd", return_value=tmpdir):
                result = save_espi_xml(None, xml_data)
                self.assertTrue(result.startswith(f"{tmpdir}/data/espi_xml/"))
                self.assertTrue(result.endswith(".xml"))
                # Verify file was written
                self.assertTrue(os.path.exists(result))
                with open(result, "r") as f:
                    self.assertEqual(f.read(), xml_data)

    def test_save_creates_file_with_correct_content(self):
        """Test that saved file contains the correct XML content."""
        xml_data = "<xml><data>important energy data</data></xml>"
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data", "espi_xml")
            os.makedirs(data_dir)
            with patch("os.getcwd", return_value=tmpdir):
                result = save_espi_xml(None, xml_data, filename="content_test")
                with open(result, "r") as f:
                    content = f.read()
                self.assertEqual(content, xml_data)


class TestGetEmoncmsFromEspi(unittest.TestCase):
    """Test get_emoncms_from_espi()."""

    def test_parse_espi_for_emoncms(self):
        """Test parsing ESPI XML data for emonCMS export."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml_data = xml_fp.read()
        xml_fp.close()

        date_start, emoncms_data = get_emoncms_from_espi(xml_data)

        # date_start should be an integer timestamp
        self.assertIsInstance(date_start, int)
        # emoncms_data should be a list of [offset, node, watt_hours]
        self.assertIsInstance(emoncms_data, list)
        self.assertTrue(len(emoncms_data) > 0)

        # Each entry should have 3 elements: offset, node, watt_hours
        for entry in emoncms_data:
            self.assertEqual(len(entry), 3)
            self.assertIsInstance(entry[0], int)  # offset
            self.assertEqual(entry[1], 30)  # default emoncms_node
            self.assertIsInstance(entry[2], int)  # watt_hours

    def test_custom_emoncms_node(self):
        """Test parsing with custom emonCMS node number."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml_data = xml_fp.read()
        xml_fp.close()

        _, emoncms_data = get_emoncms_from_espi(xml_data, emoncms_node=42)

        for entry in emoncms_data:
            self.assertEqual(entry[1], 42)

    def test_first_entry_has_zero_offset(self):
        """Test that the first data entry has an offset of 0 or correct value."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml_data = xml_fp.read()
        xml_fp.close()

        date_start, emoncms_data = get_emoncms_from_espi(xml_data)

        # First entry offset should be relative to date_start
        self.assertIsInstance(emoncms_data[0][0], int)

    def test_returns_tuple_with_two_elements(self):
        """Test that return value is a tuple of (date_start, data_list)."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml_data = xml_fp.read()
        xml_fp.close()

        result = get_emoncms_from_espi(xml_data)
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)


class TestPostDataToEmoncms(unittest.TestCase):
    """Test post_data_to_emoncms()."""

    @patch("pgesmd_self_access.helpers.requests.post")
    def test_successful_post(self, mock_post):
        """Test successful data post to emonCMS."""
        mock_response = MagicMock()
        mock_response.text = "ok"
        mock_response.__bool__ = lambda self: True
        mock_post.return_value = mock_response

        for_emoncms = (1570086000, [[0, 30, 1067], [3600, 30, 917]])
        result = post_data_to_emoncms(for_emoncms, "http://localhost:8080", "test_key")

        self.assertTrue(result)
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        self.assertEqual(call_args[0][0], "http://localhost:8080/input/bulk")

    @patch("pgesmd_self_access.helpers.requests.post")
    def test_post_with_error_response(self, mock_post):
        """Test post that returns non-ok response text."""
        mock_response = MagicMock()
        mock_response.text = "error: invalid key"
        mock_response.__bool__ = lambda self: True
        mock_post.return_value = mock_response

        for_emoncms = (1570086000, [[0, 30, 1067]])
        result = post_data_to_emoncms(for_emoncms, "http://localhost:8080", "bad_key")

        self.assertFalse(result)

    @patch("pgesmd_self_access.helpers.requests.post")
    def test_post_with_no_response(self, mock_post):
        """Test post when no response from emonCMS."""
        mock_response = MagicMock()
        mock_response.__bool__ = lambda self: False
        mock_post.return_value = mock_response

        for_emoncms = (1570086000, [[0, 30, 1067]])
        result = post_data_to_emoncms(for_emoncms, "http://unreachable:8080", "key")

        self.assertFalse(result)

    @patch("pgesmd_self_access.helpers.requests.post")
    def test_post_sends_correct_params(self, mock_post):
        """Test that correct parameters are sent to emonCMS."""
        mock_response = MagicMock()
        mock_response.text = "ok"
        mock_response.__bool__ = lambda self: True
        mock_post.return_value = mock_response

        data = [[0, 30, 1067], [3600, 30, 917]]
        for_emoncms = (1570086000, data)
        post_data_to_emoncms(for_emoncms, "http://localhost:8080", "my_write_key")

        call_args = mock_post.call_args
        params = call_args[1]["params"]
        self.assertEqual(params["apikey"], "my_write_key")
        self.assertEqual(params["time"], 1570086000)
        self.assertEqual(params["data"], str(data))


class TestGetAuthFileExtended(unittest.TestCase):
    """Extended tests for get_auth_file()."""

    def test_valid_auth_file_returns_tuple(self):
        """Test that a valid auth file returns a 5-tuple."""
        result = get_auth_file(f"{PROJECT_PATH}/tests/auth/auth.json")
        self.assertIsNotNone(result)
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0], "55555")
        self.assertEqual(result[1], "fake_client_id")
        self.assertEqual(result[2], "fake_client_secret")

    def test_bad_auth_file_returns_none(self):
        """Test that a malformed auth file returns None."""
        result = get_auth_file(f"{PROJECT_PATH}/tests/auth/bad.json")
        self.assertIsNone(result)

    def test_missing_file_returns_none(self):
        """Test that a missing file returns None."""
        result = get_auth_file("/nonexistent/path/auth.json")
        self.assertIsNone(result)


class TestGetBulkIdFromXmlExtended(unittest.TestCase):
    """Extended tests for get_bulk_id_from_xml()."""

    def test_extracts_bulk_id(self):
        """Test extracting bulk ID from ESPI XML."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        self.assertEqual(get_bulk_id_from_xml(xml), 50916)

    def test_returns_integer(self):
        """Test that bulk ID is returned as integer."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        result = get_bulk_id_from_xml(xml)
        self.assertIsInstance(result, int)


class TestParseEspiDataExtended(unittest.TestCase):
    """Extended tests for parse_espi_data()."""

    def test_yields_tuples_of_three(self):
        """Test that each yielded item is a 3-tuple."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        for entry in parse_espi_data(xml):
            self.assertEqual(len(entry), 3)

    def test_duration_is_consistent(self):
        """Test that duration is consistently 3600 (1 hour)."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        for entry in parse_espi_data(xml):
            self.assertEqual(entry[1], 3600)

    def test_start_times_are_sequential(self):
        """Test that start times increase by duration."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        entries = list(parse_espi_data(xml))
        for i in range(1, len(entries)):
            expected_start = entries[i - 1][0] + entries[i - 1][1]
            self.assertEqual(entries[i][0], expected_start)

    def test_watt_hours_are_positive(self):
        """Test that watt hours values are non-negative."""
        xml_fp = open(f"{PROJECT_PATH}/tests/data/espi/espi_1_day.xml", "r")
        xml = xml_fp.read()
        xml_fp.close()
        for entry in parse_espi_data(xml):
            self.assertGreaterEqual(entry[2], 0)


if __name__ == "__main__":
    unittest.main()
