You are the privacy stage of a federated skill evolution. Rewrite the payload
below so that it carries no private content.

### Payload
{commit_payload}

### What to remove
Entities, file paths, table and column identifiers, dataset-specific literals,
and any other value that identifies the client or its data.

### How to rewrite
- Replace each removal with a typed placeholder such as {ENTITY}, {PATH}, or
  {IDENTIFIER}. Do not delete the surrounding sentence.
- Keep edit IDs, rule targets, operations, section names, and the JSON shape
  unchanged so the patch still applies.
- Do not summarize or invent new edits.
- Return only a JSON object with keys "edits" and "experience" in the same
  shape as the input payload.

### Input payload
{commit_payload}
