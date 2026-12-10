# Architecture decisions

| Decision | Alternative | Rationale and consequence |
| --- | --- | --- |
| Python 3.11 target, standard library core | Start with a large dependency stack | Available locally and in CI; initial codec tests run without package installs. |
| Modular monolith | Microservices | Reduces operational overhead for a semester project. |
| Bounded JSON archive header and binary payload | Pickle | Auditable and language-neutral; format must be versioned explicitly. |
| Raw fallback when payload does not shrink | Always use requested codec | Avoids avoidable expansion; archive header can still cause total expansion. |
| Source-level train/test partitioning | Random byte/window split | Prevents document or audio-window leakage. |
| Separate API and Prefect dependency environments | Install both extras together | Prefect 3.9.7 requires FastAPI below 0.166 while the tested API uses 0.167; separate containers avoid an unsatisfiable combined environment. |
