# VISUAL MAP

Graph: graphify-out/graph.json, GRAPH_REPORT.md, graph.html; 1575 nodes, 3739 edges in final structural extraction. Final clustering crashed with Windows
access violation 3221225477. HTML/report are the earlier 80-community snapshot; see
graph-refresh-final.txt and graph-cluster-final.txt.
Semantic documentation extraction remains unavailable; dynamic links need runtime confirmation.

Tier 1 reviewed in implementation scope: Python entrypoints/config/database/schema, startup,
API auth and router registration, profile persistence/protocols, logging and provider probes;
frontend API client, Settings integration and package/configuration files.
Tier 2: relevant stores, scheduler, safety/persona, new optional voice worker and affected tests.
Tier 3: existing visual primitives, generated route tree and unrelated leaf utilities sampled.
No claim of whole-repo full-read coverage or completed later telephony/Calendar parity.

Runtime map:
Dashboard -> authenticated API -> SQLite/store or private .env model registry.
Optional local WebRTC -> Deepgram STT -> saved persona/model adapter -> safety -> Deepgram TTS.
Cloud fallback, LiveKit/SIP, business tools and recording worker integration remain pending.

Actual desktop/mobile model screenshots: memory/evidence/FEATURE-model-profiles-after.png and
FEATURE-model-profiles-mobile.png. Local voice client: local-voice-client.png (disconnected).
Real HTTP/browser tests validate contracts; graph relationships alone are not verification.

## Current integrated map
Launcher -> API + dashboard + voice + native LiveKit (or configured external service).
Dashboard AI Persona -> admin API -> soul/knowledge/memory stores; additive mode migration.
Phone -> final client origin -> SmallWebRTC or LiveKit -> VAD/STT -> bounded saved persona
references -> model adapter -> safety -> TTS. SIP monitor handles own prefixed rooms only.
New Tier1 scope fully read: local runner, voice local, livekit service/native bootstrap,
company document extraction, persona store, main router/config and API client. Tests and UI
integration read in scope. Unrelated UI primitives remain sampled; no full-repo audit claim.

Latest structural extraction:1635 nodes/3921 edges across162 code files; graph-integrated-final.txt. HTML/report remain older clustered snapshots.

## Full Graphify rebuild - 2026-10-18
Explicit user invocation graphify(.) completed with host semantic extraction and local graph
processing.339 detected/~344834words:167code99documents2PDF69images2audio.337 represented;
all170 semantic document/PDF/image files covered by74chunks, no skipped semantic source.
Both WAVs untranscribed: faster-whisper unavailable. AST1591nodes3991rawedges; merged758semantic
nodes/643edges plus172 literal repository-path citation bridges. Final2380nodes4582edges,
226 labeled communities. Built-in NetworkX Louvain fallback avoids known native Leiden crash.
Report/HTML/JSON refreshed together. HTML Chromium canvas/search(confirm_stop)/selection PASS,
no runtime errors; graph query resolves current port_conflicts functions and source lines.
Outputs checked locally against4 supplied API keys:0matches. No application source edited.
Automatic approval review rejected Gemini probe due private README external-transfer risk;
no external semantic request ran or alternate vendor used. Host token/cost usage unreported,
not measured zero. Cost tracker marks unmetered run explicitly. No added hook or service.
Raw health warning retained:283dangling-endpoint edges4selfloops183undirected endpoint collapses
(incl34duplicates),31additional postbuild resolution/stubnodes. These limit graph completeness;
not application defect evidence. Benchmark heuristic16.7x reduction (~9512querytokens), baseline
119000words differs from actual scan344834words; not a production performance guarantee.
Evidence graphify-full-extraction.txt, graphify-full-build.txt, graphify-full-export.txt,
graphify-full-health.json, graphify-full-query.txt, graphify-full-benchmark.txt,
graphify-full-browser.json, graphify-full-visualization.png, graphify-full-analysis.json.

2026-10-19: source delta after full graph: voice/recording.py and WAV media support plus optional policy-block fallback. Source reviewed directly with prior caller graph; graph JSON/HTML snapshot predates this delta. Mark refresh needed rather than claiming current structural coverage.
