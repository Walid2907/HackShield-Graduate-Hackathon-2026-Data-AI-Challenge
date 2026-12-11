# Model benchmark (`/pick-model`)

Local models pulled into Ollama on this machine, benchmarked on 3 role tasks against the dev set's 4 synthetic cases (dev-set numbers, see docs/limits.md). Cost is 0 EUR per call (local inference); latency is real local inference time.

| model | license | image? | arbiter score | arbiter lat (ms) | vision score | letter score | invented citations | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| phi4-mini:latest | MIT | no | 25.0 | 14996.5 | - | 100.0 | 0 | - |
| qwen2.5:1.5b | Apache-2.0 | no | 0.0 | 11015.9 | - | 50.0 | 0 | - |
| qwen2.5:3b | Qwen-Research (non-commercial) | no | 50.0 | 16917.8 | - | 100.0 | 0 | - |
| qwen2.5:7b | Apache-2.0 | no | 75.0 | 29209.6 | - | 50.0 | 0 | - |
| qwen2.5vl:3b | Apache-2.0 | yes | 25.0 | 14214.2 | 33.3 | 50.0 | 0 | - |
