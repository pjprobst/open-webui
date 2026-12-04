"""Run the personal chat app on loopback only."""

import argparse
import asyncio
import os
from pathlib import Path
import secrets
import sys
import webbrowser


DEFAULT_PORT = 47321
ROOT = Path(__file__).resolve().parent
OPENROUTER = 'https://openrouter.ai/api/v1'


class LocalOnly:
    """Protect the account-free instance from other websites and DNS rebinding."""

    def __init__(self, app, port):
        self.app = app
        self.hosts = {f'127.0.0.1:{port}'.encode(), f'localhost:{port}'.encode()}

    async def __call__(self, scope, receive, send):
        kind = scope['type']
        if kind in {'http', 'websocket'}:
            headers = dict(scope['headers'])
            host = headers.get(b'host', b'')
            origin = headers.get(b'origin')
            session_bootstrap = kind == 'http' and scope['path'] == '/api/v1/personal/session'
            if host not in self.hosts or ((origin is not None or session_bootstrap) and origin != b'http://' + host):
                if kind == 'websocket':
                    await send({'type': 'websocket.close', 'code': 1008})
                else:
                    await send({'type': 'http.response.start', 'status': 403, 'headers': []})
                    await send({'type': 'http.response.body', 'body': b'Local access only.'})
                return
            if session_bootstrap:
                scope.setdefault('state', {})['local_session_allowed'] = True
        await self.app(scope, receive, send)


def configure(port):
    # The instance deliberately has one automatically signed-in user. Do not bind it to a LAN.
    os.umask(0o077)
    data = Path(os.environ.get('DATA_DIR', ROOT / '.chat-data')).expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True)
    secret_file = data / '.session-key'
    try:
        with secret_file.open('x') as file:
            file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    os.environ.update(
        PERSONAL_CHAT='true',
        WEBUI_AUTH='false',
        WEBUI_AUTH_COOKIE_SAME_SITE='strict',
        WEBUI_SECRET_KEY=secret_file.read_text().strip(),
        DATA_DIR=str(data),
        FRONTEND_BUILD_DIR=str(ROOT / 'build'),
        CORS_ALLOW_ORIGIN=f'http://127.0.0.1:{port};http://localhost:{port}',
    )
    # User-configured choices can still be changed from advanced settings. These
    # defaults are applied to a fresh database, not on every restart.
    defaults = {
        'WEBUI_URL': f'http://127.0.0.1:{port}',
        'ENABLE_OPENAI_API': 'false',  # Enabled by the key form on first setup.
        'OPENAI_API_BASE_URL': OPENROUTER,
        'DEFAULT_MODELS': 'openrouter/auto',
        'RAG_EMBEDDING_ENGINE': 'openai',
        'RAG_EMBEDDING_MODEL': 'openai/text-embedding-3-small',
        'RAG_OPENAI_API_BASE_URL': OPENROUTER,
        'ENABLE_CHANNELS': 'true',
        'ENABLE_SUBAGENTS': 'true',
        'ENABLE_TOOL_PERMISSIONS': 'true',
        'ENABLE_USER_STATUS': 'false',
        'ENABLE_VERSION_UPDATE_CHECK': 'false',
        'ENABLE_EASTER_EGGS': 'false',
        'ENABLE_PUBLIC_ACTIVE_USERS_COUNT': 'false',
        'AUDIT_LOG_LEVEL': 'NONE',
    }
    for key, value in defaults.items():
        os.environ.setdefault(key, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=DEFAULT_PORT, help=f'local port (default: {DEFAULT_PORT})')
    parser.add_argument('--open', action='store_true', help='open the app in your default browser after startup')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('--port must be between 1 and 65535')
    if not (ROOT / 'build' / 'index.html').is_file():
        parser.exit(1, 'The frontend has not been built. Follow the setup steps in README.md.\n')
    venv_dir = ROOT / '.venv'
    venv_python = venv_dir / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if venv_python.exists() and Path(sys.prefix).resolve() != venv_dir:
        os.execv(str(venv_python), [str(venv_python), str(ROOT / 'chat.py'), *sys.argv[1:]])
    if sys.version_info[:2] not in {(3, 11), (3, 12)}:
        parser.exit(1, 'This app requires Python 3.11 or 3.12. See README.md.\n')
    try:
        import uvicorn
    except ImportError:
        parser.exit(1, 'Install the Python dependencies first. See README.md.\n')

    configure(args.port)
    sys.path.insert(0, str(ROOT / 'backend'))
    from open_webui.main import app

    class ChatServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if args.open and self.started:
                url = f'http://localhost:{args.port}/'
                try:
                    if await asyncio.to_thread(webbrowser.open, url):
                        return
                except (OSError, webbrowser.Error):
                    pass
                print(f'Could not open a browser. Visit {url}', file=sys.stderr)

    ChatServer(uvicorn.Config(LocalOnly(app, args.port), host='127.0.0.1', port=args.port, proxy_headers=False)).run()


if __name__ == '__main__':
    main()
