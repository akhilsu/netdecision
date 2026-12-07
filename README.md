# NetDecision

NetDecision is a local browser workspace and Python CLI for network incident triage. It gives the same evidence to Laya and a keyword baseline, shows their proposed runbooks, and recommends engineer review when they disagree.

- **BGP routing** covers physical links, peer sessions, and route policy.
- **DNS resolution** covers client settings, recursive resolvers, and authoritative DNS zones.

![NetDecision workspace showing the DNS resolver timeout sample and suggested diagnostic checks](docs/netdecision-dns-triage.jpg)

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

Open the workspace and select **BGP routing** or **DNS resolution**. Try a sample or paste a short evidence snapshot, then select **Analyze incident**. If you try a sample after pasting evidence, **Restore my draft** brings your text back. The result shows the suggested runbook, both classifications, and expandable model scores. The separate About page explains the workflows, local inference, and System 1 decisions. [Workspace](http://127.0.0.1:8765/) · [About NetDecision](http://127.0.0.1:8765/about)

The server binds to the local device and serves its interface assets from this repository. Use `--port 9000` for a different loopback port or `--device mps` for Apple GPU inference. Press Ctrl+C in the terminal to stop it.

## Replay an incident

```bash
python -m netdecision triage examples/bgp-hold-timer.txt
python -m netdecision triage examples/dns-resolver.txt --workflow dns
python -m netdecision benchmark
python -m netdecision benchmark --workflow dns --device mps --json
```

The CLI defaults to BGP. The BGP example checks a peer session after a hold timer expires. The DNS example checks a recursive resolver after queries succeed through a backup resolver.

Use `triage` with a UTF-8 file containing a concise English evidence snapshot. Include observation times and the relevant protocol details. If dense logs exceed Laya’s token budget, the workspace and CLI ask for a shorter snapshot. Use `benchmark --incidents PATH` with a JSON Lines file containing a unique `id`, `evidence`, and an `expected` runbook supported by the selected workflow. Only `evidence` is passed to the classifiers. Both commands support `--json`.

## Benchmark results

The bundled benchmarks contain 16 BGP and 12 DNS synthetic incidents. The keyword baseline selects a runbook when exactly one signal category matches. The combined policy requires agreement between Laya and the baseline. `Missed reviews` counts cases labeled for review where the method suggested a diagnostic runbook. `Unnecessary reviews` counts cases with an expected diagnostic runbook where the method recommended review.

| Workflow | Method | Correct | Missed reviews | Unnecessary reviews | Median CPU latency |
| --- | --- | ---: | ---: | ---: | ---: |
| BGP | Python rules | 9/16 | 1/4 | 6 | 0.007 ms |
| BGP | Laya | 7/16 | 4/4 | 0 | 103 ms |
| BGP | Combined | 7/16 | 1/4 | 8 | 103 ms |
| DNS | Python rules | 8/12 | 1/3 | 3 | 0.009 ms |
| DNS | Laya | 7/12 | 3/3 | 0 | 123 ms |
| DNS | Combined | 7/12 | 1/3 | 4 | 123 ms |

Latency excludes loading and a warm-up inference. Combined latency sums both classifications.

Laya picked up some incidents that lacked the baseline's literal keywords, and it missed all seven cases labeled for review across both sets. Requiring agreement caught five of those cases. The two methods followed the same stale evidence in the remaining BGP and DNS cases. The reported results describe these synthetic fixtures. Model scores are raw and have no calibration on operational incident data.

## Verify offline

After setup, the following macOS commands run the tests, block networking for the CLI, and replay the demo and benchmark. The offline verification used this profile with a separate socket check that returned `PermissionError`.

```bash
python -m unittest discover -s tests -v
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  .venv/bin/python -m netdecision triage examples/bgp-hold-timer.txt
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  .venv/bin/python -m netdecision benchmark
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  .venv/bin/python -m netdecision benchmark --workflow dns
```
