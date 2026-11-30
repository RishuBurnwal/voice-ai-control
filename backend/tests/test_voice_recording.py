import asyncio
import json
import wave

from fastapi.testclient import TestClient
from backend.config import Settings
from backend.main import create_app
from backend.session_files import list_sessions
from backend.voice.recording import VoiceArchive


def test_archive_wav_and_transcript_are_available_to_dashboard(tmp_path):
    archive = VoiceArchive(tmp_path, transport='webrtc')
    archive.append_audio(b'\x00\x10\x00\x20'*16000,16000,2)
    archive.append_text('user','What is the warranty?')
    archive.append_text('assistant','The warranty is 24 months.')
    archive.close()
    archive.close()
    with wave.open(str(archive.folder/'recording.wav')) as audio:
        assert audio.getnchannels()==2 and audio.getframerate()==16000
        assert audio.getnframes()==16000
    sessions=list_sessions(tmp_path)
    assert sessions[0]['recording_available']
    assert 'user: What is the warranty?' in sessions[0]['transcript']
    assert 'assistant: The warranty is 24 months.' in sessions[0]['transcript']
    data=json.loads((archive.folder/'session.json').read_text())
    assert data['status']=='ended' and data['recording_notice']
    app=create_app(Settings(_env_file=None,call_session_root=str(tmp_path),admin_api_token='synthetic-token',session_sync_enabled=False))
    with TestClient(app) as client:
        path=f"/api/sessions/{archive.folder.parent.name}/{archive.folder.name}/recording"
        assert client.get(path).status_code==401
        headers={'Authorization':'Bearer synthetic-token'}
        response=client.get(path,headers=headers)
        assert response.status_code==200 and response.headers['content-type']=='audio/wav'
        assert response.content.startswith(b'RIFF')
        response=client.get(path+'/stream',headers={**headers,'Range':'bytes=0-43'})
        assert response.status_code==206 and response.headers['content-type']=='audio/wav'


def test_voice_frame_taps_keep_each_speaker_once(tmp_path):
    from backend.voice.recording import transcript_tap
    from pipecat.frames.frames import TranscriptionFrame, TTSTextFrame
    from pipecat.processors.frame_processor import FrameDirection
    async def run():
        archive=VoiceArchive(tmp_path,transport='webrtc')
        user=transcript_tap(archive,'user');assistant=transcript_tap(archive,'assistant')
        async def discard(*_):pass
        user.push_frame=discard;assistant.push_frame=discard
        for frame in [TranscriptionFrame('Hello','synthetic','now'),TTSTextFrame('Welcome','sentence')]:
            await user.process_frame(frame,FrameDirection.DOWNSTREAM)
            await assistant.process_frame(frame,FrameDirection.DOWNSTREAM)
        archive.close()
        assert [m['role'] for m in archive.summary['messages']]==['user','assistant']
    asyncio.run(run())
