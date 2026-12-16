"""Tests for cypheraudio.transcript (searchable transcript, jump-to-minute).

Expected times below are computed by hand from the fixtures (for
example 01:02:05.000 is 3600 + 120 + 5 = 3725 seconds), never by
calling the code under test.
"""

import math
import unittest

from cypheraudio.transcript import (
    Cue,
    coverage_seconds,
    cue_at,
    format_timestamp,
    parse_srt,
    parse_vtt,
    search,
    word_count,
)

VTT_FIXTURE = """\
WEBVTT - Aula de história do Brasil
Kind: captions
Language: pt-BR

NOTE
Transcrição revisada pela comunidade.
Não apagar este comentário.

intro-1
00:00:04.500 --> 00:00:09.000 align:start position:0%
<v Maria Silva>Bom dia! Hoje vamos falar do coração do Brasil.</v>

00:09.250 --> 00:14.000
<v João>O conhecimento <b>não</b> pode ser calado
por ninguém, em lugar nenhum.</v>

capitulo-final
01:02:05.000 --> 01:02:11.500 line:90%
<v Maria Silva>Então guardem esta lição &amp; compartilhem.</v>
"""

SRT_FIXTURE = """\
1
00:00:04,500 --> 00:00:09,000
Bom dia! Hoje vamos falar do coração do Brasil.

2
00:00:09,250 --> 00:00:14,000 X1:10 X2:600 Y1:400 Y2:450
<i>O conhecimento não pode ser calado</i>
por ninguém, em lugar nenhum.

3
01:02:05,000 --> 01:02:11,500
Então guardem esta lição e compartilhem.
"""


class TestCue(unittest.TestCase):
    def test_to_dict(self):
        cue = Cue(start=4.5, end=9, text=" Bom dia. ", speaker=" Maria ")
        self.assertEqual(
            cue.to_dict(),
            {"start": 4.5, "end": 9.0, "text": "Bom dia.", "speaker": "Maria"},
        )

    def test_speaker_defaults_to_empty(self):
        self.assertEqual(Cue(0.0, 1.0, "Olá.").speaker, "")

    def test_end_before_start_rejected(self):
        with self.assertRaises(ValueError):
            Cue(start=10.0, end=9.0, text="Invertido.")

    def test_negative_and_non_finite_rejected(self):
        with self.assertRaises(ValueError):
            Cue(start=-1.0, end=1.0, text="Negativo.")
        with self.assertRaises(ValueError):
            Cue(start=0.0, end=math.inf, text="Infinito.")


class TestParseVtt(unittest.TestCase):
    def test_realistic_portuguese_fixture(self):
        cues = parse_vtt(VTT_FIXTURE)
        self.assertEqual(len(cues), 3)

        self.assertEqual(cues[0].start, 4.5)
        self.assertEqual(cues[0].end, 9.0)
        self.assertEqual(cues[0].speaker, "Maria Silva")
        self.assertEqual(
            cues[0].text, "Bom dia! Hoje vamos falar do coração do Brasil."
        )

        # MM:SS.mmm form, no cue identifier, markup stripped, the two
        # payload lines joined into one sentence.
        self.assertEqual(cues[1].start, 9.25)
        self.assertEqual(cues[1].end, 14.0)
        self.assertEqual(cues[1].speaker, "João")
        self.assertEqual(
            cues[1].text,
            "O conhecimento não pode ser calado por ninguém, "
            "em lugar nenhum.",
        )

        # 01:02:05.000 = 3725 seconds; the &amp; entity is decoded.
        self.assertEqual(cues[2].start, 3725.0)
        self.assertEqual(cues[2].end, 3731.5)
        self.assertEqual(cues[2].speaker, "Maria Silva")
        self.assertEqual(
            cues[2].text, "Então guardem esta lição & compartilhem."
        )

    def test_voice_tag_with_class_and_other_tags(self):
        cues = parse_vtt(
            "WEBVTT\n\n"
            "00:00.000 --> 00:03.000\n"
            "<v.loud Ana Paula><i>Escutem</i> <c.destaque>bem</c> isto.</v>\n"
        )
        self.assertEqual(cues[0].speaker, "Ana Paula")
        self.assertEqual(cues[0].text, "Escutem bem isto.")

    def test_cues_sorted_by_start_and_blank_blocks_skipped(self):
        cues = parse_vtt(
            "WEBVTT\n\n\n"
            "00:20.000 --> 00:25.000\nSegundo trecho.\n"
            "\n\n"
            "00:05.000 --> 00:10.000\nPrimeiro trecho.\n"
            "\n"
        )
        self.assertEqual(
            [(cue.start, cue.text) for cue in cues],
            [(5.0, "Primeiro trecho."), (20.0, "Segundo trecho.")],
        )

    def test_crlf_and_bom_tolerated(self):
        cues = parse_vtt(
            "\ufeffWEBVTT\r\n\r\n00:01.000 --> 00:02.500\r\nOlá, mundo.\r\n"
        )
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].end, 2.5)
        self.assertEqual(cues[0].text, "Olá, mundo.")

    def test_missing_header_rejected(self):
        with self.assertRaises(ValueError):
            parse_vtt("00:01.000 --> 00:02.000\nSem cabeçalho.\n")
        with self.assertRaises(ValueError):
            parse_vtt("")

    def test_malformed_timestamp_lines_rejected(self):
        bad_lines = [
            "agora --> depois",  # words, not timestamps
            "00:00:04,500 --> 00:00:09,000",  # SRT commas are not WebVTT
            "0:04.500 --> 0:09.000",  # minutes need two digits
            "00:04.5 --> 00:09.0",  # fraction needs three digits
            "00:75.000 --> 01:20.000",  # seconds above 59 (75 s field)
            "00:04.500 -> 00:09.000",  # broken arrow, no timing line
        ]
        for line in bad_lines:
            with self.subTest(line=line):
                with self.assertRaises(ValueError):
                    parse_vtt(f"WEBVTT\n\n{line}\nTexto qualquer.\n")

    def test_end_before_start_rejected(self):
        with self.assertRaises(ValueError):
            parse_vtt(
                "WEBVTT\n\n00:10.000 --> 00:05.000\nDe trás para frente.\n"
            )


class TestParseSrt(unittest.TestCase):
    def test_realistic_portuguese_fixture(self):
        cues = parse_srt(SRT_FIXTURE)
        self.assertEqual(len(cues), 3)
        self.assertEqual(
            [(cue.start, cue.end) for cue in cues],
            [(4.5, 9.0), (9.25, 14.0), (3725.0, 3731.5)],
        )
        self.assertEqual(
            cues[0].text, "Bom dia! Hoje vamos falar do coração do Brasil."
        )
        # Positioning coordinates after the end time are ignored, the
        # italic tags are stripped, payload lines are joined.
        self.assertEqual(
            cues[1].text,
            "O conhecimento não pode ser calado por ninguém, "
            "em lugar nenhum.",
        )
        self.assertTrue(all(cue.speaker == "" for cue in cues))

    def test_empty_input_and_blank_blocks(self):
        self.assertEqual(parse_srt(""), [])
        self.assertEqual(parse_srt("\n\n   \n"), [])

    def test_cues_sorted_by_start(self):
        cues = parse_srt(
            "1\n00:00:20,000 --> 00:00:25,000\nSegundo trecho.\n\n"
            "2\n00:00:05,000 --> 00:00:10,000\nPrimeiro trecho.\n"
        )
        self.assertEqual([cue.start for cue in cues], [5.0, 20.0])

    def test_malformed_input_rejected(self):
        bad_inputs = [
            # Period decimals are WebVTT, not SRT.
            "1\n00:00:04.500 --> 00:00:09.000\nTexto.\n",
            # End before start.
            "1\n00:00:10,000 --> 00:00:05,000\nTexto.\n",
            # No timestamp line at all.
            "1\nIsto não é uma legenda.\n",
            # Seconds above 59.
            "1\n00:00:75,000 --> 00:01:20,000\nTexto.\n",
        ]
        for bad in bad_inputs:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_srt(bad)


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.cues = parse_vtt(VTT_FIXTURE)

    def test_accent_insensitive_search_with_jump_timestamp(self):
        results = search(self.cues, "coracao")
        self.assertEqual(
            results,
            [
                {
                    "cue_index": 0,
                    "start": 4.5,
                    "end": 9.0,
                    "text": "Bom dia! Hoje vamos falar do coração do Brasil.",
                    "speaker": "Maria Silva",
                    "timestamp": "0:04",
                }
            ],
        )

    def test_case_and_accent_insensitive_both_ways(self):
        self.assertEqual(len(search(self.cues, "CORAÇÃO")), 1)
        self.assertEqual(len(search(self.cues, "NAO")), 1)
        self.assertEqual(search(self.cues, "licao")[0]["timestamp"], "1:02:05")

    def test_multi_word_query_requires_all_words(self):
        results = search(self.cues, "conhecimento calado")
        self.assertEqual([r["cue_index"] for r in results], [1])
        # Word order in the query does not matter.
        self.assertEqual(
            [r["cue_index"] for r in search(self.cues, "calado conhecimento")],
            [1],
        )
        # One absent word sinks the whole query.
        self.assertEqual(search(self.cues, "conhecimento inexistente"), [])
        # Words split across different cues do not combine.
        self.assertEqual(search(self.cues, "coração lição"), [])

    def test_empty_query_matches_nothing(self):
        self.assertEqual(search(self.cues, ""), [])
        self.assertEqual(search(self.cues, "   "), [])
        self.assertEqual(search(self.cues, "?!."), [])

    def test_no_match(self):
        self.assertEqual(search(self.cues, "xilofone"), [])


class TestCueAt(unittest.TestCase):
    def setUp(self):
        self.cues = [
            Cue(0.0, 5.0, "Abertura."),
            Cue(5.0, 10.0, "Primeiro tema."),
            Cue(20.0, 30.0, "Segundo tema."),
        ]

    def test_inside_and_boundaries(self):
        self.assertEqual(cue_at(self.cues, 0.0).text, "Abertura.")
        self.assertEqual(cue_at(self.cues, 4.999).text, "Abertura.")
        # At an exact boundary the cue that starts there wins.
        self.assertEqual(cue_at(self.cues, 5.0).text, "Primeiro tema.")
        self.assertEqual(cue_at(self.cues, 29.5).text, "Segundo tema.")

    def test_gaps_before_and_after(self):
        self.assertIsNone(cue_at(self.cues, 10.0))  # exact end, then a gap
        self.assertIsNone(cue_at(self.cues, 15.0))
        self.assertIsNone(cue_at(self.cues, 30.0))
        self.assertIsNone(cue_at(self.cues, -1.0))
        self.assertIsNone(cue_at([], 1.0))

    def test_overlapping_cues(self):
        cues = [Cue(0.0, 100.0, "Narração longa."), Cue(10.0, 20.0, "À parte.")]
        # The most recently started cue wins while it lasts...
        self.assertEqual(cue_at(cues, 15.0).text, "À parte.")
        # ...and the longer cue underneath is still there afterwards.
        self.assertEqual(cue_at(cues, 50.0).text, "Narração longa.")


class TestFormatTimestamp(unittest.TestCase):
    def test_oracle_table(self):
        cases = [
            (0, "0:00"),
            (9, "0:09"),
            (59.9, "0:59"),
            (60, "1:00"),
            (65.9, "1:05"),  # floor, never a minute not yet reached
            (599, "9:59"),
            (3599, "59:59"),
            (3600, "1:00:00"),
            (3725, "1:02:05"),
            (36000 + 61, "10:01:01"),
        ]
        for seconds, expected in cases:
            with self.subTest(seconds=seconds):
                self.assertEqual(format_timestamp(seconds), expected)

    def test_invalid_seconds_rejected(self):
        for bad in (-1, math.nan, math.inf):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    format_timestamp(bad)


class TestCounts(unittest.TestCase):
    def test_word_count(self):
        cues = parse_vtt(VTT_FIXTURE)
        # By hand: 9 + 11 + 6 words in the three fixture cues.
        self.assertEqual(word_count(cues), 26)
        self.assertEqual(word_count([]), 0)

    def test_coverage_seconds_counts_overlap_once(self):
        cues = [
            Cue(0.0, 10.0, "Um."),
            Cue(5.0, 12.0, "Dois."),  # overlaps the first by 5 seconds
            Cue(20.0, 25.0, "Três."),
        ]
        # Union by hand: [0, 12] is 12 seconds, [20, 25] is 5.
        self.assertEqual(coverage_seconds(cues), 17.0)
        self.assertEqual(coverage_seconds([]), 0.0)

    def test_coverage_of_fixture(self):
        # (9.0 - 4.5) + (14.0 - 9.25) + (3731.5 - 3725.0) = 15.75.
        self.assertEqual(coverage_seconds(parse_srt(SRT_FIXTURE)), 15.75)


if __name__ == "__main__":
    unittest.main()
