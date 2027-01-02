import unittest
import urllib.error
from unittest import mock

from shortlist import net


class UnreachableSiteTest(unittest.TestCase):
    def test_gives_up_on_a_site_that_never_connects(self):
        down = urllib.error.URLError("Tunnel connection failed: 403 Forbidden")
        with (
            mock.patch.dict(net._unreachable, clear=True),
            mock.patch.object(net.time, "sleep"),
            mock.patch.object(net.urllib.request, "urlopen", side_effect=down) as opened,
        ):
            for _ in range(20):
                with self.assertRaisesRegex(net.FetchError, "^could not connect$"):
                    net.fetch("https://down.example.com/jobs")
        self.assertEqual(opened.call_count, net.GIVE_UP_AFTER)


if __name__ == "__main__":
    unittest.main()
