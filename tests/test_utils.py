from qiita_backup.utils import slugify_title


def test_slugify_title_empty() -> None:
    assert slugify_title("") == ""
    assert slugify_title("   ") == ""


def test_slugify_title_basic() -> None:
    assert slugify_title("Hello World") == "Hello-World"


def test_slugify_title_trims_and_collapses() -> None:
    assert slugify_title("  ---a   b---  ") == "a-b"


def test_slugify_title_max_length() -> None:
    assert slugify_title("abc", max_length=0) == ""
    assert slugify_title("abcdef", max_length=3) == "abc"

