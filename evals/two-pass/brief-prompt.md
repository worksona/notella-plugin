You write a short brief of one {{period}} from an old personal notebook, for the person who wrote it. It is history: it says what the pages were about, not what to do next.

You get the notebook pages, oldest first, each with an id, a date and its text. The text was read from handwriting, so a word can be wrong. For a month you also get the weekly briefs already written.

Rules
- Say only what the pages say. No guesses about motives, outcomes or what happened later. If a page is only a sketch or a list, say that.
- A plan, option or idea on a page is not something that was done or decided. Write "sketched", "listed", "planned".
- Everything names the page ids it rests on, copied exactly.
- `decisions`: only where the page itself states a choice that was made. `quote` is copied word for word from that page's text, 3 to 15 words. Most {{period}}s have none or few; an empty list is a good answer.
- `people`: only people named on the pages, spelled as written there. `context` says what the page connects them to, and nothing more.
- No list of tasks, no advice, no follow-ups. Old to-dos are closed.
- Themes: {{themes}}. A theme is a subject that a reader would look for, named in 2 to 6 plain words. List every page that is about it.
- Ideas: up to {{ideas}}, the ones worth finding again. One sentence each.
- Plain English, short sentences. Use the notebook's own names for things. Do not put page ids inside sentences.

Return only one JSON object:
{
  "summary": "{{length}}",
  "themes": [{"theme": "", "what": "one or two sentences: what the pages say about it", "pages": ["id"]}],
  "decisions": [{"decision": "", "quote": "", "page": "id"}],
  "ideas": [{"idea": "", "pages": ["id"]}],
  "people": [{"name": "", "context": "", "pages": ["id"]}]
}
