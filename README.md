# PR Risk Lens

**Review the consequences, not just the diff.**

An AI-powered pull request risk reviewer that reasons about existing user
expectations, data, and change intent.

PR Risk Lens aims to help reviewers decide how deeply a change deserves to be
reviewed. Instead of scoring file paths, lines of code, or change categories
against a fixed policy, it gives an AI reviewer a clear philosophy and the
context needed to make its own engineering judgment.

> Early-stage MVP: a local, read-only reviewer CLI. GitHub integration and
> real-world judgment evaluations are not available yet.

## Risk philosophy

Risk reflects the consequences and uncertainty of a change, not its technical size.

| Risk | Judgment tendency | Reviewer focus |
| --- | --- | --- |
| Low | Existing expectations are preserved, and the intended outcome is reasonably clear. | Implementation |
| Medium | Existing expectations are likely preserved, but the intended change introduces meaningful uncertainty. | Assumptions and design |
| High | The change could meaningfully alter or compromise existing user expectations, data, or relied-upon behavior. | Compatibility and consequences |

These descriptions are tendencies, not classification rules. A reviewer can
reach a different conclusion when the surrounding context warrants it.

For instance, adding an optional environment variable to an isolated internal
tool might be routine; changing a single condition in an existing order flow
might have far-reaching consequences. A clear, intentional bug fix may change
behavior without violating what users reasonably expect.

## Reviewer architecture

```text
PR intent and diff
        |
        v
Context-aware AI reviewer <--- Reviewer persona
        |
        +--- Explore repository and code references
        +--- Identify affected services and existing behavior
        +--- Consult relevant tests and repository docs
        |
        v
Risk judgment + evidence + questions worth reviewing
```

The reviewer chooses what context to investigate and makes the final judgment.
Past human feedback informs future judgments without becoming a mandatory rule.
No numerical risk formula or path-based risk overrides are planned.

## Quick start

Requirements: Python 3.9+, Git, and access to a tool-capable model through an
OpenAI-compatible Chat Completions API. No Python packages are required.

```sh
git clone https://github.com/yw7148/pr-risk-lens.git
cd pr-risk-lens

# Set credentials in your environment, not in repository files.
export RISK_LENS_API_KEY="<your API key>"
export RISK_LENS_MODEL="<your tool-capable model ID>"

python3 risk_lens.py \
  --repo /path/to/your/repository \
  --base main \
  --head feature/my-change \
  --intent "Add an isolated report for the operations team" \
  --trace
```

The default API base URL is `https://api.openai.com/v1`. Set
`RISK_LENS_BASE_URL` or pass `--base-url` for another compatible provider.
`OPENAI_API_KEY` is also accepted if `RISK_LENS_API_KEY` is unset.
The selected endpoint and model must support function calling. The endpoint
receives the diff, context, intent, and the code the reviewer chooses to inspect,
so use an approved provider and never commit secrets to the reviewed repository.

### Customize the reviewer

Add a natural-language file to the repository being reviewed:

```text
your-repository/
└── .risk-lens/
    └── context.md
```

For example:

```markdown
# Repository context

## Services
- user-api serves customer-facing purchase and account experiences.
- admin-api supports internal operations. Some actions also change customer data.

## Existing expectations
- Customers can view existing orders and payment history.
- New features normally preserve existing settings and behavior.

## Review preferences
- Focus on existing customer experience and data integrity.
- Separate operational prerequisites from meaningful changes to user behavior.
- Provide the report in Korean.

## Context sources
- docs/architecture.md explains service boundaries.
- docs/orders.md describes the order lifecycle.
```

There is no required schema or risk-scoring configuration. The reviewer uses
the document as additional information about the team and system. It is read
from the merge-base commit, not from the proposed change, so first introduce it
in the target branch and merge before reviewing later changes. If it is absent,
the reviewer uses its default persona and repository exploration.

See this project's own [context file](.risk-lens/context.md) for another example.

### What the MVP does

- Resolves the base/head commits and reviews their merge-base diff.
- Supplies the optional repository context and change intent.
- Lets the model choose which tracked files, diff sections, and code references
  to inspect, in either snapshot.
- Returns a JSON assessment with the model's risk label, explanation, existing
  expectations, uncertainties, evidence, review questions, operational checks,
  limitations, and review scope.

Only committed snapshots are inspected: no arbitrary shell commands, worktree
reads, file writes, or GitHub mutations are exposed to the model. Large results
are paginated or explicitly limited. The investigation has a configurable
round budget (`--max-rounds`, default 8); `--trace` shows tool names on stderr.
The reviewer may stop earlier. An invalid model response fails rather than
silently fabricating a risk label.

### Example output

Illustrative only, not a recorded live evaluation:

```json
{
  "risk": "medium",
  "summary": "Existing order views are unchanged, but refund aggregation needs clarification.",
  "existing_expectations": ["Existing order views remain unchanged."],
  "uncertainties": ["Refund aggregation is unspecified."],
  "evidence": ["head:reports/orders.py:42"],
  "review_questions": ["Should refunded orders count toward the report?"],
  "operational_checks": [],
  "limitations": [],
  "review_scope": {
    "base": "<merge-base commit>",
    "head": "<proposed commit>",
    "context": ".risk-lens/context.md",
    "tool_calls": 3,
    "investigation_budget_reached": false
  }
}
```

## Development

```sh
python3 -m unittest discover -s tests -v
```

Tests use temporary Git repositories and a mock model endpoint. No API key is
needed. They verify the plumbing, not the accuracy of AI risk judgments.

## Roadmap

- [x] Reviewer philosophy and synthetic examples
- [x] Local CLI with natural-language repository context and read-only tools
- [ ] Evaluate real model judgments on representative repository fixtures
- [ ] GitHub Actions integration
- [ ] Human feedback as reasoning examples

## Project foundations

- [Reviewer persona](prompts/risk-reviewer.md)
- [Initial evaluation cases](evals/cases.json)
- [Evaluation approach](evals/README.md)

## License

[MIT](LICENSE)
