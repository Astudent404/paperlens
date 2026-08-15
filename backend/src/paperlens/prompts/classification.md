Task: Classify this research paper.

Use:

* the supplied taxonomy;
* paper title;
* abstract;
* problem;
* method;
* experiments.

Choose exactly one primary category.

Choose zero or one secondary category.

If no category is appropriate, use "Other".

Also generate concise dynamic tags in three groups:

1. task_tags
2. method_tags
3. application_tags

Rules:

* Prefer established technical terminology.
* Avoid vague tags such as "AI", "research", "technology" when a more precise tag exists.
* Avoid duplicate or near-duplicate tags.
* Do not generate more tags merely to fill space.
* Do not create extremely long tag phrases.
* Maximum 10 tags per group.
* Return confidence from 0.0 to 1.0.

Available taxonomy:

{{taxonomy}}

Paper information:

{{paper_analysis}}

Return valid JSON only.
