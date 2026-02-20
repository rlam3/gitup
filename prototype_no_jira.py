import tiktoken  # To estimate token count
import openai
from langchain_openai import OpenAIChat

# Constants
TOKEN_LIMIT = 120000  # Stay well within the 128k limit
CHUNK_SIZE = 40000  # Approximate chunk size for splitting diffs

llm = OpenAIChat(model="gpt-4-turbo")


def estimate_tokens(text):
    """Estimate the number of tokens in a given text."""
    enc = tiktoken.encoding_for_model("gpt-4")
    return len(enc.encode(text))


def chunk_text(text, chunk_size):
    """Break large diffs into smaller chunks to avoid token overflow."""
    lines = text.split("\n")
    chunks = []
    current_chunk = []

    for line in lines:
        current_chunk.append(line)
        if estimate_tokens("\n".join(current_chunk)) > chunk_size:
            chunks.append("\n".join(current_chunk))
            current_chunk = []

    if current_chunk:
        chunks.append("\n".join(current_chunk))

    return chunks


def analyze_diff(diff_text, pr_title, pr_number):
    """Analyze a single PR's diff, chunking if necessary."""
    diff_chunks = chunk_text(diff_text, CHUNK_SIZE)
    pr_summary = []

    for i, chunk in enumerate(diff_chunks):
        print(f"Analyzing PR #{pr_number} - Chunk {i + 1}/{len(diff_chunks)}")
        messages = [
            {
                "role": "system",
                "content": "You are a developer preparing a technical analysis of recent code changes.",
            },
            {
                "role": "user",
                "content": f"Analyze the following code diff and summarize the technical impact:\n\n{chunk}",
            },
        ]

        try:
            response = llm.invoke(messages)
            pr_summary.append(response.content)
        except Exception as e:
            print(f"Error analyzing PR #{pr_number} - Chunk {i + 1}: {e}")

    return f"### PR #{pr_number}: {pr_title}\n" + "\n".join(pr_summary)


def analyze_all_prs(merged_prs):
    """Analyze all merged PRs, summarizing each separately before rolling up."""
    all_summaries = []

    for pr in merged_prs:
        pr_title = pr["title"]
        pr_number = pr["number"]
        pr_diff = pr["diff"]

        pr_summary = analyze_diff(pr_diff, pr_title, pr_number)
        all_summaries.append(pr_summary)

    final_summary = "\n\n".join(all_summaries)

    # Generate a final high-level summary from all PR analyses
    print("Generating final summary...")
    messages = [
        {
            "role": "system",
            "content": "You are a technical lead summarizing multiple PR analyses into a high-level report.",
        },
        {
            "role": "user",
            "content": f"Summarize the technical impact of the following PRs:\n\n{final_summary}",
        },
    ]

    try:
        response = llm.invoke(messages)
        return response.content
    except Exception as e:
        print(f"Error generating final summary: {e}")
        return final_summary  # Fall back to raw concatenated summaries if LLM fails


# Example Usage
merged_prs = [
    {
        "title": "feat(tastytrade): add quote streaming with type-safe models",
        "number": 24,
        "diff": "...",
    },
    # Add more PRs with "title", "number", and "diff"
]
final_analysis = analyze_all_prs(merged_prs)
print(final_analysis)
