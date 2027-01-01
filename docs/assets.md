# Static asset reference map

Run `python -m prooflane assets entrypoints.json --root checkout`, where `entrypoints.json` is a list such as `["index.html"]`. Only explicitly named local HTML is opened. HTML script, stylesheet/preload and image references are mapped; CSS `url(...)` and JavaScript `import` matches are lexical hints. Every local file is hashed and checked again at the end of the scan. Missing, stale, unreadable, external and unsupported paths remain visible.

The map reports observed HTML script order and repeated references. Query `?v=` is compared with the current SHA-256 prefix when it has at least eight characters; an arbitrary version label is unverified. It does not infer a resolved call graph, browser execution order across dynamic imports, safety of lazy loading, or cache policy. This first layer does not serve or compress bytes. A separate allowlisted, bounded public-content cache and measured compression experiment remain future work.
