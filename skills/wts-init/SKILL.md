---
name: wts-init
description: Configure the OpenAPI source in this project when the developer explicitly invokes wts-init for first use or reconfiguration.
disable-model-invocation: true
---

# Configure the project

Begin on an explicit request to run this skill. Installation ends before this step.

1. Work from the API project root. Read an existing `.open-docs/config.json` first. Reuse a working source on repeat runs. When it needs to change, preserve existing cards, progress and reviewed contracts.
2. Look for the project's documented OpenAPI export command or maintained OpenAPI file. In a monorepo, use the service named by the developer. Ask which source to use if several are plausible. If the project has no source, explain what the developer needs to supply. The operation list comes from OpenAPI.
3. Verify the chosen source using the project's normal environment. Parse the output as JSON or YAML and confirm that it contains an `openapi` version and a `paths` object. Prefer an existing offline export when available. An exporter runs in its configured working directory and writes the document to stdout.
4. Save the working source in `.open-docs/config.json`, using paths relative to the API project root. Choose one of the two shapes below. Substitute the real path or command. Keep credentials in the project's environment.

```json
{"source": {"file": "contracts/openapi.json"}}
```

```json
{"source": {"cwd": "services/ledger", "argv": ["make", "-s", "export-openapi"]}}
```

Create `.open-docs/cards/` as needed. In the [conversation language](../wts-describe/SKILL.md#conversation-language), report the verified source and one actual method and path. If the project has no accepted route list, mention `python3 .open-docs/tool/build_openapi.py --accept-routes` to start tracking added and removed operations. Save a reviewed baseline only at the developer's explicit request.
