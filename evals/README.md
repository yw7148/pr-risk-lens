# Evaluating reviewer judgment

These initial synthetic cases illustrate the project's review philosophy. They
describe hypothetical changes rather than real company code or actual PRs.

Each case includes an indicative assessment (`expected_lean`) and the reasoning
a reviewer should consider. The expected level is not a runtime rule and is
not proof that another conclusion is wrong.

## Evaluation approach

1. Present the case's change and available context to the reviewer without the
   reference assessment or reasoning.
2. Compare its judgment with the indicative assessment.
3. Inspect whether its explanation understands existing expectations, change
   intent, and meaningful uncertainties.
4. Review disagreement manually. A well-grounded alternative can be a good
   judgment, while a matching label with weak reasoning can be a bad one.

The first set is meant to test reasoning, including the ability to distinguish
new behavior from existing expectations. Later versions should use realistic
repository fixtures with context that must be discovered rather than provided
up front, and independently reviewed examples for regression evaluation.

No automated evaluation runner has been implemented yet.
