Task: Extract bibliographic and high-level metadata from the research paper.

Use the provided chunks, especially the paper header, abstract, introduction, references to project/code URLs, and relevant metadata.

Return JSON matching the provided schema.

Extract:

* title;
* authors;
* abstract;
* publication type;
* venue if explicitly stated;
* publication date or year;
* DOI;
* arXiv ID;
* language;
* author-provided keywords if available.

Rules:

* Do not infer a venue merely from formatting.
* Do not invent DOI or arXiv ID.
* Do not guess publication dates.
* If only the year is known, populate only year.
* Keep the title in the original language.
* Preserve author names as written.
* Do not include affiliations inside author names.

Return valid JSON only.

Paper content:

{{document_chunks}}
