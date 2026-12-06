# Kaggle Game Arena replication (6 Dec 2026)

The OG matched-AUC test, run on Kaggle's public Game Arena chess games (`kaggle/chess-text-gameplay`, CC BY 4.0). Every one of 946,931 LLM moves was graded with Stockfish 15.1 at depth 14, the OG grader's depth. The OG difficulty measures were computed on the 204,981 contested positions. 43 models, 495,386 contested moves with telemetry, 26,908 blunders. No model calls. About $0.93 of spot-VM time.

| | Kaggle (43 models) | OG (14 settings) |
|---|---|---|
| Latency AUC, matched on move number x difficulty | 0.60 to 0.75 per model, every 95% interval above 0.5. Pooled 0.666 [0.662, 0.670] | 0.59 to 0.67 for thinking models, about 0.45 to 0.49 without reasoning |
| Difficulty index alone | 0.74 to 0.85 | 0.74 to 0.81 |
| Held-out gain of trace over position + difficulty | +0.019 to +0.069 | +0.02 to +0.03 |

Shared models: Opus 5.5 0.665 (OG 0.666), Sonnet 5.5 0.672 (OG 0.646 / 0.657), Haiku 5.5 0.617 (OG 0.593 to 0.631), GPT-6 Luna 0.636 (OG 0.570 / 0.595 / 0.492), GPT-5.4 mini 0.683 (OG 0.598 at low effort).

Read [`report.md`](report.md) for the method, the verdict on each finding (solid / suggestive / not supported), the deviations, the cost and the files.
