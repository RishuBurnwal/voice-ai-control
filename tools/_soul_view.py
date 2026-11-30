from pathlib import Path
from dotenv import load_dotenv
load_dotenv('.env')
from backend.config import Settings
from backend.database import create_pool
from backend.soul_store import get_soul, build_system_prompt
s = Settings(_env_file='.env')
pool = create_pool(s); pool.open(); pool.wait(timeout=20)
soul = get_soul(pool)
pool.close()
for k in ('name','company_name','role','language','personality','tone','prompt_mode'):
    print(f'{k}: {soul.get(k)}')
print('greeting:', repr(soul.get('greeting'))[:400])
print('rules:', repr(soul.get('rules'))[:600])
print('limitations:', repr(soul.get('limitations'))[:400])
print('fallback:', repr(soul.get('fallback_message'))[:200])
print('knowledge entries:', len(soul.get('knowledge') or []), '| memory:', len(soul.get('memory') or []))
sp = build_system_prompt(soul, query='')
print('system prompt chars:', len(sp))
Path('data/logs/_system_prompt.txt').write_text(sp, encoding='utf-8')
print('wrote data/logs/_system_prompt.txt')
