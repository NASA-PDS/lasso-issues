"""Tests for loading the canonical PDS products config."""
import os
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock
from unittest.mock import patch

from lasso.issues.issues.RstRddReport import RstRddReport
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

    def test_invalid_product_mappings_raise_for_both_sources(self):
        for content in ("products: []", "products: null", "products:\n  bad: null",
                        "products:\n  bad: []", "products:\n  bad: value"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmpdir:
                path = os.path.join(tmpdir, "custom.yaml")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(content)
                with self.assertRaises(ProductsConfigError):
                    load_products_config(config_path=path)
                with patch("urllib.request.urlopen", return_value=_fake_response(content)):
                    with self.assertRaises(ProductsConfigError):
                        load_products_config()

    def test_invalid_repositories_raise_for_both_sources(self):
        for content in (
            "products:\n  bad:\n    repositories: null",
            "products:\n  bad:\n    repositories: some-repo",
            "products:\n  bad:\n    repositories: {a: b}",
            "products:\n  bad:\n    repositories: [ok, 1]",
            "products:\n  bad:\n    repositories: [ok, null]",
        ):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmpdir:
                path = os.path.join(tmpdir, "custom.yaml")
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(content)
                with self.assertRaises(ProductsConfigError):
                    load_products_config(config_path=path)
                with patch("urllib.request.urlopen", return_value=_fake_response(content)):
                    with self.assertRaises(ProductsConfigError):
                        load_products_config()

    def test_non_boolean_ignore_raises(self):
        for value in ('"false"', '"true"', "null", "1", "[]"):
            content = f"products:\n  bad:\n    ignore: {value}\n    repositories: [r]"
            with self.subTest(value=value):
                with patch("urllib.request.urlopen", return_value=_fake_response(content)):
                    with self.assertRaises(ProductsConfigError):
                        load_products_config()

    def test_boolean_ignore_is_valid(self):
        for value in ("true", "false"):
            content = f"products:\n  p:\n    ignore: {value}\n    repositories: [r]"
            with self.subTest(value=value):
                with patch("urllib.request.urlopen", return_value=_fake_response(content)):
                    self.assertEqual(get_ignored_repos(load_products_config()), {"r"} if value == "true" else set())

    def test_missing_or_empty_repositories_is_valid(self):
        for content in ("products:\n  p: {}", "products:\n  p:\n    repositories: []"):
            with self.subTest(content=content):
                with patch("urllib.request.urlopen", return_value=_fake_response(content)):
                    self.assertEqual(get_ignored_repos(load_products_config()), set())

    def test_empty_products_mapping_is_valid(self):
        with patch("urllib.request.urlopen", return_value=_fake_response("products: {}")):
            self.assertEqual(load_products_config(), {"products": {}})

    def test_invalid_utf8_raises_for_both_sources(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "custom.yaml")
            with open(path, "wb") as fh:
                fh.write(b"\xff")
            with self.assertRaises(ProductsConfigError):
                load_products_config(config_path=path)

        response = _fake_response("")
        response.read.return_value = b"\xff"
        with patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(ProductsConfigError):
                load_products_config()


class ReportProductsConfigTest(unittest.TestCase):
    """Tests for reuse of the products config in RDD reports."""

    def test_report_loads_config_once(self):
        config = {
            "products": {
                "keep": {"repositories": ["good-repo"]},
                "skip": {"ignore": True, "repositories": ["bad-repo"]},
            },
        }
        for group_by_component in (False, True):
            with self.subTest(group_by_component=group_by_component):
                with patch("lasso.issues.issues.RstRddReport.load_products_config", return_value=config) as load:
                    with patch("lasso.issues.issues.RstRddReport.GithubConnection.get_connection"):
                        with patch("lasso.issues.issues.RstRddReport.RstClothReferenceable"):
                            with patch("builtins.open"):
                                report = RstRddReport("NASA-PDS", build="B1", group_by_component=group_by_component)
                load.assert_called_once_with()
                self.assertEqual(report._ignored_repos, {"bad-repo"})
                expected = {"good-repo": ("keep", config["products"]["keep"])} if group_by_component else {}
                self.assertEqual(report._repo_to_product, expected)


if __name__ == "__main__":
    unittest.main()
