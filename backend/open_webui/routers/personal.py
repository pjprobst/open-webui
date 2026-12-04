"""The single-key setup surface for the loopback-only personal launcher."""

import asyncio
import re
import secrets

import aiohttp
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr

from open_webui.env import AIOHTTP_CLIENT_SESSION_SSL
from open_webui.internal.db import get_async_session
from open_webui.models.config import Config
from open_webui.models.users import Users
from open_webui.retrieval.utils import get_embedding_function
from open_webui.routers.auths import signup_handler
from open_webui.routers.openai import clear_models_cache
from open_webui.utils.auth import create_session_response, get_admin_user
from open_webui.utils.mfa import get_auth
from open_webui.utils.images.connections import normalize_image_connection
from open_webui.utils.session_pool import get_session
from open_webui.utils.videos.connections import normalize_video_connection


router = APIRouter()
BASE_URL = 'https://openrouter.ai/api/v1'
CONNECTION_ID = 'personal-openrouter'
LOCAL_OWNER = 'admin@localhost'
owner_lock = asyncio.Lock()


@router.post('/session')
async def local_session(request: Request, response: Response, db=Depends(get_async_session)):
    if not getattr(request.state, 'local_session_allowed', False):
        raise HTTPException(403, 'Use the local chat launcher.')
    async with owner_lock:
        user = await Users.get_user_by_email(LOCAL_OWNER, db=db)
        if user is None:
            if await Users.has_users(db=db):
                raise HTTPException(409, 'This database is not a personal chat database.')
            user = await signup_handler(request, LOCAL_OWNER, secrets.token_urlsafe(32), 'User', db=db, source='system')
        if user.role != 'admin':
            raise HTTPException(403, 'The local owner is not an administrator.')
    response.headers['Cache-Control'] = 'no-store'
    return await create_session_response(
        request, user, db, response, set_cookie=True, source='system', auth=await get_auth(user.id)
    )


class KeyForm(BaseModel):
    key: SecretStr


async def openrouter_connected() -> bool:
    config = await Config.get_many('openai.enable', 'openai.api_base_urls', 'openai.api_keys')
    return bool(
        config.get('openai.enable')
        and any(
            url.rstrip('/') == BASE_URL and key
            for url, key in zip(config.get('openai.api_base_urls') or [], config.get('openai.api_keys') or [])
        )
    )


async def verify_key(key: str):
    session = await get_session()
    try:
        async with session.get(
            f'{BASE_URL}/key',
            headers={'Authorization': f'Bearer {key}'},
            timeout=aiohttp.ClientTimeout(total=12),
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
            allow_redirects=False,
        ) as response:
            if response.status in (401, 403):
                raise HTTPException(400, 'OpenRouter rejected the key.')
            if response.status != 200:
                raise HTTPException(502, 'Could not verify the key with OpenRouter.')
    except (aiohttp.ClientError, TimeoutError) as error:
        raise HTTPException(502, 'Could not reach OpenRouter.') from error


def upsert_connection(connections: list[dict], new: dict) -> list[dict]:
    for index, connection in enumerate(connections):
        if connection.get('id') == CONNECTION_ID:
            same_target = connection.get('url') == BASE_URL and connection.get('type') == 'openai'
            updated = {**connection, 'key': new['key']} if same_target else new
            return [*connections[:index], updated, *connections[index + 1 :]]
    return [*connections, new]


@router.post('/openrouter-key')
async def save_openrouter_key(request: Request, form: KeyForm, user=Depends(get_admin_user)):
    key = form.key.get_secret_value().strip()
    if not re.fullmatch(r'[!-~]{1,512}', key):
        raise HTTPException(400, 'Paste a valid OpenRouter API key.')
    await verify_key(key)

    config = await Config.get_many(
        'openai.api_base_urls',
        'openai.api_keys',
        'images.connections',
        'videos.connections',
        'rag.embedding_engine',
        'rag.embedding_model',
        'rag.openai.api_base_url',
        'rag.embedding_batch_size',
        'rag.enable_async_embedding',
        'rag.embedding_concurrent_requests',
    )
    urls = list(config.get('openai.api_base_urls') or [])
    keys = list(config.get('openai.api_keys') or [])[: len(urls)]
    keys.extend([''] * (len(urls) - len(keys)))
    for index, url in enumerate(urls):
        if url.rstrip('/') == BASE_URL:
            keys[index] = key
            break
    else:
        urls.append(BASE_URL)
        keys.append(key)

    media = {'id': CONNECTION_ID, 'name': 'OpenRouter', 'type': 'openai', 'url': BASE_URL, 'key': key}
    updates = {
        'openai.enable': True,
        'openai.api_base_urls': urls,
        'openai.api_keys': keys,
        'image_generation.enable': True,
        'images.connections': upsert_connection(
            config.get('images.connections') or [],
            normalize_image_connection({**media, 'config': {'capabilities': {'image_edit': False}}}),
        ),
        'video_generation.enable': True,
        'videos.connections': upsert_connection(
            config.get('videos.connections') or [], normalize_video_connection(media)
        ),
    }
    use_for_embeddings = (
        config.get('rag.embedding_engine') == 'openai'
        and (config.get('rag.openai.api_base_url') or '').rstrip('/') == BASE_URL
    )
    if use_for_embeddings:
        updates['rag.openai.api_key'] = key

    await Config.upsert(updates)
    if use_for_embeddings:
        request.app.state.EMBEDDING_FUNCTION = get_embedding_function(
            'openai',
            config.get('rag.embedding_model'),
            embedding_function=None,
            url=BASE_URL,
            key=key,
            embedding_batch_size=config.get('rag.embedding_batch_size'),
            enable_async=config.get('rag.enable_async_embedding'),
            concurrent_requests=config.get('rag.embedding_concurrent_requests'),
        )
    await clear_models_cache(request)
    return {'connected': True}
