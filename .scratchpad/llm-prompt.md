LLM Prompt:

Context: We are building a web app that generates daily standup updates using AI. The app needs to pull data from GitHub and Jira, summarize it into a standup report, and allow users to refine the report interactively.

Key Requirements:

    The frontend should use Vue.js and integrate the chatgpt-ui repository for a chat interface.
    The backend should use FastAPI and handle OAuth login via GitHub and Jira.
    Use WebSockets for real-time communication between the frontend and backend.
    Allow users to generate a standup update that summarizes:
        GitHub commits/PRs.
        Jira story/ticket being worked on.
        Estimated time to completion.
        Blockers (if any).
    Users should be able to refine or regenerate the summary via an interactive chat (like ChatGPT).

Technical Details:

    Frontend:
        Use the chatgpt-ui template (Vue.js) for the chat interface.
        Include buttons for connecting integrations (GitHub and Jira).
        Implement a WebSocket client to send and receive data in real-time.
        Display the standup update and allow users to interact via the chat interface to refine or regenerate the summary.

    Backend:
        Use FastAPI to create the backend.
        Implement OAuth authentication with GitHub and Jira APIs to fetch commits/PRs and stories/tickets.
        Create an endpoint to generate the standup update based on the data pulled from GitHub and Jira.
        Implement a WebSocket endpoint to manage real-time updates between the frontend and the backend (i.e., the AI-powered standup summary and chat interface).
        Integrate with an AI model (preferably Anthropic or DeepSeek Coder) to generate the standup summary, including handling prompts to refine the summary interactively.

AI Model Prompting:

    Provide the AI model with the following context when generating standup updates:
        The user’s GitHub commits/PRs.
        The Jira story/ticket they are working on.
        The estimated time to completion for the task.
        Any blockers (if present).
        Request a concise and clear standup update that the user can share with their team.

Expected Outcome:

    A fully functioning prototype that:
        Authenticates users via OAuth with GitHub/Jira.
        Fetches data from GitHub and Jira.
        Generates a standup summary via AI.
        Allows users to interact and refine the summary via an integrated chat interface.
        Does not persist data or summaries for now (future support for persistence is optional).

Timeline:

    Day 1:
        Set up frontend (Vue.js) and backend (FastAPI).
        Implement OAuth integration for GitHub and Jira.
        Create WebSocket communication for real-time updates.
    Day 2:
        Integrate AI model (Anthropic/DeepSeek Coder).
        Finalize the chat interface and allow users to refine their standup updates interactively.
        Test the system end-to-end.

This plan will help guide the LLM to generate the required code and architecture. It's broken into clear tasks with expected outcomes and timelines for completion in 1-2 days.
