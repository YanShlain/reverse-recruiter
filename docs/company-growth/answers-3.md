# Answers 3

## User reply (verbatim)

> Approve with refetch

## The question it answers (orchestrator's wording, shown to the user)

"Your 221 stored jobs won't get growth by themselves. They were fetched under the other account and have no insights block, and searches reuse stored details (SearchService._cached_details). Two ways to handle it: delete data/pipeline_jobs.json and lose your statuses and interviews, or approve with a small addition: refetch any stored job that has no insights block."

"Do you approve the plan, with or without the refetch for stored jobs?"

So the user approves the plan with this one addition: when a search finds a job already stored whose description has no Premium insights block, fetch its details again instead of reusing the cached ones. The 30% threshold stays as proposed.
