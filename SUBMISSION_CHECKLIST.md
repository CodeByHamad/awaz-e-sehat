# Final submission checklist

## Mandatory competition requirements

- [x] Disclose external APIs, SDKs, libraries, models, data sources and third-party assets in [README.md](README.md).
- [x] Disclose OpenAI Codex and ChatGPT as development assistants.
- [ ] Substantiate development of core logic, system integration and workflow during **November 16–28, 2026**. The available source history begins with snapshot import `b2420a6` on November 27, followed by documentation changes on November 28. Obtain contemporaneous work records that establish when the core features were developed.
- [x] Publish the complete source and submission assets in the [public GitHub repository](https://github.com/CodeByHamad/awaz-e-sehat) and link it in the README.
- [x] Verify the Railway landing page, `/health`, and `/ready` over public HTTPS and record the URL in the README. [Railway deployment](https://awaz-e-sehat-production.up.railway.app)
- [ ] Enter the live HTTPS URL in the competition submission form.
- [ ] Record and upload a public or reviewer-accessible walkthrough of **two minutes or less**. Confirm final duration and permissions. Use [DEMO_SCRIPT.md](DEMO_SCRIPT.md).
- [x] Prepare the presentation deck in PDF or PPTX format. [PDF deck](docs/Awaz-e-Sehat.pdf)

## Release checks

- [x] Provide Windows startup instructions, production container configuration, and a placeholder-only environment template.
- [x] Document feature limits, privacy considerations and which integrations require configuration.
- [x] Prepare fictional accounts and scenario data. Use a separate demo database and a new persistent volume for public hosting.
- [x] Build the frontend, run 49 backend tests and both Chrome smoke suites, and exercise local production startup, allowed-origin checks and secure sessions.
- [x] Run the wellness Chrome suite against Railway and verify synthetic registration, login, health-history persistence within the running service, cross-account isolation, diet generation, and live Marham results.
- [x] Verify the Railway security patch. New sessions set `Secure` and `HttpOnly`, `/docs` and `/openapi.json` return 404, and both deployment probes still return HTTP 200.
- [x] Verify eligible medication guidance, three live pharmacy price listings, and consultation-specific Marham results for a fictional adult consultation after the Railway security update.
- [x] Review the publication-source text snapshot. A targeted pattern scan found no matching provider credentials, private-key markers, credential-bearing URLs or Pakistani national-ID-like strings among 57 text files. The database, runtime fixtures, private exports and local environment are excluded from publication. This does not establish that any original Git history is clean.
- [ ] Confirm the Railway datastore path matches a mounted volume, verify the backup and restore procedure, and demonstrate persistence through a controlled deployment. Public readiness only verifies database connectivity.
- [ ] Inspect the original Git history with an approved secret scanner before publication. Scan all branches and tags. Rotate or revoke credentials if any are found, and remove exposure through the repository owner's approved process. Preserve authentic development provenance.
- [ ] Test live integrations that will be demonstrated, including any configured AI, map, pharmacy, mail or social provider. Do not imply support beyond verified behavior.
- [ ] Add the official team name and approved contributor names and roles. The public repository is under `CodeByHamad`.
- [ ] Confirm the final video, deck, source link and live deployment link in the competition submission form.
