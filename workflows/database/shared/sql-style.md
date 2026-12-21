# SQL style

> The SQL style every database workflow follows when it writes or rewrites a query. Shared by `query` and `optimize`; the style query in `~/code/workflows/database/context/` shows it by example.

---

- Use lower case SQL keywords
- Use short table aliases
- Use trailing commas
- Include a semicolon on its own final line
- Preserve the `where 1=1` style so filters can be toggled easily
- Prefer joins formatted like the style query
- Prefer CTEs when they improve readability or avoid repeated logic
- Avoid nested queries unless required for correctness or performance
- Add comments for useful toggleable filters or non-obvious logic
- Do not add a default `limit`
