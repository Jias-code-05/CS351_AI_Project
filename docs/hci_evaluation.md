# OmniCompress Phase 4.6 HCI evaluation and demo

## Final interface evidence, 2026-12-16

Microsoft Edge at 100% browser zoom completed the seven-view journey against the rebuilt local Docker API. The browser script exercised AI Balanced, Maximum, manual neural, invalid archive handling, two selected files through independent verified archives, and restoration/download of one exact batch file. It checked keyboard skip navigation and mobile horizontal overflow. Saved captures: [AI Insights](hci-evidence/final/after-insights-desktop.png), [Neural Studio](hci-evidence/final/after-neural-studio-desktop.png), [Experiments](hci-evidence/final/after-experiments-desktop.png), [local E11 study](hci-evidence/final/after-e11-local-deployment-desktop.png), [MLOps](hci-evidence/final/after-mlops-desktop.png), [multi-file compression](hci-evidence/final/after-batch-compress-desktop.png), [multi-archive restoration](hci-evidence/final/after-batch-restore-desktop.png) and mobile captures in the same directory. This is browser automation evidence, not a human participant study or SUS score. Folder recovery, combined archives and reliable server-side cancellation remain open product requirements.

## Integrated application check, 2026-12-16

The final integration branch was checked against the original approved `103a41e4...` optimizer and the real local Prefect service in Docker Compose. [Integrated desktop overview](hci-evidence/integrated/after-overview-desktop.png), [desktop result](hci-evidence/integrated/after-result-desktop.png), [mobile overview](hci-evidence/integrated/after-overview-mobile.png), and [mobile Compress](hci-evidence/integrated/after-compress-mobile.png) were captured from that running application. These are separate from the teammate's in-process transport screenshots.

The updated Edge task script traversed all seven views, used AI Balanced, Fast, Maximum, manual adaptive neural and manual Gzip, compared a held-out derived DOCX with ZIP, showed an actual supported WAV forecast, inspected current E16 and four Prefect runs, entered through the keyboard skip link, and checked a 390-pixel viewport for horizontal overflow. Its restored 5,040-byte text file and 27,209-byte derived DOCX were read from Edge's real download directory and matched the originals byte for byte. A 9 MiB highly repetitive file exercised the counted File System Access writer; 871 archive bytes were written to the mock writer. The native save dialog and its physical disk path were not exercised. The 32 MiB Linux HTTP maximum-mode round trip was separately byte exact. Exact commands and values are in PROJECT_PROGRESS.md.

These are automated task checks. No participant completion rate, task time, satisfaction score, or SUS result has been collected. The protocol below is ready for consenting group members. The user's original Word document and screen recording were unavailable, so no direct usability or compression observation about those files is claimed.

Open /ui with the approved model manifest and decoder directory configured for AI Balanced, learned codecs, and audio forecasts. Configure the Prefect API URL for live runs. The committed historical evidence is available when current-model reports are unavailable. E11 is pending.

## Demo and participant task protocol

1. Compress an ordinary document and identify its original and complete archive sizes.
2. Choose Maximum and identify two measured algorithms in its shortlist.
3. Compress a file that expands and decide whether to keep the original, ZIP, or Omni.
4. Restore an .omni archive and explain the difference between header inspection and verification.
5. Explain the recommended codec with the approved optimizer loaded.
6. Find the manual adaptive neural codec and compress an eligible source.
7. Locate E16 and find the status of E11.
8. Inspect current Prefect task attempts and find the notification evidence.

Use the same files and task instructions for consenting participants. Record completion, time, errors, interaction count, ease of use, and confusing labels without coaching. Compare mobile and desktop results separately. Participant sessions and SUS scores are pending.

## Heuristic review

| Nielsen heuristic | Design evidence |
|---|---|
| Visibility of status | Active navigation, backend stages, byte progress, and measured result summaries. |
| Match with the real world | Familiar file and size terms. Explain entropy, PCA, and recommendation scores near their values. |
| User control and freedom | Separate Download, Verify and Restore controls. The browser handles file replacement prompts. |
| Consistency and standards | Native links, radio groups, file inputs, selects, disclosure, tables and progress. |
| Error prevention | Upload-limit copy backed by the API, eligible codec options, and bounded archive previews. |
| Recognition over recall | Mode descriptions, labeled navigation and experiment category filters. |
| Flexibility and efficiency | Quick default paths and advanced manual, ZIP and research tools on demand. |
| Minimalist design | One main workflow per view and one experiment shown at a time. |
| Help recover from errors | Messages explain corruption, missing decoders, service availability and expansion near the action. |
| Help and documentation | Settings & Help explains modes, compatibility, verification and decoder retention. |

Shneiderman's rules are reflected in consistent controls, responsive layouts, informative status feedback, closure at result and recovery, prevention of invalid choices, reversible navigation and canceled saves, deliberate user actions, and visible context to reduce memory load.

Norman's signifiers include labeled drop zones, mode cards and disclosures. Selecting and dropping files supply the affordances. Mode labels map to service choices, status gives feedback, and eligibility constrains invalid actions. Fitts's law informs the 44-pixel primary targets and large clickable radio cards. Hick–Hyman informs the three visible modes and progressive disclosure of manual options. Gestalt proximity groups related controls, similarity repeats components, continuity keeps navigation stable, and figure-ground contrast separates working areas. These design choices are subject to participant testing.

Review references include [Nielsen's heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/) and [Shneiderman's golden rules](https://www.cs.umd.edu/users/ben/goldenrules.html).

## Automated evidence

Compare the [original desktop](hci-evidence/before-desktop.png) and [redesigned desktop](hci-evidence/after-compress-desktop.png), and the [original mobile](hci-evidence/before-mobile.png) and [redesigned mobile](hci-evidence/after-compress-mobile.png). The Chromium check uses real FastAPI handlers through an in-process test transport because outbound loopback sockets are restricted here. It uses the supplied neural model and a dedicated PCM test decoder. See the [browser checks](hci-evidence/browser-checks.json), the [isolated trained-optimizer check](hci-evidence/browser-optimizer-checks.json), and [media data](hci-evidence/media-comparison.json). All 56 existing API, archive, ML and operational unit tests passed. The normal service can run the updated Node browser smoke script.

## Compression performance

The reported 33.8 MB recording reduced to 31.4 MB would correspond to about 7.1% savings. The recording was unavailable for direct inspection. The original E16 real-media comparison remains in Experiments.

The local follow-up compares complete Maximum-mode archives with ZIP Deflate level 9 across three project files and two generated controls. In the repeated-block control, independent v3 gzip chunks added 50,488 bytes compared with whole-file gzip. Only 27 bytes were explicit frame records. The high-entropy control stored all three chunks raw and expanded by 369 bytes, made up of 342 header bytes and 27 frame bytes. The controls quantify framing and reset effects, and video savings depend on the actual file. The saved README row has SHA-256 `295813f34d3f590dfb5b51d0cf1aea0aef5bd8e9f2cf47b8bd872d96674d29ce`; the README was later rewritten, so a rerun will not reproduce that particular row byte for byte. Preserve the original JSON and compare newly generated results separately.

~~~powershell
python -m scripts.run_hci_media_check --output .test-hci-media-check.json
~~~

The separate Media Optimizer concept in Settings & Help proposes a preview of size and quality, explicit consent for irreversible re-encoding, and a new output copy. It awaits approval.

## Outstanding verification

- Live browser testing with the original approved optimizer and configured Prefect service.
- Native save-picker testing. The automated writer counts chunks and received bytes.
- Human task observation and SUS if suitable.
- Docker builds and Compose verification where the engine is available.
- GitHub Actions, an authorized deployment, actual external notification delivery, and E11 measurements. See [deployment](deployment.md).
