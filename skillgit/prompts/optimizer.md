You are improving a shared skill document using evidence from one client.
The client holds a private training set; you see scored execution trajectories,
not gold answers.

### Current skill document
{current_document}

### Execution trajectories on this client's slice
{trajectories}

### Global experience document
{global_experience}

### Editing contract
Propose at most {edit_budget} edits over named rules. Allowed operations:
- append: target is the new rule name; content is only the new rule body.
- insert-after: target is an existing rule name; content is one complete
  "## RULE:name" block to insert immediately after it.
- replace: target is an existing rule name; content is its replacement body.

Ground every edit in the trajectories. Do not repeat a revision recorded as
rejected in global experience. Keep the full document under {size_ceiling}
estimated tokens.

Return only one JSON object with this shape:
{
  "edits": [
    {
      "operation": "append|insert-after|replace",
      "target": "rule-name",
      "content": "exact revision text",
      "evidence": ["trajectory-grounded reason"]
    }
  ],
  "experience": {
    "summary": "what this round established",
    "failure_patterns": ["one reusable failure pattern per entry"],
    "expected_effect": "expected effect of these edits"
  }
}

Do not edit a rule that the patch does not name. Do not include private task
data, client identifiers, paths, table names, or gold answers.
