import importlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from chat import DEFAULT_PORT, LocalOnly, ROOT, configure


BASE_URL = f'http://127.0.0.1:{DEFAULT_PORT}'


class PersonalChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        temp = cls.enterClassContext(TemporaryDirectory())
        cls.enterClassContext(
            patch.dict(
                os.environ,
                {
                    'DATA_DIR': temp,
                    'DATABASE_URL': f'sqlite:///{temp}/webui.db',
                    'REDIS_URL': '',
                    'VECTOR_DB': 'chroma',
                    'RAG_EMBEDDING_ENGINE': 'openai',
                    'RAG_OPENAI_API_BASE_URL': 'https://openrouter.ai/api/v1',
                },
            )
        )
        configure(DEFAULT_PORT)
        sys.path.insert(0, str(ROOT / 'backend'))
        cls.addClassCleanup(sys.path.pop, 0)
        app = importlib.import_module('open_webui.main').app
        cls.client = cls.enterClassContext(TestClient(LocalOnly(app, DEFAULT_PORT), base_url=BASE_URL))
        cls.data = Path(temp)
        cls.auth = cls.sign_in(cls.client)

    @classmethod
    def sign_in(cls, client):
        response = client.post('/api/v1/personal/session', headers={'Origin': BASE_URL})
        response.raise_for_status()
        return {'Authorization': f'Bearer {response.json()["token"]}'}

    def post(self, path, data, **kwargs):
        response = self.client.post('/api/v1/' + path, json=data, headers=self.auth, **kwargs)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def get(self, path, **kwargs):
        response = self.client.get('/api/v1/' + path, headers=self.auth, **kwargs)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_local_host_and_origin(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        self.assertEqual(self.client.get('/health', headers={'Host': 'not-local.example'}).status_code, 403)
        self.assertEqual(
            self.client.post('/api/v1/personal/session', headers={'Origin': 'https://not-local.example'}).status_code,
            403,
        )
        config = self.client.get('/api/config', headers=self.auth).json()
        self.assertEqual(config['name'], 'Chat')
        self.assertTrue(config['features']['personal_chat'])
        self.assertFalse(config['features']['auth'])
        self.assertEqual(self.client.post('/api/v1/personal/session').status_code, 403)
        for path in ('/api/v1/auths/signin', '/api/v1/auths/signup', '/ollama/api/chat'):
            self.assertEqual(self.client.post(path, json={}).status_code, 404)
        for path in ('/api/v1/analytics', '/api/v1/chats/stats/export'):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_saved_history_folders_search_bookmarks_and_share(self):
        self.assertTrue((self.data / 'webui.db').is_file())
        folder = self.post('folders/', {'name': 'Desk'})
        created = self.post(
            'chats/new',
            {
                'folder_id': folder['id'],
                'chat': {
                    'title': 'Saved notes on copper',
                    'models': ['openrouter/auto'],
                    'history': {
                        'currentId': 'msg-1',
                        'messages': {'msg-1': {'id': 'msg-1', 'role': 'user', 'content': 'Copper is conductive.'}},
                    },
                },
            },
        )
        chat_id = created['id']
        self.assertEqual(created['folder_id'], folder['id'])
        self.assertTrue(self.post(f'chats/{chat_id}/pin', {})['pinned'])
        self.assertIn(chat_id, [chat['id'] for chat in self.get('chats/pinned')])
        self.assertIn(chat_id, [chat['id'] for chat in self.get('chats/search', params={'text': 'copper'})])
        share_id = self.post(f'chats/{chat_id}/share', {})['share_id']
        self.assertIn('Copper', str(self.get(f'chats/share/{share_id}')))
        # A fresh session sees the same stored chat instead of relying on browser memory.
        self.client.cookies.clear()
        fresh_auth = self.sign_in(self.client)
        restored = self.client.get(f'/api/v1/chats/{chat_id}', headers=fresh_auth)
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertIn('Copper', str(restored.json()))

    def test_workspace_and_features_restored(self):
        features = self.client.get('/api/config', headers=self.auth).json()['features']
        for name in ('notes', 'calendar', 'channels', 'automations', 'memories', 'tools', 'functions', 'subagents'):
            self.assertTrue(features[f'enable_{name}'], name)
        self.assertEqual(self.post('notes/create', {'title': 'Journal'})['title'], 'Journal')
        self.assertEqual(self.post('calendars/create', {'name': 'Home'})['name'], 'Home')
        self.assertEqual(self.post('channels/create', {'name': 'Ideas', 'type': 'standard'})['name'], 'ideas')
        for path in ('tools/', 'functions/', 'skills/', 'automations/list', 'memories/'):
            self.get(path)

        async def embed(model, texts, url, key, prefix, user):
            return [[1.0, 0.0] for _ in texts]

        with patch('open_webui.retrieval.utils.agenerate_openai_batch_embeddings', new=embed):
            self.assertEqual(
                self.post('knowledge/create', {'name': 'Reference', 'description': ''})['name'], 'Reference'
            )
            uploaded = self.client.post(
                '/api/v1/files/',
                headers=self.auth,
                params={'process_in_background': 'false'},
                files={'file': ('sample.txt', b'Test document about copper', 'text/plain')},
            )
            self.assertEqual(uploaded.status_code, 200, uploaded.text)
            file_id = uploaded.json()['id']
            result = self.post('retrieval/query/doc', {'collection_name': f'file-{file_id}', 'query': 'copper'})
            self.assertIn('Test document about copper', str(result))
            self.assertEqual(self.post('memories/add', {'content': 'I like copper.'})['content'], 'I like copper.')

    def test_openrouter_key_connections(self):
        session = MagicMock()
        upstream_key = session.get.return_value.__aenter__.return_value
        upstream_key.status = 401
        path = '/api/v1/personal/openrouter-key'
        with patch('open_webui.routers.personal.get_session', new=AsyncMock(return_value=session)):
            response = self.client.post(path, json={'key': 'sk-or-test-key'}, headers=self.auth)
            self.assertEqual(response.status_code, 400, response.text)
            upstream_key.status = 200
            saved = self.client.post(path, json={'key': 'sk-or-test-key'}, headers=self.auth)
            replaced = self.client.post(path, json={'key': 'sk-or-replacement-key'}, headers=self.auth)
        self.assertEqual(saved.json(), {'connected': True}, saved.text)
        self.assertEqual(replaced.json(), {'connected': True}, replaced.text)
        args, kwargs = session.get.call_args
        self.assertEqual(args, ('https://openrouter.ai/api/v1/key',))
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer sk-or-replacement-key')
        self.assertFalse(kwargs['allow_redirects'])
        config = self.client.get('/api/config', headers=self.auth)
        self.assertTrue(config.json()['features']['openrouter_connected'])
        self.assertNotIn('sk-or-', config.text)
        image_config = self.get('images/config')
        video_config = self.get('videos/config')
        self.assertTrue(image_config['ENABLE_IMAGE_GENERATION'])
        self.assertTrue(video_config['ENABLE_VIDEO_GENERATION'])
        self.assertEqual(len(video_config['VIDEO_CONNECTIONS']), 1)

        model = {'id': 'openrouter/auto', 'name': 'Auto', 'owned_by': 'openrouter'}
        upstream_chat = AsyncMock(
            return_value={
                'choices': [{'message': {'role': 'assistant', 'content': 'Example reply'}, 'finish_reason': 'stop'}],
            }
        )
        with (
            patch('open_webui.routers.openai.get_models_request', new=AsyncMock(return_value={'data': [model]})),
            patch('open_webui.utils.chat.generate_openai_chat_completion', new=upstream_chat),
        ):
            response = self.client.post(
                '/api/chat/completions',
                headers=self.auth,
                json={
                    'model': 'openrouter/auto',
                    'messages': [
                        {'role': 'user', 'content': 'What is copper?'},
                        {'role': 'assistant', 'content': 'Copper is a metal.'},
                        {'role': 'user', 'content': 'Does it conduct electricity?'},
                    ],
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('Example reply', response.text)
        upstream_chat.assert_awaited_once()
        self.assertEqual(
            upstream_chat.call_args.kwargs['form_data']['messages'][-1]['content'], 'Does it conduct electricity?'
        )

        media = MagicMock()
        media_response = media.get.return_value.__aenter__.return_value
        media_response.ok = True
        media_response.json.return_value = {'data': [{'id': 'test/images', 'name': 'Test Images'}]}
        with patch('open_webui.utils.images.connections.get_session', new=AsyncMock(return_value=media)):
            discovered = self.get('images/models')
        self.assertTrue(any(model['id'].endswith(':test/images') for model in discovered), discovered)
        self.assertEqual(media.get.call_args.kwargs['url'], 'https://openrouter.ai/api/v1/images/models')
        media_output = media.post.return_value.__aenter__.return_value
        media_output.ok = True
        media_output.json.return_value = {'data': [{'b64_json': 'example'}]}
        with (
            patch('open_webui.routers.images.get_session', new=AsyncMock(return_value=media)),
            patch('open_webui.routers.images.get_image_data', new=AsyncMock(return_value=(b'example', 'image/png'))),
        ):
            result = self.post('images/generations', {'prompt': 'A copper kettle', 'model': discovered[0]['id']})
        self.assertTrue(result[0]['id'])
        self.assertEqual(media.post.call_args.kwargs['url'], 'https://openrouter.ai/api/v1/images')
        self.assertFalse(media.post.call_args.kwargs['allow_redirects'])


if __name__ == '__main__':
    unittest.main()
