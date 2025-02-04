import os
from typing import Dict, List

from dotenv import load_dotenv
from github import Github
from openai import OpenAI
from rich.console import Console

load_dotenv()
console = Console()


def log_anthropic_message(system: str, content: str) -> None:
    """Log a message using Deepseek R1 model via OpenRouter."""
    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.getenv("GITUP_OPENROUTER_API_KEY"),
    )

    response = client.chat.completions.create(
        extra_headers={
            "HTTP-Referer": "https://github.com/yourusername/yourrepo",  # Update with your repo URL
            "X-Title": "GitUp",  # Your project name
        },
        model="deepseek-chat",  # Deepseek model name on OpenRouter
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ],
        max_tokens=1000,
    )
    console.print(
        f"[bold green]Deepseek Response:[/bold green] {response.choices[0].message.content}"
    )


def get_merged_changes(
    token: str, username: str, org_name: str, repo_name: str
) -> List[Dict]:
    """Get merged changes from GitHub."""
    github = Github(token)
    repo = github.get_repo(f"{org_name}/{repo_name}")
    merged_pulls = repo.get_pulls(state="closed", sort="created", direction="desc")

    changes = []
    for pull in merged_pulls:
        if pull.merged and pull.user.login == username:
            changes.append(
                {
                    "title": pull.title,
                    "body": pull.body,
                    "url": pull.html_url,
                    "merged_at": pull.merged_at,
                    "files": [f.filename for f in pull.get_files()],
                }
            )
    return changes


def analyze_technical_changes(changes: List[Dict]) -> str:
    """Analyze technical changes from merged PRs."""
    system_prompt = "Analyze these code changes and summarize the technical impact:"
    content = "\n".join([f"{change['title']}\n{change['body']}" for change in changes])
    log_anthropic_message(system_prompt, content)
    return content


def generate_standup_update(changes: List[Dict]) -> str:
    """Generate a standup update from merged changes."""
    system_prompt = "Generate a concise standup update based on these changes:"
    content = "\n".join([f"{change['title']}\n{change['body']}" for change in changes])
    log_anthropic_message(system_prompt, content)
    return content


def display_summary(changes: List[Dict]) -> None:
    """Generate and display a standup summary from merged changes."""
    if changes:
        console.print("\n[bold cyan]🔄 Code Changes[/bold cyan]\n")

        def display_tree(title: str, content: str, emoji_list: List[str]) -> None:
            console.print(f"[bold]{emoji_list[0]} {title}[/bold]")
            for line in content.split("\n"):
                if line.strip():
                    console.print(f"  {emoji_list[1]} {line}")

        for change in changes:
            display_tree(
                f"{change['title']} ({change['merged_at'].strftime('%Y-%m-%d')})",
                change["body"],
                ["📝", "📄"],
            )
            console.print(f"  🔗 [link={change['url']}]View PR[/link]")
    else:
        console.print("[bold yellow]No merged changes found.[/bold yellow]")


def main() -> None:
    """Main function to run the prototype."""
    token = os.getenv("GITHUB_TOKEN")
    username = os.getenv("GITHUB_USERNAME")
    org_name = os.getenv("GITHUB_ORG")
    repo_name = os.getenv("GITHUB_REPO")

    required_vars = {
        "GITHUB_TOKEN": token,
        "GITHUB_USERNAME": username,
        "GITHUB_ORG": org_name,
        "GITHUB_REPO": repo_name,
        "GITUP_OPENROUTER_API_KEY": os.getenv("GITUP_OPENROUTER_API_KEY")
    }
    
    missing_vars = [name for name, value in required_vars.items() if not value]
    
    if missing_vars:
        console.print("[bold red]Missing required environment variables:[/bold red]")
        for var in missing_vars:
            console.print(f"  - {var}")
        console.print("\nPlease set these variables in your .env file or environment.")
        return

    changes = get_merged_changes(token, username, org_name, repo_name)
    analyze_technical_changes(changes)
    generate_standup_update(changes)
    display_summary(changes)


if __name__ == "__main__":
    main()
