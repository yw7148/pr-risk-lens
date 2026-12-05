# PR Risk Lens repository context

## Project and users

PR Risk Lens helps software developers prioritize pull request review attention.
Its output is advisory: it does not approve, reject, or merge pull requests.

## What existing users should be able to expect

- The reviewer makes its own judgment rather than applying fixed risk scores.
- Repository context can inform the judgment through natural language.
- The reviewer reads committed code without modifying the target repository.
- The CLI returns a machine-readable assessment or a clear failure, not a
  fabricated risk label.

## Review preferences

Consider impact on review quality, compatibility of the CLI and its output,
and the confidentiality of repository context. Distinguish changes to the
reviewer's judgment from changes to its presentation or operational setup.

The project's example judgments in `evals/cases.json` are illustrative
references, not mandatory classification rules.
