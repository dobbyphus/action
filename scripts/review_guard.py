"""Report whether the bot already posted a formal review on a PR head."""

import re
import sys
from pathlib import Path

from verify_review_output import load_reviews

FORMAL_STATES = {"APPROVED", "CHANGES_REQUESTED"}


def _is_passing_comment(body: str) -> bool:
    # GitHub can reject a formal review, leaving a COMMENTED review with
    # the original REQUEST_CHANGES verdict. Never let prose override it.
    verdict = re.search(r"^### Verdict[ \t]*\r?$", body, re.MULTILINE)
    if verdict:
        return body[verdict.end() :].strip() == "COMMENT"
    return "No blocking issues found." in body


def has_formal_review(
    reviews: list[dict], bot_login: str, head_sha: str, approve: bool = True
) -> bool:
    for review in reviews:
        user = review.get("user")
        if (
            isinstance(user, dict)
            and user.get("login") == bot_login
            and review.get("commit_id") == head_sha
            and (
                review.get("state") in FORMAL_STATES
                or (
                    not approve
                    and review.get("state") == "COMMENTED"
                    and _is_passing_comment(review.get("body") or "")
                )
            )
        ):
            return True

    return False


def main() -> None:
    if len(sys.argv) not in {4, 5}:
        print(
            "Usage: review_guard.py <bot_login> <head_sha> <reviews.json> [approve]",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        reviews = load_reviews(Path(sys.argv[3]))
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    approve = len(sys.argv) == 4 or sys.argv[4].lower() == "true"
    print(
        "true"
        if has_formal_review(reviews, sys.argv[1], sys.argv[2], approve)
        else "false"
    )


if __name__ == "__main__":
    main()
