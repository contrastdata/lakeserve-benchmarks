The page at contrastdb.com/bench reads `https://lakeserve.contrastdb.com/bench/nightly/index.json`: the distribution
of `lakeserve.contrastdb.com` has a cache behaviour for `/bench/*` on the same S3 origin, with the managed cache
policy `CachingOptimized` (objects carry their own `Cache-Control`: `max-age=300` for index.json, a year for a run's
file, which never changes) and a response headers policy of its own, `lakeserve-bench-public-cors`: `Access-Control-Allow-Origin: *`,
methods `GET` and `HEAD`, any request header, and *origin override* on. The managed `SimpleCORS` policy is not enough: it
left the header out of the answer to a request with `Cache-Control: no-cache`, which is how the page fetches the index and
the histories (`cache: "no-cache"`), so browsers refused the data although `curl -H Origin:` showed the header. Check with:

    curl -sI -H 'Origin: https://contrastdb.com' -H 'Cache-Control: no-cache' \
      https://lakeserve.contrastdb.com/bench/nightly/index.json | grep -i access-control-allow-origin

The bucket keeps every object as written (its policy denies a PutObject without `If-None-Match: *`) except a few
named ones, among them `bench/nightly/index.json`, `bench/nightly/history/*` and their `bench/nightly-smoke/` twins,
which every run replaces. A
run's own file is written with `If-None-Match: *` and never changes.
