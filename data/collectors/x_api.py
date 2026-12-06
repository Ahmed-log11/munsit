"""X recent search -> data/x.csv.  STUB.

TODO(Platform):
- Bearer token in .env (X_BEARER_TOKEN); spending limit set in the Developer Console
- GET https://api.x.com/2/tweets/search/recent with query, max_results=100, paginate with next_token
- tweet.fields=created_at,lang,geo ; expansions=geo.place_id for area when available
- cache raw responses to data/raw/x/ so a re-run costs nothing
"""

# One query per operator: brand (name variants or handle) AND a telecom word.
QUERY_TEMPLATE = '({brand}) (باقة OR صلاحية OR الشبكة OR النت OR شريحة OR تجديد) lang:ar -is:retweet'
OPERATORS = {
    # "operator_name": '"name in arabic" OR name_en OR @handle',
}
