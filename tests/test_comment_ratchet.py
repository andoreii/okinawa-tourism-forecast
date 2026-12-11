from comment_ratchet import py_comments


def test_finds_full_and_inline_comments_but_not_strings():
    src = 'x = 1  # inline\n# full\ns = "# not a comment"\n'
    assert py_comments(src) == [(1, "# inline", False), (2, "# full", True)]
