# Local models

VeriClaim runs with **no model at all** if none is installed (`make test`, `make eval`
and every fallback). The models below are a layer for three roles. Vision is on by
default for what the rules cannot read: drawings are read by the rules, and only real
photos (or a drawing without a known zone) go to the vision model when a local server
answers; `VERICLAIM_VISION=rules` switches it off. The arbiter and the letter are switched
on with `VERICLAIM_<ROLE>=llm` (see `.env.example`). They run on this machine through
[Ollama](https://github.com/ollama/ollama) (MIT license), on loopback only, with no API key
and no cloud call.

The choice per role comes from `make model-bench` (`results/model-benchmark.md`) and is
written in `config/models.yaml`. Only models under a permissive license (Apache-2.0 or MIT)
are eligible.

| role | Ollama tag | upstream model | parameters | license | size (Q4_K_M) |
| --- | --- | --- | --- | --- | --- |
| arbiter | `qwen2.5:7b` | [Qwen/Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | 7.6B | Apache-2.0 | 4.7 GB |
| arbiter fallback, letter | `phi4-mini` | [microsoft/Phi-4-mini-instruct](https://huggingface.co/microsoft/Phi-4-mini-instruct) | 3.8B | MIT | 2.5 GB |
| vision | `qwen2.5vl:3b` | [Qwen/Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct) | 3.8B | Apache-2.0 | 3.2 GB |
| letter fallback | `qwen2.5:1.5b` | [Qwen/Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | 1.5B | Apache-2.0 | 1.0 GB |

The full license text of each model, as shipped with the weights, is in
[`licenses/`](licenses/) (written by `make llm-licenses` from `ollama show --license`).

Excluded: `qwen2.5:3b`. It was benchmarked, but its weights ship under the Qwen Research
License (non-commercial use only), which does not fit an insurance product.

## Where the weights live

`models/ollama` is a symlink to the Ollama model store (git-ignored, about 12 GB). On the
team machine the project disk has only a few GB free, so the store sits on the large data
disk (`/media/wkerdad/ext4_part/.ollama/models`) and is linked here. Elsewhere, point the
link (or `OLLAMA_MODELS_DIR`) at any folder with enough space:

```bash
ln -s /path/with/space/ollama-models models/ollama
```

## Commands

```bash
make llm-serve    # start Ollama on 127.0.0.1:11434, CPU backend, weights from models/ollama
make llm-pull     # pull every model named in config/models.yaml, then save their licenses
make llm-licenses # rewrite models/licenses/ from the pulled models
make model-bench  # re-run the benchmark (results/model-benchmark.{json,md})
make test-llm     # live tests against the running server
```

`make llm-serve` turns Vulkan off (`OLLAMA_VULKAN=0`): on a machine without a real GPU,
Ollama otherwise picks a software renderer and runs about 50 times slower.
