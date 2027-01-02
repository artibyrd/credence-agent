---
name: mesh-cluster
description: Dynamic P2P mesh peering (N >= 1, f = floor((N-1)/3)), local 13-node Watts-Strogatz benchmark testing, Byzantine Sybil cartel isolation (3f+1), and playground chaos simulation.
---

# P2P Mesh Cluster & Peering Orchestration Skill

Use this skill when orchestrating, monitoring, or testing the decentralized P2P mesh network topology.

## Architectural Boundary
- **Live Production Telemetry**: Reflects actual dynamic nodes ($N \ge 1$) from `PeerMetricRecord` and local node identity. When $N=1$, operates in `STANDALONE` mode ($f=0$). Byzantine quorum activates dynamically when $N \ge 4$ ($f = \lfloor (N-1)/3 \rfloor$). Never expose mock data or simulation buttons on production consoles.
- **Node Naming & Multi-Environment Identity**: Nodes resolve authoritative aliases (`Settings.effective_node_alias`):
  - **Production (`ENV=production`)**: `credence-prod-us-central1`
  - **Development (`ENV=development`)**: `credence-dev-us-central1`
  - **Local Default**: `credence-local-anchor` (or custom `--name` / `--alias` CLI flag).
- **Multi-Node Vitals Inspection**: Nexus NOC (`credence.nexus`) supports interactive node click-through on both topology canvas and leaderboard rows, switching to Tab 3 ("Node Vitals") with a dynamic Inspected Node Selector to inspect local daemon metrics vs remote peer validator stats.
- **Chaos Playground (`playground.md`)**: Dedicated 5-scenario 13-node Watts-Strogatz chaos simulation engine (Normal, Barbell Split, 3f+1 Sybil Eclipse, Genesis Seed Failover, Epidemic Burst) for interactive exploration and training.
- **Local Test Benchmark**: Canonical 13-node Watts-Strogatz lattice ($N=13, d=4, \beta=0.20, f=4$) used for hermetic pytest execution (`test_mesh_cluster.py`).

## Core Commands
- `just mesh-cluster-up`: Launch 13-node cluster with `hardware_guard.py` memory pre-flight.
- `just test -k mesh_cluster`: Execute hermetic cluster tests in pytest.
- `credence serve --name my-custom-anchor`: Start server engine with custom node alias.
- `credence mesh --port 8765 --seed wss://relay.credence.nexus:8765`: Start an interactive relay node.
- `credence stats --mesh`: Inspect live swarm peering health and dynamic Byzantine quorum state.

## Network Topology Invariants
- **Benchmark Topology**: Watts-Strogatz small-world lattice ($N = 13$, degree $d = 4$, rewiring $\beta = 0.20$).
- **Byzantine Resilience**: $N \ge 3f + 1$ ($N = 13, f = 4$) cartels isolated.
- **Resource Constraints**: Hard `mem_limit: 128m` Docker cgroups per container; hardware guard throttles on $<2\text{GB}$ RAM hosts.
- **Pathological Scenarios**: Linear Daisy Chain TTL exhaustion, Barbell Netsplit partition recovery, Sybil Eclipse attack isolation, and Star topology flood control.

## Core Invariants & Mathematical Specifications
- **`inv-5factor-node-quality` — 5-Factor Node Quality ($Q_i$)**: Node reputation evaluates 5 composite factors:
  $$Q_i = 0.25 U_i + 0.30 C_i + 0.25 G_i + 0.10 T_i + 0.10 K_i$$
  where $U_i$ is historical uptime, $C_i$ is consensus alignment, $G_i$ is DOM grounding precision, $T_i$ is timely submission latency, and $K_i$ is key tenure longevity. Bootstrap seeds (`peers.json`) require root Ed25519 verification.
- **`inv-canonical-json-ed25519` — RFC 8785 Canonical JSON & Ed25519 Custody**: Envelopes use RFC 8785 canonical bytes with UTC timestamps; payload alterations invalidate Ed25519 verification. All mesh gossip attestations and attestation envelopes serialize deterministically prior to signature generation.

## Concurrent Swarm Testing Best Practices
- **Session Isolation**: When executing concurrent node tasks (`asyncio.gather(*tasks)`), always provision independent `AsyncSession` instances per node using `async_sessionmaker(bind=engine)` to prevent session flush race conditions.
- **Rendezvous Verification**: Verify that concurrent swarm nodes prioritize distinct feeds by asserting non-overlapping feed polling sequences across heterogeneous node pubkeys (`compute_feed_affinity(node_pubkey, feed_url)`).
- **P2P Cross-Adoption**: Verify that newly audited articles in node bursts are gossiped via `MeshGossipRelay.broadcast_attestation` and adopted by peer nodes at $0.00 token cost via `check_mesh_effort_avoidance`.

## Standards Governance Red-Team Testing (`test_mesh_rfc_redteam.py`)
- **Quorum Consensus ($N=13$)**: Tests 13 honest nodes reaching $\ge 66.7\%$ Byzantine Quorum or $\ge 70.0\%$ Domain-Weighted Quorum.
- **Byzantine Cartel Attack Defense**: Simulates 4 colluding Byzantine nodes ($f=4, 3f+1=13$) attempting to force-ratify malicious/overbroad rules. 9 honest nodes reject and protect Content-Addressed Storage ($30.77\% < 66.7\%$).
- **Headroom Floor Circuit Breaker**: Nodes operating under quota pressure ($<40\%$ token headroom) reject shadow trial canaries with `QUOTA_PRESERVED`.
- **Temporal Trajectory DAG Immutability**: Verifies that upgrading standards (e.g. `v1.0.0` $\to$ `v2.0.0`) preserves bit-for-bit cryptographic verification of historical receipts under original CAS digests.

## Open Mempool & FastMCP Trust Boundary Guardrails
- **Sovereign Key Isolation**: Never sign untrusted remote submissions (public SSE/HTTP MCP calls or mempool submits) with the coordinator's sovereign Ed25519 key. Public remote anchors must supply and verify the caller's own `worker_pubkey` + `worker_signature` against a server-captured `Snapshot` and store under the caller's pubkey.
- **Authoritative Server-Side Ingestion**: Public `http(s)://` `/api/queue/enqueue` requests must ignore untrusted caller-supplied `normalized_text` and capture authoritative prose + SHA-256 server-side via SSRF-safe, rate-limited, byte-capped fastpath HTTP fetch (no Playwright on public enqueue). `/api/queue/submit` must fail closed (`HTTP 422`) on empty text or ungrounded quotes (`G=1.00`).
- **Claim Proof-of-Possession & Atomic Locks**: `/api/queue/claim` must serialize lease assignment under an atomic lock, derive `model_family` server-side from `model_slug`, and verify a fresh Ed25519 PoP signature over `(action="mempool_claim", worker_pubkey, model_slug, claim_timestamp)`.
- **Real-Endpoint Red-Team Verification**: Security gauntlet tests (`tests/integration/test_worker_redteam_gauntlet.py`) must exercise actual production FastAPI/FastMCP handlers and parser/validator functions—never local helper functions defined inside the test file.
- **Public Quorum Floor & Structural Pre-Consensus Staging**: Non-operator HTTP and anonymous MCP enqueues clamp `target_quorum` to `[3, 7]` and require `>= 3` workers across `>= 2` distinct model families (`compute_effective_quorum` / `has_met_consensus_quorum`). Never insert unvetted pre-consensus rows into the public `Audit` table; stage pending submissions in `AuditJob.staged_submissions_json` and materialize `Snapshot`/`Audit`/`Violation` rows, `_COMPLETED_REPORTS`, and worker telemetry strictly upon consensus finalization.
- **Remote Anchor Isolation & Prompt Delimiting**: Unauthenticated remote `verify_and_anchor` receipts persist with `evaluation_method = "fastmcp_remote_worker_anchor"` (preserving `ADR-0001`), bounded UTC `audited_at` (`[now - 365d, now + 5m]`), and server-side score/classification consistency (`validate_score_and_classification_consistency`). Every public `Audit` query or join MUST apply `public_audit_clause()` (enforced by Tier 2 AST gate), and MCP tools/resources must wrap worker-authored text in `<untrusted_source_text>` delimiters.
- **Earned Galileo Authority & Lineage Binding**: `_is_verified_authority` requires `>= 25` evaluations, `>= 5` normalized root FQDNs (via `seen_domains_json`, IDNA-normalized, excluding raw IP literals), and `>= 14` days active. Model family resolution uses delimiter-anchored regexes (`leases.py`), `/api/queue/submit` binds `model_slug` and `evaluation_model` to the claimed lease, and `credence worker --no-fetch` opts out of direct outbound HTTP fetches.
- **Trust-Anchored Mempool Quorum & Anti-Lockout (`queue_trust.py`)**: Finalizing a public mempool job requires `>= 1` sovereign trust anchor (authenticated operator submission, `CREDENCE_TRUSTED_WORKER_PUBKEYS`, `GENESIS_NODE_PUBLIC_KEY_HEX`, local node key, or graduated veteran volunteer with `>= 5` concordant finalized rounds, `Q_w >= 0.75`, mean deviation `<= 15.0`, and `0` slashes/grounding rejections). Unanchored Sybil quorums stay provisional (`awaiting_trust_anchor=True`, `worker_unanchored_provisional`), trusted anchors bypass pre-stuffed Sybil slots during `/api/queue/claim` & `/api/queue/submit`, unanchored newcomers are bounded to `effective_quorum` staged/leased slots per job and per-IP rate-limited (`60/min` claim, `20/min` remote `verify_and_anchor`, `MAX_ANCHOR_VIOLATIONS = 100`).

