GATE: FAIL
ROUND: 2
SOURCE_SHA: 9aa49a8f548810478c9bc393c7996ca00d2fe8156de03e91a9598d2641315acf
TESTS_SHA: 5e7ebaf4fdb982070d25387e76b2fb69780758d551bda21de59285f699c41943

- [x] test lock
- [x] forbidden patterns
- [x] api: uv sync (reused: unchanged since it passed at 15:26:27)
- [x] api: pytest (reused: unchanged since it passed at 15:26:27) - 234 passed in 8.62s
- [x] web: npm ci (5 s)
- [x] web: build (3 s)
- [x] web: playwright install (2 s)
- [ ] web: test (33 s)

## Failure: web: test
```
[WebServer] 2026-12-09 15:29:49,028 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:49,030 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.9
[WebServer] 2026-12-09 15:29:49,222 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:49,222 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/session/ensure status=200 duration_ms=0.8
[WebServer] 2026-12-09 15:29:49,225 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:49,226 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.4
[WebServer] 2026-12-09 15:29:49,233 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/ query=- body=-
[WebServer] 2026-12-09 15:29:49,233 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/ status=200 duration_ms=0.4
[WebServer] 2026-12-09 15:29:49,235 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Tel Aviv District, Israel","max_days_old":7,"min_match_score":60,"work_type":[],"max_pages":3}
[WebServer] 2026-12-09 15:29:49,237 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=2.9
[WebServer] 2026-12-09 15:29:49,587 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:49,587 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/saved status=200 duration_ms=0.5
[WebServer] 2026-12-09 15:29:49,590 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:49,592 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.8
[WebServer] 2026-12-09 15:29:49,686 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:49,686 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/session/ensure status=200 duration_ms=0.3
[WebServer] 2026-12-09 15:29:49,688 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:49,689 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-09 15:29:49,700 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/ query=- body=-
[WebServer] 2026-12-09 15:29:49,700 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/ status=200 duration_ms=0.4
[WebServer] 2026-12-09 15:29:49,702 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Tel Aviv District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-09 15:29:49,703 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=1.1
[WebServer] 2026-12-09 15:29:50,129 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:50,129 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/saved status=200 duration_ms=0.3
[WebServer] 2026-12-09 15:29:50,132 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:50,133 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.5
[WebServer] 2026-12-09 15:29:50,349 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:50,350 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/session/ensure status=200 duration_ms=0.4
[WebServer] 2026-12-09 15:29:50,351 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:50,353 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.4
[WebServer] 2026-12-09 15:29:50,366 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/ query=- body=-
[WebServer] 2026-12-09 15:29:50,367 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/ status=200 duration_ms=0.6
[WebServer] 2026-12-09 15:29:50,368 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Tel Aviv District, Israel","max_days_old":null,"min_match_score":null,"work_type":[],"max_pages":3}
[WebServer] 2026-12-09 15:29:50,369 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=0.8
[WebServer] 2026-12-09 15:29:50,740 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:50,741 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/saved status=200 duration_ms=0.4
[WebServer] 2026-12-09 15:29:50,743 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:50,745 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.2
[WebServer] 2026-12-09 15:29:50,833 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:50,834 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/session/ensure status=200 duration_ms=0.4
[WebServer] 2026-12-09 15:29:50,835 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:50,836 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-09 15:29:50,858 INFO backend.api.middleware.request_logging API request method=OPTIONS path=/api/v1/search/ query=- body=-
[WebServer] 2026-12-09 15:29:50,859 INFO backend.api.middleware.request_logging API response method=OPTIONS path=/api/v1/search/ status=200 duration_ms=0.6
[WebServer] 2026-12-09 15:29:50,861 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Tel Aviv District, Israel","max_days_old":7,"min_match_score":100,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-09 15:29:50,862 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=1.4
[WebServer] 2026-12-09 15:29:51,240 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:51,241 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.5
[WebServer] 2026-12-09 15:29:51,324 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:51,325 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.2
[WebServer] 2026-12-09 15:29:51,338 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Tel Aviv District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-09 15:29:51,340 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=1.3
[WebServer] 2026-12-09 15:29:51,669 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:51,670 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.4
[WebServer] 2026-12-09 15:29:51,739 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:51,740 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-09 15:29:52,054 INFO backend.api.middleware.request_logging API request method=GET path=/api/v1/search/saved query=- body=-
[WebServer] 2026-12-09 15:29:52,056 INFO backend.api.middleware.request_logging API response method=GET path=/api/v1/search/saved status=200 duration_ms=1.6
[WebServer] 2026-12-09 15:29:52,122 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-09 15:29:52,123 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
```
