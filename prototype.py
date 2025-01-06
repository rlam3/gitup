import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional  # noqa: UP035
from urllib.request import Request, urlopen

import anthropic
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

# Initialize Anthropic client
anthropic_key = os.getenv("ANTHROPIC_API_KEY")
if not anthropic_key:
    raise ValueError("ANTHROPIC_API_KEY environment variable is required")
CLAUDE = anthropic.Anthropic(api_key=anthropic_key)


# Mock Jira data structure
class MockJiraTicket:
    def __init__(self, key: str, summary: str, status: str):
        self.key = key
        self.summary = summary
        self.status = status


# Type aliases for GitHub activity
GitHubActivity = Dict[str, str | datetime | int | List[str]]
PRDiff = Dict[str, List[str]]


def analyze_changes(diff_text: str, title: str = "", description: str = "") -> str:
    """
    Use Claude to analyze code changes and provide insights.
    """
    if not diff_text.strip():
        print(f"\n⚠️  No changes to analyze for: {title}")
        return "No changes to analyze"

    print(f"\n🔍 Analyzing changes for: {title}")
    print(
        f"📝 Description: {description[:200]}..."
        if description
        else "No description provided"
    )

    # Count actual changes (added/removed lines)
    change_count = len(
        [l for l in diff_text.split("\n") if l.startswith("+") or l.startswith("-")]
    )
    total_lines = len(diff_text.split("\n"))
    print(f"📊 Changes: {change_count} modified lines in {total_lines} total lines")

    # Print a sample of the actual changes
    print("\nSample changes:")
    changes_shown = 0
    for line in diff_text.split("\n"):
        if line.startswith("+") or line.startswith("-"):
            if changes_shown < 5:
                print(f"  {line[:100]}...")
                changes_shown += 1
            else:
                remaining = (
                    sum(
                        1
                        for l in diff_text.split("\n")
                        if l.startswith("+") or l.startswith("-")
                    )
                    - 5
                )
                if remaining > 0:
                    print(f"  ... and {remaining} more changes")
                break

    prompt = f"""You are a helpful assistant analyzing code changes. Please provide a concise, technical summary of the following changes:

Title: {title}
Description: {description}

Changes:
{diff_text}

Please provide a brief, technical summary that includes:
1. The main purpose of these changes
2. Key technical changes (new dependencies, API changes, etc.)
3. Potential impact on the system

Focus on the most significant changes and keep your response to 2-3 clear, technical sentences."""

    print("\n📤 Sending request to Claude...")

    try:
        message = CLAUDE.messages.create(
            model="claude-3-opus-20240229",
            max_tokens=1000,
            temperature=0,
            system="You are a helpful assistant that analyzes code changes and provides concise, technical summaries focused on the most significant changes.",
            messages=[{"role": "user", "content": prompt}],
        )
        analysis = message.content
        print("\n📥 Received analysis from Claude:")
        print("=" * 40)
        print(analysis)
        print("=" * 40)
        return analysis
    except Exception as e:
        print(f"\n❌ Error generating analysis: {e}")
        return "Unable to analyze changes due to an error"


def get_pr_diff(pr: PullRequest) -> PRDiff:
    """
    Get the diff for a PR and extract key changes using GitHub SDK.
    Returns a dict with 'added' and 'removed' lines.
    """
    added_lines = []
    removed_lines = []
    patches = []

    # Get files changed in PR
    for file in pr.get_files():
        # Skip files that are too large or binary
        if not file.patch:
            continue

        patches.append(f"File: {file.filename}\n{file.patch}")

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

    return {
        "added": added_lines,
        "removed": removed_lines,
        "patches": patches,
    }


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
                # Get commit diff
                try:
                    # Combine patches from all files
                    patches = []
                    for file in commit.files:
                        if file.patch:
                            patches.append(f"File: {file.filename}\n{file.patch}")
                    diff = "\n\n".join(patches)

                    analysis = analyze_changes(diff, title=commit.commit.message)
                    activity.append(
                        {
                            "type": "commit",
                            "repo": repo.name,
                            "message": commit.commit.message,
                            "sha": commit.sha[:7],
                            "date": commit.commit.author.date,
                            "analysis": analysis,
                        }
                    )
                except Exception as e:
                    print(f"Error analyzing commit {commit.sha}: {e}")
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
                    # Get PR diff and analysis
                    try:
                        diff = get_pr_diff(pr)
                        analysis = analyze_changes(
                            "\n".join(diff["patches"]),
                            title=pr.title,
                            description=pr.body or "",
                        )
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
                                "analysis": analysis,
                            }
                        )
                    except Exception as e:
                        print(f"Error analyzing PR #{pr.number}: {e}")
                        # Still add PR without analysis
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
                summary.extend(
                    [
                        f"  • [{date_str}] Committed: {item['message']} ({item['repo']}@{item['sha']})",
                        "    Analysis:",
                        *[
                            f"      {line}"
                            for line in (
                                item.get("analysis", "No analysis available").split(
                                    "\n"
                                )
                                if isinstance(item.get("analysis"), str)
                                else ["No analysis available"]
                            )
                        ],
                    ]
                )
            else:  # PR
                pr_summary = [
                    f"  • [{date_str}] PR: {item['title']} (#{item['number']} in {item['repo']} - {item['status']})"
                ]

                # Add analysis if available
                if "analysis" in item:
                    pr_summary.extend(
                        [
                            "    Analysis:",
                            *[
                                f"      {line}"
                                for line in (
                                    item["analysis"].split("\n")
                                    if isinstance(item["analysis"], str)
                                    else ["No analysis available"]
                                )
                            ],
                        ]
                    )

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
