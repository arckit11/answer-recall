from recall.corpus import split


def words(text: str) -> int:
    return len(text.split())


def test_headings_inside_code_fences_are_not_headings() -> None:
    text = "intro\n\n## Real {#custom}\n\n```bash\n## not a heading\n```\n"
    assert [a for a, _, _ in split.sections(text)] == ["_intro", "custom"]


def test_anchors_follow_hugo_and_repeats_are_numbered() -> None:
    text = "## What's next\nx\n## Set up\ny\n### Set up\nz\n"
    assert [a for a, _, _ in split.sections(text)] == [
        "_intro",
        "what-s-next",
        "set-up",
        "set-up-1",
    ]


def test_trail_drops_siblings() -> None:
    text = "## A\n### B\n## C\n"
    assert [t for _, t, _ in split.sections(text)] == [[], ["A"], ["A", "B"], ["C"]]


def test_code_is_never_split_unless_it_alone_is_too_big() -> None:
    code = "```\n" + "\n".join(f"line {i}" for i in range(10)) + "\n```"
    small = split.pack([split.Block("code", code)], 100, words)
    assert len(small) == 1 and small[0][0].text == code
    big = split.pack([split.Block("code", code)], 8, words)
    assert len(big) > 1
    assert all(words(b.text) <= 8 for part in big for b in part)


def test_sentences_are_substrings_and_code_is_one_item() -> None:
    page = split.split_page(
        "Title",
        "A Pod stops. It gets 30 seconds, e.g. by default. Then `x.y` ends.\n\n```\na. B\n```\n",
        400,
        words,
    )[0]
    sentences = page.sentences()
    assert sentences == [
        "A Pod stops.",
        "It gets 30 seconds, e.g. by default.",
        "Then `x.y` ends.",
        "```\na. B\n```",
    ]
    assert all(s in page.body for s in sentences)


def test_table_rows_are_items_and_the_rule_row_is_dropped() -> None:
    page = split.split_page("T", "| a | b |\n|---|---|\n| 1 | 2 |\n", 400, words)[0]
    assert page.sentences() == ["| a | b |", "| 1 | 2 |"]


def test_markup_is_removed_outside_code_spans() -> None:
    line = "See [the **Pod** `a_b_c` docs](/x) and <br/> `[not](a link)` for <pod-name>."
    assert split.inline(line) == "See the Pod `a_b_c` docs and `[not](a link)` for <pod-name>."
