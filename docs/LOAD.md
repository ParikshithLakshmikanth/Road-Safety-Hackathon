# Local simulation load protocol

Set before measurement. The warm decision update target is p95 below 500 ms at ten operators. There must be zero lost acknowledgements, duplicate assignments or corrupted states at every level. Unexpected request failures fail the verification run. This is a bounded local exercise on prepared synthetic graphs. It cannot estimate production capacity.

Run `python -m scripts.load` in the activated environment. The harness binds 127.0.0.1:8021 itself and aborts if unavailable. Each group has a fresh, single-worker FastAPI process with a disposable SQLite WAL database. The harness stops only its own worker. Do not run two harnesses at once. Graphs S01, S02, S03 and S45 alternate by operator. Independent incidents each have two WebSocket subscribers. Initial create includes cold routing or a concurrent cache hit. Warm rounds perform a snapshot with the legal route matrix, a caller answer, and a reset. Quantiles use nearest rank on complete client HTTP timings. Separate fan-out timings include the request and both delivered events. Throughput counts successful measured HTTP responses over wall time, including the time to set up sockets. CPU is worker process user plus system time divided by elapsed time, where 100% is one logical core.

The 1, 10, 25 and 50 operator runs use closed-loop clients. A separate paced soak overlaps a bounded paired evaluation in a separate process. Stop before exhausting memory. Dedicated recovery checks race assignments on S49 and restart near a fork on S50, verify stale writes are rejected, replay the journal and reconnect both subscribers. The JSON records the workload, cache, contention, measurements and outcomes separately.

## Failure history and interpretation

The first SQLite run had three HTTP 500 responses at 50 concurrent operators. Two creates and one reset exceeded the SQLite busy timeout at the writer boundary. See [before lock](load-before-lock.json). A process-local lock now serialises SQLite write transactions before BEGIN IMMEDIATE. Unique claims and revisions remain enforced inside each transaction. A later run stopped at the 512 MiB host headroom guard with container work still active. The profiles command now stops the project database and routing containers before exercising load. The same resource guard remains in force. Interrupted measurements stay in artifacts/latest-load-progress.json rather than replacing completed evidence.

The repeat reached these warm answer latencies on Windows, 16 logical processors and about 15.3 GiB of RAM. RPS covers the entire HTTP mix, including reads and resets. The route graphs are small synthetic exercises. See [full measurements](load.json) for the measured sizes, sample counts, hardware and other quantiles.

Operators | p50 ms | p95 ms | p99 ms | Successful requests/s | Acknowledgements
---|---|---|---|---|---
1 | 10.34 | 11.27 | 11.27 | 104.17 | 17
10 | 213.29 | 271.96 | 323.70 | 60.62 | 170
25 | 567.57 | 630.90 | 645.43 | 64.28 | 425
50 | 1035.90 | 1300.06 | 1393.90 | 61.77 | 850

No HTTP errors were observed at these levels in the repeat. The ten-operator p95 met the 500 ms engineering goal. Both larger groups exceeded it. Throughput flattened while contention rose. Consider a PostGIS write benchmark and a shared event coordinator before targeting sustained concurrency above ten operators or scaling beyond one process. The measured limit is a load point, not a supported production capacity.

