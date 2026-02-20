import os
from typing import Dict, List

from dotenv import load_dotenv
from github import Github
from langchain_community.chat_models import ChatOpenAI
from langchain.schema import SystemMessage, HumanMessage
from rich.console import Console

load_dotenv()
console = Console()


def log_langchain_message(system: str, content: str) -> str:
    """Call the LLM using Deepseek R1 via OpenRouter with LangChain and return its response."""
    try:
        console.print("[bold magenta]Initializing LLM...[/bold magenta]")
        llm = ChatOpenAI(
            openai_api_base="https://openrouter.ai/api/v1",
            openai_api_key=os.getenv("GITUP_OPENROUTER_API_KEY"),
            model_name="deepseek/deepseek-r1-distill-llama-70b:free",
            max_tokens=1000,
        )
        messages = [SystemMessage(content=system), HumanMessage(content=content)]
        console.print(
            "[bold magenta]Sending the following messages to LLM:[/bold magenta]"
        )
        console.print(f"System message: {system}")
        console.print(
            f"User message: {content[:500]}{'...' if len(content) > 500 else ''}"
        )  # print first 500 chars

        # Use the recommended 'invoke' method
        response = llm.invoke(messages)
        console.print("[bold magenta]LLM invoke returned.[/bold magenta]")
        if response is None:
            console.print("[bold red]No response received from LLM.[/bold red]")
            return ""
        else:
            # Check if response.content is iterable (debug purpose)
            try:
                _ = iter(response.content)
            except TypeError:
                console.print(
                    "[bold red]LLM response.content is not iterable as expected.[/bold red]"
                )
            console.print(
                f"[bold green]Deepseek Response:[/bold green] {response.content}"
            )
            return response.content
    except Exception as e:
        console.print(f"[bold red]Error calling LLM: {e}[/bold red]")
        return ""


def get_merged_changes(
    token: str, username: str, owner_name: str, repo_name: str
) -> List[Dict]:
    """Get merged changes from GitHub with diff context (patches)."""
    console.print("[bold magenta]Fetching merged changes from GitHub...[/bold magenta]")
    github = Github(token)
    repo = github.get_repo(f"{owner_name}/{repo_name}")
    merged_pulls = repo.get_pulls(state="closed", sort="created", direction="desc")

    changes = []
    for pull in merged_pulls:
        if pull.merged and pull.user.login == username:
            # Collect diffs for each file that has a patch (code change)
            diffs = [f.patch for f in pull.get_files() if f.patch]
            changes.append(
                {
                    "number": pull.number,
                    "title": pull.title,
                    "body": pull.body or "No description provided.",
                    "url": pull.html_url,
                    "merged_at": pull.merged_at,
                    "diffs": diffs,
                }
            )
    console.print(f"[bold magenta]Found {len(changes)} merged changes.[/bold magenta]")
    return changes


def generate_standup_update(changes: List[Dict]) -> str:
    """
    Generate a standup update using PR diffs as context.
    For each merged PR, include its title, description, and diff context.
    """
    if not changes:
        console.print(
            "[bold yellow]No changes available for standup update.[/bold yellow]"
        )
        return "No activity found in the specified time period."

    context_lines = []
    for pr in changes:
        context_lines.append(f"Pull Request #{pr['number']}: {pr['title']}")
        context_lines.append(f"Description: {pr['body']}")
        if pr["diffs"]:
            context_lines.append("Diffs:")
            context_lines.extend(pr["diffs"])
        context_lines.append("")  # Blank line between PRs

    prompt = f"""You are generating a daily standup update for a development team. Based on the following recent code changes, provide a clear summary for the standup meeting:

{chr(10).join(context_lines)}

Format your response as follows:

📝 What I Completed:
- Summarize the main accomplishments from merged PRs and code changes.
- Focus on business value and user-facing improvements.

🏗️ What I'm Working On:
- Extract any current work in progress from PR descriptions or diff context.
- Include technical challenges being addressed.

⏱️ Time Estimate:
- Provide a rough estimate for completing the current work.
- Consider complexity shown in the code changes.

🚧 Blockers:
- Identify any blockers or dependencies from the code changes or discussions.
- Note any architectural decisions needed.

Keep each section brief and focused on what the team needs to know."""

    system_prompt = (
        "You are a developer preparing a concise standup update for your team."
    )
    console.print("[bold magenta]Generating standup update prompt...[/bold magenta]")
    update = log_langchain_message(system_prompt, prompt)
    console.print("[bold magenta]Finished generating standup update.[/bold magenta]")
    return update


def analyze_technical_changes(changes: List[Dict]) -> str:
    """
    Analyze technical changes from merged PRs using their diff context.
    This function builds a prompt and sends it to the LLM.
    """
    if not changes:
        return "No technical changes to analyze."

    context_lines = []
    for pr in changes:
        context_lines.append(f"Pull Request #{pr['number']}: {pr['title']}")
        if pr["diffs"]:
            context_lines.append("Diffs:")
            context_lines.extend(pr["diffs"])
        context_lines.append("")  # Blank line between PRs

    prompt = f"""Analyze the following code diffs from recently merged PRs and summarize the technical impact of these changes:

{chr(10).join(context_lines)}

Provide your analysis in a clear and concise manner."""

    system_prompt = (
        "You are a developer preparing a technical analysis of recent code changes."
    )
    analysis = log_langchain_message(system_prompt, prompt)
    return analysis


def display_summary(changes: List[Dict]) -> None:
    """Display a summary of merged PRs without showing individual files."""
    if changes:
        console.print("\n[bold cyan]🔄 Code Changes Summary[/bold cyan]\n")
        for pr in changes:
            console.print(f"[bold]PR #{pr['number']}:[/bold] {pr['title']}")
            console.print(
                f"[dim]Merged at: {pr['merged_at'].strftime('%Y-%m-%d %H:%M')}[/dim]"
            )
            console.print(f"Description: {pr['body']}")
            console.print(f"  🔗 [link={pr['url']}]View PR[/link]\n")
    else:
        console.print("[bold yellow]No merged changes found.[/bold yellow]")


def main() -> None:
    """Main function to run the prototype."""
    token = os.getenv("GITHUB_TOKEN")
    username = os.getenv("GITHUB_USERNAME")
    owner_name = os.getenv("GITHUB_OWNER")
    repo_name = os.getenv("GITHUB_REPO")

    required_vars = {
        "GITHUB_TOKEN": token,
        "GITHUB_USERNAME": username,
        "GITHUB_OWNER": owner_name,
        "GITHUB_REPO": repo_name,
        "GITUP_OPENROUTER_API_KEY": os.getenv("GITUP_OPENROUTER_API_KEY"),
    }

    missing_vars = [name for name, value in required_vars.items() if not value]
    if missing_vars:
        console.print("[bold red]Missing required environment variables:[/bold red]")
        for var in missing_vars:
            console.print(f"  - {var}")
        console.print("\nPlease set these variables in your .env file or environment.")
        return

    changes = get_merged_changes(token, username, owner_name, repo_name)

    # Technical Analysis (optional)
    console.print("[bold magenta]Generating technical analysis...[/bold magenta]")
    analysis = analyze_technical_changes(changes)
    if analysis:
        console.print("\n[bold cyan]🛠️ Technical Analysis:[/bold cyan]")
        console.print(analysis)
    else:
        console.print("[bold yellow]No technical analysis generated.[/bold yellow]")

    # Generate and display the standup update from the LLM response
    console.print("[bold magenta]Generating standup update...[/bold magenta]")
    standup_update = generate_standup_update(changes)
    if standup_update:
        console.print("\n[bold cyan]🎯 Standup Update:[/bold cyan]")
        console.print(standup_update)
    else:
        console.print("[bold red]No standup update was generated.[/bold red]")

    # Display a simple summary of PRs
    display_summary(changes)


if __name__ == "__main__":
    main()
