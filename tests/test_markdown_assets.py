from qiita_backup.markdown_assets import extract_image_urls, filter_http_urls, replace_urls


def test_extract_image_urls_inline_and_angle() -> None:
    md = "\n".join(
        [
            "![a](https://example.com/a.png)",
            "![b](<https://example.com/b.png>)",
            "![c](https://example.com/c.png \"title\")",
            "![dup](https://example.com/a.png)",
        ]
    )
    assert extract_image_urls(md) == [
        "https://example.com/a.png",
        "https://example.com/b.png",
        "https://example.com/c.png",
    ]


def test_filter_http_urls() -> None:
    assert filter_http_urls(["https://a", "http://b", "ftp://c", "/local.png"]) == [
        "https://a",
        "http://b",
    ]


def test_replace_urls_simple() -> None:
    md = "![a](https://example.com/a.png)\ntext https://example.com/a.png"
    out = replace_urls(md, {"https://example.com/a.png": "images/a.png"})
    assert "images/a.png" in out
    assert "https://example.com/a.png" not in out

