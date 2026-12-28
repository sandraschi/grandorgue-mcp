"""gh runs git itself, so inherited GIT_* variables must not reach it (BUG-090)."""

from grandorgue_mcp.utils.gh_cli import _no_prompt_env


def test_inherited_git_redirects_are_removed(monkeypatch):
    hijack = ["GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0"]
    for name in hijack:
        monkeypatch.setenv(name, "x")
    env = _no_prompt_env()
    assert [name for name in hijack if name in env] == []
    assert env["GIT_TERMINAL_PROMPT"] == "0"
