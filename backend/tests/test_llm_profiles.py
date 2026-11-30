"""Real loopback protocol servers and private profile persistence tests."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from backend.config import Settings
from backend.llm_profiles import ModelProfile, ModelRegistry, ModelRequestError, complete, create_model_router

AUTH = {"Authorization": "Bearer synthetic-admin"}


def draft(**fields):
    return {"name": "Synthetic model", "provider": "custom", "protocol": "openai_chat_completions", "base_url": "https://models.example/v1", "model_id": "test-model", "api_key": "synthetic-private-key", "context_window": 8192, "max_output_tokens": 512, "thinking_effort": "high", **fields}


@pytest.fixture
def registry(tmp_path):
    env = tmp_path / '.env'
    env.write_text('UNCHANGED=yes\n', encoding='utf-8')
    settings = Settings(_env_file=None, admin_api_token='synthetic-admin')
    return ModelRegistry(settings, env)


@contextmanager
def vendor():
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append({'path': self.path, 'headers': dict(self.headers), 'body': body})
            payload = {'choices': [{'message': {'content': 'Connection verified.'}}]}
            if self.path.endswith('/messages'):
                payload = {'content': [{'type': 'thinking', 'thinking': 'not a reply'}, {'type': 'text', 'text': 'Connection verified.'}]}
            elif self.path.endswith('/responses'):
                payload = {'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'Connection verified.'}]}]}
            if body['model'] == 'fail':
                self.send_response(503)
                payload = {'error': 'synthetic-private-key'}
            else:
                self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())
        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/v1', calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize('protocol,endpoint', [('openai_chat_completions','/chat/completions'),('anthropic_messages','/messages'),('openai_responses','/responses')])
def test_real_protocol_request_and_response(protocol, endpoint):
    with vendor() as (url, calls):
        profile = ModelProfile(**draft(protocol=protocol, base_url=url))
        assert complete(profile, [{'role':'system','content':'Be brief.'},{'role':'user','content':'Hello'}]) == 'Connection verified.'
    request = calls[0]
    assert request['path'] == '/v1' + endpoint
    assert request['body']['model'] == 'test-model'
    if protocol == 'anthropic_messages':
        assert request['headers']['x-api-key'] == 'synthetic-private-key'
        assert request['body']['system'] == 'Be brief.'
        assert request['body']['thinking'] == {'type':'adaptive'}
        assert request['body']['output_config'] == {'effort':'high'}
        assert request['body']['max_tokens'] == 512
    else:
        assert request['headers']['Authorization'] == 'Bearer synthetic-private-key'
        if protocol == 'openai_responses':
            assert request['body']['reasoning'] == {'effort':'high'}
            assert request['body']['max_output_tokens'] == 512
            assert request['body']['store'] is False
        else:
            assert request['body']['reasoning_effort'] == 'high'
            assert request['body']['max_tokens'] == 512


def test_private_storage_roundtrip_blank_edit_key_retention_and_selection(registry):
    profile = registry.save(draft())
    assert 'synthetic-private-key' not in str(profile)
    assert profile['key_present'] is True
    public_edit = {key:value for key,value in profile.items() if key not in ('id','key_present')}
    registry.save({**public_edit, 'name':'Edited', 'api_key':''}, profile['id'])
    assert registry.get(profile['id']).api_key.get_secret_value() == 'synthetic-private-key'
    registry.select(profile['id'])
    reloaded = ModelRegistry(Settings(_env_file=registry.env_file), registry.env_file)
    assert reloaded.listing()['primary_id'] == profile['id']
    assert reloaded.get(profile['id']).name == 'Edited'
    assert 'UNCHANGED=yes' in registry.env_file.read_text()
    assert 'synthetic-private-key' not in repr(registry.settings)


@pytest.mark.parametrize('messages', [[3], [{'role':'tool','content':'x'}], [{'role':'user','content':3}], [{'role':'user','content':'x'*9000}]])
def test_bad_input_and_context_budget_are_rejected_before_network(messages):
    with pytest.raises(ModelRequestError):
        complete(ModelProfile(**draft()), messages)


@pytest.mark.parametrize('url', ['http://models.example/v1', 'https://name:secret@models.example/v1', 'https://models.example/v1?key=secret'])
def test_custom_key_destination_validation(url):
    with pytest.raises(ValidationError):
        ModelProfile(**draft(base_url=url))


def test_invalid_profile_does_not_modify_file(registry):
    original = registry.env_file.read_bytes()
    with pytest.raises(Exception):
        registry.save(draft(context_window=512, max_output_tokens=1024))
    assert registry.env_file.read_bytes() == original


def test_real_api_crud_auth_protocols_and_fallback(registry):
    app = FastAPI()
    app.include_router(create_model_router(registry.settings, registry.env_file))
    with TestClient(app) as client, vendor() as (url, calls):
        assert client.get('/api/llm/profiles').status_code == 401
        first = client.post('/api/llm/profiles', headers=AUTH, json=draft(base_url=url, model_id='fail')).json()
        second = client.post('/api/llm/profiles', headers=AUTH, json=draft(base_url=url, name='Fallback')).json()
        assert first['id'] != second['id']
        response = client.put('/api/llm/selection', headers=AUTH, json={'primary_id': first['id'], 'fallback_id': second['id']})
        assert response.status_code == 200
        response = client.post('/api/llm/complete', headers=AUTH, json={'messages':[{'role':'user','content':'Hello'}]})
        assert response.status_code == 200
        assert response.json()['fallback_used'] is True
        assert response.json()['profile_id'] == second['id']
        listing = client.get('/api/llm/profiles', headers=AUTH)
        assert 'synthetic-private-key' not in listing.text
        assert client.delete('/api/llm/profiles/'+first['id'], headers=AUTH).status_code == 409
        assert client.post('/api/llm/profiles/'+second['id']+'/test', headers=AUTH).json()['ok'] is True
        assert client.post('/api/llm/complete', headers=AUTH, json={'messages':[3]}).status_code == 502
        assert len(calls) == 3  # Malformed content made no vendor request.


def test_new_destination_requires_deliberate_key_entry(registry):
    from fastapi import HTTPException
    profile = registry.save(draft())
    original = registry.env_file.read_bytes()
    with pytest.raises(HTTPException) as error:
        registry.save(draft(base_url='https://another.example/v1', api_key=''), profile['id'])
    assert error.value.status_code == 400
    assert registry.env_file.read_bytes() == original
    registry.save(draft(base_url='https://another.example/v1', api_key='new-synthetic-key'), profile['id'])
    assert registry.get(profile['id']).api_key.get_secret_value() == 'new-synthetic-key'
