# How this comparison was run

One RTX PRO 6000 Blackwell Server Edition, 96 GB. One request at a time. Linux x86-64, CUDA 13.4.92, driver 620.73.04. Two release builds used the same server environment and verified model file. Stock ran first. Buckwell ran second in a new server process. Both servers received an arithmetic warm-up excluded from the reported results.

| Component | Revision |
|---|---|
| Basalt | [7611a96c](https://github.com/jesdga95/basalt/tree/7611a96c5cda45d202ad3ce5ff9154935c47d96b) |
| Buckwell | [Original draft, not the current build](../../STABILITY.md#engine-patch-versions). Patch SHA-256 `25b9443343e8ce13770ab9ca66e469211c5dfc69a6be8345b7bc7b4ebd5dfc0f` |
| Qwen4-35B-A3B NVFP4 | [fde27ca9](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/fde27ca96fb02865c677d689a453ae23e826ddfb) |
| Model SHA-256 | `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0` |

The Linux launcher used the 32 GB preset with a 1,048,576-token limit on the physical 96 GB card. This preset selects runtime options and does not emulate the speed or memory capacity of a consumer card. Stock used a separate build from an unmodified archive of the pinned Basalt revision. It used the common launch options from the Strict command, omitting all Buckwell experiments and tail skipping. Buckwell used the Fast preset unchanged. This tests complete configurations. It cannot attribute differences to one kernel or optimization. No Default Full 8/8 measurement is part of this run.

## Requests

Each request was a single user message sent to the streaming chat API with temperature 0, seed 342615, thinking disabled, and no conversation transcript from any earlier answer.

The first nine prompts, M0 through M8, were short math tests. M0 is the laptop benchmark's original train problem and M1 through M8 change speeds, departure times and distances. Each reply had an 800-token limit. A numeric pass needs the correct final value and a clean end. The format check separately requires a final line of the form `ANSWER: <integer>`. The original benchmark searched the entire response for either 45360 or 45,360. See the `legacy` field for that result. Related word problems are a narrow diagnostic.

The following writing prompts use the same underlying long input. Each asks for 500–650 words in paragraphs and allows up to 1,600 output tokens. The input is mostly public source and documentation from upstream Basalt, with three original editorial notes embedded at roughly 55,000, 514,000 and 935,000 tokens. This tests retrieval from a technical archive during natural-language generation. P0 asks for a feature, P1 a letter and P2 a story. The harness stopped after P1 on each engine because P1 reused fewer than 990,000 tokens. This limited expensive fresh reads to two per engine. P2 is listed in the prompts for transparency and has no score. Each is a new user message. Basalt can reuse shared input prefixes. The cached counts in the results come from the API, including zero on a fresh upload.

The archive uses the pinned Basalt tree under docs, src and include. The harness filters text files below 300,000 bytes, converts to ASCII, replaces angle brackets, inserts the notes, then takes a common prefix. A small padding sequence before each instruction adjusts the rendered length to the same target. Recorded API counts take precedence over the sizing pass. The stored SHA-256 for each full user message allows comparison across engines. The bundled prompt list includes the writing instructions and notes, and excludes the large common corpus.

## Calculations and limitations

- Each decode rate is 1,000 times completed output tokens divided by the engine's reported decode milliseconds. Pooled values use totals across matched requests. Prompt processing, warm-up, and input tokens are excluded from that rate. All measured replies count toward speed.
- Time to first text starts before sending the API call and ends at the first visible content in the stream. Wall time runs until stream completion. Neither includes server startup or preparation of the test documents.
- Word counts use whitespace separation. The three boolean coverage fields test for literal phrases. A human-readable assessment of meaning is given separately, since a paraphrase can preserve a fact and a literal match can still be misleading.
- Device samples are five seconds apart. Short decode phases may fall between samples. These readings cannot establish peak usage, power limits, or the cause of a speed difference. The server summary includes the warm-up as the first completion for each engine.
- Each engine ran once in fixed order. The prompts share material and the generated replies differ. This is a paired case study with no estimate of run-to-run variance. A stable performance claim would need independent repeats, alternating order and more inputs.

## Audit

Run `python recalculate.py` from this folder with Python 3.10 or newer. It uses the standard library and the recorded responses. It does not launch a model. The script verifies response hashes, matched prompt hashes, counts, decode rates, and all nine math keys. The CSV contains one row per measured request. The JSON Lines file includes the generated answers as plain data. The transcript is for reading only.


## Checkpoint diagnostic

The optional `checkpoint.cpp` test uses two unchanged header files from the pinned Basalt source. With a local copy of that revision, set BASALT_SRC to its root. This check needs a C++17 compiler. It does not launch a model.

```sh
g++ -std=c++17 -I"$BASALT_SRC/src" -I"$BASALT_SRC/include" checkpoint.cpp -o check_boundary
./check_boundary
```

The test uses synthetic stand-ins for role IDs. In this example, two simulated one-million-token messages share 999,918 tokens. Their first eligible turn checkpoint comes later at 999,995 and cannot be reused after the edit. A follow-up retaining the original message still matches that checkpoint. These example positions illustrate the mechanism. Actual reuse is measured in `results.csv`. Real retention also depends on server state.
