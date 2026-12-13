Answers to intake round 2 questions, discussed one by one with the user. User's replies are quoted verbatim; the context line before each says what was asked.

1. Apply button (Search page "Apply (N)" and its Pipeline twin "Re-open URLs", backend POST /apply). Asked: keep or remove?
   User: "Remove it"

2. Review queue and Pipeline page. Asked what the Pipeline page should become.
   User: "I want the Pipeline show all the jobs I ever applied with their status. Remove panels in appears in the attached" (the attached screenshots marked the In progress / Applied / Skipped sub-tabs and the yellow "Review queue — confirm after applying on LinkedIn / Confirm applied / Confirm skipped / Re-open URLs" bar)
   User: "2. Remove it" (the Review queue)
   Agreed result: Pipeline page = one table of every job that has a progress stage, from all searches, Status column shows the stage, Status cell click opens the details panel. Remove the sub-tabs, the Review queue bar, the "Review queue" top-menu link, POST /pipeline/confirm.

3. Skip action. Resolved by 1 and 2: "skipped" existed only for Confirm skipped, so it goes away. Hiding unwanted jobs stays with the existing X exclusion buttons. Apply dimming is moot (Apply removed).

4. Rejected jobs on the Pipeline page. Asked: show them (A) or hide them (B)?
   User: "Show them (A)"
   Result: rejected jobs never appear again in search results, but stay visible on the Pipeline page with Status "rejected".

5. Existing data. Real data has 559 jobs; 3 have a stage (1 screening, 2 withdrawn); 1 has an old lifecycle value (in_progress, with stage withdrawn); 0 have old rejected or skipped. Asked: drop the old lifecycle field and keep the 3 existing stages as they are?
   User: "Yes, drop it"
