import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional  # noqa: UP035
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from github import Github  # type: ignore
from github.GitCommit import GitCommit  # type: ignore
from github.MainClass import Github as GithubType  # type: ignore
from github.NamedUser import NamedUser  # type: ignore
from github.PaginatedList import PaginatedList
from github.PullRequest import PullRequest
from github.Repository import Repository

# Load environment variables from .env file
load_dotenv()


# Mock Jira data structure
class MockJiraTicket:
    def __init__(self, key: str, summary: str, status: str):
        self.key = key
        self.summary = summary
        self.status = status


# Type aliases for GitHub activity
GitHubActivity = Dict[str, str | datetime | int | List[str]]
PRDiff = Dict[str, List[str]]


def get_pr_diff(pr: PullRequest) -> PRDiff:
    """
    Get the diff for a PR and extract key changes using GitHub SDK.
    Returns a dict with 'added' and 'removed' lines.
    """
    added_lines = []
    removed_lines = []

    # Get files changed in PR
    for file in pr.get_files():
        # Skip files that are too large or binary
        if not file.patch:
            continue

        # Parse the patch to extract changes
        for line in file.patch.split("\n"):
            # Skip diff headers and context lines
            if not line.startswith("+") and not line.startswith("-"):
                continue
            # Skip diff markers
            if line.startswith("+++") or line.startswith("---"):
                continue

            if line.startswith("+"):
                # Clean up the line and skip empty ones
                clean_line = line[1:].strip()
                if clean_line and not re.match(r"^[\s{}()]*$", clean_line):
                    added_lines.append(f"{file.filename}: {clean_line}")
            elif line.startswith("-"):
                # Clean up the line and skip empty ones
                clean_line = line[1:].strip()
                if clean_line and not re.match(r"^[\s{}()]*$", clean_line):
                    removed_lines.append(f"{file.filename}: {clean_line}")

    return {"added": added_lines, "removed": removed_lines}


def get_github_activity(
    token: str, username: str, org_name: str, repo_name: str
) -> List[GitHubActivity]:
    """
    Fetch GitHub activity (commits and PRs) from the last 48 hours for a specific repository.
    Only includes commits authored by the user and PRs created by the user.
    """
    g: GithubType = Github(token)

    # Calculate time window based on current day
    now = datetime.now(timezone.utc)
    current_day = now.weekday()  # Monday is 0, Sunday is 6

    # If it's Sunday (6) or Monday (0), look back to Friday
    if current_day == 6:  # Sunday
        since = now - timedelta(days=2)  # Look back to Friday
    elif current_day == 0:  # Monday
        since = now - timedelta(days=3)  # Look back to Friday
    else:
        since = now - timedelta(hours=48)  # Standard 48-hour window

    activity: List[GitHubActivity] = []

    try:
        # Get authenticated user
        auth_user: NamedUser = g.get_user()
        print(f"Authenticated as: {auth_user.login}")

        # List accessible repositories from stride-nyc
        print("\nAccessible stride-nyc repositories:")
        for repo in g.get_user().get_repos():  # type: Repository
            if repo.full_name.startswith("stride-nyc/"):
                print(f"- {repo.full_name}")

        # Try to get repository directly
        repo: Repository = g.get_repo(f"{org_name}/{repo_name}")
        print(f"\nSuccessfully accessed repository: {repo.full_name}")

        # Get commits authored by user in last 48 hours
        try:
            commits: PaginatedList[GitCommit] = repo.get_commits(
                author=username, since=since
            )
            for commit in commits:  # type: GitCommit
                activity.append(
                    {
                        "type": "commit",
                        "repo": repo.name,
                        "message": commit.commit.message,
                        "sha": commit.sha[:7],
                        "date": commit.commit.author.date,
                    }
                )
        except Exception as e:
            print(f"Error fetching commits: {e}")

        # Get PRs created by user in last 48 hours
        try:
            pulls: PaginatedList[PullRequest] = repo.get_pulls(state="all")
            for pr in pulls:  # type: PullRequest
                # Only include PRs created by user in last 48 hours
                if pr.user.login == username and pr.created_at > since:
                    # Get PR diff
                    try:
                        diff = get_pr_diff(pr)
                        activity.append(
                            {
                                "type": "pr",
                                "repo": repo.name,
                                "title": pr.title,
                                "number": pr.number,
                                "status": pr.state,  # 'open' or 'closed'
                                "date": pr.created_at,
                                "added_lines": diff["added"],
                                "removed_lines": diff["removed"],
                            }
                        )
                    except Exception as e:
                        print(f"Error fetching diff for PR #{pr.number}: {e}")
                        # Still add PR without diff
                        activity.append(
                            {
                                "type": "pr",
                                "repo": repo.name,
                                "title": pr.title,
                                "number": pr.number,
                                "status": pr.state,
                                "date": pr.created_at,
                            }
                        )
        except Exception as e:
            print(f"Error fetching PRs: {e}")

    except Exception as e:
        print(f"Error accessing repository: {e}")

    # Sort activity by date, most recent first
    activity.sort(key=lambda x: x["date"], reverse=True)
    return activity


def get_mock_jira_tickets() -> List[MockJiraTicket]:
    """Mock function to simulate Jira ticket data."""
    return [
        MockJiraTicket("PROJ-123", "Implement OAuth flow", "In Progress"),
        MockJiraTicket("PROJ-124", "Add WebSocket support", "To Do"),
    ]


def generate_standup_summary(
    github_activity: List[GitHubActivity], jira_tickets: List[MockJiraTicket]
) -> str:
    """Generate a standup summary from GitHub and Jira data."""
    summary: List[str] = []

    # Add GitHub activity
    if github_activity:
        # Determine time window message
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day in [0, 6]:  # Sunday or Monday
            summary.append("🔨 Recent Activity (Since Friday):")
        else:
            summary.append("🔨 Recent Activity (Last 48 Hours):")
        for item in github_activity:
            date_str = item["date"].strftime("%Y-%m-%d %H:%M")
            if item["type"] == "commit":
                summary.append(
                    f"  • [{date_str}] Committed: {item['message']} ({item['repo']}@{item['sha']})"
                )
            else:  # PR
                pr_summary = [
                    f"  • [{date_str}] PR: {item['title']} (#{item['number']} in {item['repo']} - {item['status']})"
                ]

                # Add diff summary if available
                if "added_lines" in item and "removed_lines" in item:
                    added = item["added_lines"]
                    removed = item["removed_lines"]
                    if added or removed:
                        pr_summary.append("    Changes:")
                        if added:
                            pr_summary.append(f"      Added ({len(added)} lines):")
                            # Show up to 5 added lines
                            for line in added[:5]:
                                pr_summary.append(f"      + {line}")
                            if len(added) > 5:
                                pr_summary.append(
                                    f"      + ... and {len(added) - 5} more"
                                )
                        if removed:
                            pr_summary.append(f"      Removed ({len(removed)} lines):")
                            # Show up to 5 removed lines
                            for line in removed[:5]:
                                pr_summary.append(f"      - {line}")
                            if len(removed) > 5:
                                pr_summary.append(
                                    f"      - ... and {len(removed) - 5} more"
                                )

                summary.extend(pr_summary)
    else:
        # Determine time window message for no activity
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day in [0, 6]:  # Sunday or Monday
            summary.append("No GitHub activity since Friday")
        else:
            summary.append("No GitHub activity in the last 48 hours")

    # Add Jira tickets
    summary.append("\n📋 Current Tickets:")
    for ticket in jira_tickets:
        summary.append(f"  • {ticket.key}: {ticket.summary} ({ticket.status})")

    # Add estimated completion
    summary.append("\n⏰ Estimated Completion:")
    summary.append("  • End of week")  # Mock estimate

    # Add blockers (mock)
    summary.append("\n🚧 Blockers:")
    summary.append("  • None currently")

    return "\n".join(summary)


def main() -> None:
    # Get GitHub configuration from environment variables
    github_token: Optional[str] = os.getenv("GITHUB_TOKEN")
    github_username: Optional[str] = os.getenv("GITHUB_USERNAME")
    github_org: str = "stride-nyc"  # Organization name
    github_repo: str = "conductor"  # Repository name

    if not github_token or not github_username:
        print(
            "Error: Please set GITHUB_TOKEN and GITHUB_USERNAME environment variables"
        )
        return

    try:
        # Fetch GitHub activity for specific repository
        activity = get_github_activity(
            github_token, github_username, github_org, github_repo
        )

        # Get mock Jira tickets
        tickets = get_mock_jira_tickets()

        # Generate summary
        summary = generate_standup_summary(activity, tickets)

        print("\n=== 🌟 Daily Standup Summary ===\n")
        print(summary)
        print("\n===============================")

    except Exception as e:
        print(f"Error generating standup summary: {e}")


if __name__ == "__main__":
    main()
