# NetDecision

NetDecision is a local browser workspace and Python CLI for replaying BGP incidents. It gives the same evidence to Laya and a keyword baseline, shows their proposed runbooks, and recommends engineer review when they disagree. The runbooks cover physical links, BGP sessions, route policy, and cases that need more evidence.

## Set up

The pinned environment was verified on an Apple Silicon Mac with Python 3.14. Run these commands from the repository root.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m netdecision setup
```

Setup installs Laya 0.3.20 from PyPI and downloads the public English checkpoint, about 809 MiB on disk. The checkpoint lives in `.models/` and the CLI loads it from that directory with Hugging Face offline mode enabled. Both CPU and Apple GPU inference run in the Python process. [Laya package](https://pypi.org/project/laya/0.3.20/) · [Pinned checkpoint](https://huggingface.co/convaiinnovations/laya/tree/fe2b7719c095b82cdb2bfeedefc1fee30e506c21)

## Open the browser workspace

```bash
python -m netdecision web
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765), choose a sample or paste a short evidence snapshot, then select **Analyze incident**. The result shows the suggested runbook, both classifications, and expandable model scores. **About NetDecision** explains local inference, System 1 decisions, and the synthetic benchmark.

The server binds to the local device and serves its interface assets from this repository. Use `--port 9000` for a different loopback port or `--device mps` for Apple GPU inference. Press Ctrl+C in the terminal to stop it.

## Replay an incident

```bash
python -m netdecision triage examples/bgp-hold-timer.txt
python -m netdecision benchmark
python -m netdecision benchmark --device mps --json
```

The example shows a BGP hold timer expiring while the connected interface and direct peer reachability remain healthy. Both methods select `bgp_session`, so the recommendation points to neighbor state, BGP notifications, and session timers.

Use `triage` with a UTF-8 file containing a concise English evidence snapshot. Include observation times, current interface and peer state, route changes, and any relevant log excerpts. Use `benchmark --incidents PATH` with a JSON Lines file containing a unique `id`, `evidence`, and `expected` runbook for each incident. Only `evidence` is passed to the classifiers. Both commands support `--json`.

## Benchmark results

The bundled set contains 16 hand-written synthetic incidents, with four expected cases per runbook. The keyword baseline selects a runbook when exactly one signal category matches. The combined policy requires agreement between Laya and the baseline. `Missed reviews` counts cases labeled for review where the method suggested a diagnostic runbook. `Unnecessary reviews` counts cases with an expected diagnostic runbook where the method recommended review.

| Method | Correct | Missed reviews | Unnecessary reviews | Median CPU latency |
| --- | ---: | ---: | ---: | ---: |
| Python rules | 9/16 | 1/4 | 6 | 0.008 ms |
| Laya | 7/16 | 4/4 | 0 | 102 ms |
| Combined | 7/16 | 1/4 | 8 | 102 ms |

On this Mac, median Laya latency was about 49 ms with `--device mps`, with the same number of correct cases. Latency excludes loading and a warm-up inference. Combined latency sums both classifications. The CPU model load took about 1.45 seconds in the measured process.

Laya picked up some incidents that lacked the baseline's literal keywords, but missed all four policy cases and all four cases labeled for review. Requiring agreement caught three review cases and sent eight diagnosable cases to review. Both methods followed the same stale timer alert in the remaining review case. The fixture results describe this example set. Model scores are raw and have no calibration on operational BGP data.

## Verify offline

After setup, the following macOS commands run the tests, block networking for the CLI, and replay the demo and benchmark. The offline verification used this profile with a separate socket check that returned `PermissionError`.

```bash
python -m unittest discover -s tests -v
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  .venv/bin/python -m netdecision triage examples/bgp-hold-timer.txt
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  .venv/bin/python -m netdecision benchmark
```
