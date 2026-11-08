"""Tests for the pull request / merge request merge decisions of the S-04 hook."""

import pytest

import protect_git_branches as hook

BLOCKED_COMMANDS = [
    "gh pr merge 12",
    "gh pr merge --squash --delete-branch",
    "gh pr merge --auto 12",
    "gh pr merge --admin 12",
    "gh -R o/r pr merge 1",
    "gh --repo o/r pr merge 1",
    "gh pr merge 1 -R o/r",
    "GH_TOKEN=x gh pr merge 1",
    "A=1 B=2 gh pr merge 1",
    "env GH_TOKEN=x gh pr merge 1",
    "sudo gh pr merge 1",
    "sudo -E gh pr merge 1",
    "env -i gh pr merge 1",
    "command gh pr merge 1",
    "nohup gh pr merge 1",
    "/usr/local/bin/gh pr merge 1",
    "'gh' pr merge 1",
    "echo ok && gh pr merge 1",
    "gh pr list; gh pr merge 1",
    "gh pr view 1 | gh pr merge 1",
    "gh pr view 1 || gh pr merge 1",
    "bash -c 'gh pr merge 1'",
    "sh -c \"gh pr merge 1\"",
    "eval 'gh pr merge 1'",
    "glab mr merge 5",
    "glab mr merge --when-pipeline-succeeds 5",
    "glab -R o/r mr merge 5",
    "glab merge-request merge 5",
    "az repos pr update --id 1 --status completed",
    "az repos pr update --id 1 --status Completed",
    "az repos pr update --id 1 --status=completed",
    "az repos pr update --id 1 --auto-complete true",
    "az repos pr update --id 1 --auto-complete True",
    "az repos pr update --id 1 --auto-complete=true",
    "az repos pr update --id 1 --auto-complete",
    "az repos pr create --title x --auto-complete true",
    "az -o json repos pr update --id 1 --status completed",
    "gh api -X PUT repos/o/r/pulls/1/merge",
    "gh api repos/o/r/pulls/1/merge",
    "gh api /repos/o/r/pulls/1/merge",
    "gh api --method PUT repos/o/r/pulls/1/merge -f merge_method=squash",
    "gh api repos/o/r/merges -f base=main -f head=x",
    "gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: \"x\"}) { clientMutationId } }'",
    "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {}) { clientMutationId } }'",
    "gh api graphql -f query='mutation { MERGEPULLREQUEST(input: {}) { x } }'",
    "glab api -X PUT projects/1/merge_requests/2/merge",
    "glab api projects/o%2Fr/merge_requests/2/merge",
    "curl -X PUT https://api.github.com/repos/o/r/pulls/1/merge",
    "curl -X PUT -H 'Authorization: token x' https://api.github.com/repos/o/r/pulls/1/merge -d '{}'",
    "curl --request PUT https://gitlab.com/api/v4/projects/1/merge_requests/2/merge",
    "curl -X POST https://bitbucket.org/2.0/repositories/o/r/pullrequests/3/merge",
    "curl https://api.github.com/repos/o/r/pulls/1/merge?x=1",
    "curl -X POST https://api.github.com/repos/o/r/merges -d '{}'",
    "curl -X POST https://api.github.com/graphql -d '{\"query\":\"mutation { mergePullRequest(input: {}) { x } }\"}'",
    "wget --method=PUT https://api.github.com/repos/o/r/pulls/1/merge",
    "http PUT api.github.com/repos/o/r/pulls/1/merge",
    "xh PUT api.github.com/repos/o/r/pulls/1/merge",
    "for i in 1 2; do gh pr merge $i; done",
    "gh pr merge $(gh pr list -q '.[0].number')",
    "echo $(gh pr merge 1)",
    "gh pr merge 1\ngh pr list",
    "echo done\ngh pr merge 1",
    "X=$(gh pr view 1) && gh pr merge 1",
    "(gh pr merge 1)",
    "{ gh pr merge 1; }",
    "`gh pr merge 1`",
    "gh pr merge 1 # now",
    "if true; then gh pr merge 1; fi",
    "curl -X PUT \"https://api.github.com/repos/o/r/pulls/$N/merge\"",
    "glab mr merge $ID",
    "\"gh\" pr merge $ID",
    "echo $X; 'gh' pr merge 1",
    "gh pr \\\nmerge $ID",
    "gh api graphql -f query='mutation { mergePullRequest(input: {}) { x } }' $(echo)",
    "az repos pr update --id $ID --status completed",
    "gh api graphql -f query='mutation { mergePullRequest(input: {x: 1}) { y } }' && echo hi",
]

ALLOWED_COMMANDS = [
    "gh pr create --base main",
    "gh pr create --title x --body y",
    "gh pr view 12",
    "gh pr list",
    "gh pr checks",
    "gh pr status",
    "gh pr diff 1",
    "gh pr comment 1 --body merge",
    "gh pr merge --disable-auto 12",
    "gh issue list",
    "gh -R o/r pr view 1",
    "glab mr create",
    "glab mr view 5",
    "glab mr list",
    "glab mr note 5 -m merge",
    "az repos pr create --title x",
    "az repos pr create --title x --auto-complete false",
    "az repos pr update --id 1 --status abandoned",
    "az repos pr update --id 1 --status active",
    "az repos pr update --id 1 --auto-complete false",
    "az repos pr update --id 1 --auto-complete=false",
    "az repos pr list",
    "az repos pr show --id 1",
    "az repos list",
    "gh api repos/o/r/pulls/1",
    "gh api repos/o/r/pulls/1/comments",
    "gh api repos/o/r/pulls/1/merge-base",
    "gh api repos/o/r/pulls",
    "gh pr comment 1 --body 'see repos/o/r/pulls/1/merge'",
    "glab mr note 5 -m 'see projects/1/merge_requests/2/merge'",
    "az repos pr update --id 1 --auto-complete False",
    "gh api repos/o/r/merges-list",
    "gh api graphql -f query='query { viewer { login } }'",
    "glab api projects/1/merge_requests/2",
    "glab api projects/1/merge_requests/2/notes",
    "curl https://api.github.com/repos/o/r/pulls/1",
    "curl -X POST https://api.github.com/repos/o/r/pulls -d '{}'",
    "curl https://example.com/merge",
    "curl https://example.com",
    "wget https://example.com/file.tar.gz",
    "http GET api.github.com/repos/o/r",
    "xh api.github.com/repos/o/r",
    "grep -r \"gh pr merge\" docs/",
    "grep -rn 'glab mr merge' .",
    "echo \"gh pr merge\"",
    "echo 'curl -X PUT /repos/o/r/pulls/1/merge'",
    "printf 'gh pr merge 1'",
    "git commit -m \"doc: gh pr merge\"",
    "git commit -m 'doc: glab mr merge'",
    "cat notes.md | grep 'gh pr merge'",
    "echo \"gh pr merge $X\"",
    "git commit -m \"doc: gh pr merge $X\"",
    "grep \"gh pr merge\" $(ls)",
    "echo \"gh pr merge\" \"$HOME\"",
    "ls",
    "git status",
    "git merge feature",
    "python3 script.py merge",
    "gh",
    "gh --version",
    "gh pr",
    "az",
    "az repos pr",
    "",
    "   ",
]


@pytest.mark.parametrize("command", BLOCKED_COMMANDS)
def test_blocks_the_merge_of_a_pull_request(command):
    reason = hook.check_pull_request_merge(command)

    assert reason


@pytest.mark.parametrize("command", ALLOWED_COMMANDS)
def test_allows_commands_that_do_not_merge_a_pull_request(command):
    reason = hook.check_pull_request_merge(command)

    assert reason is None


@pytest.mark.parametrize("command", [None, 12, ["gh", "pr", "merge"], {"command": "gh pr merge"}])
def test_non_string_command_is_not_a_merge(command):
    reason = hook.check_pull_request_merge(command)

    assert reason is None


def test_reason_says_that_a_person_does_the_merge():
    reason = hook.check_pull_request_merge("gh pr merge 1")

    assert reason.startswith("S-04:")
    assert "merge" in reason
    assert "a person" in reason


def test_reason_says_that_creating_and_viewing_are_allowed():
    reason = hook.check_pull_request_merge("glab mr merge 5")

    assert "create" in reason
    assert "view" in reason


def test_reason_is_the_same_message_constant_for_every_program():
    reasons = {
        hook.check_pull_request_merge("gh pr merge 1"),
        hook.check_pull_request_merge("curl -X PUT https://x/pulls/1/merge"),
        hook.check_pull_request_merge("az repos pr update --status completed"),
    }

    assert reasons == {hook.PULL_REQUEST_MERGE_MESSAGE}


@pytest.mark.parametrize(
    "tool_name",
    [
        "mcp__github__merge_pull_request",
        "mcp__gitlab__merge_merge_request",
        "mcp__github__enable_pr_auto_merge",
        "mcp__pdf__merge_files",
        "mcp__github__MergePullRequest",
        "mcp__GitHub__MERGE_PULL_REQUEST",
        "mcp__x__merge",
        "mcp__merge__anything",
        "mcp__gitlab__create_merge_request_note",
    ],
)
def test_blocks_mcp_tool_whose_name_contains_merge(tool_name):
    assert hook.is_merge_tool(tool_name) is True


@pytest.mark.parametrize(
    "tool_name",
    [
        "mcp__github__create_pull_request",
        "mcp__github__get_pull_request",
        "mcp__github__list_pull_requests",
        "Read",
        "Bash",
        "Edit",
        "merge",
        "Merge",
        "my_merge_tool",
        "",
    ],
)
def test_allows_tool_that_is_not_an_mcp_merge(tool_name):
    assert hook.is_merge_tool(tool_name) is False


@pytest.mark.parametrize("tool_name", [None, 3, ["mcp__github__merge_pull_request"]])
def test_non_string_tool_name_is_not_a_merge_tool(tool_name):
    assert hook.is_merge_tool(tool_name) is False
