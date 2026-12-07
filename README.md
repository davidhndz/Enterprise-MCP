# Enterprise MCP

An enterprise Model Context Protocol (MCP) project connecting **GitHub, Jira, and SharePoint** so an agent can investigate questions across source code, work tracking, and organizational knowledge.

I am building a common tool interface for three systems with different identities, permissions, and retrieval models. An agent should be able to understand a Jira issue, locate its GitHub implementation, and consult SharePoint guidance in one investigation, while respecting the employee's access in every system.

The project centralizes access and analysis. The original repositories, issues, and documents remain the sources of truth; search indexes are derived retrieval aids.

## Project status

The **current implementation** provides the identity foundation and delegated Graph access. The **target architecture** extends it with SharePoint retrieval, my existing GitVectorSearch engine, and Atlassian's hosted MCP service.

| Area | Implemented in this repository | Target / remaining work |
| --- | --- | --- |
| MCP server | Python MCP SDK, Streamable HTTP, ASGI application hosted with Uvicorn | Remotely hosted enterprise tool gateway |
| Employee identity | Single-tenant Entra v2 token verification and `whoami` | Organizational admission policy and app assignment |
| Desktop sign-in | MSAL, silent acquisition, Windows DPAPI-encrypted token cache | Production client lifecycle and provider connection management |
| Microsoft Graph | `graph_whoami`: delegated on-behalf-of (OBO) exchange and `/me` identity check | SharePoint search and selective document retrieval |
| SharePoint knowledge index | Not implemented | Azure AI Search ingestion, hybrid retrieval, semantic ranking, and permission enforcement |
| GitHub | No adapter or index here | Integrate GitVectorSearch, user authorization, organization crawling, and updates |
| Jira | Hosted MCP tested successfully; gateway adapter pending | Per-user connection to Atlassian's hosted MCP and approved read tools |
| Hosting | Local HTTP server; a development Azure App Service hostname is allowed by transport configuration | Verify deployed behavior and select production hosting and index storage |

Installation and authentication details are preserved in [Local setup and Entra testing](docs/local-setup.md). See [Graph OBO setup](docs/graph-obo-setup.md) for the current delegated Graph milestone.

## Architecture principles

1. **Use each resource's own authority.** Entra authenticates the MCP caller and governs Microsoft access. GitHub and Atlassian authorize their own resources. MCP sign-in does not grant access to all three systems.
2. **Separate identity from retrieval.** Authenticating a user, obtaining a downstream token, searching an index, and retrieving source content are distinct steps with separate permission checks.
3. **Choose retrieval for the source.** Use delegated Graph for personal or targeted documents, Azure AI Search for curated knowledge, syntax-aware vector retrieval for code, and hosted Atlassian tools for Jira.
4. **Retrieve progressively.** Return summaries and small chunks first, then fetch fuller context for promising candidates. Answers should cite original sources and identify indexed revisions or freshness.
5. **Begin with read access.** Remote writes are a future governance decision. Proposing a fix or preparing a local patch does not require permission to modify enterprise systems.

## Current architecture

```mermaid
sequenceDiagram
    participant Employee
    participant Client as Windows test client / MSAL
    participant Entra as Microsoft Entra ID
    participant MCP as Enterprise MCP HTTP server
    participant Graph as Microsoft Graph
    Employee->>Client: Start authenticated MCP test
    Client->>Entra: Interactive or silent token acquisition
    Entra-->>Client: Access token for MCP API
    Client->>MCP: Bearer token and tool call
    MCP->>MCP: Verify signature, issuer, audience, tenant, lifetime and delegated claims
    MCP->>MCP: Enforce required MCP scope
    alt whoami
        MCP-->>Client: Validated employee identity
    else graph_whoami
        MCP->>Entra: OBO exchange with caller assertion and API credential
        Entra-->>MCP: Delegated Graph User.Read token
        MCP->>Graph: GET /me
        Graph-->>MCP: Employee profile
        MCP->>MCP: Match Graph employee ID to validated caller
        MCP-->>Client: Profile without credentials
    end
```

The desktop client and API use separate Entra app registrations. The client requests `api://<MCP_API_CLIENT_ID>/mcp.access`; the server validates the API's v2 token audience as its client ID GUID. HTTP middleware enforces the configured MCP scope. Identity comes from validated claims, never an employee ID supplied as a tool argument.

The verifier accepts RS256 tokens from one configured tenant, retrieves Microsoft's signing keys, and validates required claims. `whoami` returns the tenant ID, employee object ID, optional username, and scopes. The current server has no development token issuer or alternative authentication mode.

`graph_whoami` is a delegated connectivity and identity probe. It requests only `User.Read`, calls `/me`, and checks that Graph returned the same employee. The API credential stays on the server. Its OBO implementation uses a request-local MSAL cache and repeats the exchange per invocation. Synchronous authentication and Graph I/O run off the async event loop. Interactive claims-challenge handling and document search are not implemented.

Desktop scripts preserve sign-in with MSAL Extensions and Windows DPAPI in an application-scoped cache under `%LOCALAPPDATA%`, isolated by tenant, client, and API. They attempt silent token reuse or renewal before opening a browser. This is a desktop client cache, not a shared server credential store. Scripts acquire tokens at startup and exit after testing; there is no background renewal service.

### Code map

| File / directory | Responsibility |
| --- | --- |
| `src/enterprise_mcp/server.py` | Application factory, MCP tools, HTTP transport, host/origin configuration |
| `src/enterprise_mcp/auth/config.py` | Environment-based Entra and MCP settings |
| `src/enterprise_mcp/auth/factory.py` | Verifier and MCP authentication settings |
| `src/enterprise_mcp/auth/entra_token_verifier.py` | Signing-key retrieval and access-token validation |
| `src/enterprise_mcp/auth/identity_context.py` | Employee identity returned by `whoami` |
| `src/enterprise_mcp/auth/desktop_sign_in.py` | Interactive sign-in and encrypted client cache |
| `src/enterprise_mcp/auth/graph_obo.py` | Delegated Graph exchange and profile probe |
| `scripts/` | Offline security checks and live sign-in / MCP / Graph clients |
| `docs/` | Setup and operational instructions |

The current stack is Python 3.14+, `mcp[cli]`, MSAL, MSAL Extensions, `pyjwt[crypto]`, `python-dotenv`, and Uvicorn. Tree-sitter, LanceDB, embedding providers, and Azure AI Search belong to the planned integrations. The enterprise server currently exposes HTTP; GitVectorSearch supports both stdio and HTTP.

## Target architecture

```mermaid
flowchart TD
    U[Employee using an agent] --> C[MCP client / agent host]
    C -->|Entra-authenticated requests| G[Enterprise MCP gateway]
    G --> S[SharePoint tools]
    G --> H[GitHub tools]
    G --> J[Jira adapter / downstream MCP client]
    S -->|Delegated user access| M[Microsoft Graph search and content]
    S -->|User permission enforcement| A[Azure AI Search knowledge index]
    I[SharePoint ingestion and permission synchronization] --> A
    H -->|User-authorized API access| GH[GitHub API]
    H -->|Repository permission enforcement| V[GitVectorSearch / LanceDB]
    APP[GitHub App webhooks] --> Q[Indexing queue / worker]
    Q --> V
    J -->|User-authorized Atlassian connection| R[Atlassian hosted MCP]
```

This is the proposed gateway design. Jira integration requires the gateway to act as a downstream MCP client and manage each user's Atlassian connection; the existing server does neither. GitHub and Atlassian accounts must be explicitly linked to the validated Entra employee through authenticated connection flows rather than inferred from matching email addresses.

Background ingestion uses a separate service identity. What that identity can index must never define what a human caller can retrieve.

### Authentication and session lifecycle

| Boundary | Authority | Access decision |
| --- | --- | --- |
| Agent to enterprise MCP | Microsoft Entra ID | Is the caller admitted to the API with its required delegated scope? |
| MCP to Microsoft content | Entra / delegated Microsoft Graph | What can this employee access within the application's granted permissions? |
| MCP to GitHub | GitHub user OAuth authorization | Which repositories may this user access through the approved integration? |
| GitHub ingestion | GitHub App installation | Which repositories may the worker index? This is separate from user access. |
| MCP to Jira | Atlassian user authorization | Which sites, projects, issues, and related content may the caller access? |

The intended experience is occasional interactive sign-in followed by silent acquisition where supported. There is no universal fixed login window: token lifetimes, refresh support, consent, revocation, Conditional Access, and provider policy determine when interaction is required. GitHub token behavior also depends on the selected app and token type.

Only the Windows Entra client cache is implemented today. GitHub and Atlassian connections need isolated, encrypted credential storage and disconnect/revocation handling. Entra supports the Microsoft 365 and Azure governance direction, but server admission still requires appropriate assignments, policies, and application configuration.

## SharePoint: two complementary retrieval paths

### 1. Delegated Graph search and targeted retrieval

For personal documents, a known site or folder, or material outside the curated index, use Microsoft Graph in the caller's delegated context. The proposed tool searches within a constrained scope, returns ranked candidates and snippets, and retrieves a full document or chunk only after candidate selection. An agent can reformulate questions into search terms and compare the evidence. Microsoft documents file and site search through the [Microsoft Search API in Graph](https://learn.microsoft.com/en-us/graph/search-concept-files).

This offers a practical first implementation without building another document index. Its weakness is retrieval quality: relevant documents may use different vocabulary, snippets omit context, and repeated query rewrites increase latency, tool calls, and model token consumption. Persistence cannot guarantee a hit. Live permission checks also do not imply the underlying search index reflects every content change immediately.

**Current milestone:** delegated `/me` access is implemented. SharePoint search, extraction, document retrieval, and permission behavior still need implementation and live tests with authorized and unauthorized users.

### 2. Organizational knowledge with Azure AI Search

For recurring organizational questions, build a curated document/chunk index in Azure AI Search. The intended pipeline is discovery, extraction, chunking, embedding, and indexing, followed by hybrid keyword/vector retrieval and semantic ranking. Azure is preferred for its integration with Microsoft 365, Entra identities, and Azure hosting.

Every chunk needs source IDs, links, modification times, and permission metadata. Results must be filtered using the caller's effective access before titles, snippets, or content reach the agent. Authenticating to the search service is distinct from permission to read an indexed document. Microsoft's [document-level access-control overview](https://learn.microsoft.com/azure/search/search-document-level-access-overview) describes permission-aware approaches; connector support, API requirements, and permission coverage must be validated for the indexed content.

I chose this approach for more consistent retrieval, fewer agent query rewrites, and faster, cheaper searches across organizational knowledge. Operational cost planning will include ingestion, embeddings, storage, and the search service alongside query costs.

The main operational challenge is content and permission freshness. Revoked access, group changes, deletions, sharing links, and broken permission inheritance need explicit handling. The design needs synchronization, a defined freshness limit, and live authorization checks where needed. Content with missing or stale authorization information should be withheld until access can be established.

### Routing the two paths

Use delegated Graph for personal or targeted retrieval and the curated index for organizational knowledge. Support an explicit route or bounded fallback when indexed evidence is weak. Both paths should return source references and identify coverage or freshness limits. Fallbacks must preserve authorization boundaries.

## GitHub: GitVectorSearch and API retrieval

I built **GitVectorSearch** as a separate project and will integrate it as the code-search engine for this gateway. Its core chunking, indexing, and retrieval are largely complete and work well across Python, TypeScript, JavaScript, and C#. Organization crawling and remote integration are the next steps.

| Technology | Role in GitVectorSearch |
| --- | --- |
| Python MCP SDK | Agent tools over stdio and HTTP |
| Tree-sitter | Syntax-aware parsing and chunking |
| Ollama | Local embeddings where code must remain local |
| OpenAI embeddings | Planned remote option for indexing throughput and retrieval quality |
| LanceDB | Vector storage and retrieval |
| Docker | Containerized runtime intended for Azure container hosting |
| Python, TypeScript, JavaScript, C# | Supported languages; more languages require parser integration and chunking validation |

I originally used local Ollama embeddings to keep sensitive code within the organization where I was working. On my small Lenovo laptop, indexing could take up to eight hours, which slowed development. OpenAI embeddings provide the speed, cost efficiency, and retrieval quality this project needs for remote deployment. I plan to use them in production within the deploying organization's provider and data-handling policies. Changing embedding models requires compatible vectors and index migration or rebuilding.

### Organization ingestion and updates

The planned worker discovers repositories available to a GitHub App installation, checks out selected revisions, chunks supported source, and maintains the index. GitHub Apps support organization installation, repository-scoped permissions, and webhooks; see [GitHub's app overview](https://docs.github.com/en/apps/creating-github-apps/about-creating-github-apps/about-creating-github-apps).

Webhooks will enqueue incremental indexing after changes. Implementation should verify signatures, handle duplicate deliveries, and reconcile periodically to recover missed events. Deleted files, repository removal, installation changes, and revoked access must remove or restrict affected results. Records need repository, path, commit, branch, and line references so the agent can identify the exact code behind an answer.

An installation's indexing access does not grant every employee search access. Enforce repository permissions before returning code, paths, or snippets. GitHub API tools will complement vector search for unindexed repositories, exact files, current revisions, and metadata under the caller's permitted access.

### Evaluation results

In my testing, GitVectorSearch outperformed grep-based workflows and the GitHub plugin tools in ChatGPT/OpenAI environments:

| Metric | Result |
| --- | --- |
| Model token consumption | 40% lower |
| Task completion time | 30% faster |
| Tool calls | 51% fewer |
| Answer accuracy | Substantially higher |

These results make GitVectorSearch the foundation for GitHub retrieval in this project. Combined with GitHub API access for unindexed repositories and current source, it gives an agent the context to explain code, investigate defects, and propose local changes with fewer tokens, fewer tool calls, and faster answers. Remote write permissions remain a separate governance decision.

## Jira: reuse Atlassian's hosted MCP

I initially expected to build Jira retrieval directly against its API, much like the first SharePoint path. Atlassian's hosted MCP service already provides the capabilities this project needs. In testing, it has worked well for tickets, stories, documents, semantic and keyword search, and relationship-aware investigation. Integrating that connection into this gateway is the remaining work.

Atlassian offers a hosted service that users authorize for accessible resources; this is not necessarily a separate endpoint deployed for each organization. See its [MCP setup guide](https://support.atlassian.com/rovo/docs/getting-started-with-the-atlassian-remote-mcp-server/) and [authentication documentation](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/).

The integration should support precise Jira queries and related-issue retrieval, adding semantic search and Teamwork Graph context where enabled. The [supported tool catalog](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/) describes these capabilities. Availability depends on configuration, permissions, and service version; enriched search/graph calls can consume Rovo credits and belong in cost measurements.

The gateway should discover and expose an approved subset of tools, isolate user/site connections, handle pagination and rate limits, and return original issue links. Hosted write tools must not become available simply because the downstream service offers them. OAuth/client compatibility and the exact read-tool set need verification during integration.

## Example: investigate a defect across systems

1. Search Jira for a reported problem and retrieve its acceptance criteria, discussion, and related issues.
2. Follow explicit repository links or verified identifiers to GitHub. Retrieve implementation chunks and inspect current source before proposing a fix.
3. Search SharePoint for development standards, business rules, or IT guidance that constrain the solution.
4. Explain the defect and proposed change with citations to the issue, source revision, and documents. State gaps caused by access or missing evidence.
5. If separately authorized, prepare a local patch for review. Creating a remote pull request, editing a ticket, or changing a document is a future write capability governed by the deploying organization's policies.

Connecting evidence also supports onboarding, impact analysis, incident investigation, and checking implementations against documented requirements. An agent's evidence is always limited to what the employee may access.

## Implementation roadmap

| Stage | Deliverable | Evidence of completion |
| --- | --- | --- |
| 1. Identity foundation | Existing Entra verification, desktop cache, `whoami`, and Graph probe | Offline security checks plus recorded live Entra -> MCP -> Graph identity tests |
| 2. First SharePoint path | Constrained delegated search and selective content retrieval | Relevant retrieval and denied access tested with distinct users |
| 3. GitHub integration | GitVectorSearch integration, user authorization, worker, webhooks, API fallback | Relevance, access isolation, deletion handling, and indexing freshness verified |
| 4. Jira integration | Per-user hosted MCP connection and approved read tools | Issue/search/relationship workflows tested with authorized and restricted users |
| 5. Organizational knowledge | Azure AI Search ingestion and permission-aware hybrid retrieval | Relevance, permission changes, and Graph-only cost/latency comparison evaluated |
| 6. Operational readiness | Hosting, durable index storage, managed secrets, monitoring, recovery, and disconnect flows | Deployment/recovery exercised and cross-resource investigation demonstrated |
| 7. Optional writes | Narrowly scoped mutation tools | Organizational approval, auditability, and action-specific review controls established |

Production work includes stable tool schemas, bounded results, timeouts, pagination, and retry behavior. Audit records should identify caller, tool, source, and outcome without credentials or unnecessary content. Retrieved text is evidence, not authority to change permissions or execute embedded instructions.

## Running and verifying the current project

From the repository root:

```powershell
uv python install 3.14
uv sync
# Configure Entra registrations and private .env using docs/local-setup.md.
uv run uvicorn enterprise_mcp.server:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp
# Requires server-side Graph consent and credential setup:
uv run python scripts/test_entra_mcp.py --url http://127.0.0.1:8000/mcp --graph-obo
```

Offline checks:

```powershell
uv run python scripts/test_entra_token_verifier.py
uv run python scripts/test_entra_mcp_offline.py
uv run python scripts/test_desktop_sign_in.py
uv run python scripts/test_graph_obo.py
```

Offline checks use synthetic tokens or mocked services. They do not prove live consent, deployment behavior, SharePoint document access, or GitHub/Jira integration. See the [setup guide](docs/local-setup.md) for expected results, account selection, sign-out, and troubleshooting. Keep `.env`, token caches, and credentials out of version control.

## Decisions still to finalize

- GitVectorSearch repository location and integration method: package, imported code, or separate service.
- GitHub OAuth/app design, repository/branch coverage, and indexing freshness target.
- SharePoint sites/libraries, supported formats, and acceptable permission/content freshness.
- Approved embedding provider/model, remote code-processing policy, and evaluation budget.
- Azure topology, persistent index storage, intended agent clients, and provider credential storage.
- Atlassian connection compatibility, permitted sites/tools, and future write boundaries.
