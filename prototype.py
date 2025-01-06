import os
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import anthropic
from dotenv import load_dotenv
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

# Initialize Anthropic client
anthropic_key = os.getenv("ANTHROPIC_API_KEY")
if not anthropic_key:
    raise ValueError("ANTHROPIC_API_KEY environment variable is required")
CLAUDE = anthropic.Anthropic(api_key=anthropic_key)


def get_merged_changes(
    token: str, username: str, org_name: str, repo_name: str
) -> List[Dict]:
    """
    Fetch merged changes (PRs and their associated commits) by the user.
    Focus on what was actually integrated into the codebase.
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

        # Get merged PRs within time window
        print("\n🔍 Searching for merged PRs since", since.strftime("%Y-%m-%d %H:%M:%S"))
        pulls: PaginatedList[PullRequest] = repo.get_pulls(
            state="closed",  # We want merged PRs
            sort="updated",  # Sort by most recently updated
            direction="desc",  # Newest first
            base="main",     # Only PRs merged to main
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

                # Get commit messages
                print("  ⚡ Fetching commits...")
                commit_messages = []
                commit_count = 0
                for commit in pr.get_commits():
                    commit_count += 1
                    commit_messages.append(f"- {commit.commit.message}")
                print(f"  ✓ Found {commit_count} commits")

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
                        }
                    )
                    print("  ✓ Data combined successfully")
                except Exception as e:
                    print(f"  ❌ Error combining data: {e}")

    except Exception as e:
        print(f"\n❌ Error accessing repository: {e}")
        return []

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
    
    return changes


def analyze_technical_changes(changes: List[Dict]) -> str:
    """Generate a technical analysis of the code changes."""
    if not changes:
        return "No merged changes found in the specified time period."

    start_time = datetime.now()
    print("\n🔍 Starting analysis...")
    print(f"Started at: {start_time.strftime('%H:%M:%S')}")

    # Build context for Claude
    print("\n⚡ Building context for analysis...")
    context = []
    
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

    prompt = f"""You are a technical lead reviewing a series of merged changes. Please analyze these changes and provide a concise, structured summary:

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

    print("\n📤 Sending request to Claude...")
    print(f"Request size: {len(prompt):,} characters")
    try:
        message = CLAUDE.messages.create(
            model="claude-3-opus-20240229",
            max_tokens=2000,
            temperature=0,
            system="You are a technical lead providing comprehensive analysis of code changes and their architectural impact.",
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


def generate_standup_update(changes: List[Dict]) -> str:
    """Generate a standup-focused summary of recent changes."""
    if not changes:
        return "No merged changes found in the specified time period."

    print("\n🔍 Generating standup update...")
    context = []
    
    for pr in changes:
        # Add PR title and description
        context.append(f"\nPull Request #{pr['number']}: {pr['title']}")
        if pr["body"]:
            context.append(pr["body"])
        
        # Add commit messages (skip merge commits)
        for msg in pr["commits"]:
            if not msg.startswith("- Merge"):
                context.append(msg)

    prompt = f"""You are generating a daily standup update. Based on the recent code changes, provide a clear summary that would be helpful for a team standup meeting:

{chr(10).join(context)}

Format your response as follows:

📝 What I Completed:
- Summarize the main accomplishments from the merged PRs
- Focus on business value and user-facing changes

🏗️ What I'm Working On:
- Extract current work in progress from PR descriptions and commits
- Include technical challenges being addressed

⏱️ Time Estimate:
- Provide a rough estimate for completing the current work
- Consider complexity shown in the code changes

🚧 Blockers:
- Identify any blockers or dependencies from PR comments
- Note any architectural decisions needed

Keep each section brief and focused on what the team needs to know."""

    try:
        message = CLAUDE.messages.create(
            model="claude-3-opus-20240229",
            max_tokens=2000,
            temperature=0,
            system="You are a developer preparing a concise standup update for your team.",
            messages=[{"role": "user", "content": prompt}],
        )
        return str(message.content)
    except Exception as e:
        print(f"\n❌ Error generating standup update: {e}")
        return "Unable to generate standup update due to an error"


def display_summary(changes: List[Dict]) -> None:
    """Generate and display a standup summary from merged changes."""
    console = Console()
    
    # Print header
    console.print("\n[bold cyan]🌟 Daily Standup Summary[/bold cyan]\n")

    if changes:
        # Determine time window message
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day in [0, 6]:  # Sunday or Monday
            console.print("[bold]🔨 Recent Activity (Since Friday):[/bold]\n")
        else:
            console.print("[bold]🔨 Recent Activity (Last 48 Hours):[/bold]\n")

        # Print PRs and commits
        for pr in changes:
            # PR header
            console.print(Panel(
                f"[bold cyan]PR #{pr['number']}:[/bold cyan] {pr['title']}\n"
                f"[dim]Merged at: {pr['merged_at'].strftime('%Y-%m-%d %H:%M')}[/dim]",
                expand=False
            ))
            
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
        technical_analysis = analyze_technical_changes(changes)
        if technical_analysis and technical_analysis != "Unable to analyze changes due to an error":
            display_tree("📊 Technical Analysis", technical_analysis, ["🎯", "📦", "🏗️", "🔄"])

        # Display standup update
        standup_update = generate_standup_update(changes)
        if standup_update and standup_update != "Unable to generate standup update due to an error":
            display_tree("🎯 Standup Update", standup_update, ["📝", "🏗️", "⏱️", "🚧"])

    else:
        # No changes message
        now = datetime.now(timezone.utc)
        current_day = now.weekday()
        if current_day in [0, 6]:  # Sunday or Monday
            console.print("[yellow]No merged changes since Friday[/yellow]")
        else:
            console.print("[yellow]No merged changes in the last 48 hours[/yellow]")


def main() -> None:
    console = Console()
    
    # Get GitHub configuration from environment variables
    github_token: Optional[str] = os.getenv("GITHUB_TOKEN")
    github_username: Optional[str] = os.getenv("GITHUB_USERNAME")
    github_org: str = "stride-nyc"  # Organization name
    github_repo: str = "conductor"  # Repository name

    if not github_token or not github_username:
        console.print(
            "[red]Error: Please set GITHUB_TOKEN and GITHUB_USERNAME environment variables[/red]"
        )
        return

    try:
        # Fetch merged changes
        changes = get_merged_changes(
            github_token, github_username, github_org, github_repo
        )

        # Display both summaries
        display_summary(changes)

    except Exception as e:
        console.print(f"[red]Error generating summary: {e}[/red]")


if __name__ == "__main__":
    main()
