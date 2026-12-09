"""Tests for loading the canonical PDS products config."""
import os
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock
from unittest.mock import patch

from lasso.issues.issues.utils import get_ignored_repos
from lasso.issues.issues.utils import load_products_config
from lasso.issues.issues.utils import PRODUCTS_CONFIG_URL
from lasso.issues.issues.utils import ProductsConfigError

VALID_YAML = """
products:
  keep:
    repositories:
      - good-repo
  skip:
    ignore: true
    repositories:
      - bad-repo
"""


def _fake_response(text):
    resp = MagicMock()
    resp.read.return_value = text.encode("utf-8")
    resp.__enter__.return_value = resp
    return resp


class LoadProductsConfigTest(unittest.TestCase):
    """Tests for load_products_config."""

    def test_fetches_canonical_url_by_default(self):
        with patch("urllib.request.urlopen", return_value=_fake_response(VALID_YAML)) as urlopen:
            config = load_products_config()
        self.assertEqual(urlopen.call_args[0][0], PRODUCTS_CONFIG_URL)
        self.assertEqual(get_ignored_repos(config), {"bad-repo"})

    def test_ignores_config_in_working_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "conf"))
            with open(os.path.join(tmpdir, "conf", "pds-products.yaml"), "w") as fh:
                fh.write("products:\n  local:\n    ignore: true\n    repositories: [local-repo]\n")
            cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                with patch("urllib.request.urlopen", return_value=_fake_response(VALID_YAML)):
                    config = load_products_config()
            finally:
                os.chdir(cwd)
        self.assertEqual(get_ignored_repos(config), {"bad-repo"})

    def test_explicit_path_is_used(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "custom.yaml")
            with open(path, "w") as fh:
                fh.write(VALID_YAML)
            with patch("urllib.request.urlopen") as urlopen:
                config = load_products_config(config_path=path)
            urlopen.assert_not_called()
        self.assertEqual(get_ignored_repos(config), {"bad-repo"})

    def test_missing_explicit_path_raises(self):
        with self.assertRaises(ProductsConfigError):
            load_products_config(config_path="/nonexistent/pds-products.yaml")

    def test_fetch_failure_raises(self):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(ProductsConfigError):
                load_products_config()

    def test_invalid_yaml_raises(self):
        with patch("urllib.request.urlopen", return_value=_fake_response("products: [unclosed")):
            with self.assertRaises(ProductsConfigError):
                load_products_config()

    def test_missing_products_key_raises(self):
        with patch("urllib.request.urlopen", return_value=_fake_response("other: 1\n")):
            with self.assertRaises(ProductsConfigError):
                load_products_config()


if __name__ == "__main__":
    unittest.main()
