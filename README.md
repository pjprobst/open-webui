# Personal Chat

A local, single-user Open WebUI fork with a monochrome interface and OpenRouter by default.

## Run

One-time setup (Node.js 22 and Python 3.12; install [uv](https://docs.astral.sh/uv/) for the Python commands below):

```sh
CYPRESS_INSTALL_BINARY=0 ONNXRUNTIME_NODE_INSTALL_CUDA=skip npm ci --force
npm run build
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
```

```sh
python3 chat.py
```

Pass `--open` to open the page in your default browser after the server starts.

Open <http://localhost:47321> and choose **Add OpenRouter key**. You can change it from the sidebar. Chat defaults to `openrouter/auto`. Override the listening port with `python3 chat.py --port 47322`. There is no sign-in or signup screen. The app creates or reuses a local owner record to keep your data together. Don't expose the launcher through a network or public proxy.

## Data and features

- Chat history, bookmarks, folders, uploads, and settings persist in `.chat-data/` (or `DATA_DIR`). The database migrates automatically. Search and sharing are available from the sidebar and chat menus. Share links are only reachable on the same machine; use **Export** to send a copy elsewhere.
- **Workspace** contains knowledge bases, tools, skills, and functions. The chat composer has attachments and media controls; the sidebar has notes, calendar, automations, and channels. Configure optional agent hosts and external tools in **Settings**. Tools, plugins, and agents can run code or call services; only add ones you trust.
- The key is stored in the local configuration database, not the browser. Treat `.chat-data/` as private. The default OpenRouter connection also backs document embeddings and image/video generation. Requests to those services send the necessary content to OpenRouter and may incur charges.

Run the integration tests with `.venv/bin/python -m unittest discover -s tests -v`. The tests mock OpenRouter and do not launch a browser.

License and attribution: [LICENSE](LICENSE), [LICENSE_NOTICE](LICENSE_NOTICE), [LICENSE_HISTORY](LICENSE_HISTORY). The unbranded interface is for personal use under the small-deployment license exception.
