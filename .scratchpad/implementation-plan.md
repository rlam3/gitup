    Project Overview and Requirements
    Detailed Architecture and Design
    LLM Prompt (Code Generation Plan)

This structure will help ensure that the LLM understands the scope and technical details for generating code that meets your requirements. The expectation is that this can be used as input to quickly produce an MVP prototype in 1-2 days.
Part 1: Project Overview and Requirements
Project Overview:

You are building a standup update app that uses AI to generate daily standup summaries for a user. The app will gather information from two sources:

    GitHub: Recent commits/PRs.
    Jira: Story/ticket being worked on.

The app should generate a brief and comprehensive standup update containing:

    GitHub commits/PRs.
    Story/ticket being worked on.
    Estimated time to completion.
    Blockers.
    A prompt to refine or regenerate the summary if necessary.

User Flow:

    User Signup/Login: Users will sign up and log in via a simple authentication system (e.g., OAuth with GitHub/Jira integration).
    Integration with GitHub and Jira: After logging in, users can connect their GitHub and Jira accounts for the app to pull necessary information.
    Generate Standup Update: Once connected, users can click a button to generate the standup update, with a prompt for any refinements.
    Interactive Chat: After generating the standup update, users will be able to interact with the AI (via a chatbot-style chat) to refine or add additional details.
    No Data Persistence: For now, no data or generated updates should be saved. Optionally, future enhancements could support storing conversation history or summaries.

Part 2: Detailed Architecture and Design
Frontend:

    Framework: Vue.js (leveraging the chatgpt-ui template for the chat interface).
    Key Features:
        Login interface with OAuth for GitHub/Jira.
        WebSocket integration for real-time chat with AI.
        Button to trigger standup update generation.
        Text area for refining generated updates.
        Display GitHub commits, Jira stories, and blockers.
        Live feedback from the AI with each interaction.
    Dependencies:
        WebSocket client for real-time communication.
        Axios or Fetch for API calls to integrate with GitHub and Jira.

Backend:

    Framework: FastAPI for handling API requests and WebSocket connections.
    Key Features:
        OAuth integration for user authentication with GitHub and Jira.
        Endpoints to pull data from GitHub (commits/PRs) and Jira (tickets).
        WebSocket connection to facilitate real-time updates with the AI model.
        Endpoint to send the generated standup update to the frontend.
        WebSocket endpoint to handle chat interactions after the update is generated.

LLM Integration:

    Initial LLM: Use Anthropic or DeepSeek Coder as the AI engine for summarizing and refining standup updates.
    Model Switchability: Allow switching between different models in the future with minimal changes (e.g., support for Llama).

Database:

    Temporary Data Storage: For now, no persistent storage (no need for CQRS or complex DB models).

Security Considerations:

    Use HTTPS for communication.
    Ensure OAuth token security for integrations with GitHub/Jira.
    No persistence of generated updates or chat history for now (as requested).

Part 3: LLM Prompt (Code Generation Plan)

The LLM Prompt should be detailed enough for the model to understand the full scope of the app and generate incremental value for the prototype. Here's the structured prompt:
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
