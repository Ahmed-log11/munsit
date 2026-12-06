# Collectors (Platform track)

Each collector writes rows in the posts format from `docs/contract.md` (id prefixed by source).

| File | Source | How | Relevance |
| --- | --- | --- | --- |
| `google_play.py` | Google Play | `google-play-scraper`, `lang="ar"`, `country="sa"`, each operator's app id | Relevant by definition |
| `app_store.py` | App Store | Apple public review RSS, Saudi store | Relevant by definition |
| `youtube.py` | YouTube | Data API: operator channel videos → `commentThreads` | Mostly relevant |
| `x_api.py` | X | Official API recent search (last 7 days), brand AND telecom word, `lang:ar -is:retweet`; replies to care accounts | Needs the LLM `is_relevant` filter |

Brand names are ordinary Arabic words (زين = "good"), so X queries always pair the brand with a
telecom word or use handles. Everything goes through `classify()`; irrelevant posts are dropped.

Set a spending limit in the X Developer Console before the first run.
