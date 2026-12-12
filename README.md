# Enterprise-RAG

Grove is a permission-aware Enterprise Knowledge Assistant built for the BE Project Stage II. It indexes PDF and UTF-8 TXT documents, retrieves relevant passages from PostgreSQL and pgvector, and returns answers with clickable citations.

## Run locally

### Windows launcher

On a fresh Windows checkout, install Python 3.12 and Node.js LTS with npm, then open a new PowerShell window:

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id OpenJS.NodeJS.LTS
```

From the repository root, start Grove:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1
```

The first run downloads project dependencies into the checkout. An existing portable setup is reused. The launcher starts the database, API, and frontend and opens [Grove on port 5173](http://127.0.0.1:5173). It prints the generated login details. Keep the terminal open, then press **Ctrl+C** to stop all three services. Local demo data, credentials, and logs stay under the ignored `.local-tools/local-run` directory. Add `-NoBrowser` to start without opening a browser, or `-Check` to verify startup and stop.

Running the launcher again opens the existing session. Pass `-Stop` to the same command to stop it from another terminal.

### Docker Compose

For a Docker-based setup or local semantic embeddings, start Docker and run from the repository root:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set unique values for `POSTGRES_PASSWORD`, `JWT_SECRET`, and `BOOTSTRAP_ADMIN_PASSWORD`. To seed synthetic documents and the two demo users, set a distinct `DEMO_PASSWORD` of at least 12 characters before starting. Then run:

```powershell
docker compose up --build -d
docker compose ps
```

Open [Grove at localhost:8080](http://localhost:8080) and sign in with `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`. Semantic mode runs the [pinned MiniLM Sentence Transformers model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/c9745ed1d9f207416be6d2e6f8de32d1f16199bf) on the API host. The first use downloads its weights. For a quick synthetic demo, set `EMBEDDING_MODE=demo` before initializing the database. Demo embeddings use local lexical hashing. The database records its embedding mode and detects incompatible mode changes. Use a fresh database volume or reindex your documents when switching modes.

The bootstrap account and sample data are initialized once per database. Update accounts through Administration after first start. Compose keeps PostgreSQL and the API on its internal network and binds the web port to loopback. For a hosted deployment, run the same services behind a TLS reverse proxy and use a persistent PostgreSQL/pgvector database, persistent backups, and managed secrets. Set the public HTTPS callback URI if enabling Drive.

For a server deployment, use the [production Compose runbook](deploy/README.md). It covers HTTPS, separate database credentials, migrations, readiness, and backups.

GitHub Actions can also [deploy after each verified push to `develop`](deploy/README.md#deploy-automatically-from-github) and show the live URL in its run summary. The deploy job activates when a hosting server and deployment settings are available.

### Stage II demonstration

| Account | Role | Password |
| --- | --- | --- |
| `amit@example.test` by default | Admin | `BOOTSTRAP_ADMIN_PASSWORD` |
| `rahul@example.test` | Developer, Employee | `DEMO_PASSWORD` |
| `priya@example.test` | HR, Employee | `DEMO_PASSWORD` |

1. Ask both Rahul and Priya “What is the salary structure for employees?” Priya can cite the salary policy. Rahul receives a generic insufficient-evidence response.
2. Open Priya’s citation. The API checks access again before serving the passage.
3. Sign in as Amit and set the **HR** rule on **Salary structure.txt** to **Deny**. Priya’s next query cannot retrieve the document, and the previous answer is omitted from history while access is revoked.
4. Upload a PDF as Amit, grant Developer access in Administration, and ask about the uploaded content as Rahul.
5. Open **Audit activity** to review the upload, permission changes, chat outcomes, and denied access attempts.

All sample salaries and policies are synthetic. The 12 demo documents include expanded sections, and existing demo workspaces receive them on startup while keeping document permissions and user accounts. PDF ingestion preserves page numbers when the PDF contains selectable text. Scanned PDFs require OCR before upload.

## Authorization and answer generation

```mermaid
flowchart LR
    A["Signed-in user"] --> B["Validate JWT and load current roles"]
    B --> C["Select authorized documents in PostgreSQL"]
    C --> D["Rank authorized chunks with pgvector"]
    D --> E{"Relevant passages?"}
    E -- Yes --> F["Select and validate verbatim evidence"]
    E -- No --> G["Generic insufficient-evidence response"]
    F --> H["Answer and citations"]
    F --> I["Audit outcome"]
    G --> I
```

- Local documents are private to their owner by default. Role grants extend access, and an explicit deny for any current role overrides grants and ownership. Admin is a management permission. Administrators can edit document ACLs through an opaque record even when they lack permission to see its title or contents.
- PostgreSQL materializes the authorized chunk set before exact vector ranking or single-keyword search. Search, document lists, citation reads, and chat history apply the same policy. Policy mutations take an exclusive transaction lock while reads take a shared lock, so a local revocation takes effect for subsequent requests when the update commits.
- Chat history retains references to every chunk used as context. If any of those chunks becomes inaccessible, the API omits the entire turn. Audit events store IDs, decisions, source counts, and timing. Raw questions and answers are stored only in chat history.
- Search the document library by title. Administrators can replace an uploaded file while keeping its access rules, or remove it permanently. Both actions purge saved answers based on superseded passages.
- Chat shows cited documents ordered by their best supporting passage, with a short summary and its score. When evidence is insufficient, chat returns the message without document cards. Vector queries show cosine similarity and single-word queries show PostgreSQL keyword relevance on its own scale. From chat or the library, open a document summary before downloading. Grove checks access and the document version again when downloading. New uploads and Drive syncs retain downloadable file bytes. Older files whose originals were never saved can be downloaded as indexed text.
- **My account** lets a user change their password and revokes all current sessions on success. Signing out revokes the current session. Browser sign-in uses an HttpOnly cookie and requires a same-origin client header for changes. API clients can still request bearer JWTs. Existing sessions from earlier releases require signing in again.
- The **Save to history** checkbox controls whether a question and answer are stored in Grove. Users can clear their saved history. Questions are limited to 12 per minute per account.
- With no `LLM_BASE_URL`, Grove uses local extractive answers. To use an OpenAI-compatible model, set its API base URL, `LLM_MODEL`, and `LLM_API_KEY` if required. The model sees the question and authorized passages and selects verbatim evidence. The server renders only excerpts it verifies against those passages, and builds citations from database metadata. The model has no tools. This validation checks provenance. Assess relevance and interpretation separately during evaluation.
- Use an approved model endpoint for sensitive data. A separate embedding and generation server can run locally. `MIN_SIMILARITY` defaults to 0.32 in semantic mode and 0.20 in demo mode.

## Optional Google Drive connector

1. In Google Cloud, enable the **Google Drive API**. In **Google Auth Platform**, configure the consent screen and add the Drive read-only scope `https://www.googleapis.com/auth/drive.readonly`. For an external app in testing, add each Google account under **Audience → Test users**. [Google consent screen setup](https://developers.google.com/workspace/guides/configure-oauth-consent)
2. Under **Clients**, create a **Web application** OAuth client. Add the redirect URI that matches how you run Grove. [Google OAuth web server setup](https://developers.google.com/identity/protocols/oauth2/web-server)

   | Run mode | Authorized redirect URI |
   | --- | --- |
   | Windows launcher | `http://127.0.0.1:5173/api/drive/callback` |
   | Local Docker Compose | `http://localhost:8080/api/drive/callback` |
   | Hosted deployment | Your public HTTPS origin followed by `/api/drive/callback` |

3. For Windows, stop an existing launcher, then start Grove with `-GoogleDrive` and enter the client ID and secret at the prompts. Open Grove at `http://127.0.0.1:5173` so the login cookie is sent on the callback.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1 -Stop
   powershell -NoProfile -ExecutionPolicy Bypass -File .\run-local.ps1 -GoogleDrive
   ```

   For Compose, set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI` in your local `.env`, then recreate the API container. Open Grove using the same browser origin as the registered redirect.

4. Sign in to Grove as an administrator and create a Grove account using your actual Google email. Give that account the **Admin** role if it will index files. Sign in as the new account, then open **Document library → Connect Google Drive** and choose the matching Google account. People who will search Drive documents also need to connect their own matching Google account.

An administrator can index or refresh a Google Doc, PDF, or TXT file by supplying its Drive file ID. Drive access follows each user’s own Google permissions, including access inherited on Drive. The connector checks current file accessibility, download capability, and version before retrieval. Changed versions are hidden until an administrator syncs them again, and inaccessible files are excluded when Google is unavailable. The prototype scans up to 300 visible Drive files per access check and uses manual file sync. Slack and Confluence are follow-on integrations.

## API and verification

| Endpoint | Action |
| --- | --- |
| `POST /api/auth/login`, `GET /api/auth/me` | Issue a JWT and inspect the signed-in account |
| `POST /api/auth/logout`, `POST /api/auth/password` | Revoke the current session or change passwords and revoke all sessions |
| `POST /api/documents/upload`, `GET /api/documents` | Index a document and list authorized sources |
| `PUT /api/documents/{id}/file`, `DELETE /api/documents/{id}` | Replace or remove an upload using its current version |
| `GET /api/documents/{document_id}/chunks/{chunk_id}` | Read a cited passage |
| `GET /api/documents/{id}/preview`, `GET /api/documents/{id}/download?version=…` | Read a summary and download the authorized document version |
| `POST /api/chat`, `GET /api/chat/history` | Ask a question and read authorized history |
| `DELETE /api/chat/history` | Delete the signed-in user’s saved chat turns |
| `GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` | Manage accounts and roles |
| `POST /api/admin/permissions`, `PATCH /api/admin/documents/{id}/owner` | Edit access rules and ownership |
| `GET /api/admin/audit-logs` | Review recent security and administrative events |
| `POST /api/drive/connect`, `POST /api/drive/sync` | Connect Drive and index a selected file |

GitHub Actions runs the API tests against PostgreSQL with pgvector and builds the React frontend. To run the backend suite yourself, point `TEST_DATABASE_URL` at a dedicated test database with pgvector support and connect as a role that can create schemas and the extension. Tests create and remove an isolated schema. Omitting the URL runs the unit tests only.

```powershell
cd backend
python -m pip install -r requirements-test.txt
$env:TEST_DATABASE_URL = 'postgresql://USER:PASSWORD@localhost:5432/TEST_DATABASE'
python -m pytest -q -s
```

The benchmark uses 24 labeled synthetic questions and reports Recall@5, expected supporting facts in answers, citation quote matches, restricted retrievals, and median local retrieval time. Integration tests cover PDF ingestion, tampered JWTs, direct access attempts, denial precedence, role updates, history filtering, model-context isolation, and Drive authorization with a mocked provider. The benchmark measures demo mode. Measure semantic mode and your chosen model separately before reporting live accuracy or latency.
