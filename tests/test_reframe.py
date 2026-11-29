"""Unit tests for the pure-logic parts of reframe.py (no GPU, no models, no video files).

    python -m pytest tests -q
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import reframe


def tr(*words):
    """Transcript in Whisper's shape from (text, start, end) tuples, one segment."""
    return {"segments": [{"words": [{"w": w, "s": s, "e": e} for w, s, e in words]}]}


def tr_sentences(sents, start=0.0, word_len=0.3, gap=0.05, pause=0.4):
    """Transcript from a list of sentences, words evenly spaced."""
    words, t = [], start
    for sent in sents:
        for w in sent.split():
            words.append((" " + w, t, t + word_len))
            t += word_len + gap
        t += pause
    return tr(*words), t


# ---------------------------------------------------------------- clean (caption text) --------
def test_clean_uppercases_and_strips_trailing_punctuation():
    assert reframe.clean("hello,") == "HELLO"
    assert reframe.clean("done...") == "DONE"
    assert reframe.clean("why?") == "WHY?"          # question marks stay


def test_clean_masks_profanity():
    assert reframe.clean("fuck") == "F*CK"
    assert reframe.clean("shit") == "SH*T"
    assert reframe.clean("bitches") == "B*TCHES"
    assert reframe.clean("ass") == "A**"
    assert reframe.clean("class") == "CLASS"        # word boundary: no false positive


def test_clean_removes_ass_override_braces():
    assert "{" not in reframe.clean("{hi}") and "}" not in reframe.clean("{hi}")


# ---------------------------------------------------------------- ts (ASS timestamps) ---------
def test_ts_formats_hours_minutes_seconds():
    assert reframe.ts(0) == "0:00:00.00"
    assert reframe.ts(75.5) == "0:01:15.50"
    assert reframe.ts(3725.25) == "1:02:05.25"
    assert reframe.ts(-3) == "0:00:00.00"           # negative clamps to zero


# ---------------------------------------------------------------- sentences -------------------
def test_sentences_split_on_punctuation_and_long_gaps():
    t = tr((" Hi.", 0.0, 0.3), (" How", 0.4, 0.6), (" are", 0.7, 0.9), (" you", 1.0, 1.2),
           (" later", 3.0, 3.3))                    # 1.8 s gap -> new sentence
    sn = reframe.sentences(t)
    assert [s[2] for s in sn] == ["Hi.", "How are you", "later"]
    assert sn[1][0] == 0.4 and sn[1][1] == 1.2


def test_sentences_ignores_blank_words():
    t = tr((" ", 0.0, 0.1), (" Yes.", 0.2, 0.4))
    assert [s[2] for s in reframe.sentences(t)] == ["Yes."]


# ---------------------------------------------------------------- detect_outro ----------------
TALK = [f"so then we talked about thing number {i} and it was honestly a really long story." for i in range(40)]


def test_detect_outro_finds_ad_read_at_end():
    ad = ["Call Top Dog Law today for a free case evaluation.",
          "Go to topdoglaw dot com right now.",
          "Every day I wake up."]
    t, dur = tr_sentences(TALK + ad)
    res = reframe.detect_outro(t, dur)
    assert res is not None
    cut, ad_t = res
    first_ad = [s for s in reframe.sentences(t) if s[2].startswith("Call")][0]
    assert ad_t == first_ad[0]
    assert cut < ad_t                               # cut lands before the first ad word


def test_detect_outro_none_for_plain_conversation():
    t, dur = tr_sentences(TALK)
    assert reframe.detect_outro(t, dur) is None


# ---------------------------------------------------------------- make_captions ---------------
def test_make_captions_merges_apostrophe_splits_and_stops_at_end():
    t = tr((" y", 0.0, 0.2), ("'all", 0.2, 0.4), (" ready", 0.5, 0.8), (" gone", 5.0, 5.3))
    ev = reframe.make_captions(t, {}, end_t=2.0)
    text = " ".join(e[2] for e in ev)
    assert "Y'ALL" in text and "READY" in text
    assert "GONE" not in text                       # after end_t
    assert all(e[1] <= 2.0 for e in ev)


def test_make_captions_applies_word_fixes_and_deletions():
    t = tr((" bruh", 1.0, 1.3), (" manager", 1.4, 1.8), (" um", 3.0, 3.2), (" okay", 4.0, 4.3))
    edits = {"words": [{"at": 1.1, "to": "Rob"}, {"at": 3.0, "to": ""}]}
    text = " ".join(e[2] for e in reframe.make_captions(t, edits, end_t=10.0))
    assert "ROB" in text and "BRUH" not in text
    assert " UM" not in text and "}UM" not in text


def test_make_captions_events_are_ordered_and_non_empty():
    t, dur = tr_sentences(["one two three four five six seven", "eight nine ten"])
    ev = reframe.make_captions(t, {}, end_t=dur)
    assert ev
    assert all(e[1] > e[0] for e in ev)
    assert [e[0] for e in ev] == sorted(e[0] for e in ev)


# ---------------------------------------------------------------- split_chunks ----------------
def test_split_chunks_only_splits_on_face_to_face_cuts():
    plan = [{"m": "face"}] * 300 + [{"m": "wave"}] * 100 + [{"m": "face"}] * 600
    cuts = [0, 300, 400, 700, 1000]
    b = reframe.split_chunks(plan, cuts, 1000, target_frames=250)
    assert b[0] == 0 and b[-1] == 1000
    assert 300 not in b and 400 not in b           # face<->wave boundaries never split
    assert 700 in b


def test_split_chunks_merges_tiny_tail():
    plan = [{"m": "face"}] * 1000
    b = reframe.split_chunks(plan, [0, 500, 950, 1000], 1000, target_frames=400)
    assert b == [0, 500, 1000]                      # 950 dropped: tail of 50 < 400 // 3
