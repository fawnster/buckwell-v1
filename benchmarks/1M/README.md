# Buckwell Fast vs upstream Basalt at one million tokens

13 December 2026 · RTX PRO 6000 Blackwell Server Edition · 96 GB · Linux · Qwen4-35B-A3B NVFP4

**Fast decoded 211.6 tokens/s versus 147.2 for stock (+43.7%).** This comparison includes 2 matched writing requests per engine. Each used 1,000,000 input tokens with zero cached tokens, a configured limit of 1,048,576, and the same prompt on both engines. The rate uses total output tokens divided by total engine decode seconds. Responses differed in length and content.

## Prose output and wait time

| Writing task | Stock tok/s | Fast tok/s | Change | First text, stock | First text, Fast |
|---|---:|---:|---:|---:|---:|
| Newspaper feature | 153.2 | 200.9 | +31.1% | 331.58 s | 335.57 s |
| Letter to a neighbor | 141.7 | 233.6 | +64.9% | 319.18 s | 319.61 s |

The 300 tok/s goal would require another 41.8% over the pooled Fast rate. At that goal, generating 1,000 tokens would save 1.4 seconds after prompt processing. The first uncached read took over five minutes on each engine.

| Completed reply | Input read tok/s | Output tokens | Decode seconds | Whole request | Words | Facts included |
|---|---:|---:|---:|---:|---:|---:|
| Stock Basalt · Newspaper feature | 3,021.7 | 556 | 3.6292 | 335.52 s | 486 | 3/3 |
| Buckwell Fast · Newspaper feature | 2,984.6 | 808 | 4.0226 | 339.90 s | 713 | 2/3 |
| Stock Basalt · Letter to a neighbor | 3,135.2 | 561 | 3.9600 | 323.27 s | 490 | 3/3 |
| Buckwell Fast · Letter to a neighbor | 3,131.4 | 457 | 1.9565 | 321.72 s | 403 | 3/3 |

All four writing requests finished normally, with no cutoff. Both engines reread the archive for the letter. The runner skipped the planned third story when the second request reused fewer than 990,000 tokens. Stock spent 658.8 seconds total on the two requests and Fast spent 661.6 seconds. Faster generation did not reduce total wait time across the pair.

The three editorial facts were the project name Copper Willow, a converted ferry terminal, and a fourteen-weekend pilot, placed at approximately 55K, 514K and 935K tokens. Both engines used a fresh server with the 32 GB launch preset on a physical 96 GB card. The input was a technical archive. The output instructions requested natural prose, 500–650 words per reply.

- **Feature.** Stock named the project and included the venue and duration. It also referred to “Two weekends of programming” in the same passage. Fast preserved the venue and duration and omitted the name. Neither feature met the requested length. Both presented details beyond the brief as established facts.
- **Letter.** Both included all three requested facts, discussed cost and suggested ways to evaluate the pilot. Stock assumed that the building was paid for and Fast assumed a modest conversion cost. Neither assumption was in the brief. Both were short of 500 words.

## Time to first text

The first visible text arrived after an average of 325.4 seconds for stock and 327.6 for Fast. Neither engine reused any input tokens on the second prompt. The two requests placed different instructions at the end of a long user message. That matters because the upstream server [chooses where to save state](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/program/serve/request_prefill.cpp#L41-L93) and [requires a matching prefix](https://github.com/jesdga95/basalt/blob/7611a96c5cda45d202ad3ce5ff9154935c47d96b/src/program/serve/request_restore.cpp#L147-L161) before it can resume. A CPU-only check with synthetic token IDs and the pinned boundary helpers showed that changing the tail inside one user turn can invalidate the available checkpoint. This is a plausible explanation. It is separate from the older 508K decode slowdown.

The next useful test is to keep the document as a completed earlier turn and append a question to the same history. Check cached tokens, correctness and time to first text before making a user-facing speed claim. Keep untrusted documents in user content.

## Short math diagnostic

| Measure | Stock | Fast |
|---|---:|---:|
| Final value correct | 9/9 | 9/9 |
| Correct and exact last-line format | 9/9 | 8/9 |
| Decode tok/s | 700.2 | 775.3 |
| End-to-end tok/s | 649.2 | 668.2 |

M0 asked the original laptop question. Both answered 180 minutes × 252 km = 45,360. Fast wrapped the correct M7 answer of 57,600 in Markdown bold. Every answer finished normally. These were nine related prompts with 115–137 input tokens. This test does not reproduce the three reported Windows failures or establish math accuracy at a million tokens.

## Draft verification

The server reported 53% and 61% of draft tokens accepted for stock, versus 60% and 71% for Fast on the feature and letter respectively. Stock generated 1.6 and 1.8 tokens per verification window. Fast generated 1.8 and 2.1. The nine short math responses in Fast produced 4.5–5.7 tokens per window. The tasks, output text and input lengths differ. These counters make draft acceptance worth profiling without establishing why it differed. A controlled comparison would vary input depth with the same writing tasks, while retaining the same model, mode and verification rules.

## Scope and audit

Stock ran before Fast, once each. The differences are descriptive. The run does not identify a cause, establish stable throughput or measure Default Full 8/8. [Method](METHOD.md) · [Measurements](results.csv) · [Responses](requests.jsonl) · [Offline calculations](recalculate.py)
