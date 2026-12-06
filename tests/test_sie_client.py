"""The SIE client passes SIE_REMOTE through as remote=, and nothing extra when it is unset. No network."""
import os
import unittest
from pathlib import Path
from unittest import mock

from billkul import sie


class FakeClient:
    """Records the keyword arguments it was built with."""

    def __init__(self, **kwargs):
        self.kwargs = kwargs


class SieClientRemoteTest(unittest.TestCase):
    def _build(self, **env):
        base = {"SIE_API_KEY": "test-key", "SIE_BASE_URL": "", "SIE_REMOTE": ""}
        base.update(env)
        sie._local.__dict__.pop("c", None)
        with mock.patch.dict(os.environ, base), \
                mock.patch.object(sie, "SIEClient", FakeClient), \
                mock.patch.object(sie, "_env_file", return_value=Path("missing.env")), \
                mock.patch.object(sie, "load_dotenv", return_value=False):
            if env.get("SIE_REMOTE") is None:
                os.environ.pop("SIE_REMOTE", None)
            c = sie.client()
        sie._local.__dict__.pop("c", None)
        return c

    def tearDown(self):
        sie._local.__dict__.pop("c", None)

    def test_forbid_is_passed(self):
        self.assertEqual(self._build(SIE_REMOTE="forbid").kwargs["remote"], "forbid")

    def test_unset_passes_no_remote(self):
        os.environ.pop("SIE_REMOTE", None)
        sie._local.__dict__.pop("c", None)
        with mock.patch.dict(os.environ, {"SIE_API_KEY": "test-key"}), \
                mock.patch.object(sie, "SIEClient", FakeClient), \
                mock.patch.object(sie, "_env_file", return_value=Path("missing.env")), \
                mock.patch.object(sie, "load_dotenv", return_value=False):
            os.environ.pop("SIE_REMOTE", None)
            c = sie.client()
        self.assertNotIn("remote", c.kwargs)

    def test_empty_passes_no_remote(self):
        self.assertNotIn("remote", self._build(SIE_REMOTE="  ").kwargs)


if __name__ == "__main__":
    unittest.main()
