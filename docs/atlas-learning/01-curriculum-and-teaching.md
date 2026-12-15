# 1 · Curriculum and teaching

**Goal:** A real learning session is possible immediately, before any platform work. A 15-minute question and a 60-minute investigation should both be satisfying stopping points.

## Deliver learner-owned sources

- [ ] `learning/profile.md`: math degree; six years in Python, pipelines, recommenders, model training and experiment interpretation; technical/data leadership. Prefer concise notation and experiments. Assume basic ML fluency; diagnose independent systems/PyTorch fluency with tasks. Time is variable. Protect game AI as shared, playful exploration. Keep private context out of published content.
- [ ] `learning/pedagogy.md`: combine the learning philosophy and tutor contract below. Put a short pointer in `AGENTS.md` for learning requests only. Distinguish “teach me” from “implement the platform.” Avoid a separate agent or integration for each mode.
- [ ] `curriculum.yaml`: four ordered schools, each with a one-line purpose and an ordered list of course outlines. An outline holds a stable slug, display code, title and motivating question. Once developed, replace the outline with the course reference; the authored manifest then owns its title, objectives and lesson order. See plan 2.
- [ ] Author the four starter course manifests as plain readable YAML using plan 2's contract, plus one fully worked learning note per school. Coordinate parser support in plan 2 before running the integrated build. Use broad folders for new notes only; leave existing files in place. Curate verified editions/chapters in `references.bib` and cite them with Pandoc keys. Give one essential reading per first lesson and at most one extension.
- [ ] Before the session log exists, the learner can leave a next question in a scratch dump. After plan 3, the session log is the journal. No parallel status document.

## Syllabus map

Use the following stable labels. Prior conversations used conflicting SYS101/SYS105 labels; adopt **SYS101 Performance Engineering**. Numbers aid lookup. No automatic prerequisites based on numbers.

| School | Courses to outline now, author progressively |
|---|---|
| Computer Systems | SYS101 Performance Engineering; 102 Computer Architecture; 103 Operating Systems; 104 Python Runtime and Concurrency; 105 Networking; 201 Database Internals; 202 Distributed Systems; 203 Streaming and Data Pipelines; 204 Applied Security and Tenant Isolation; 205 Reliability and Capacity Planning |
| Machine Intelligence | ML101 Neural Computation and PyTorch; 102 Transformer Architecture; 103 Autoregressive Inference; 104 Modern Architectures; 105 Training Dynamics; 201 Small-Scale Pretraining; 202 SFT, LoRA and QLoRA; 203 Distillation; 204 Preference Learning and RL; 205 GPU Computing; 206 Inference Engines; 207 Distributed ML; 301 Model Research |
| Agentic Systems | AG101 Execution Models and Evaluation; 102 Context Engineering; 103 Tools and Environments; 104 Memory and Skills; 201 Specialized Harnesses; 202 Planning and Test-Time Compute; 203 Multi-Agent Coordination; 204 Durable Execution; 301 Evaluation Science; 302 Automated Harness Optimization; 303 Self-Improving Agents; 304 Trajectory Learning. Keep open-ended research questions in the school overview. |
| Game AI & RL | AI101 Classical Game AI; 102 Search and Planning; 103 Sequential Decisions; 201 Tabular RL; 202 Deep RL; 203 Multi-Agent Learning; 204 Artificial Life |

Mathematics is shared. Link to a concept when it first matters: variance → attention; queues → serving; KL → distillation; Bellman recursion → game AI and agent training. Use a short just-in-time exercise for missing background, not an entire prerequisite school.

## First four courses

For each course, include a practical motivation, independently assessable objectives, an ordered path with a question and a finish condition for each lesson, an experiment and an unfamiliar transfer task. Future lessons can be meaningful prompts without linked files. Add resources only when they exist. Do not generate final student answers or fabricate findings.

### ML101 · Neural Computation and PyTorch — recommended first session

Predict the shifted targets, scored positions and changed weight rows in a
single CPU training step. Stanford CS 312 experiments then continue through
ML102, ML105, ML104 and ML201; A7 belongs to the optional Deep RL path.

### ML102 · Transformer Architecture

Path: tokenization → embeddings and shapes → dot products → scaling → masking → multi-head attention → positions/RoPE → normalization and residuals → feed-forward blocks → logits and decoding → tiny decoder investigation. Offer a direct jump to **Why divide by √d?**, with an optional short tensor-shape diagnostic.

First note: `notes/ml/attention-scaling.qmd`. Give a prediction prompt before revealing the derivation. With independent, zero-mean, unit-variance coordinates, derive Var(qᵀk) = d. Identify which assumptions matter. At fixed key count, predict changes in logit variance and softmax entropy for d = 16, 64, 256. Use seeded NumPy, then optionally PyTorch, to compare raw and scaled logits. Include a reproducible small example and an explicit stopping point after the derivation. Transfer: what changes if key variance is four? Next: implement the causal mask without a built-in attention layer. Reading: *Attention Is All You Need*, §3.2.1.

### SYS101 · Performance Engineering

Path: wall vs CPU time → benchmark design → profiling → throughput and concurrency → Little's law → queueing assumptions → saturation → tail latency → capacity planning. First note: `notes/systems/wall-and-cpu-time.qmd`. Predict how two similarly long workloads differ in process CPU time; compare a wait and a computation using Python timers. Explain observed differences without guessing from elapsed time alone. Transfer: what happens with worker processes? Later apply arrival-rate assumptions to an inference service. Reading: Python `time` clock documentation, then Harchol-Balter on queueing.

### AG101 · Execution Models and Evaluation

Path: observations and actions → minimal loop → action validation → termination and budgets → trajectory logging → deterministic checks → controlled harness comparison. First note: `notes/agents/agent-policy-and-harness.qmd`. Trace a deterministic mock model through a small dataset-summary task. Change only the observation returned by a tool. Identify what the harness controls and predict the next failure. No API key needed. Transfer: define a verifier for a novel input. Reading: *ReAct*, method section.

Give AG201 and AG303 particularly concrete outlines: design a data-science harness with typed dataset tools, bounded execution and statistical checks; then improve one component from failure traces. Freeze the model and budget; compare against a baseline on unseen tasks. Distinguish prompt, memory, tool, harness and weight changes. Reuse this later for ML203/AG304 trajectory distillation. Never use the held-out split to pick changes.

### AI101 · Classical Game AI

Path: seek → arrive → flee → obstacles → finite states → utility scoring → emergent behavior. First note: `notes/game-ai/seek-and-arrive.qmd`. Move a dot toward food; predict overshoot and add a slowing radius. Compare two trajectories on a simple plot. Optional shared activity: let the child place food or choose the rule, then predict what happens. No quizzes required. Reading: Reynolds, *Steering Behaviors for Autonomous Characters*.

## Tutor contract

1. Read profile, pedagogy, chosen course, current lesson and the latest relevant session. Use selective graph context when useful. Do not infer competence from the existence of a notebook or a passing AI-written project.
2. Honor the user's time and mode. **Teach** = compact explanation; **Guide** = one prompt, wait, give graded hints; **Investigate** = hypothesis, experiment, interpretation; **Examine** = unseen prompt and rubric; **Review** = critique the attempt; **Explore** = follow curiosity. A direct engineering request follows the normal coding workflow.
3. Default to a concrete prediction or derivation before exposing an answer. State assumptions, show shapes/units, and connect to a realistic failure. Give a solution when asked. Avoid repeated background questionnaires.
4. For an assessment, define criteria before grading. Distinguish independent work, hints and shown solutions. Prefer numerical checks where applicable. Cite the exact observed answer or behavior supporting the result. The learner can correct the assessment.
5. End with one sentence on what became clearer and one specific next action. If asked to record it, use plan 3. Never invent attendance, success or confidence.

**Exit check:** A fresh tutor can guide “I have 20 minutes; help me investigate attention scaling” without assigning an OS course, presenting a complete solution up front, or requiring a GPU. Each school also offers a separate first question that works without new services. Try one with the learner before expanding the platform.
