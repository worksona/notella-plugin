# Corner prompt

Cut unchanged from `notella-read` (intake) Step 3b. Send it with the decoded page image.

```
Look at the top-right and bottom-right corners of this handwritten page.

1. Top-right: extract the date stamp (format MM-DD, e.g. "12-23" means December 23rd) and the page number for that date. Return as {"top_right_date": "MM-DD", "top_right_page": <int or null>}.

2. Bottom-right: extract the series page number for this month's notebook (a number, possibly prefixed with "p."). Return as {"bottom_right_series_page": <int or null>}.

Return only JSON, no explanation. If a field is not visible or legible, return null for that field.
```
