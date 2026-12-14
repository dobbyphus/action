import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import replay_commits
from replay_commits import body_has_issue_reference, gh_api, is_commit_signed


@pytest.fixture
def replay(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("REPLAY_NEW_BRANCH_ONLY", "true")
    monkeypatch.setattr(sys, "argv", ["replay_commits.py", "start", "main"])
    results = {
        "get_current_branch": "feature",
        "get_default_branch": "main",
        "get_commits": ["local"],
        "get_remote_branch_sha": None,
        "filter_new_commits": ["local"],
        "branch_exists_on_remote": False,
        "replay_commit": "signed",
        "create_pull_request": "https://github.com/owner/repo/pull/1",
        "git": "",
        "gh_api": "",
    }
    mocks = {name: Mock(return_value=value) for name, value in results.items()}
    for name, mock in mocks.items():
        monkeypatch.setattr(replay_commits, name, mock)
    return mocks


class TestNewBranchOnly:
    def test_creates_new_ref(self, replay):
        assert replay_commits.main() == 0
        replay["gh_api"].assert_called_once_with(
            "repos/owner/repo/git/refs",
            method="POST",
            input_data={"ref": "refs/heads/feature", "sha": "signed"},
        )

    def test_rejects_existing_branch_before_replay(self, replay):
        replay["get_remote_branch_sha"].return_value = "existing"
        assert replay_commits.main() == 1
        replay["git"].assert_not_called()
        replay["replay_commit"].assert_not_called()
        replay["gh_api"].assert_not_called()

    def test_branch_created_during_replay_never_updates_ref(self, replay):
        replay["branch_exists_on_remote"].return_value = True
        replay["gh_api"].side_effect = subprocess.CalledProcessError(1, "gh")
        assert replay_commits.main() == 1
        assert replay["gh_api"].call_args.kwargs["method"] == "POST"
        replay["gh_api"].assert_called_once()
        replay["create_pull_request"].assert_not_called()

    @pytest.mark.parametrize("value", ["", "tru", "FALSE"])
    def test_invalid_policy_fails_closed(self, replay, monkeypatch, value):
        monkeypatch.setenv("REPLAY_NEW_BRANCH_ONLY", value)
        assert replay_commits.main() == 1
        replay["git"].assert_not_called()
        replay["gh_api"].assert_not_called()

    def test_default_preserves_existing_branch_mode(self, replay, monkeypatch):
        monkeypatch.delenv("REPLAY_NEW_BRANCH_ONLY")
        replay["get_remote_branch_sha"].return_value = "a" * 40
        replay["branch_exists_on_remote"].return_value = True
        assert replay_commits.main() == 0
        replay["filter_new_commits"].assert_called_once_with(
            "owner/repo", ["local"], "origin/feature"
        )
        assert replay["gh_api"].call_args.kwargs["method"] == "PATCH"


@pytest.mark.parametrize("token", [None, "", "privileged-replay-marker"])
def test_replay_token_selection(replay, monkeypatch, tmp_path, token):
    monkeypatch.setenv("GH_TOKEN", "model-token-marker")
    if token is None:
        monkeypatch.delenv("REPLAY_TOKEN", raising=False)
    else:
        monkeypatch.setenv("REPLAY_TOKEN", token)
    assert replay_commits.main() == 0

    # Exercise the actual API subprocess boundary after token selection.
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\nprintf "%s" "$GH_TOKEN"\n')
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert gh_api("repos/owner/repo") == (token or "model-token-marker")


@pytest.mark.parametrize("token", [None, "", "privileged-replay-marker"])
@pytest.mark.parametrize("count", [1, 2])
def test_pr_content_model_boundary(monkeypatch, tmp_path, token, count):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "model-token-marker")
    monkeypatch.setenv("GH_TOKEN", token or "model-token-marker")
    if token is None:
        monkeypatch.delenv("REPLAY_TOKEN", raising=False)
    else:
        monkeypatch.setenv("REPLAY_TOKEN", token)
    opencode = tmp_path / "opencode"
    opencode.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, re, sys\n"
        "from pathlib import Path\n"
        "env = {k: os.environ[k] for k in ('GH_TOKEN', 'GITHUB_TOKEN', 'REPLAY_TOKEN') if k in os.environ}\n"
        "Path('pr-model-env.json').write_text(json.dumps(env))\n"
        "paths = re.findall(r'to: (.+)', sys.argv[-1])\n"
        "Path(paths[0]).write_text('AI title')\n"
        "Path(paths[1]).write_text('AI body')\n"
    )
    opencode.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setattr(replay_commits, "get_commits", lambda _: ["commit"] * count)
    monkeypatch.setattr(replay_commits, "get_commit_subject", lambda _: "subject")
    monkeypatch.setattr(replay_commits, "get_commit_body", lambda _: "body")
    api = Mock(return_value='{"html_url":"https://github.com/owner/repo/pull/1"}')
    monkeypatch.setattr(replay_commits, "gh_api", api)
    config = replay_commits.Config(
        "owner/repo", "start", "main", "feature", "main", "", ""
    )

    assert replay_commits.create_pull_request(config, "signed").endswith("/pull/1")
    payload = api.call_args.kwargs["input_data"]
    if count == 1:
        assert payload["title"] == "subject"
        assert payload["body"] == "body"
    elif token:
        assert (payload["title"], payload["body"]) == (
            replay_commits.generate_fallback_pr_content(["commit"] * count, config)
        )
    else:
        assert payload["title"] == "AI title"
        assert payload["body"] == "AI body"

    model_env = tmp_path / "pr-model-env.json"
    if token or count == 1:
        assert not model_env.exists()
    else:
        assert json.loads(model_env.read_text())["GH_TOKEN"] == "model-token-marker"


class TestReplayFetch:
    @patch.dict(os.environ, {"GITHUB_SERVER_URL": "https://github.com"})
    @patch("replay_commits.get_commit_subject", return_value="test")
    @patch("replay_commits.get_commit_message", return_value="test")
    @patch("replay_commits.get_changed_files", return_value=["file"])
    @patch("replay_commits.create_tree", return_value="tree")
    @patch("replay_commits.create_commit", return_value="signed")
    @patch("replay_commits.git")
    def test_fetch_auth_and_failure(self, git, *_):
        def command(*args, **kwargs):
            if "fetch" in args:
                assert args == (
                    "-c",
                    "http.https://github.com/.extraheader=",
                    "-c",
                    "credential.helper=",
                    "-c",
                    "credential.helper=!gh auth git-credential",
                    "fetch",
                    "origin",
                    "signed",
                )
                assert kwargs.get("check", True)
                raise subprocess.CalledProcessError(1, "git fetch")
            return ""

        git.side_effect = command
        with pytest.raises(subprocess.CalledProcessError):
            replay_commits.replay_commit("owner/repo", "local", "start")
        assert not any(
            call.args == ("reset", "--hard", "signed") for call in git.call_args_list
        )


class TestReplayTree:
    @pytest.mark.parametrize("link_name", ["link", " link\n\r"])
    def test_uses_index_bytes_and_modes(self, tmp_path, monkeypatch, link_name):
        monkeypatch.chdir(tmp_path)
        for name in list(os.environ):
            if name.startswith("GIT_"):
                monkeypatch.delenv(name)
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        replay_commits.git("init", "-q")
        target = tmp_path / "outside-marker"
        target.write_text("DO_NOT_PUBLISH")
        paths = {
            link_name: ("120000", str(target).encode()),
            "dangling": ("120000", b"missing"),
            "executable": ("100755", b"staged\x00\xff\n"),
            "dir/regular": ("100644", b" regular\n"),
        }
        for name, (mode, content) in paths.items():
            path = tmp_path / name
            path.parent.mkdir(exist_ok=True)
            if mode == "120000":
                path.symlink_to(content.decode())
            else:
                path.write_bytes(content)
                path.chmod(0o755 if mode == "100755" else 0o644)
            replay_commits.git("add", "--", name)
        (tmp_path / "executable").write_text("UNSTAGED_DO_NOT_PUBLISH")
        (tmp_path / "executable").chmod(0o644)
        files = replay_commits.get_changed_files()
        assert set(files) == set(paths)
        blobs, tree = [], []

        def api(endpoint, **kwargs):
            data = kwargs.get("input_data", {})
            if endpoint.endswith("/blobs"):
                blobs.append(base64.b64decode(data["content"]))
                return json.dumps({"sha": str(len(blobs))})
            if endpoint.endswith("/trees"):
                tree.extend(data["tree"])
                return '{"sha":"tree"}'
            return "parent-tree"

        monkeypatch.setattr(replay_commits, "gh_api", api)
        assert (
            replay_commits.create_tree(
                "owner/repo", "parent", files + ["deleted", "dir"]
            )
            == "tree"
        )
        for entry in tree:
            if entry["path"] in ("deleted", "dir"):
                assert entry["sha"] is None
            else:
                mode, content = paths[entry["path"]]
                assert entry["mode"] == mode
                assert blobs[int(entry["sha"]) - 1] == content
        assert b"DO_NOT_PUBLISH" not in blobs


class TestIsCommitSigned:
    @patch("replay_commits.gh_api")
    def test_signed_commit_returns_true(self, mock_gh_api):
        mock_gh_api.return_value = "true"
        assert is_commit_signed("owner/repo", "abc123") is True
        mock_gh_api.assert_called_once_with(
            "repos/owner/repo/commits/abc123",
            jq=".commit.verification.verified",
            check=False,
        )

    @patch("replay_commits.gh_api")
    def test_unsigned_commit_returns_false(self, mock_gh_api):
        mock_gh_api.return_value = "false"
        assert is_commit_signed("owner/repo", "abc123") is False

    @patch("replay_commits.gh_api")
    def test_api_error_returns_false(self, mock_gh_api):
        mock_gh_api.return_value = ""
        assert is_commit_signed("owner/repo", "abc123") is False

    @patch("replay_commits.gh_api")
    def test_null_response_returns_false(self, mock_gh_api):
        mock_gh_api.return_value = "null"
        assert is_commit_signed("owner/repo", "abc123") is False


class TestBodyHasIssueReference:
    def test_no_reference_empty_body(self):
        assert body_has_issue_reference("", "42") is False

    def test_no_reference_empty_issue(self):
        assert body_has_issue_reference("Some body text", "") is False

    def test_closes_lowercase(self):
        assert body_has_issue_reference("Closes #42", "42") is True

    def test_closes_uppercase(self):
        assert body_has_issue_reference("CLOSES #42", "42") is True

    def test_close_singular(self):
        assert body_has_issue_reference("Close #42", "42") is True

    def test_closed(self):
        assert body_has_issue_reference("Closed #42", "42") is True

    def test_fixes(self):
        assert body_has_issue_reference("Fixes #42", "42") is True

    def test_fix(self):
        assert body_has_issue_reference("Fix #42", "42") is True

    def test_fixed(self):
        assert body_has_issue_reference("Fixed #42", "42") is True

    def test_resolves(self):
        assert body_has_issue_reference("Resolves #42", "42") is True

    def test_resolve(self):
        assert body_has_issue_reference("Resolve #42", "42") is True

    def test_resolved(self):
        assert body_has_issue_reference("Resolved #42", "42") is True

    def test_with_colon(self):
        assert body_has_issue_reference("Closes: #42", "42") is True

    def test_multiline_body(self):
        body = "Some description\n\nCloses #42\n\nMore text"
        assert body_has_issue_reference(body, "42") is True

    def test_different_issue_number(self):
        assert body_has_issue_reference("Closes #42", "99") is False

    def test_no_keyword(self):
        assert body_has_issue_reference("Related to #42", "42") is False

    def test_partial_number_match(self):
        assert body_has_issue_reference("Closes #420", "42") is False

    def test_issue_as_substring(self):
        assert body_has_issue_reference("Closes #142", "42") is False

    def test_in_middle_of_text(self):
        body = "This PR fixes #42 by updating the logic"
        assert body_has_issue_reference(body, "42") is True
