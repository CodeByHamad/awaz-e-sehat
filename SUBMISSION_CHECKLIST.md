# Final submission checklist

## Mandatory competition requirements

- [x] Disclose external APIs, SDKs, libraries, models, data sources and third-party assets in [README.md](README.md).
- [x] Disclose OpenAI Codex and ChatGPT as development assistants.
- [ ] Substantiate development of core logic, system integration and workflow during **November 16–28, 2026**. This snapshot contains no Git history. Use authentic commit history and any contemporaneous evidence. Do not change timestamps or reconstruct claims.
- [x] Publish the complete source and submission assets in the [public GitHub repository](https://github.com/CodeByHamad/awaz-e-sehat) and link it in the README.
- [x] Deploy a working public HTTPS instance with a fresh synthetic database, verify the landing page and readiness endpoint, and record the URL in the README. [Live demo](https://shannon-leasing-cruz-act.trycloudflare.com)
- [ ] Enter the live HTTPS URL in the competition submission form.
- [ ] Record and upload a public or reviewer-accessible walkthrough of **two minutes or less**. Confirm final duration and permissions. Use [DEMO_SCRIPT.md](DEMO_SCRIPT.md).
- [x] Prepare the presentation deck in PDF or PPTX format. [PDF deck](docs/Awaz-e-Sehat.pdf)

## Release checks

- [x] Provide Windows startup instructions, production container configuration, and a placeholder-only environment template.
- [x] Document feature limits, privacy considerations and which integrations require configuration.
- [x] Prepare fictional accounts and scenario data. Use a separate demo database and a new persistent volume for public hosting.
- [x] Build the frontend, run 49 backend tests and both Chrome smoke suites, and exercise local production startup, allowed-origin checks and secure sessions.
- [x] Review the publication-source text snapshot. A targeted pattern scan found no matching provider credentials, private-key markers, credential-bearing URLs or Pakistani national-ID-like strings among 57 text files. The database, runtime fixtures, private exports and local environment are excluded from publication. This does not establish that any original Git history is clean.
- [ ] Run the Docker image on a Docker-capable host. Check HTTPS, health probes, cookie handling, volume persistence, and startup with the production settings.
- [ ] Inspect the original Git history with an approved secret scanner before publication. Scan all branches and tags. Rotate or revoke credentials if any are found, and remove exposure through the repository owner's approved process. Preserve authentic development provenance.
- [ ] Test live integrations that will be demonstrated, including any configured AI, map, pharmacy, mail or social provider. Do not imply support beyond verified behavior.
- [ ] Add the actual team name, contributor names and roles, and public repository owner with approval.
- [ ] Confirm the final video, deck, source link and live deployment link in the competition submission form.
