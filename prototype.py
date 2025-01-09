import os
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple

import anthropic
from dotenv import load_dotenv
from jira import JIRA
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.tree import Tree
from rich.text import Text
from github import Github  # type: ignore
from github.GitCommit import GitCommit  # type: ignore
from github.MainClass import Github as GithubType  # type: ignore
from github.NamedUser import NamedUser  # type: ignore
from github.PaginatedList import PaginatedList
from github.PullRequest import PullRequest
from github.Repository import Repository

# Load environment variables from .env file
load_dotenv()

# Configuration Constants
JIRA_PROJECTS = ["CON"]  # List of Jira project keys to include
JIRA_EXCLUDED_STATUSES = ["closed", "resolved", "backlog"]  # Statuses to filter out
GITHUB_CONFIG = {
    "org": "stride-nyc",      # Organization name
    "repo": "conductor",      # Repository name
    "base": "main",          # Base branch for PRs
}

# Initialize Anthropic client
anthropic_key = os.getenv("ANTHROPIC_API_KEY")
if not anthropic_key:
    raise ValueError("ANTHROPIC_API_KEY environment variable is required")
CLAUDE = anthropic.Anthropic(api_key=anthropic_key)


def log_anthropic_message(system: str, content: str) -> None:
    """Log the complete message being sent to Anthropic."""
    print("\n" + "="*80)
    print("ANTHROPIC MESSAGE:")
    print("-"*40)
    print("System:")
    print(system)
    print("-"*40)
    print("Content:")
    print(content)
    print("="*80 + "\n")


def extract_ticket_ids(text: str) -> Set[str]:
    """Extract Jira ticket IDs from text using regex."""
    # Match common Jira ticket patterns like ABC-123
    pattern = r'[A-Z]+-\d+'
    return set(re.findall(pattern, text))


def get_jira_client() -> Optional[JIRA]:
    """Initialize Jira client from environment variables."""
    jira_server = os.getenv("JIRA_SERVER")
    jira_email = os.getenv("JIRA_EMAIL")
    jira_token = os.getenv("JIRA_API_TOKEN")

    if not all([jira_server, jira_email, jira_token]):
        print("\n⚠️  Jira credentials not found - skipping Jira integration")
        return None

    try:
        return JIRA(
            server=jira_server,
            basic_auth=(jira_email, jira_token)
        )
    except Exception as e:
        print(f"\n❌ Error connecting to Jira: {e}")
        return None


def get_valid_statuses(jira: JIRA) -> List[str]:
    """Get valid status values from Jira."""
    try:
        # Get all available statuses
        statuses = [status.name for status in jira.statuses()]
        if not statuses:
            print("  ❌ No status values found")
            return []
        
        print(f"  ✓ Found valid statuses: {', '.join(statuses)}")
        return statuses
    except Exception as e:
        print(f"  ❌ Error getting statuses: {e}")
        return []


def get_user_tickets(jira: Optional[JIRA], email: str) -> Dict[str, Dict]:
    """Fetch tickets assigned to user within time window."""
    if not jira:
        return {}

    ticket_details = {}
    print(f"\n🎫 Fetching Jira tickets...")

    try:
        # Get valid status values
        statuses = get_valid_statuses(jira)
        if not statuses:
            return {}

        # Calculate time window (same as GitHub)
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day == 0:  # Monday
            since = now - timedelta(days=3)  # Since Friday
            print(f"  Looking for tickets since Friday ({since.strftime('%Y-%m-%d %H:%M:%S')})")
        else:
            since = now - timedelta(hours=48)  # Last 48 hours
            print(f"  Looking for tickets in last 48 hours (since {since.strftime('%Y-%m-%d %H:%M:%S')})")

        # Build JQL query
        # Include any status except excluded ones
        active_statuses = [s for s in statuses if not any(x in s.lower() for x in JIRA_EXCLUDED_STATUSES)]
        
        if not active_statuses:
            print("  ❌ No active status values found")
            return {}
            
        # Format status list with proper quoting
        status_list = ', '.join(f'"{s}"' for s in active_statuses)
        
        # Build project filter
        project_filter = ' OR '.join(f'project = "{p}"' for p in JIRA_PROJECTS)
        
        jql = f"""(
                 assignee = "{email}"
                 OR reporter = "{email}"
                 OR watcher = "{email}"
                )
                AND ({project_filter})
                AND updated >= "{since.strftime('%Y-%m-%d %H:%M')}"
                AND status in ({status_list})
                ORDER BY updated DESC"""

        print("  ⚡ Executing JQL query...")
        issues = jira.search_issues(jql)
        print(f"  Found {len(issues)} tickets")

        for issue in issues:
            # Store ticket details
            updated = datetime.strptime(issue.fields.updated[:19], '%Y-%m-%dT%H:%M:%S')
            ticket_details[issue.key] = {
                "key": issue.key,
                "summary": issue.fields.summary,
                "description": issue.fields.description or "",
                "status": issue.fields.status.name,
                "type": issue.fields.issuetype.name,
                "updated": updated,
                "url": f"{os.getenv('JIRA_SERVER')}/browse/{issue.key}",
                "referenced_by": set(),  # Will store PR numbers that reference this ticket
            }

            # Show match criteria
            matches = []
            try:
                if issue.fields.assignee:
                    matches.append(f"assignee ({issue.fields.assignee.displayName})")
                if issue.fields.reporter:
                    matches.append(f"reporter ({issue.fields.reporter.displayName})")
            except Exception as e:
                print(f"  ⚠️  Error checking user fields: {e}")
            
            print(f"  ✓ {issue.key}: {issue.fields.status.name}")
            print(f"    Summary: {issue.fields.summary}")
            print(f"    Matched as: {', '.join(matches)}")
            print(f"    Last updated: {updated.strftime('%Y-%m-%d %H:%M:%S')}")
            print("")  # Add blank line between tickets

    except Exception as e:
        print(f"  ❌ Error fetching tickets: {e}")

    return ticket_details


def get_merged_changes(
    token: str, username: str, org_name: str, repo_name: str, jira: Optional[JIRA] = None,
    jira_email: Optional[str] = None
) -> Tuple[List[Dict], Dict[str, Dict]]:
    """
    Fetch merged changes and Jira tickets by the user.
    Returns a tuple of (changes, tickets).
    """
    start_time = datetime.now()
    g: GithubType = Github(token)
    changes = []

    try:
        print("\n🔄 Fetching GitHub data...")
        print(f"Started at: {start_time.strftime('%H:%M:%S')}")

        # Get authenticated user
        auth_user: NamedUser = g.get_user()
        print(f"✓ Authenticated as: {auth_user.login}")

        # Get repository
        repo: Repository = g.get_repo(f"{org_name}/{repo_name}")
        print(f"✓ Connected to repository: {repo.full_name}")

        # Calculate time window
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day in [0, 6]:  # Sunday or Monday
            since = now - timedelta(days=3 if current_day == 0 else 2)
        else:
            since = now - timedelta(hours=48)

        # First get all user's tickets in the time window
        tickets = get_user_tickets(jira, jira_email) if jira_email else {}

        # Get merged PRs within time window
        print("\n🔍 Searching for merged PRs since", since.strftime("%Y-%m-%d %H:%M:%S"))
        pulls: PaginatedList[PullRequest] = repo.get_pulls(
            state="closed",  # We want merged PRs
            sort="updated",  # Sort by most recently updated
            direction="desc",  # Newest first
            base=GITHUB_CONFIG["base"],  # Only PRs merged to configured base branch
        )

        # Get first page of results
        print("  Fetching first page of PRs...")
        recent_pulls = []
        for pr in pulls:
            # Stop if we hit a PR older than our window
            if pr.updated_at < since:
                break
            recent_pulls.append(pr)
        print(f"  Found {len(recent_pulls)} PRs between {since.strftime('%Y-%m-%d %H:%M:%S')} and {now.strftime('%Y-%m-%d %H:%M:%S')}")

        pr_count = 0
        total_prs = 0
        for pr in recent_pulls:
            total_prs += 1
            print(f"\r  Checking PR #{pr.number}...", end="", flush=True)
            
            # Only include recently merged PRs by the user
            if pr.merged and pr.merged_at > since and pr.user.login == username:
                print(f"\r  Found matching PR #{pr.number} (merged by {username} at {pr.merged_at.strftime('%Y-%m-%d %H:%M:%S')})")
                pr_count += 1
                print(f"\n📦 Processing PR #{pr.number}: {pr.title}")
                print(f"  Merged at: {pr.merged_at.strftime('%Y-%m-%d %H:%M:%S')}")

                # Extract ticket IDs from PR title and body
                referenced_tickets = extract_ticket_ids(pr.title)
                if pr.body:
                    referenced_tickets.update(extract_ticket_ids(pr.body))

                # Get commit messages and extract ticket IDs
                print("  ⚡ Fetching commits...")
                commit_messages = []
                commit_count = 0
                for commit in pr.get_commits():
                    commit_count += 1
                    message = commit.commit.message
                    commit_messages.append(f"- {message}")
                    referenced_tickets.update(extract_ticket_ids(message))
                print(f"  ✓ Found {commit_count} commits")

                # Update tickets with PR references
                for ticket_id in referenced_tickets:
                    if ticket_id in tickets:
                        tickets[ticket_id]["referenced_by"].add(pr.number)

                # Get PR diff using compare API
                print("  ⚡ Fetching PR diff...")
                try:
                    # Get base and head SHAs
                    base = pr.base.sha
                    head = pr.head.sha
                    
                    # Use compare API to get complete diff
                    comparison = repo.compare(base, head)
                    print(f"  ✓ Comparing {base[:7]}...{head[:7]}")
                    
                    # Get the complete diff from all changed files
                    patches = []
                    for file in comparison.files:
                        if file.patch:
                            patches.append(f"File: {file.filename}\n{file.patch}")
                    print(f"  ✓ Got unified diff ({len(patches)} files changed)")
                except Exception as e:
                    print(f"  ❌ Error getting diff: {e}")
                    patches = []

                # Log data sizes before combining
                print("\n  📊 Data summary:")
                print(f"    Title: {len(pr.title)} chars")
                print(f"    Body: {len(pr.body or '')} chars")
                print(f"    Commits: {len(commit_messages)} messages")
                print(f"    Referenced tickets: {len(referenced_tickets)}")
                patch_size = sum(len(p) for p in patches)
                print(f"    Patches: {patch_size:,} chars")

                try:
                    # Combine all context
                    print("  ⚡ Combining data...")
                    changes.append(
                        {
                            "type": "merged_pr",
                            "title": pr.title,
                            "number": pr.number,
                            "body": pr.body or "",
                            "merged_at": pr.merged_at,
                            "commits": commit_messages,
                            "diffs": patches,
                            "referenced_tickets": list(referenced_tickets)
                        }
                    )
                    print("  ✓ Data combined successfully")
                except Exception as e:
                    print(f"  ❌ Error combining data: {e}")

    except Exception as e:
        print(f"\n❌ Error accessing repository: {e}")
        return [], {}

    print("\n⚡ Sorting changes by merge date...")
    try:
        changes.sort(key=lambda x: x["merged_at"], reverse=True)
        print("✓ Sort complete")
    except Exception as e:
        print(f"❌ Error during sort: {e}")
    
    end_time = datetime.now()
    duration = end_time - start_time
    print(f"\n✅ GitHub data fetch complete")
    print(f"Duration: {duration.total_seconds():.1f} seconds")
    print(f"Found {len(changes)} merged PRs with {sum(len(pr['diffs']) for pr in changes):,} total diff lines")
    print(f"Found {len(tickets)} related Jira tickets")
    
    return changes, tickets


def analyze_technical_changes(changes: List[Dict], tickets: Dict[str, Dict]) -> str:
    """Generate a technical analysis of the code changes."""
    if not changes:
        return "No merged changes found in the specified time period."

    start_time = datetime.now()
    print("\n🔍 Starting analysis...")
    print(f"Started at: {start_time.strftime('%H:%M:%S')}")

    # Build context for Claude
    print("\n⚡ Building context for analysis...")
    context = []
    
    # First add ticket context
    if tickets:
        context.append("\nRelated Jira Tickets:")
        for ticket in tickets.values():
            context.append(f"{ticket['key']} - {ticket['summary']} ({ticket['status']})")
            if ticket['description']:
                context.append("Description:")
                context.append(ticket['description'])
            if ticket['referenced_by']:
                context.append(f"Referenced by PRs: {', '.join(map(str, ticket['referenced_by']))}")
            context.append("")  # Add blank line between tickets
    
    # Then add PR context
    for pr in changes:
        print(f"\nProcessing PR #{pr['number']}: {pr['title']}")
        
        # Add PR title and description
        context.append(f"\nPull Request #{pr['number']}: {pr['title']}")
        if pr["body"]:
            print("  ✓ Adding PR description")
            context.append(pr["body"])
        
        # Add key commit messages (skip merge commits)
        print("  ⚡ Processing commit messages...")
        commit_count = 0
        for msg in pr["commits"]:
            if not msg.startswith("- Merge"):  # Skip merge commits
                context.append(msg)
                commit_count += 1
        print(f"  ✓ Added {commit_count} commit messages")
        
        # Add important file changes
        print("  ⚡ Processing file changes...")
        file_count = 0
        for diff in pr["diffs"]:
            if not diff.startswith("File: .gitignore") and not diff.startswith("File: package-lock.json"):
                context.append(diff)
                file_count += 1
        print(f"  ✓ Added {file_count} file diffs")

    total_size = sum(len(line) for line in context)
    print(f"\n📊 Context size: {total_size:,} characters")
    if total_size > 100000:
        print("⚠️  Large context detected - analysis may take longer")

    prompt = f"""You are a technical lead reviewing a series of merged changes and their related tickets. Please analyze these changes and provide a concise, structured summary:

{chr(10).join(context)}

Format your response as follows:

🎯 Main Goal:
- One sentence describing the primary objective

📦 Key Changes:
- Bullet point 1
- Bullet point 2
- Bullet point 3

🏗️ Architecture Impact:
- Bullet point 1
- Bullet point 2

🔄 Follow-up Tasks:
- Bullet point 1
- Bullet point 2

Keep each bullet point concise (1-2 lines) and focus on the most important aspects."""

    system = "You are a technical lead providing comprehensive analysis of code changes and their architectural impact."
    print("\n📤 Sending request to Claude...")
    print(f"Request size: {len(prompt):,} characters")
    try:
        log_anthropic_message(system, prompt)
        message = CLAUDE.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=2000,
            temperature=0,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        analysis = str(message.content)
        end_time = datetime.now()
        duration = end_time - start_time
        print("\n📥 Received analysis from Claude")
        print(f"Analysis duration: {duration.total_seconds():.1f} seconds")
        print("=" * 40)
        print(analysis)
        print("=" * 40)
        return analysis
    except Exception as e:
        print(f"\n❌ Error generating analysis: {e}")
        return "Unable to analyze changes due to an error"


def generate_standup_update(changes: List[Dict], tickets: Dict[str, Dict]) -> str:
    """Generate a standup-focused summary of recent changes."""
    if not changes and not tickets:
        return "No activity found in the specified time period."

    print("\n🔍 Generating standup update...")
    context = []
    
    # First add ticket context
    if tickets:
        context.append("\nJira Tickets:")
        for ticket in tickets.values():
            context.append(f"{ticket['key']} - {ticket['summary']} ({ticket['status']})")
            if ticket['description']:
                context.append("Description:")
                context.append(ticket['description'])
            if ticket['referenced_by']:
                context.append(f"Referenced by PRs: {', '.join(map(str, ticket['referenced_by']))}")
            context.append("")  # Add blank line between tickets
    
    # Then add PR context
    for pr in changes:
        # Add PR title and description
        context.append(f"\nPull Request #{pr['number']}: {pr['title']}")
        if pr["body"]:
            context.append(pr["body"])
        
        # Add commit messages (skip merge commits)
        for msg in pr["commits"]:
            if not msg.startswith("- Merge"):
                context.append(msg)

    prompt = f"""You are generating a daily standup update. Based on the recent code changes and Jira tickets, provide a clear summary that would be helpful for a team standup meeting:

{chr(10).join(context)}

Format your response as follows:

📝 What I Completed:
- Summarize the main accomplishments from merged PRs and completed tickets
- Focus on business value and user-facing changes

🏗️ What I'm Working On:
- Extract current work in progress from PR descriptions, commits, and in-progress tickets
- Include technical challenges being addressed

⏱️ Time Estimate:
- Provide a rough estimate for completing the current work
- Consider complexity shown in the code changes and remaining ticket work

🚧 Blockers:
- Identify any blockers or dependencies from PR comments and ticket statuses
- Note any architectural decisions needed

Keep each section brief and focused on what the team needs to know."""

    system = "You are a developer preparing a concise standup update for your team."
    print("\n📤 Sending request to Claude...")
    print(f"Request size: {len(prompt):,} characters")
    try:
        log_anthropic_message(system, prompt)
        message = CLAUDE.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=2000,
            temperature=0,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return str(message.content)
    except Exception as e:
        print(f"\n❌ Error generating standup update: {e}")
        return "Unable to generate standup update due to an error"


def display_summary(changes: List[Dict], tickets: Dict[str, Dict]) -> None:
    """Generate and display a standup summary from merged changes."""
    console = Console()
    
    # Print header
    console.print("\n[bold cyan]🌟 Daily Standup Summary[/bold cyan]\n")

    # Determine time window message
    now = datetime.now(timezone.utc)
    current_day = now.weekday()
    if current_day in [0, 6]:  # Sunday or Monday
        console.print("[bold]🔨 Recent Activity (Since Friday):[/bold]\n")
    else:
        console.print("[bold]🔨 Recent Activity (Last 48 Hours):[/bold]\n")

    # Print Jira tickets
    if tickets:
        console.print("[bold cyan]🎫 Jira Tickets[/bold cyan]\n")
        for ticket in tickets.values():
            status_color = {
                "In Progress": "yellow",
                "Review": "cyan",
                "Done": "green"
            }.get(ticket["status"], "white")
            
            panel_content = [
                f"[link={ticket['url']}]{ticket['key']}[/link] - {ticket['summary']}",
                f"[{status_color}]{ticket['status']}[/{status_color}]",
            ]
            
            if ticket["referenced_by"]:
                pr_refs = ", ".join(f"#{num}" for num in ticket["referenced_by"])
                panel_content.append(f"[dim]Referenced by PRs: {pr_refs}[/dim]")
            
            console.print(Panel("\n".join(panel_content), expand=False))

    # Print PRs and commits
    if changes:
        console.print("\n[bold cyan]🔄 Code Changes[/bold cyan]\n")
        for pr in changes:
            # PR header
            console.print(Panel(
                f"[bold cyan]PR #{pr['number']}:[/bold cyan] {pr['title']}\n"
                f"[dim]Merged at: {pr['merged_at'].strftime('%Y-%m-%d %H:%M')}[/dim]",
                expand=False
            ))
            
            # Referenced tickets
            if pr.get("referenced_tickets"):
                console.print("\n[bold]Referenced Tickets:[/bold]")
                for ticket_id in pr["referenced_tickets"]:
                    if ticket_id in tickets:
                        ticket = tickets[ticket_id]
                        status_color = {
                            "In Progress": "yellow",
                            "Review": "cyan",
                            "Done": "green"
                        }.get(ticket["status"], "white")
                        
                        console.print(
                            f"  [link={ticket['url']}]{ticket['key']}[/link] - "
                            f"{ticket['summary']} "
                            f"[{status_color}]({ticket['status']})[/{status_color}]"
                        )
            
            # Commits
            if pr["commits"]:
                console.print("\n[bold]Commits:[/bold]")
                for commit in pr["commits"]:
                    console.print(f"  {commit}")

        # Print technical analysis and standup update
        def display_tree(title: str, content: str, emoji_list: List[str]) -> None:
            """Helper function to display a tree with sections and bullet points."""
            console.print(f"\n[bold]{title}[/bold]")
            tree = Tree("")
            current_section = None
            
            # Clean up and parse the content
            if "[TextBlock(text='" in content:
                content = content.split("[TextBlock(text='")[1].split("', type='text')]")[0]
            content = content.replace("\\n", "\n")
            
            for line in content.split("\n"):
                line = line.strip()
                if not line:
                    continue
                
                # Handle section headers
                if any(emoji in line for emoji in emoji_list):
                    current_section = tree.add(f"[bold cyan]{line}[/bold cyan]")
                # Handle bullet points
                elif line.startswith("- "):
                    if current_section:
                        current_section.add(f"[white]{line[2:]}[/white]")
                    else:
                        tree.add(f"[white]{line[2:]}[/white]")
            
            console.print(Panel(tree, expand=False))

        # Display technical analysis
        technical_analysis = analyze_technical_changes(changes, tickets)
        if technical_analysis and technical_analysis != "Unable to analyze changes due to an error":
            display_tree("📊 Technical Analysis", technical_analysis, ["🎯", "📦", "🏗️", "🔄"])

        # Display standup update
        standup_update = generate_standup_update(changes, tickets)
        if standup_update and standup_update != "Unable to generate standup update due to an error":
            display_tree("🎯 Standup Update", standup_update, ["📝", "🏗️", "⏱️", "🚧"])

    else:
        # No changes message
        console.print("[yellow]No merged changes in the specified time period[/yellow]")


def main() -> None:
    console = Console()
    
    # Get configuration from environment variables
    github_token: Optional[str] = os.getenv("GITHUB_TOKEN")
    github_username: Optional[str] = os.getenv("GITHUB_USERNAME")
    jira_email: Optional[str] = os.getenv("JIRA_EMAIL")
    github_org: str = GITHUB_CONFIG["org"]
    github_repo: str = GITHUB_CONFIG["repo"]

    if not github_token or not github_username:
        console.print(
            "[red]Error: Please set GITHUB_TOKEN and GITHUB_USERNAME environment variables[/red]"
        )
        return

    if not jira_email:
        console.print(
            "[red]Error: Please set JIRA_EMAIL environment variable[/red]"
        )
        return

    try:
        # Initialize Jira client
        jira = get_jira_client()

        # Fetch merged changes and tickets
        changes, tickets = get_merged_changes(
            github_token, github_username, github_org, github_repo, jira, jira_email
        )

        # Display summaries
        display_summary(changes, tickets)

    except Exception as e:
        console.print(f"[red]Error generating summary: {e}[/red]")


if __name__ == "__main__":
    main()
