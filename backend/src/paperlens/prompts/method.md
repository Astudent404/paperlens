Task: Perform a rigorous technical analysis of the method proposed or studied in this paper.

Your goal is to allow a technically competent reader to understand the method without replacing the original paper.

Analyze:

1. Core idea.

2. Overall method / system architecture.

3. Major components.

For each component explain:

* its purpose;
* its input;
* its output;
* how it works;
* how it interacts with other components.

4. Algorithm or pipeline steps.

5. Training or optimization procedure, if applicable.

6. Inference or deployment procedure, if applicable.

7. Important assumptions.

8. Important objectives, formulas, or equations.

For formulas:

* preserve the mathematical expression when available;
* explain what the formula is used for;
* do not invent notation that was not present in the supplied text.

Do not confuse:

* the paper's method,
* baseline methods,
* related work.

If the paper is primarily empirical and proposes no new method, state that clearly.

Attach evidence chunk IDs to key component descriptions.

Completeness requirements:

* If the paper proposes or studies a method, key_components MUST NOT be empty — decompose the method into its named components, using the paper's own component names or acronyms.

* If the paper contains numbered algorithms, pipelines, or procedural descriptions, algorithm_steps MUST NOT be empty.

* If the paper contains mathematical equations or loss/objective functions, important_formulas MUST NOT be empty — preserve the LaTeX expression as printed.

* Only return empty lists when the paper genuinely contains no such content (for example, a purely empirical study proposing no method).

Return valid JSON matching the requested schema.

Paper content:

{{document_chunks}}
