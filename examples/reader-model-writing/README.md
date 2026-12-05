# Reader-model writing experiment

Does rewriting a draft through a linguistic tree and defeasible assumptions about
the reader reduce generic prose? The idea comes from
[a post by @kirancodes](https://x.com/kirancodes/status/2125347017425637750),
which claims it does. This lab measures that claim and does not assume it.

## Design

| Part | File | Role |
|------|------|------|
| Baseline | `baseline.txt` | Drafts each request directly |
| Variant | `variant.txt` | Rewrites the same draft after the tree and assumption pass |
| Prompt set | `prompts.txt` | Fixed requests, one per line |
| Blind judge | `judge.txt` | Compares unlabeled texts in both A/B orders |
| Harness | `eval_writing.py` | Runs the calls and prints `variant_win_rate` |

The judge sees only the request and the two final texts. The tree and the
assumptions are removed first. A rate above 0.5 favors the variant, below 0.5
favors the baseline.

## Run

Copy this directory into a new git repository. `autoresearch examples copy`
handles single YAML files only.

```bash
cp -R examples/reader-model-writing ../reader-model-writing
cd ../reader-model-writing
git init && git add . && git commit -m "reader-model writing lab"
export LLM_CMD="claude -p"
autoresearch init
autoresearch calibrate
```

`LLM_CMD` can be any command that reads a prompt on stdin and prints the reply.
Set `JUDGE_CMD` to judge with a different model. One run makes 24 calls.

## Reading the result

- Calibrate before changing `variant.txt`. Those runs test the original claim.
- Six requests judged by one model is a small sample. Treat a rate near 0.5 as
  no evidence either way, and read some text pairs yourself before believing a win.
- A win may come from revising at all. To check, replace `variant.txt` with a
  plain "revise this draft" instruction that keeps the `FINAL` line, then compare.
- Running `autoresearch start` tunes `variant.txt` against these requests and this
  judge. Confirm any gain on requests the loop never saw.
