# MCP Course

A notebook-based introduction to the Model Context Protocol (MCP). The course builds from the problem MCP addresses, through its architecture, to the security concepts needed to expose capabilities responsibly.

## Learning path

Work through the modules in order. Each module assumes you understand the ideas in the previous one. The numbered notebooks are the lessons; open them in Jupyter or another notebook viewer and follow the explanations and diagrams.

### Module 1: Foundations

This module explains why MCP exists and where it fits in an AI application. The central problem is that a language model cannot automatically access your company database, APIs, files, or other systems. Without a shared approach, each AI application and each external system can require a separate custom integration. That creates duplicated work and makes integrations harder to maintain.

The lessons cover:

1. [Understanding the problem MCP solves](src/mcp_course/1-Foundations/1.1-Understanding-the-problem-MCP-solves.ipynb) — Starts with an assistant that needs to work with information and actions spread across databases, APIs, files, and business systems. It explains why the model needs a way to reach those capabilities.
2. [How MCP improves this](src/mcp_course/1-Foundations/1.2-How-MCP-improves-this.ipynb) — Introduces MCP as a standard way for an AI application to discover and use capabilities supplied by MCP servers. The protocol standardizes communication; it does not provide the model, make every application compatible, or grant access by itself.
3. [What MCP stands for](src/mcp_course/1-Foundations/1.3-What-does-MCP-stand-for.ipynb) — Breaks down Model, Context, and Protocol, and explains how a server can describe the capabilities it offers and how to call them.
4. [Is MCP the same as an API?](src/mcp_course/1-Foundations/1.4-Is-MCP-the-same-as-an-API.ipynb) — Clarifies that MCP and APIs have related but distinct roles. An MCP server may call an existing API, database, or filesystem behind the scenes; MCP does not replace those systems.
5. [When should you use MCP?](src/mcp_course/1-Foundations/1.5-When-should-you-use-MCP.ipynb) — Helps decide when a reusable, consistent integration is useful and when a direct call to one fixed API is simpler.

After this module, you should be able to describe the integration problem, explain MCP's role in solving it, and distinguish MCP from the services it connects to.

### Module 2: MCP architecture

This module follows an MCP request from the user to an external system and back. It introduces the parts of an MCP setup and the rules and connection methods they use to communicate.

The lessons cover:

1. [The three main components](src/mcp_course/2-MCP-architecture/2.1-The-three-main-components.ipynb) — Explains the **host**, the user-facing application that coordinates the conversation; the **client**, which handles the MCP connection and protocol; and the **server**, which implements and exposes capabilities. A host commonly uses a separate client for each server. The server usually performs the requested operation; the host coordinates the model interaction.
2. [What happens when a user asks a question?](src/mcp_course/2-MCP-architecture/2.2-What-happens-when-a-user-asks-a-question.ipynb) — Traces the flow: the host gives the model relevant tool definitions, the model proposes a tool call, the host and client send it to the server, the server accesses the underlying system, and the result returns to the model for a user-facing answer. The model does not connect directly to the database.
3. [The three core server capabilities](src/mcp_course/2-MCP-architecture/2.3-The-three-core-server-capabilities.ipynb) — Compares **tools** (actions or queries the model can request), **resources** (information the host or client can retrieve as context), and **prompts** (reusable message templates). It also highlights that tools can change real systems, so their descriptions and constraints matter.
4. [What is JSON-RPC?](src/mcp_course/2-MCP-architecture/2.4-What-is-JSON-RPC.ipynb) — Introduces JSON-RPC 2.0, the common format MCP uses for requests, responses, and notifications. This lets clients communicate without knowing how each server implements its capabilities internally.
5. [What is a transport?](src/mcp_course/2-MCP-architecture/2.5-What-is-a-transport.ipynb) — Distinguishes the message rules from the way messages travel. It introduces **STDIO**, commonly used for a local server process, and **Streamable HTTP**, used to connect to a server over HTTP, including remote deployments.

After this module, you should be able to explain who participates in an MCP connection, trace a tool call, choose the right capability type for a need, and distinguish the protocol from its transport.

### Module 3: Authentication and security

This module covers how an MCP server can establish who is making a request and decide what that caller may do. The key distinction is that a valid identity does not automatically grant access to every capability. Security decisions must be enforced by trusted application and server code, not left to the language model.

The lessons cover:

1. [Authentication](src/mcp_course/3-MCP-Authentication-and-Security/3.1.Authentication.ipynb) — Defines authentication as verifying the identity of a user or client, and motivates it with examples of company data and operations that should not be open to everyone.
2. [Authentication vs. authorization](src/mcp_course/3-MCP-Authentication-and-Security/3.2-Authentication-vs-authorization.ipynb) — Separates identity checks from permission checks, and introduces auditing (recording access) and transport encryption (protecting data in transit) as additional security concerns.
3. [What is a credential?](src/mcp_course/3-MCP-Authentication-and-Security/3.3-What-is-a-credential.ipynb) — Surveys credentials such as passwords, API keys, bearer tokens, cookies, OAuth tokens, and client certificates. It explains bearer tokens and why reusable secrets must be protected from repositories, browser code, and logs.
4. [Common authentication methods](src/mcp_course/3-MCP-Authentication-and-Security/3.4-Common-authentication-methods.ipynb) — Compares API keys, bearer tokens, OAuth/OpenID Connect, and session-based authentication, including typical uses and trade-offs. Use this lesson to understand why a simple shared secret can suit a learning setup while a multi-user application generally needs stronger identity and permission flows.
5. [What is OAuth 2.1?](src/mcp_course/3-MCP-Authentication-and-Security/3.5-What-is-OAuth-2.1.ipynb) — Explains the roles of a client, authorization server, and protected resource, and how an access token is issued, sent, and validated. It distinguishes resource-server support from providing an application's sign-in interface or issuing tokens.
6. [What are scopes and roles?](src/mcp_course/3-MCP-Authentication-and-Security/3.6-What are scopes and roles.ipynb) — Explains scopes as permissions attached to a token and roles as groups of permissions associated with responsibilities. It also explains why one shared token cannot, by itself, distinguish individual users.
7. [How authentication fits into MCP](src/mcp_course/3-MCP-Authentication-and-Security/3.7-How authentication fits into MCP.ipynb) — Applies the concepts to a tool request: authenticate the request at the server boundary, check authorization, and only then perform the operation. It also explains common HTTP status codes for authentication, authorization, and request failures.

After this module, you should be able to distinguish authentication from authorization, recognize common credential types, understand the purpose of OAuth, scopes, and roles, and identify where access checks belong in an MCP system.

### Module 4: End-to-end project — Company MCP

This project brings the earlier concepts together in a company management assistant backed by MySQL. You prepare a company database, expose its data and operations through an MCP server, and connect the server to an AI assistant using LangChain and Streamlit.

The project walks through:

- Creating and populating a MySQL database for departments, employees, projects, tasks, customers, and invoices, including relationships between those records.
- Creating a dedicated MySQL user for the application and configuring the database connection through environment variables.
- Building the Python-to-MySQL connection layer, then implementing an MCP server that exposes database operations as tools.
- Connecting to the server with MCP Inspector and exercising read and write operations, such as finding employees, searching projects, listing invoices, creating records, assigning tasks, and updating task status.
- Connecting the MCP server to an LLM with LangChain and using a Streamlit chat interface to ask questions and request operations in natural language.

The [Company MCP project README](src/mcp_course/4-End-To-End-Project-1/company-mcp/README.md) contains the detailed database setup, SQL examples, environment configuration, implementation steps, and run instructions. Complete Modules 1–3 first so the project’s host/client/server flow, tools, and security concepts are familiar.

## Suggested study approach

- Read the lessons in numerical order and use each module's diagrams to follow the flow between components.
- For each example, identify what the model decides, what the host/client coordinates, and what the server actually enforces or executes.
- Keep the distinctions in mind: MCP versus an API; host versus client versus server; tool versus resource versus prompt; protocol versus transport; authentication versus authorization.

## Repository layout

```text
src/mcp_course/
├── 1-Foundations/                         # Why MCP exists and when it fits
├── 2-MCP-architecture/                    # Components, capabilities, messages, transports
├── 3-MCP-Authentication-and-Security/     # Identity, credentials, OAuth, permissions
└── 4-End-To-End-Project-1/
    └── company-mcp/                       # Company management assistant backed by MySQL
```
