import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from review_guard import has_formal_review

BOT = "lambdaphus[bot]"
HEAD = "e5f0f778"


def review(state: str, commit_id: str = HEAD, login: str = BOT) -> dict:
    return {"user": {"login": login}, "state": state, "commit_id": commit_id}


class TestHasFormalReview:
    def test_detects_formal_review_on_head(self):
        assert has_formal_review([review("APPROVED")], BOT, HEAD)
        assert has_formal_review([review("APPROVED")], BOT, HEAD, approve=False)
        assert has_formal_review([review("CHANGES_REQUESTED")], BOT, HEAD)

    @pytest.mark.parametrize(
        "body",
        [
            "No blocking issues found.",
            "### Summary\nNo blocking issues.\n\n### Verdict\nCOMMENT",
            "Tests passed.\r\n\r\n### Verdict\r\n\r\nCOMMENT\r\n",
        ],
    )
    def test_detects_passing_comment_on_head(self, body: str) -> None:
        passing = review("COMMENTED") | {"body": body}
        assert has_formal_review([passing], BOT, HEAD, approve=False)
        assert not has_formal_review([passing], BOT, HEAD)
        assert not has_formal_review([passing], BOT, "other-head")
        assert not has_formal_review([passing], "other-bot", HEAD)

    @pytest.mark.parametrize(
        "body",
        [
            None,
            "No blocking issues.",
            "Use COMMENT for this PR.",
            "> ### Verdict\n> COMMENT",
            "### Verdict\nCOMMENT\nMore review pending.",
            "### Verdict\nCOMMENT\n### Verdict\nREQUEST_CHANGES",
            "No blocking issues found.\n### Verdict\nREQUEST_CHANGES",
            "No blocking issues found.\n### Verdict\nAPPROVE",
            "No blocking issues found.\n### Verdict\n",
        ],
    )
    def test_other_comments_do_not_skip_review(self, body: str | None) -> None:
        comment = review("COMMENTED") | {"body": body}
        assert not has_formal_review([comment], BOT, HEAD, approve=False)

    def test_ignores_comments_other_heads_and_other_users(self):
        reviews = [
            review("COMMENTED"),
            review("APPROVED", commit_id="0ld0ld00"),
            review("APPROVED", login="someone"),
            {"state": "APPROVED", "commit_id": HEAD},
        ]

        assert not has_formal_review(reviews, BOT, HEAD)


def test_skipped_review_is_not_verified():
    # A skipped agent step has a null exit_code, which GitHub coerces to
    # match '0', so the verify step needs its own skip guard.
    action = (Path(__file__).parent.parent / "action.yaml").read_text()
    verify = action.split("- name: Verify review output")[1].split("shell:")[0]

    assert "steps.review_baseline.outputs.skip != 'true'" in verify
