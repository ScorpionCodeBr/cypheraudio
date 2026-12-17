"""Lock-screen / headset controls (Media Session) in both players.

Static contract checks, in the style of test_sleep_timer.py: both the
installable web player and the shelf site register the same action
handlers, publish metadata and position state, and guard every call so
a browser without Media Session keeps working. Behaviour itself is
exercised by running the real app.js files in a Node harness during
maintenance rounds.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACTIONS = ["play", "pause", "stop", "seekbackward", "seekforward",
           "seekto", "previoustrack", "nexttrack"]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class TestMediaSessionBothPlayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = read("web", "app.js")
        cls.site = read("site", "app.js")

    def test_same_handlers_registered(self):
        for js in (self.web, self.site):
            for action in ACTIONS:
                self.assertIn(f'on("{action}"', js, action)

    def test_guarded_when_unsupported(self):
        for js in (self.web, self.site):
            self.assertIn('"mediaSession" in navigator', js)
            self.assertIn('typeof MediaMetadata !== "undefined"', js)
            self.assertIn("try { ms.setActionHandler(action, handler); }",
                          js)

    def test_metadata_and_position_state(self):
        for js in (self.web, self.site):
            self.assertIn("new MediaMetadata(", js)
            self.assertIn('"CypherAudio VOX"', js)
            self.assertIn("ms.setPositionState({", js)
            self.assertIn("ms.playbackState =", js)

    def test_seek_offsets_match_in_page_buttons(self):
        # Web player buttons skip -15s/+30s; site arrows skip +-15s.
        self.assertIn("details.seekOffset) || 15", self.web)
        self.assertIn("details.seekOffset) || 30", self.web)
        self.assertEqual(self.site.count("details.seekOffset) || 15"), 2)

    def test_web_metadata_names_work_and_chapter(self):
        self.assertIn("title: els.workTitle.textContent", self.web)
        self.assertIn("updateMediaMetadata();", self.web)
        # Artwork only when served: the single-file player must not
        # point at icon files that are not next to it.
        self.assertIn('window.location.protocol !== "file:"', self.web)

    def test_site_metadata_names_track_and_composer(self):
        # Shelf track or network work: the lock screen names what
        # is actually playing, never the previous shelf track.
        self.assertIn("title: netPlay ? netPlay.title : title(t)",
                      self.site)
        self.assertIn("t.composer + (performer(t)", self.site)
        self.assertIn("netPlay.author", self.site)

    def test_single_file_player_carries_it(self):
        single = read("packaging", "VOX.html")
        self.assertIn("initMediaSession();", single)
        self.assertIn('on("nexttrack"', single)


if __name__ == "__main__":
    unittest.main()
