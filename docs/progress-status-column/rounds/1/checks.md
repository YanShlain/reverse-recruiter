GATE: FAIL
ROUND: 1
SOURCE_SHA: e1c0cb35ff5c103194ff1b760ffaddfc7632f3e6682a3f82fe2f507fc60b877e
TESTS_SHA: cccf1ef3aa76a065411955ab49b7666424b0151a29d5c87a45fe6992e1d6e9bb

- [x] test lock
- [x] forbidden patterns
- [x] backend: uv sync (reused: unchanged since it passed at 19:09:13)
- [x] backend: pytest (reused: unchanged since it passed at 19:09:13) - 328 passed, 2 warnings in 30.50s
- [x] frontend: npm ci (4 s)
- [x] frontend: build (3 s)
- [x] frontend: playwright install (2 s)
- [ ] frontend: test (61 s)

## Failure: frontend: test
```
[WebServer] 2026-12-13 19:10:19,937 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:19,945 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=8.7
[WebServer] 2026-12-13 19:10:20,438 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:20,439 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.7
[WebServer] 2026-12-13 19:10:20,451 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":null,"min_match_score":null,"work_type":[],"max_pages":3}
[WebServer] 2026-12-13 19:10:20,458 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=6.9
[WebServer] 2026-12-13 19:10:20,858 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:20,859 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:20,876 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":100,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:20,884 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=8.7
[WebServer] 2026-12-13 19:10:21,294 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:21,295 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.2
[WebServer] 2026-12-13 19:10:21,306 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:21,314 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=8.8
[WebServer] 2026-12-13 19:10:21,678 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:21,679 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-13 19:10:22,044 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:22,045 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:22,495 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:22,496 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:22,500 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:22,507 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=10.9
[WebServer] 2026-12-13 19:10:22,811 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:22,812 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:22,826 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:22,834 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=7.6
[WebServer] 2026-12-13 19:10:23,211 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:23,212 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:23,319 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:23,320 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-13 19:10:23,334 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":60,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:23,343 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=9.4
[WebServer] 2026-12-13 19:10:23,728 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:23,729 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.1
[WebServer] 2026-12-13 19:10:23,837 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:23,838 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:24,296 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:24,297 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:24,796 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:24,797 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-13 19:10:25,529 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:25,530 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-13 19:10:26,179 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:26,180 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
(node:12488) Warning: The 'NO_COLOR' env is ignored due to the 'FORCE_COLOR' env being set.
(Use `node --trace-warnings ...` to show where the warning was created)
(node:4032) Warning: The 'NO_COLOR' env is ignored due to the 'FORCE_COLOR' env being set.
(Use `node --trace-warnings ...` to show where the warning was created)
[WebServer] 2026-12-13 19:10:42,282 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:42,283 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.1
[WebServer] 2026-12-13 19:10:42,912 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:42,913 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.0
[WebServer] 2026-12-13 19:10:43,512 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:43,513 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=1.2
[WebServer] 2026-12-13 19:10:44,080 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:44,080 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.9
[WebServer] 2026-12-13 19:10:44,624 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/session/ensure query=- body=-
[WebServer] 2026-12-13 19:10:44,625 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/session/ensure status=200 duration_ms=0.8
[WebServer] 2026-12-13 19:10:44,637 INFO backend.api.middleware.request_logging API request method=POST path=/api/v1/search/ query=- body={"keywords":"(\"Software Engineer\" OR \"AI Engineer\" OR \"Staff Engineer\" OR \"Tech Lead\" OR \"Backend\" OR \"Developer\" OR \"Team Lead\" OR \"Team Leader\" OR \"Software Engineering Manager\" OR \"SW Engineer\" OR \"Full Stack Engineer\" OR \"Back End Developer\") NOT (Researcher OR PhD OR Intern)","location":"Central District, Israel","max_days_old":7,"min_match_score":null,"work_type":["on-site","hybrid"],"max_pages":3}
[WebServer] 2026-12-13 19:10:44,658 INFO backend.api.middleware.request_logging API response method=POST path=/api/v1/search/ status=200 duration_ms=22.3
```
