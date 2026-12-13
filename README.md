# Agent Recovery Lab

**Phanindra Reddy Kamana** · Independent researcher, India · MIT license

This single-host experiment tests what happens to a delayed tool call after the user changes an instruction offline. It compares six recovery policies against the same 1,024 simulated calendar schedules, with two abrupt worker exits per trial. All data are synthetic. No messages or calendar invitations go to real users.

## The four failures worth reproducing

A meeting starts at 1 pm. A request to move it to 2 pm gets buffered. The user goes back to 1 pm while offline. On reconnect, the server is already at 1 pm, so an ordinary conditional updater leaves version zero in place. The original request can still pass the version check and move the meeting after the client reports success.

Try the three focused regression tests in a disposable local checkout on Linux.

```sh
python3 -m unittest -v test_recovery.Test.test_silent_stale_write test_recovery.Test.test_noop_version_bump test_recovery.Test.test_noop_closed
```

## Reproduce the study

Use a terminal on Linux or WSL with Python 3.12 and SQLite. The main experiment uses the Python standard library. Run from this directory, without Python optimization flags. The experiment uses forked workers, temporary SQLite files and a loopback HTTP listener. It does not require external network access or an API key.

```sh
python3 verify.py
sh reproduce.sh
```

The first command checks the recorded results. The second runs 12 regression tests, recreates all schedules, replays saved model predictions, and checks 90 HTTP deliveries. It writes into `recheck/` and compares the generated CSV files byte for byte against the originals. The runner deliberately exits each child with code 83. Run as a standalone program, outside a multithreaded notebook. Allow a few minutes on a slow disk.

| Policy in traces | Behavior | Completed | Correctly paused | Mismatched |
|---|---|---:|---:|---:|
| replay | Retry unless locally acknowledged | 186 | 0 | 838 |
| key | Add server-side revision keys | 360 | 0 | 664 |
| read | Inspect state before choosing an action | 558 | 259 | 207 |
| cas | Validate the observed version and retry on change | 668 | 352 | 4 |
| bump | Advance an unchanged initial version | 672 | 352 | 0 |
| seal | Store a terminal decision and reject old calls | 672 | 352 | 0 |

A correct pause preserves another editor's competing change. It is **not an automatic completion**. The schedules are constructed cases with shared histories. These counts do not predict uptime or field reliability.

## What each trial tests

The script starts with one meeting at 1 pm and a stored request for 2 pm. Each task owns a separate client database and service database. The key is the revision number within that isolated task. Each accepted agent write emits a notification record in the same SQLite transaction. Human edits do not generate agent notifications.

* Initial interruption (8) covers a saved plan, a queued request, two interrupted service transactions, a commit without a reply, an interrupted local acknowledgement, a durable acknowledgement and a delayed redelivery of a committed call.
* Offline intent (4) keeps 2 pm, changes to 3 pm, changes twice to 3 then 4 pm, or restores 1 pm.
* External edit (8) covers no edit, a title change, agreement, a conflicting 5 pm change, a change to 5 pm and back, or a title change, agreement or conflict between the recovery read and transaction. Only the time writer is tracked.
* Second interruption (4) occurs after observation, inside the recovery transaction, after service commit or after recording the local decision.

The independent reference routine in `oracle.py` derives the required hour, title, status and exact ordered notification log from the schedule. The driver delivers any queued original after recovery. A trace entry such as `2/4` means revision 2 wrote 4 pm. A dash means no record. Repeated keys, excessive records and mismatches are overlapping diagnostic flags. A held decision never counts as autonomous success.

## Limits and negative controls

* `results/boundary.csv` has 144 targeted trials including controls. Each policy produced unwanted effects in 12 of 16 early-delivery cases despite the correct final hour. Removing the terminal record before delivery also broke four seal cases. A monotonic version bump survived that particular deletion.
* `loopback.py` buffers a real POST in a second process on 127.0.0.1 and closes the connection without a reply. Recovery still uses the local storage interface. Ten repeats of each of nine conditions test the ordering, not the frequency of a network failure.
* Durable disks, one task, no new edits after the scripted race, and control over the service transaction are assumptions. Database loss, partitions of indefinite length, separate notification services and arbitrary concurrent writers are outside the benchmark. This is research software.

## Optional local language-model run

The main grid uses explicit structured times. A separate probe scores the next-token logits for the digits 1–4, restricted to those four choices. The 48 English utterances are synthetic, with four rotations of each of 12 templates. Four demonstrations were tried after observing the initial results on the same examples. This is exploratory.

| SmolLM2 Instruct model | Zero examples | Four examples |
|---|---:|---:|
| 135M | 23/48 | 43/48 |
| 360M | 31/48 | 46/48 |

The single-hour rule accepted 24 correct cases and deferred 24. Run the main reproduction first, then optionally use a fresh virtual environment. Model downloads total about 500 MB. Model files are excluded from this repository and have their own licenses.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-probe.txt
sh rerun_models.sh
```

The downloader compares the [135M](https://huggingface.co/onnx-community/SmolLM2-135M-Instruct-ONNX) and [360M](https://huggingface.co/onnx-community/SmolLM2-360M-Instruct-ONNX) files with the saved SHA-256 digests before inference. CPU quantization can produce platform-specific differences. The model replay checks decisions and outputs, not bitwise equality of floating-point logits.

## Artifacts and provenance

The full primary trace is stored in `results/trials.csv.gz`. The serial and parallel runs produced identical CSV output. Environment summaries record the two runs. The model CSV files contain all prompts' variable text, labels, predictions and candidate scores. The prompt wrapper and demonstrations are in `probe.py`. All scenarios and outputs are synthetic. An OpenAI coding assistant helped design the tests, generate code and examples, run the programs and draft the documentation. No production data, company integrations or live model APIs were used.

Related work includes [Suneja et al.](https://arxiv.org/abs/2612.00477), [Li](https://arxiv.org/abs/2609.29095), [Xu](https://arxiv.org/abs/2611.23353) and [Ben Allal et al.](https://arxiv.org/abs/2502.02737). The tests here are original scripts. They do not reproduce the results of those papers.
