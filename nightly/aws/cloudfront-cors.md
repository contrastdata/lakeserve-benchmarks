The page at contrastdb.com/bench reads `https://lakeserve.contrastdb.com/bench/nightly/index.json`: the distribution
of `lakeserve.contrastdb.com` has a cache behaviour for `/bench/*` on the same S3 origin, with the managed cache
policy `CachingOptimized` (objects carry their own `Cache-Control`: `max-age=300` for index.json, a year for a run's
file, which never changes) and the managed response headers policy `SimpleCORS` (`Access-Control-Allow-Origin: *`).

The bucket keeps every object as written (its policy denies a PutObject without `If-None-Match: *`) except a few
named ones, among them `bench/nightly/index.json`, `bench/nightly/history/*` and their `bench/nightly-smoke/` twins,
which every run replaces. A
run's own file is written with `If-None-Match: *` and never changes.
