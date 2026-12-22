# NeGNU SHUE terminal viewer

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../README.en.md) · [Module directory](../docs/wiki/modules.en.md)

The operator selects a JSONL event. The viewer displays its source, event type and original trust, transport or Retain fields. With no input it opens a demo.

Select a source with `--input PATH`. Files accept one JSON object or JSON Lines. Use `--input -` for standard input with one object per line. Up/down selects an event, Tab changes the view, D pages through fields and End follows the last record. Use `--plain` to compare fields with the source log.

**How to interpret the result**

The demo badge identifies synthetic data. Compare a card with the original log and distinguish historical verification from a current verdict.

**Objects and fields**

| Element | How to read it |
|---|---|
| Record source | Each row carries fields provided by its producer. Distinguish a client, server or synthetic fixture when diagnosing a result. |
| Result card | The card helps locate the original event. Interpret status and time according to the producing command’s contract. |

Implementation · [Command entry point](../scripts/negnu.py) · [aprime_tui.py · main](aprime_tui.py#L953)

[Definitions](../docs/wiki/entities.en.md#viewer) · [Algorithm](../docs/wiki/workflows.en.md#commands)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B scripts/negnu.py --help
```

<a id="record"></a>

<a id="a--консоль-проверок"></a>

## NeGNU SHUE · Inspection Console

The terminal log receives the results of NeGNU SHUE Trust Check, test environment SOCKS/TLS Local Events and SecureWorkload Retain Decision. In the left column, you can select a record, in the right - see the observation and fields of the original report. In a narrow window, the card of the selected entry remains.

<a id="запуск"></a>

### Run

For full-screen mode, you need a POSIX terminal with UTF-8. Verified on Linux with Python 3.12. The standard Python library is sufficient. Run a demo from the unpacked kit catalog.

```sh
python3 aprime_tui.py
```

Run `python3 -I -B scripts/negnu.py` at the repository root. Every locale displays **NeGNU SHUE**. The previous commands `scripts/firefly.py` and `scripts/aprime_tui.py` still work.

The demo plays six synthetic records marked «ДЕМО». The bar below the journal tracks playback. Use `--no-motion` to display all six records at once. Streamed records appear as they arrive. The activity indicator stops when the stream closes.

| keyboard | Action. |
|---|---|
| ^/↓ or K/J | Previous or next entry of the current section |
| Tab, ← / → or 1 – 4 | Change of the section "Everything", "Transport", "Trust", "Retain" |
| D | Next page of fields when the card is not placed in its entirety |
| End | Go to the last entry and watch for new ones |
| Space/R | Pause and Continuation/Repeat Demo |
| T | The next color scheme |
| L | Repeat the flashlight. |
| Q or Ctrl+C | Exit with Terminal Restoration |

<a id="цикада-и-цветовые-схемы"></a>

### Cicada and color schemes

In the cap of the console there is a stencil of a cicada. When starting and changing the theme, a flashlight spot passes along its wings in 1, 4 seconds. In the terminal with a narrow window, a compact version of the sign appears. The L key repeats the motion. With the `--no-motion` flag or in `NO_COLOR=1` mode, the cicada is stationary.

| Theme | Value for `--theme` | Screen background | Cicada paint | Lantern light |
|---|---|---|---|---|
| Forest amber | `forest` | `#111B17` | `#C19B5E` | `#FFF0BD` |
| Blue steel. | `steel` | `#111D2A` | `#7EA9BC` | `#E8FAFF` |
| Copper print | `copper` | `#231916` | `#CF906D` | `#FFE3B0` |
| Twilight. | `dusk` | `#201A2C` | `#AE94C9` | `#F9E9FF` |
| Field notebook | `paper` | `#EEE7D5` | `#AAB594` | `#FFF0C6` |

At the first launch, the theme “Forest Amber” was chosen. For a bright theme, launch `python3 aprime_tui.py --theme paper`. It has a cicada on a dark plaque.

[Theme preview recorded before the rename](aprime-cicada-themes.gif)

<a id="свои-результаты"></a>

### Their results

The kit includes `transport.jsonl` with four cases from the local run of curl and Python. Instead, you can specify your file.

```sh
python3 aprime_tui.py --input result.json
python3 aprime_tui.py --input transport.jsonl
python3 aprime_tui.py --plain --input result.json
```

From the root of the project, you can observe local test environment events as they arrive. In Bash, `pipefail` retains the manufacturer’s error in conveyor status.

```sh
set -o pipefail
python3 -I -B -u scripts/security/testdata/spki-lab/run.py | python3 -I -B scripts/negnu.py --input -
```

A file may contain one JSON-formatted object or several objects one at a time. The stdin stream expects one object per line. The full-screen log saves the latest 500 entries. For a file, the limit 16 MB applies, for a stream line - 1 MB.

| Source | What you see on the card |
|---|---|
| `aprime-pod-outcome-verify` | Historical assessment on `AsOf`, time of receipt of the certificate, term and image. `CISuccess=true` is compatible with `CurrentTrust=false`. |
| `aprime-pod-outcome-verify --registered` | Same historical score as well as `StoredAt` and registered target including UID and Generation. |
| `aprime-pod-outcome-current verify` | Results of current trust inspection at the time specified by the inspector. Shown are `AsOf`, `ValidUntil` and `Checkpoint.CheckedAt`. Opening a saved file does not update this estimate. |
| Local test environment `spki-lab` | The proxy counts the received TCP connections and disassembled SOCKS CONNECT. The server counts GET and HTTP bytes. When `client_trace` is present, the client phase, connection attempt and DNSStart are visible. For reader certificate, the timeline and fingerprint are shown. |
| `aprime-secureworkload-retain watch`, profile finalizer v2 | One solution per line. The card shows the action, phase, identifiers of the plan and operation. To check the number of closures of the plan, you need receipt storage, for the availability of the application - measurement of the application itself. |

All times displayed are given to UTC. The test is taken from the `pass` test environment field. In a scenario with someone else’s key, three observations are possible at once – the test was passed, the proxy received one CONNECT, the server received zero GET. Curl does not have a customer track. In the old `transport.jsonl`, the `socks_connect` value was set by a constant, so the console shows only HTTP meters. Explicit `null` for an unavailable counter or process code is output as "no data."

The console displays information from the report. Signatures and credentials are verified by the original NeGNU SHUE command. For the solution in CI, use its source completion code and machine-readable result. For the viewer, `0` means successful reading and `2` means login error. If stdout is redirected or full-screen mode is not available, text output is automatically selected. For the monochrome terminal, `NO_COLOR=1` is provided.
