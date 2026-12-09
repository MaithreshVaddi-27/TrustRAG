# Model benchmark (fixed prompt, temp 0, max_tokens 120)

Prompt: Solve briefly. Then end with exactly one line: ANSWER: <number>. Question: A store had 17 apples, sold 5, then received 8. How many apples now?
Expected ANSWER: 20

## MLX (port 8080)
| model | secs | answer line | pass |
|---|---|---|---|
| mlx-community/Llama-3.2-1B-Instruct-4bit | 2.8 | To find the number of apples now, we need to subtract the number sold  | no |
| lmstudio-community/LFM2.5-2.6B-MLX-4bit | 3.8 |  | no |
| mlx-community/SmolLM3-3B-4bit | 6.5 | ANSWER | no |
| mlx-community/gemma-3-4b-it-4bit | 8.4 | ANSWER: 20 | yes |
| mlx-community/Qwen3-4B-Instruct-2507-4bit | 14.6 | ANSWER: 20 | yes |
| mlx-community/LFM2.5-1.2B-Instruct-OptiQ-4bit | 1.6 | ANSWER: 30 | no |
| mlx-community/Llama-3.2-3B-Instruct-4bit | 4.0 | ANSWER: 20. | yes |
| mlx-community/Qwen3.5-2B-MLX-4bit | 4.3 |  | no |

## Ollama (port 11434)
| model | secs | answer line | pass |
|---|---|---|---|
| qwen3:1.7b | 3.7 |  | no |
| gemma3:1b | 2.1 | ANSWER: 20 | yes |

## llama.cpp (port 9931)
| model | secs | answer line | pass |
|---|---|---|---|
| LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M | 3.0 | ANSWER: 20 | yes |
| LiquidAI/LFM2.5-VL-1.6B-GGUF:Q4_K_M | 3.2 | ANSWER: 20. | yes |
| bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M | 5.8 |  | no |
| ggml-org/SmolLM3-3B-GGUF:Q4_K_M | 7.5 |  | no |
| second-state/SmolLM2-1.7B-Instruct-GGUF:Q4_K_M | 3.8 | 10 apples now. ANSWER: 10 | no |

## Best per provider (measured, keep for each provider)
| provider | best model | secs | evidence |
|---|---|---|---|
| MLX | mlx-community/Llama-3.2-3B-Instruct-4bit | 4.0 | ANSWER: 20 (also pass: gemma-3-4b 8.4s, Qwen3-4B 14.6s) |
| Ollama | gemma3:1b | 2.1 | ANSWER: 20 (qwen3:1.7b produced no final answer) |
| llama.cpp | LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M | 3.0 | ANSWER: 20 (also pass: LFM2.5-VL-1.6B 3.2s) |

Caveat: one arithmetic prompt is weak evidence; re-run with a broader eval set before treating this as final.

## Double-check (3 prompts: arithmetic, extraction, strict instruction)

Each provider's winner was re-tested with two more prompts (max-payload extraction; "list exactly two colors"):

| provider | winner | arithmetic | extraction | instruction | verdict |
|---|---|---|---|---|---|
| MLX | Llama-3.2-3B-Instruct-4bit | pass | "10 megabytes" | "Blue, Red" | holds |
| Ollama | gemma3:1b | pass | "10" | "Red, Blue" | holds |
| llama.cpp | LFM2.5-1.2B-Instruct-GGUF | pass | "10 megabytes" | "Red, Blue" | holds |

All three winners passed all three prompts, so the per-provider choice is stable across prompt types, not just the arithmetic one. This is still a small hand-written set; the project eval harness remains the authoritative measure.
