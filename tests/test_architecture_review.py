"""Public review export uses sanitized metrics and bundled assets only."""

import pytest


def test_export_works_offline_and_has_no_external_requests():
    from research import review

    raw = review.render("a" * 40)
    assert "What should change?" in raw and "Spare space" in raw
    assert "default-src 'none'" in raw and "data:font/woff2" in raw
    assert "submissions" not in raw and "Bearer " not in raw and "private/" not in raw
    assert "fetch(" not in raw and "XMLHttpRequest" not in raw
    for key in ("decision", "auditloop", "requests", "patch", "transfer", "scale", "review"):
        assert f'id="{key}"' in raw and f'data-view="{key}"' in raw
    assert "@@JSON@@" not in raw
    with pytest.raises(ValueError):
        review.render("bad")
